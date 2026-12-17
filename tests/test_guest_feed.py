from test_core import c
from db import Session, Job, select
import guest_feed


def test_shared_edition(c,monkeypatch):
    path="/api/v1/feed/for-you"
    first=c.get(path).json()
    assert 1<=len(first["items"])<=8 and first["next"] is None
    c.post("/api/v1/interactions",json=dict(kind="hide",target=first["items"][0]["id"])).raise_for_status()
    assert c.get(path).json()==first
    c.cookies.clear()
    assert c.get(path).json()==first
    assert c.get(path+"?cursor=8").json()["items"]==[]
    c.post("/api/v1/auth/register",json=dict(email="guest-test@example.org",password="a-test-password")).raise_for_status()
    assert "guestEdition" not in c.get(path).json()
    c.delete("/api/v1/profile?delete=true").raise_for_status()


def test_admin_budget_and_restarts(c,monkeypatch):
    date="2099-01-01"
    monkeypatch.setattr(guest_feed,"today",lambda:date)
    monkeypatch.setattr(guest_feed.sources,"licensed",lambda p:False)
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
