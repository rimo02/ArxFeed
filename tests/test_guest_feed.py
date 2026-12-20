from test_core import c
from db import Session, Job, select
import guest_feed


def test_preview_limits_all_feed_routes(c, monkeypatch):
    monkeypatch.setenv("GUEST_PREVIEW", "1")
    assert c.get("/api/v1/profile").json()["preview"]
    for path in ("feed", "feed/for-you"):
        preview = c.get("/api/v1/" + path + "?limit=50").json()
        assert 0 < len(preview["items"]) <= 35
        assert preview["next"] is None
        assert not c.get("/api/v1/" + path + "?cursor=35").json()["items"]
    for path in ("feed/latest", "feed/following", "search?q=ai", "trending", "live?q=ai"):
        assert c.get("/api/v1/" + path).status_code == 401
    c.post("/api/v1/auth/register", json=dict(email="preview@example.org", password="preview-password")).raise_for_status()
    assert not c.get("/api/v1/profile").json()["preview"]
    assert "guestEdition" in c.get("/api/v1/feed/for-you").json()
    c.get("/api/v1/feed/latest").raise_for_status()
    c.delete("/api/v1/profile?delete=true").raise_for_status()


def test_shared_edition(c,monkeypatch):
    path="/api/v1/feed/for-you"
    first=c.get(path).json()
    assert 1<=len(first["items"])<=12 and first["total"] <= 35
    c.post("/api/v1/interactions",json=dict(kind="hide",target=first["items"][0]["id"])).raise_for_status()
    assert c.get(path).json()==first
    c.cookies.clear()
    assert c.get(path).json()==first
    assert c.get(path+"?cursor=35").json()["items"]==[]
    c.post("/api/v1/auth/register",json=dict(email="guest-test@example.org",password="a-test-password")).raise_for_status()
    assert "guestEdition" not in c.get(path).json()
    c.delete("/api/v1/profile?delete=true").raise_for_status()


def test_admin_budget_and_restarts(c,monkeypatch):
    date="2099-01-01"
    monkeypatch.setattr(guest_feed,"today",lambda:date)
    monkeypatch.setattr(guest_feed,"select_edition",lambda s,d:[
        dict(id=str(i),version=1,analysis=dict(scope="Excerpts")) for i in range(4)])
    for key,value in dict(PROVIDER="openai",KEY="test-key",MODEL="test",DAILY="1").items():
        monkeypatch.setenv("GUEST_AI_"+key,value)
    calls=[]
    async def generate(p,provider,model,key,**kwargs):
        calls.append(p["id"])
        return fake_summary(provider),50
    monkeypatch.setattr(guest_feed.novelty,"detailed",generate)
    guest_feed.prepare()
    guest_feed.prepare()
    assert calls==["0"]
    assert guest_feed.page(0,8)["items"][0]["analysis"]["new"]=="Shared"
    assert "test-key" not in str(guest_feed.page(0,8))

def test_daily_archive_and_cap(c, monkeypatch):
    dates = iter(["2099-03-01", "2099-03-02"])
    date = next(dates)
    monkeypatch.setattr(guest_feed, "today", lambda: date)
    monkeypatch.setattr(guest_feed, "select_edition", lambda s, d: [
        dict(id=f"{d}-{i}", version=1, analysis=dict(scope="Excerpts")) for i in range(35)
    ])
    calls = []
    async def analyze(p, provider, model, key, **kwargs):
        calls.append(p["id"])
        return fake_summary(provider), 1
    monkeypatch.setattr(guest_feed.novelty, "detailed", analyze)
    for name, value in dict(PROVIDER="openai", MODEL="mock", KEY="fake", DAILY="50").items():
        monkeypatch.setenv("GUEST_AI_"+name, value)
    guest_feed.prepare()
    guest_feed.prepare()
    assert len(calls) == len(set(calls)) == 35
    date = next(dates)
    assert guest_feed.page(35, 10)["items"] == []
    archive = guest_feed.page(34, 2, archive=True)["items"]
    assert [p["id"] for p in archive] == ["2099-03-02-34", "2099-03-01-0"]

def test_publisher_failure_is_visible(c, monkeypatch):
    import httpx
    import pytest
    date = "2099-04-01"
    monkeypatch.setattr(guest_feed, "today", lambda: date)
    monkeypatch.setattr(guest_feed, "select_edition", lambda s, d: [
        dict(id=str(i), version=1, analysis=dict(scope="Excerpts")) for i in range(3)])
    for key, value in dict(PROVIDER="gemini", KEY="fake", MODEL="mock", DAILY="35").items():
        monkeypatch.setenv("GUEST_AI_"+key, value)
    async def reject(*args, **kwargs):
        req = httpx.Request("POST", "https://example.org")
        httpx.Response(400, request=req, text="User location is not supported").raise_for_status()
    monkeypatch.setattr(guest_feed.novelty, "detailed", reject)
    assert guest_feed.prepare()["verified"] == 0
    with Session() as s:
        assert s.get(Job, "guest-work:"+date+":0").info["error"] == "unsupported_location"
        assert not s.get(Job, "guest-call:"+date+":1")

def fake_summary(provider):
    return dict(scope="Abstract", new="Shared", provider=provider,
                claims={"innovation": [{"quote": "Supported by abstract"}]})


