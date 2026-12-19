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
    async def generate(p,provider,model,key):
        calls.append(p["id"])
        return {"scope":"Abstract","new":"Shared"},50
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
    async def analyze(p, provider, model, key):
        calls.append(p["id"])
        return {"scope": "Abstract"}, 1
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
    async def reject(*args):
        req = httpx.Request("POST", "https://example.org")
        httpx.Response(400, request=req, text="User location is not supported").raise_for_status()
    monkeypatch.setattr(guest_feed.novelty, "detailed", reject)
    with pytest.raises(RuntimeError, match="No daily"):
        guest_feed.prepare()
    with Session() as s:
        assert s.get(Job, "guest-work:"+date+":0").info["error"] == "unsupported_location"
        assert not s.get(Job, "guest-call:"+date+":1")
