import time
from urllib.parse import parse_qs, urlparse

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from test_core import c
from chatgpt_login import digest


def test_partner_login(c, monkeypatch):
    monkeypatch.setenv("OPENAI_ID", "partner-test")
    path = "/api/v1/oauth/openai"
    r = c.get(path, follow_redirects=False)
    query = parse_qs(urlparse(r.headers["location"]).query)
    assert query["code_challenge_method"] == ["S256"]
    assert c.get(path+"?code=test&state=bad").status_code == 403
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    key = jwt.algorithms.RSAAlgorithm.to_jwk(private.public_key(), as_dict=True)
    key["kid"] = "test"
    claims = dict(iss="https://auth.openai.com", aud="partner-test", sub="reader",
                  nonce="wrong", iat=int(time.time()), exp=int(time.time())+120)

    async def post(self, url, data):
        assert digest(data["code_verifier"]) == query["code_challenge"][0]
        token = jwt.encode(claims, private, algorithm="RS256", headers={"kid":"test"})
        return httpx.Response(200, request=httpx.Request("POST",url), json={"id_token":token})

    async def get(self, url):
        return httpx.Response(200, request=httpx.Request("GET",url), json={"keys":[key]})

    monkeypatch.setattr(httpx.AsyncClient,"post",post)
    monkeypatch.setattr(httpx.AsyncClient,"get",get)
    url = path+"?code=test&state="+query["state"][0]
    assert c.get(url, follow_redirects=False).status_code == 401
    claims["nonce"] = query["nonce"][0]
    assert c.get(url, follow_redirects=False).status_code == 307
    assert c.get("/api/v1/profile").json()["name"] == "openai:reader"
    assert c.get(url, follow_redirects=False).status_code == 403
