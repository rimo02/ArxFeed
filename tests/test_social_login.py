from urllib.parse import urlparse, parse_qs
import pytest
import httpx
from test_core import c
from chatgpt_login import digest


@pytest.mark.parametrize("provider,host,identity", [
    ("google","accounts.google.com",{"sub":"google-user"}),
    ("github","github.com",{"id":1042}),
])
def test_oauth_round_trip(c, monkeypatch, provider, host, identity):
    monkeypatch.setenv(provider.upper()+"_ID","client")
    monkeypatch.setenv(provider.upper()+"_SECRET","test-secret")
    assert provider in c.get("/api/v1/profile").json()["providers"]
    path="/api/v1/oauth/"+provider
    start=c.get(path,follow_redirects=False)
    url=urlparse(start.headers["location"])
    q=parse_qs(url.query)
    assert url.hostname==host
    assert q["redirect_uri"]==["http://localhost:3000"+path]
    assert q["code_challenge_method"]==["S256"]
    assert "test-secret" not in start.headers["location"]
    assert c.get(path+"?code=abc&state=bad").status_code==403

    async def post(self,url,data,headers):
        assert data["client_secret"]=="test-secret"
        assert digest(data["code_verifier"])==q["code_challenge"][0]
        assert data["redirect_uri"]==q["redirect_uri"][0]
        return httpx.Response(200,request=httpx.Request("POST",url),json={"access_token":"example"})

    async def get(self,url,headers):
        assert headers["Authorization"]=="Bearer example"
        return httpx.Response(200,request=httpx.Request("GET",url),json=identity)

    monkeypatch.setattr(httpx.AsyncClient,"post",post)
    monkeypatch.setattr(httpx.AsyncClient,"get",get)
    callback=path+"?code=abc&state="+q["state"][0]
    assert c.get(callback,follow_redirects=False).headers["location"]=="http://localhost:3000"
    assert c.get("/api/v1/profile").json()["name"]==provider+":"+str(next(iter(identity.values())))
    assert c.get(callback,follow_redirects=False).status_code==403
    assert c.get(path+"?error=access_denied",follow_redirects=False).headers["location"]=="http://localhost:3000"
