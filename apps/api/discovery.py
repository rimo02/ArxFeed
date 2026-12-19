"""On-demand API discovery. Cache result IDs, never users' raw search terms."""

import asyncio, hashlib, time, re, datetime as dt, logging
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from contextlib import contextmanager
from filelock import FileLock
import httpx
from db import Session, Paper, Job, select, env, func
import ingestion as ar
from excerpts import preview

LATEST = "live:announcements"
PAGE = 20


@contextmanager
def lock(name, timeout=30):
    if env("REDIS_URL"):
        with ar.redis().lock(
            "discovery:" + name, timeout=600, blocking_timeout=timeout
        ):
            yield
    else:
        with FileLock(str(Path(__file__).parent / (".arxiv-" + name)), timeout=timeout):
            yield


def recent_page(start, token):
    args = {"verb": "ListRecords"}
    if token:
        args["resumptionToken"] = token
    else:
        args.update(metadataPrefix="arXivRaw", **{"from": start})
    raw = asyncio.run(ar.request("https://oaipmh.arxiv.org/oai?" + urlencode(args)))
    return ar.raw_records(raw)


def prepare_existing():
    """Upgrade older cached paper cards in small transactions without touching keys."""
    from sqlalchemy import or_

    with Session.begin() as s:
        rows = s.scalars(
            select(Paper)
            .where(
                Paper.data["analysis"]["scope"].as_string() == None,
                Paper.data["prepared"]["scope"].as_string() == None,
                Paper.data["abstract"].as_string() != "",
                or_(
                    Paper.data["withdrawn"].as_boolean() == None,
                    Paper.data["withdrawn"].as_boolean() == False,
                ),
            )
            .order_by(Paper.date.desc())
            .limit(120)
        )
        for paper in rows:
            paper.data = dict(paper.data, prepared=preview(paper.data).get("analysis"))


def refresh():
    try:
        with lock("recent", 0):
            prepare_existing()
            old = ar.previous(LATEST)
            if old.get("next_check", 0) > time.time():
                return
            today = dt.datetime.now(dt.timezone.utc).date()
            partial = ar.previous("live:partial")
            start = (today - dt.timedelta(days=2)).isoformat()
            if partial.get("token"):
                start = max(start, partial.get("start", start))
            elif old.get("updated"):
                start = max(
                    start,
                    dt.datetime.fromtimestamp(old["updated"], dt.timezone.utc)
                    .date()
                    .isoformat(),
                )
            token = partial.get("token") if partial.get("start") == start else None
            total = partial.get("total", 0) if token else 0
            try:
                for _ in range(6):
                    docs, token = recent_page(start, token)
                    with Session.begin() as s:
                        from db import save

                        for d in docs:
                            if d.get("deleted"):
                                p = s.get(Paper, d["id"])
                                if not p:
                                    continue
                                d = dict(p.data, withdrawn=True)
                            elif d["date"] < (
                                today - dt.timedelta(days=7)
                            ).isoformat() and not s.get(Paper, d["id"]):
                                continue
                            save(s, d)
                    total += len(docs)
                    ar.checkpoint("live:partial", start=start, token=token, total=total)
                    if not token:
                        break
                ar.checkpoint(
                    LATEST,
                    updated=time.time(),
                    next_check=time.time() + (60 if token else 1800),
                    partial=bool(token),
                    total=total,
                )
            except Exception as exc:
                if str(exc) == "badResumptionToken":
                    ar.checkpoint("live:partial", token=None)
                logging.warning("Recent metadata refresh: %s", type(exc).__name__)
                if not ar.cooldown():
                    try:
                        from db import save
                        docs = asyncio.run(ar.query(search_query="all:*", start=0,
                            sortBy="submittedDate", sortOrder="descending", max_results=100))
                        if docs:
                            with Session.begin() as s:
                                for d in docs:
                                    save(s, d)
                            ar.checkpoint(LATEST, updated=time.time(), next_check=time.time()+1800,
                                          partial=True, source="atom", total=len(docs))
                            return
                    except Exception as fallback:
                        logging.warning("Atom fallback failed: %s", type(fallback).__name__)
                ar.checkpoint(
                    LATEST,
                    updated=old.get("updated"),
                    unavailable=True,
                    next_check=time.time() + max(ar.cooldown(), 120),
                )
    except Exception as exc:
        logging.warning(
            "Refresh already running or unavailable: %s", type(exc).__name__
        )


