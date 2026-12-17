"""Per-account encrypted provider credentials, metered analysis and cache."""

import asyncio, datetime, os, time, pathlib
import httpx
from cryptography.fernet import Fernet
from pydantic import BaseModel, SecretStr, Field
from typing import Literal
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException
from db import Session, Credential, Usage, Breakdown, Paper, env, pg, secrets
from novelty import PROMPT_VERSION, detailed
from sources import source


def cipher():
    key = env("PAPERFLOW_KEY")
    if key:
        return Fernet(key.encode())
    if pg:
        raise HTTPException(503, "Operator must configure PAPERFLOW_KEY")
    path = pathlib.Path(__file__).with_name("local.key")
    if not path.exists():
        try:
            with os.fdopen(
                os.open(path, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600), "wb"
            ) as f:
                f.write(Fernet.generate_key())
        except FileExistsError:
            pass
    return Fernet(path.read_bytes())


class Settings(BaseModel):
    provider: Literal["openai", "anthropic", "gemini","ollama"]
    model: str = Field(pattern=r"^[a-zA-Z0-9._:-]{1,100}$")
    key: SecretStr | None = None
    daily: int = Field(ge=1, le=500)
    automatic: bool = True


def day():
    return datetime.datetime.now(datetime.timezone.utc).date().isoformat()


def describe(s, u):
    c = s.get(Credential, u.id)
    usage = s.get(Usage, (u.id, day()))
    return dict(
        localModel=env("PAPERFLOW_LOCAL_MODEL") or None,
        configured=bool(c),
        provider=c.provider if c else None,
        model=c.model if c else None,
        automatic=bool(c and c.automatic),
        daily=c.daily if c else 10,
        calls=usage.calls if usage else 0,
        tokens=usage.tokens if usage else 0,
    )


def configure(s, u, body):
    if not u.name:
        raise HTTPException(401, "Sign in to connect an API key")
    c = s.get(Credential, u.id)
    if body is None:
        if c:
            s.delete(c)
    else:
        key = body.key.get_secret_value().strip() if body.key else ""
        if body.provider=="ollama":
            if body.model!=env("PAPERFLOW_LOCAL_MODEL") or key:
                raise HTTPException(422,"Select the configured local model without an API key")
            key="local-only"
        if not key and (not c or c.provider != body.provider):
            raise HTTPException(422, "Enter a provider key")
        if key and (
            not key.isascii() or not key.isprintable() or not 10 <= len(key) <= 1024
        ):
            raise HTTPException(422, "Invalid provider key")
        if not c:
            c = Credential(user=u.id)
            s.add(c)
        if body.provider=="ollama":
            c.secret=""
        elif key:
            c.secret = cipher().encrypt(key.encode()).decode()
        c.provider, c.model, c.daily, c.automatic = (
            body.provider,
            body.model,
            body.daily,
            int(body.automatic),
        )
        c.generation = secrets.token_hex(12)
    s.commit()
    return describe(s, u)


def identity(c, p):
    return (
        c.user,
        p["id"],
        p["version"],
        ":".join((c.provider, c.model, PROMPT_VERSION)),
    )


def state(s, u, p):
    c = s.get(Credential, u.id)
    row = s.get(Breakdown, identity(c, p)) if c else None
    if not row:
        return dict(status="idle")
    if row.status == "working" and time.time() - row.stamp > 310:
        return dict(status="failed", error="Task expired. Retry manually.")
    return dict(status=row.status, **(row.result or {}))


