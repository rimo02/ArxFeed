import os, sys, tempfile, pathlib, asyncio

root = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "apps/api"))
os.environ["LIVE_FEED"] = "0"
os.environ["DATABASE_URL"] = "sqlite:///" + tempfile.mkdtemp() + "/test.db"
os.environ["ORIGIN"] = "http://localhost:3000"
os.environ.pop("ADMIN_KEY", None)
from main import app
from fastapi.testclient import TestClient
from db import *
from ingestion import atom, rss, oai, gate, checkpoint, previous
from novelty import Reading, generate
import pytest


def test_provider_failure(monkeypatch):
    import httpx

    monkeypatch.setenv("AI_MODEL", "example")
    monkeypatch.setenv("AI_PROVIDER", "ollama")

    async def unavailable(*args, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(httpx.AsyncClient, "post", unavailable)
    d = next(atom(sample))
    with pytest.raises(httpx.ConnectError):
        asyncio.run(generate(d))
    assert "analysis" not in d


def test_announcement():
    from ingestion import announcements

    raw = """<rss><item><guid>oai:arXiv.org:0000.00001v3</guid>
    <pubDate>Wed, 16 Dec 2026 00:00:00 -0500</pubDate><category>math.NT</category>
    <description>Announce Type: replace Abstract: A test revision.</description></item></rss>"""
    d = next(announcements(raw))
    assert d["version"] == 3 and d["date"] == "2026-12-16"
    assert d["abstract"] == "A test revision."


sample = """<feed xmlns="http://www.w3.org/2005/Atom"><entry>
<id>https://arxiv.org/abs/0000.00001v2</id><published>2001-01-01</published>
<title>Test model</title><author><name>A</name></author>
<category term="cs.LG"/><category term="stat.ML"/>
<summary>Our test model uses examples.</summary></entry></feed>"""


@pytest.fixture
def c():
    with TestClient(app, headers={"X-PaperFlow": "1"}) as c:
        yield c


def test_ingest(c):
    d = next(atom(sample))
    assert d["version"] == 2 and len(d["categories"]) == 2
    with Session.begin() as s:
        assert save(s, d)
        assert not save(s, d)
        assert not save(s, dict(d, version=1))
        assert save(s, dict(d, version=3))
    checkpoint("example", token="cursor")
    assert previous("example")["token"] == "cursor"
    assert rss(
        "<rss><item><link>https://arxiv.org/abs/0000.00001</link></item></rss>"
    ) == {"0000.00001": None}
    assert (
        oai(
            "<root><record><header><identifier>oai:arXiv.org:0000.00001</identifier></header></record><resumptionToken>A</resumptionToken></root>"
        )[1]
        == "A"
    )


def test_evidence(monkeypatch):
    d = next(atom(sample))
    a = Reading(new=d["abstract"], tags=["Algorithm"], difficulty="Advanced")
    assert a.verified(d, "test")["evidence"] == [d["abstract"]]
    a.result = "95% accuracy"
    with pytest.raises(ValueError):
        a.verified(d, "test")
    monkeypatch.setenv("AI_PROVIDER", "")
    assert asyncio.run(generate(d)) == (None, 0)


def test_gate(monkeypatch):
    from contextlib import nullcontext

    class Stub:
        value = 0

        def lock(self, *args, **kwargs):
            return nullcontext()

        def get(self, k):
            return self.value

        def set(self, k, v):
            self.value = v

    r = Stub()
    delays = []
    monkeypatch.setattr(time, "sleep", delays.append)
    for _ in range(2):
        with gate(r):
            pass
    assert 3 < delays[0] <= 3.1


def test_cursor(c):
    a = c.get("/api/v1/feed/latest?limit=4").json()
    b = c.get("/api/v1/feed/latest?cursor=" + str(a["next"])).json()
    assert len(a["items"]) == 4 and a["items"][-1]["date"] >= b["items"][0]["date"]
    assert c.get("/api/v1/feed?limit=0").status_code == 422
    assert c.get("/api/v1/papers/unknown").status_code == 404


def test_search(c):
    assert (
        c.get("/api/v1/feed/latest?q=Schanuel").json()["items"][0]["id"] == "schanuel"
    )
    assert c.get("/api/v1/feed/latest?category=math.").json()["items"]
    assert c.get("/api/v1/search?author=Vaswani").json()["items"]


def test_rank(c):
    def first():
        return c.get("/api/v1/feed").json()["items"][0]["id"]

    initial = first()
    assert initial == "2305.14314"
    c.post(
        "/api/v1/interactions", json={"target": first(), "kind": "hide"}
    ).raise_for_status()
    assert first() != initial
    c.post(
        "/api/v1/interactions", json={"target": "math.NT", "kind": "follow"}
    ).raise_for_status()
    assert c.get("/api/v1/feed/following").json()["items"][0]["id"] == "schanuel"


def test_accounts(c):
    a = {"email": "a@example.org", "password": "long-test-password"}
    c.post("/api/v1/auth/register", json=a).raise_for_status()
    c.post("/api/v1/bookmarks", json={"target": "1706.03762"}).raise_for_status()
    c.delete("/api/v1/profile").raise_for_status()
    assert c.get("/api/v1/profile").json()["state"] == {}
    assert (
        c.post("/api/v1/auth/login", json=dict(a, password="badpassword")).status_code
        == 401
    )
    c.post("/api/v1/auth/login", json=a).raise_for_status()
    assert "1706.03762" in c.get("/api/v1/profile").json()["state"]["bookmark"]
    assert c.get("/api/v1/admin/jobs").status_code == 403
    assert (
        c.post(
            "/api/v1/interactions", json={}, headers={"origin": "https://example.org"}
        ).status_code
        == 403
    )
    c.delete("/api/v1/profile?delete=true").raise_for_status()