def convert(work):
    for loc in work.get("locations") or []:
        url = urlsplit(loc.get("landing_page_url") or loc.get("pdf_url") or "")
        if url.hostname not in ("arxiv.org", "www.arxiv.org") or not re.match(
            r"^/(abs|pdf)/", url.path
        ):
            continue
        raw = url.path.split("/", 2)[2].removesuffix(".pdf")
        try:
            i, v = ar.identifier(raw)
        except ValueError:
            continue
        abstract = work.get("abstract_inverted_index") or {}
        text = " ".join(
            w
            for _, w in sorted(
                (pos, w) for w, indices in abstract.items() for pos in indices
            )
        )
        date = work.get("publication_date")
        if not date or not work.get("title"):
            continue
        try:
            dt.date.fromisoformat(date)
        except ValueError:
            continue
        authors = [
            a["author"]["display_name"]
            for a in work.get("authorships", [])
            if a.get("author", {}).get("display_name")
        ]
        return dict(
            id=i,
            version=v if re.search(r"v\d+$", raw) else 0,
            authors=authors or ["Authors unavailable"],
            date=date,
            title=work["title"],
            abstract=text,
            categories=["arXiv"],
            source="OpenAlex",
            date_type="indexed publication",
        )
    return None


def alternate(query, offset):
    if ar.previous("live:openalex").get("until", 0) > time.time():
        raise RuntimeError("Search cooldown")
    params = dict(
        search=query,
        filter="locations.source.id:S4306400194",
        per_page=PAGE,
        page=1 + offset // PAGE,
        select="title,publication_date,authorships,abstract_inverted_index,locations",
    )
    if env("OPENALEX_API_KEY"):
        params["api_key"] = env("OPENALEX_API_KEY")
    r = httpx.get("https://api.openalex.org/works", params=params, timeout=12)
    if r.status_code in (429, 503):
        ar.checkpoint("live:openalex", until=time.time() + ar.retry_seconds(r))
    r.raise_for_status()
    rows = r.json()["results"]
    return [d for row in rows if (d := convert(row))], len(rows) == PAGE


def fetch(term, offset, direct):
    if not direct and ar.previous("live:atom").get("until", 0) > time.time():
        raise RuntimeError("Search cooldown")
    try:
        rows = asyncio.run(ar.lookup(term, offset))
    except httpx.HTTPStatusError as e:
        if not direct and e.response.status_code in (429, 503):
            ar.checkpoint(
                "live:atom", until=time.time() + max(600, ar.retry_seconds(e.response))
            )
        raise
    return rows, len(rows) == PAGE and not direct


def search(term, offset=0, prefer=""):
    term = " ".join(term.split())
    if not term:
        raise ValueError("Missing search term")
    raw = (
        re.sub(
            r"^(?:arxiv:|https?://(?:www\.)?arxiv.org/(?:abs|pdf)/)",
            "",
            term,
            flags=re.I,
        )
        .split("?")[0]
        .split("#")[0]
        .removesuffix(".pdf")
    )
    try:
        ar.identifier(raw)
        term = raw
        direct = True
    except ValueError:
        direct = False
    digest = hashlib.sha256(f"{term.casefold()}|{offset}|{prefer}".encode()).hexdigest()
    key = "results:" + digest

    def result(ids, source, more, cached=False):
        with Session() as s:
            found = {
                p.id: p.data for p in s.scalars(select(Paper).where(Paper.id.in_(ids)))
            }
        items = [preview(found[i]) for i in ids if i in found]
        return dict(
            items=items,
            source=source,
            cached=cached,
            next=offset + PAGE if more and items and offset < 9980 else None,
        )

    with lock(digest):
        old = ar.previous(key)
        if old.get("expires", 0) > time.time():
            return result(old["ids"], old["source"], old["more"], True)
        source = "arXiv"
        try:
            if prefer in ("OpenAlex", "local") and not direct:
                raise RuntimeError("Continue same index")
            rows, more = fetch(term, offset, direct)
        except Exception:
            if old:
                return result(old["ids"], old["source"], old["more"], True)
            try:
                if direct or (offset and prefer in ("arXiv", "local")):
                    raise RuntimeError("Direct lookup unavailable")
                rows, more = alternate(term, offset)
                source = "OpenAlex"
                ar.commit(rows)
            except Exception:
                source = "local"
                with Session() as s:
                    stmt = select(Paper.id).order_by(Paper.date.desc(), Paper.id)
                    for w in term.lower().split()[:12]:
                        stmt = stmt.where(Paper.body.contains(w, autoescape=True))
                    ids = list(s.scalars(stmt.offset(offset).limit(PAGE + 1)))
                return result(ids[:PAGE], source, len(ids) > PAGE, True)
        ids = list(dict.fromkeys(d["id"] for d in rows))
        ar.checkpoint(
            key, ids=ids, source=source, more=more, expires=time.time() + 3600
        )
        with Session.begin() as s:
            s.query(Job).filter(
                Job.key.like("results:%"),
                Job.info["time"].as_float() < time.time() - 86400,
            ).delete(synchronize_session=False)
        return result(ids, source, more)
