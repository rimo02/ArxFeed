"""Sign in with ChatGPT for registered partners. Identity only."""
import base64
import hashlib
import secrets
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import HTTPException
from fastapi.responses import RedirectResponse


def digest(value):
    raw = hashlib.sha256(value.encode()).digest()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


async def authorize(req, params, secret, auth, token, jwks, scope, code, state):
    if not code:
        verifier = secrets.token_urlsafe(48)
        query = dict(**params, scope=scope, response_type="code",
                     state=digest("state:"+verifier), nonce=digest("nonce:"+verifier),
                     code_challenge=digest(verifier), code_challenge_method="S256")
        r = RedirectResponse(auth+"?"+urlencode(query))
        r.set_cookie("pf_openai", verifier, httponly=True, max_age=600,
                     samesite="lax", secure=params["redirect_uri"].startswith("https:"))
        return r
    verifier = req.cookies.get("pf_openai")
    if not verifier or not secrets.compare_digest(state.encode(), digest("state:"+verifier).encode()):
        raise HTTPException(403, "Expired sign-in. Start again.")
    form = dict(**params, code=code, grant_type="authorization_code", code_verifier=verifier)
    if secret:
        form["client_secret"] = secret
    try:
        async with httpx.AsyncClient(timeout=12) as client:
            response = await client.post(token, data=form)
            encoded = response.raise_for_status().json()["id_token"]
            header = jwt.get_unverified_header(encoded)
            if header["alg"] != "RS256" or not header["kid"]:
                raise ValueError
            response = await client.get(jwks)
            keys = jwt.PyJWKSet.from_dict(response.raise_for_status().json())
            key = keys[header["kid"]]
            if key.key_type != "RSA" or key.public_key_use not in (None,"sig"):
                raise ValueError
            claims = jwt.decode(encoded, key.key, algorithms=["RS256"],
                audience=params["client_id"], issuer="https://auth.openai.com",
                options={"require":["iat","exp","sub","nonce","aud","iss"]})
            if (not claims["sub"] or claims["nonce"] != digest("nonce:"+verifier)
                or claims.get("azp",params["client_id"]) != params["client_id"]
                or claims["aud"] not in (params["client_id"],[params["client_id"]])):
                raise ValueError
            return claims["sub"]
    except (jwt.PyJWTError, httpx.HTTPError, KeyError, TypeError, ValueError):
        raise HTTPException(401, "Could not verify ChatGPT identity. Sign in again.") from None
