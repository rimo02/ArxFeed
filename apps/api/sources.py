import asyncio, json, sys, re, subprocess, base64, time, pathlib, threading
from db import Session, Source
from ingestion import request, identifier
from sqlalchemy.exc import IntegrityError

locks = [threading.Lock() for _ in range(32)]
slots = threading.BoundedSemaphore(2)


def licensed(d):
    return bool(
        d["id"] != "schanuel"
        and not d.get("withdrawn")
        and re.fullmatch(
            r"https?://creativecommons\.org/(licenses/by/[234]\.0|publicdomain/zero/1\.0)/?",
            d.get("license") or "",
        )
    )


def pdfurl(d):
    identifier(d["id"])
    return "https://arxiv.org/pdf/" + d["id"] + "v" + str(int(d["version"]))


def source(d, raw=None):
    if not licensed(d):
        return None
    key = (d["id"], d["version"])
    with locks[hash(key) % len(locks)]:
        with Session() as s:
            old = s.get(Source, key)
            if old and (old.passages or old.figure or old.stamp > time.time() - 600):
                return old
        result = {}
        try:
            with slots:
                if raw is None:
                    raw = asyncio.run(request(pdfurl(d)))
                if not raw.startswith(b"%PDF-"):
                    raise ValueError("Not PDF")
                result = json.loads(
                    subprocess.run(
                        [
                            sys.executable,
                            "-I",
                            str(pathlib.Path(__file__).with_name("extract.py")),
                            d.get("title","")[:500],
                            d.get("abstract","")[:3500],
                        ],
                        input=raw,
                        capture_output=True,
                        timeout=45,
                        check=True,
                    ).stdout
                )
        except Exception:
            if raw is None:
                return None
        record = Source(
            paper=key[0],
            version=key[1],
            stamp=time.time(),
            passages=result.get("pages", {}),
            figure=result.get("figure"),
            image=base64.b64decode(result.get("image", "")),
        )
        try:
            with Session.begin() as s:
                return s.merge(record)
        except IntegrityError:
            with Session() as s:
                return s.get(Source, key)