def queue_analysis(s, u, p, bg, automatic):
    c = s.get(Credential, u.id)
    if not c or not u.name:
        raise HTTPException(403, "Connect your own API key in Settings")
    if automatic and not c.automatic:
        raise HTTPException(409, "Automatic analysis is off")
    if p.get("withdrawn") or p["id"] == "schanuel" or not p.get("abstract"):
        raise HTTPException(422, "No active arXiv source")
    key = identity(c, p)
    old = state(s, u, p)
    if old["status"] in ("ready", "working") or (
        automatic and old["status"] == "failed"
    ):
        return old
    usage = s.get(Usage, (u.id, day()))
    if usage and usage.calls >= c.daily:
        raise HTTPException(429, "Daily AI limit reached. Resets at midnight UTC.")
    now = time.time()
    try:
        if old["status"] == "idle":
            s.add(
                Breakdown(
                    user=u.id,
                    paper=p["id"],
                    version=p["version"],
                    config=key[3],
                    status="working",
                    stamp=now,
                )
            )
        else:
            count = (
                s.query(Breakdown)
                .filter_by(
                    user=u.id, paper=p["id"], version=p["version"], config=key[3]
                )
                .filter((Breakdown.status == "failed") | (Breakdown.stamp < now - 310))
                .update(dict(status="working", result=None, stamp=now))
            )
            if not count:
                return dict(status="working")
        s.commit()
    except IntegrityError:
        s.rollback()
        return state(s, u, p)
    bg.add_task(process, key, c.generation, now)
    return dict(status="working")


def reserve(uid, generation):
    today = day()
    with Session() as s:
        c = s.get(Credential, uid)
        if not c or c.generation != generation:
            raise RuntimeError("Settings changed")
        if not s.get(Usage, (uid, today)):
            s.add(Usage(user=uid, day=today, calls=0, tokens=0))
            try:
                s.commit()
            except IntegrityError:
                s.rollback()
        # Enforce the current limit in the same write that claims the call.
        # Other tabs, manual requests and key changes can race the initial check.
        cap = (
            select(Credential.daily)
            .where(Credential.user == uid, Credential.generation == generation)
            .scalar_subquery()
        )
        used = s.execute(
            update(Usage)
            .where(Usage.user == uid, Usage.day == today, Usage.calls < cap)
            .values(calls=Usage.calls + 1)
            .execution_options(synchronize_session=False)
        )
        if not used.rowcount:
            raise OverflowError
        if c.provider=="ollama":
            if c.model!=env("PAPERFLOW_LOCAL_MODEL"):raise RuntimeError("Local model disabled")
            secret=""
        else:
            secret = cipher().decrypt(c.secret.encode()).decode()
        s.commit()
        return today, c.provider, c.model, secret


def process(key, generation, stamp):
    uid, i, v, config = key
    error = "Source or provider unavailable. Please retry."
    reserved = False
    try:
        with Session() as s:
            p = s.get(Paper, i).data
            if p["version"] != v or p.get("withdrawn"):
                raise RuntimeError
        doc = source(p)
        today, provider, model, secret = reserve(uid, generation)
        reserved = True

        def usage(n):
            with Session.begin() as s:
                s.execute(
                    update(Usage)
                    .where(Usage.user == uid, Usage.day == today)
                    .values(tokens=Usage.tokens + max(0, n))
                )

        result, _ = asyncio.run(
            detailed(
                p, provider, model, secret, doc.passages if doc else None, usage=usage
            )
        )
        error = None
    except OverflowError:
        error = "Daily AI limit reached. Retry after midnight UTC."
    except httpx.HTTPStatusError as exc:
        error = {
            401: "Provider rejected this key.",
            402: "Provider credits exhausted. Check your API billing.",
            403: "Check your provider key and model access.",
            429: "Provider quota or rate limit reached.",
            400: "Check model name and context size.",
            404: "Provider model not found.",
        }.get(exc.response.status_code, "Provider request failed.")
    except (ValueError, KeyError, IndexError, TypeError):
        error = "AI response did not pass schema or evidence checks. Retry to request a new response."
    except Exception:
        pass
    with Session.begin() as s:
        job = s.get(Breakdown, key)
        if not job or job.stamp != stamp:
            return
        # No provider attempt was made. A race for the last slot, changed key,
        # or a new paper version must not leave a permanently failed reading.
        if not reserved:
            s.delete(job)
            return
        job.status = "failed" if error else "ready"
        job.result = {"error": error} if error else {"analysis": result}
