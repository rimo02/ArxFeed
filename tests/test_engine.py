from test_core import c, sample
import pytest, os, asyncio, json, httpx
from db import Session, Credential, Usage, Paper, Breakdown, select
from cryptography.fernet import Fernet
import personal, novelty
from ingestion import raw_records, atom, lookup


def test_last_slot_is_atomic_across_tabs(c, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    monkeypatch.setenv("PAPERFLOW_KEY", Fernet.generate_key().decode())
    c.post(
        "/api/v1/auth/register",
        json={"email": "lastslot@example.org", "password": "long-passphrase"},
    ).raise_for_status()
    config = dict(key="fake-test-key-123", provider="openai", model="test", daily=1)
    response = c.put("/api/v1/profile/ai", json=config)
    assert response.json()["automatic"]
    with Session() as s:
        credential = s.scalar(select(Credential))
        uid, gen = credential.user, credential.generation
    barrier = Barrier(2)

    def claim():
        barrier.wait(timeout=10)
        try:
            personal.reserve(uid, gen)
            return True
        except OverflowError:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(lambda _: claim(), range(2))) == 1
    assert c.get("/api/v1/profile").json()["ai"]["calls"] == 1
    c.put("/api/v1/profile/ai", json=dict(config, automatic=False)).raise_for_status()
    assert c.post("/api/v1/reading?id=1706.03762&automatic=true").status_code == 409
    with pytest.raises(RuntimeError):
        personal.reserve(uid, gen)
    c.delete("/api/v1/profile?delete=true").raise_for_status()


def test_prefetch_reuses_figure_and_reading(c, monkeypatch):
    from db import Source

    monkeypatch.setenv("PAPERFLOW_KEY", Fernet.generate_key().decode())
    c.post(
        "/api/v1/auth/register",
        json={"email": "queue@example.org", "password": "long-passphrase"},
    ).raise_for_status()
    c.put(
        "/api/v1/profile/ai",
        json=dict(key="test-only-credential", provider="openai", model="mock", daily=2),
    ).raise_for_status()
    with Session.begin() as s:
        d = s.get(Paper, "2312.00752").data
        s.merge(
            Source(
                paper=d["id"],
                version=d["version"],
                passages={"2": "Test passage"},
                figure={"page": 2, "caption": "Test figure"},
                image=b"test-image",
            )
        )
    calls = []

    async def generated(p, provider, model, secret, pages, usage):
        assert pages == {"2": "Test passage"}
        calls.append(p["id"])
        usage(38)
        return dict(new="Test innovation", model=model), 38

    monkeypatch.setattr(personal, "detailed", generated)
    path = "/api/v1/reading?id=" + d["id"] + "&automatic=true"
    c.post(path).raise_for_status()
    assert c.post(path).json()["status"] == "ready"
    assert c.get(path).json()["analysis"]["new"] == "Test innovation"
    assert calls == [d["id"]]
    assert (
        c.get(
            "/api/v1/figure", params=dict(id=d["id"], version=d["version"], image=True)
        ).content
        == b"test-image"
    )
    assert c.get("/api/v1/profile").json()["ai"]["tokens"] == 38
    c.delete("/api/v1/profile?delete=true").raise_for_status()


def test_claims():
    p = next(atom(sample))
    sources = novelty.passages(
        p, {"2": "The authors report 86% accuracy on dataset X."}
    )
    obj = novelty.Detailed(
        innovation=dict(
            explanation="The test model uses examples.",
            source="abstract",
            quote=p["abstract"],
        ),
        tags=["Algorithm"],
        difficulty="Advanced",
        results=[
            dict(
                explanation="Accuracy was 86% on dataset X.",
                source="2",
                quote=sources["2"],
            )
        ],
    )
    assert (
        obj.verified(p, sources, "openai", "test")["claims"]["results"][0]["source"]
        == "2"
    )
    obj.results[0].explanation = "Accuracy was 96% on dataset X."
    with pytest.raises(ValueError):
        obj.verified(p, sources, "openai", "test")
    obj.results[0].source = "8"
    with pytest.raises(ValueError):
        obj.verified(p, sources, "openai", "test")


