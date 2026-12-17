import json
from test_core import c
from cryptography.fernet import Fernet
from extract import relevance
import novelty


def test_caption_match():
    context = ("Entangled photons in diamond cavities", "We trap photons in cavities")
    assert relevance("Photon pairs in diamond cavities", *context) > relevance("Architecture overview", *context)


def test_chat(c, monkeypatch):
    monkeypatch.setenv("PAPERFLOW_KEY", Fernet.generate_key().decode())
    path="/api/v1/papers/1706.03762/ask"
    body={"question":"What is new?"}
    assert c.post(path,json=body).status_code==403
    c.post("/api/v1/auth/register",json=dict(email="chat@example.org",password="test-only-pass")).raise_for_status()
    c.put("/api/v1/profile/ai",json=dict(key="test-only-key",model="test",provider="openai",daily=3)).raise_for_status()
    calls=[]

    async def reply(provider,model,key,prompt,data,max_output):
        assert max_output==1000
        calls.append(json.loads(data))
        return json.dumps(dict(answer="Attention",citations=[1 if len(calls)<3 else 999])),12

    monkeypatch.setattr(novelty,"request_json",reply)
    result=c.post(path,json=body).json()
    assert result["citations"]==[calls[0]["evidence"]["1"]]
    follow=dict(question="How?",history=[dict(**body,answer=result["answer"])])
    assert c.post(path,json=follow).status_code==200
    assert calls[1]["history"]==follow["history"]
    assert c.post(path,json=body).status_code==502
    assert c.post(path,json=body).status_code==429
    assert c.post("/api/v1/reading?id=1706.03762").status_code==429
    assert c.get("/api/v1/profile").json()["ai"]["tokens"]==36
    c.delete("/api/v1/profile?delete=true").raise_for_status()