def mock_edition(monkeypatch, date):
    monkeypatch.setattr(guest_feed, "today", lambda: date)
    monkeypatch.setattr(guest_feed, "select_edition", lambda s, d: [
        dict(id=str(i), title="Title", abstract="The model learns from examples.",
             version=1, analysis=dict(scope="Excerpts")) for i in range(35)])
    for k, v in dict(PROVIDER="gemini", MODEL="mock", KEY="fake", DAILY="45").items():
        monkeypatch.setenv("GUEST_AI_" + k, v)
    waits = []
    monkeypatch.setattr(guest_feed.time, "sleep", waits.append)
    return waits


def test_retry_validation_rate_limit_and_restart(c, monkeypatch):
    import httpx
    import json
    date = "2099-05-01"
    waits = mock_edition(monkeypatch, date)
    calls = []

    async def gemini(provider, model, key, prompt, *args):
        calls.append(prompt)
        if len(calls) == 1:
            req = httpx.Request("POST", "https://example.org")
            httpx.Response(429, request=req, headers={"Retry-After": "41"}).raise_for_status()
        quote = "Incorrect supporting text." if len(calls) <= 10 else "The model learns from examples."
        return json.dumps(dict(innovation=dict(source="abstract", quote=quote,
                          explanation="Learning from examples."), tags=["Learning"],
                          difficulty="Beginner")), 1

    monkeypatch.setattr(guest_feed.novelty, "request_json", gemini)
    result = guest_feed.prepare()
    assert result == dict(verified=35, target=35, papers=35, requests=45, complete=True)
    assert waits[0] == 41
    assert all(("omit all optional" in p) == (i >= 35) for i, p in enumerate(calls))
    assert guest_feed.prepare() == result
    assert len(calls) == 45
    assert all(guest_feed.verified(p) for p in guest_feed.page(0, 35)["items"])
    with Session() as s:
        assert s.get(Job, guest_feed.PREFIX + date).info["coverage"] == result


def test_incomplete_is_durable_and_budget_is_hard(c, monkeypatch):
    date = "2099-06-01"
    mock_edition(monkeypatch, date)
    calls = []
    async def fail(p, *args, **kwargs):
        calls.append(p["id"])
        if p["id"] == "0":
            return fake_summary("gemini"), 1
        raise TimeoutError()
    monkeypatch.setattr(guest_feed.novelty, "detailed", fail)
    result = guest_feed.prepare()
    assert not result["complete"] and result["verified"] == 1
    assert guest_feed.prepare() == result
    assert len(calls) == 45 and calls.count("0") == 1
    assert len(set(calls[:35])) == 35

def test_catalog_scroll_follows_and_refresh(c, monkeypatch):
    from db import save
    monkeypatch.setenv("CATALOG_FEED", "1")
    monkeypatch.setenv("GUEST_PREVIEW", "0")
    monkeypatch.setattr(guest_feed, "today", lambda: "2099-07-01")
    def paper(n):
        return dict(id=f"catalog-{n}", version=1, date="2099-06-30", title="Sample",
                    authors=["Example"], categories=["cs.CV"], abstract="A new approach.")
    with Session.begin() as s:
        for i in range(80):
            save(s, paper(i))
    path = "/api/v1/feed/"
    first = c.get(path+"for-you?limit=20").json()
    pages = [first]
    for _ in range(3):
        pages.append(c.get(path+"for-you", params=dict(limit=20, cursor=pages[-1]["next"],
                                                       snapshot=first["snapshot"])).json())
    assert len({d["id"] for page in pages for d in page["items"]}) == 80
    assert first["featuredCount"] == 35
    latest = c.get(path+"latest").json()
    with Session.begin() as s:
        save(s, dict(paper(100), date="2099-07-01"))
    assert c.get(path+"latest", params={"snapshot":latest["snapshot"]}).json()["items"] == latest["items"]
    assert c.get(path+"latest").json()["items"][0]["id"] == "catalog-100"
    c.post("/api/v1/interactions", json=dict(kind="follow",target="cs.CV")).raise_for_status()
    following = c.get(path+"following").json()
    assert following["next"] and all("cs.CV" in d["categories"] for d in following["items"])


def test_visit_order_is_stable_and_new_arrivals_surface(c, monkeypatch):
    from db import save
    monkeypatch.setenv("CATALOG_FEED", "1")
    monkeypatch.setenv("GUEST_PREVIEW", "0")
    date = "2099-12-31"
    monkeypatch.setattr(guest_feed, "today", lambda: date)
    def paper(n):
        return dict(id=f"visit-{n}", version=1, date=date, title=f"Paper {n}",
                    authors=["Example"], categories=["cs.CV"], abstract="A new approach.")
    with Session.begin() as s:
        for i in range(80):
            save(s, paper(i))
    path = "/api/v1/feed/for-you"
    def page(visit, cursor=0, snapshot=0):
        return c.get(path, params=dict(visit=visit, cursor=cursor, snapshot=snapshot, limit=20)).json()
    first = page("123")
    assert first["items"] == page("123")["items"]
    assert first["items"] != page("456")["items"]
    with Session.begin() as s:
        save(s, paper(100))
    assert page("456")["items"][0]["id"] == "visit-100"
    pages = [first]
    while pages[-1]["next"] is not None:
        pages.append(page("123", pages[-1]["next"], first["snapshot"]))
    ids = [p["id"] for batch in pages for p in batch["items"]]
    assert len(ids) == len(set(ids))
    assert {f"visit-{i}" for i in range(80)} <= set(ids)
    assert "visit-100" not in ids