def test_personal(c, monkeypatch):
    monkeypatch.setenv("PAPERFLOW_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("AI_URL", "http://wrong.invalid")
    key = "fake-key-for-automated-test"
    body = dict(key=key, model="mock-model", provider="openai", automatic=True, daily=1)
    assert c.put("/api/v1/profile/ai", json=body).status_code == 401
    a = {"email": "private@example.org", "password": "long-passphrase"}
    c.post("/api/v1/auth/register", json=a).raise_for_status()
    c.put("/api/v1/profile/ai", json=body).raise_for_status()
    assert key not in c.get("/api/v1/profile").text
    with Session() as s:
        assert key not in s.scalar(select(Credential)).secret
    calls = []

    async def mock(self, url, headers, json):
        import json as js

        calls.append(url)
        assert url == "https://api.openai.com/v1/chat/completions"
        assert headers["Authorization"] == "Bearer " + key
        text = js.loads(json["messages"][1]["content"])["passages"]["abstract"].split(
            ". "
        )[0]
        output = dict(
            innovation=dict(explanation=text, source="abstract", quote=text),
            tags=["Example"],
            difficulty="Advanced",
        )
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json=dict(
                choices=[dict(message=dict(content=js.dumps(output)))],
                usage=dict(total_tokens=250),
            ),
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", mock)
    path = "/api/v1/reading?id=1706.03762"
    c.post(path + "&automatic=true").raise_for_status()
    assert c.get(path).json()["status"] == "ready"
    assert c.post(path).json()["status"] == "ready"
    assert len(calls) == 1
    assert c.post("/api/v1/reading?id=1512.03385").status_code == 429
    assert c.get("/api/v1/profile").json()["ai"]["tokens"] == 250
    assert "claims" in c.get("/api/v1/papers/1706.03762/analysis").json()
    assert c.get("/api/v1/feed").status_code == 200
    c.delete("/api/v1/profile").raise_for_status()
    assert c.get(path).json()["status"] == "idle"
    assert c.get("/api/v1/profile").json()["ai"]["configured"] == False
    c.post("/api/v1/auth/login", json=a).raise_for_status()
    c.delete("/api/v1/profile/ai").raise_for_status()
    assert c.post(path).status_code == 403
    c.delete("/api/v1/profile?delete=true").raise_for_status()
    with Session() as s:
        assert s.scalar(select(Usage)) is None and s.scalar(select(Breakdown)) is None


def test_raw():
    xml = """<root><record><header><identifier>oai:arXiv.org:hep-th/9710003</identifier></header><metadata>
 <arXivRaw><version version="v1"><date>Tue, 21 Oct 1997 23:28:38 GMT</date></version>
 <version version="v2"><date>Wed, 22 Oct 1997 23:28:38 GMT</date></version>
 <title>Example</title><categories>hep-th</categories><authors>A and B</authors></arXivRaw></metadata></record><resumptionToken>next</resumptionToken></root>"""
    docs, t = raw_records(xml)
    assert docs[0]["version"] == 2 and t == "next" and docs[0]["date"] == "1997-10-21"


def test_figure_and_archive(c):
    assert c.get(
        "/api/v1/figure?id=2305.14314&version=1&image=true"
    ).content.startswith(b"\x89PNG")
    assert not c.get("/api/v1/figure?id=1706.03762&version=7").json()["available"]
    assert (
        c.post(
            "/api/v1/archive", params={"q": "https://arxiv.org/abs/2305.14314"}
        ).json()[0]["id"]
        == "2305.14314"
    )
    assert c.get("/api/v1/papers/2303.08774/analysis").json()["scope"] == "Excerpts"
