import re, os, time, asyncio, datetime, httpx
from defusedxml import ElementTree as xml
from db import Job, Session, save, env
from redis import Redis
from contextlib import contextmanager
from urllib.parse import urlencode
from email.utils import parsedate_to_datetime

categories = env(
    "CATEGORIES",
    "cs.AI,cs.LG,cs.CL,cs.CV,cs.NE,cs.RO,cs.DC,cs.AR,stat.ML,q-bio.BM,q-bio.QM,quant-ph",
).split(",")


def clean(s):
    return " ".join((s or "").split())


def field(e, t):
    return clean(e.findtext("{*}" + t))


def identifier(s):
    m = re.fullmatch(
        r"([a-zA-Z.-]+/\d{7}|\d{4}\.\d{4,5})(?:v(\d+))?", s.split("/abs/")[-1]
    )
    if not m:
        raise ValueError("Bad identifier")
    return m[1], int(m[2] or 1)


def atom(raw):
    root = xml.fromstring(raw)
    for e in root.findall("{*}entry"):
        i, v = identifier(field(e, "id"))
        cats = [c.get("term") for c in e.findall("{*}category")]
        if not cats:
            continue
        authors = [field(a, "name") for a in e.findall("{*}author")]
        summary = field(e, "summary")
        yield dict(
            id=i,
            version=v,
            authors=authors,
            categories=cats,
            primary=cats[0],
            title=field(e, "title"),
            abstract=summary,
            date=field(e, "published")[:10],
            updated=field(e, "updated"),
            doi=field(e, "doi"),
            journal=field(e, "journal_ref"),
            source="atom",
            url="https://arxiv.org/abs/" + i,
            pdf="https://arxiv.org/pdf/" + i,
            withdrawn=bool(
                re.search(
                    "withdrawn by|paper has been withdrawn",
                    summary + " " + field(e, "comment"),
                    re.I,
                )
            ),
        )


def rss(raw):
    root = xml.fromstring(raw)
    return {
        identifier(field(x, "link"))[0]: field(x, "pubDate") or None
        for x in root.findall(".//{*}item")
    }


def announcements(raw):
    for x in xml.fromstring(raw).findall(".//{*}item"):
        i, v = identifier(field(x, "guid").split(":")[-1])
        date = parsedate_to_datetime(field(x, "pubDate")).date().isoformat()
        summary = field(x, "description").partition("Abstract:")[2].strip()
        categories = [clean(c.text) for c in x.findall("{*}category")]
        if not categories or not summary:
            continue
        yield dict(
            id=i,
            version=v,
            date=date,
            announcement=date,
            date_type="announcement",
            title=field(x, "title"),
            abstract=summary,
            authors=field(x, "creator").split(", "),
            categories=categories,
            source="rss",
            license=field(x, "rights"),
            event=field(x, "announce_type"),
            withdrawn="withdrawn by" in summary.lower(),
        )


def oai(raw):
    root = xml.fromstring(raw)
    err = root.find("{*}error")
    if err is not None and err.get("code") != "noRecordsMatch":
        raise ValueError(err.text)
    records = {}
    for r in root.findall(".//{*}record"):
        h = r.find("{*}header")
        i = identifier(field(h, "identifier").split(":")[-1])[0]
        records[i] = {
            "deleted": h.get("status") == "deleted",
            "license": clean(r.findtext(".//{*}license")),
        }
    return records, clean(root.findtext(".//{*}resumptionToken"))


def redis():
    return Redis.from_url(
        env("REDIS_URL", "redis://localhost:6379/0"), decode_responses=True
    )


@contextmanager
def gate(r):
    with r.lock("arxiv:gate", timeout=90, blocking_timeout=180):
        if hasattr(r, "exists") and r.exists("arxiv:cooldown"):
            raise RuntimeError("arXiv cooldown in effect")
        delay = float(r.get("arxiv:next") or 0) - time.time()
        if delay > 0:
            time.sleep(delay)
        try:
            yield
        finally:
            r.set("arxiv:next", time.time() + 3.1)


class LocalGate:
    """Shared across processes in the same local installation without Redis."""

    def __init__(self):
        from pathlib import Path

        import tempfile
        self.base = Path(tempfile.gettempdir()) / "arxfeed-gate"
        self.base.mkdir(mode=0o700, exist_ok=True)

    def lock(self, *args, **kwargs):
        from filelock import FileLock

        return FileLock(str(self.base / ".arxiv-mutex"), timeout=90)

    def get(self, key):
        f = self.base / (".arxiv-" + key.split(":")[-1])
        return f.read_text() if f.exists() else None

    def set(self, key, v, ex=None):
        (self.base / (".arxiv-" + key.split(":")[-1])).write_text(
            str(time.time() + ex if ex else v)
        )

    def exists(self, key):
        return float(self.get(key) or 0) > time.time()


def retry_seconds(response):
    retry = response.headers.get("Retry-After", "120").strip()
    try:
        return max(
            4,
            (
                int(retry)
                if retry.isdigit()
                else int(parsedate_to_datetime(retry).timestamp() - time.time()) + 1
            ),
        )
    except (TypeError, ValueError, OverflowError):
        return 120


def cooldown():
    if env("REDIS_URL"):
        return max(0, redis().ttl("arxiv:cooldown"))
    return max(0, int(float(LocalGate().get("arxiv:cooldown") or 0) - time.time()) + 1)


async def request(url):
    limiter = redis() if env("REDIS_URL") else LocalGate()
    with gate(limiter):
        async with httpx.AsyncClient(
            timeout=35, headers={"User-Agent": env("ARXIV_AGENT", "ArxFeed/1.0")}
        ) as client:

            async def bounded():
                async with client.stream("GET", url) as response:
                    if response.status_code != 200:
                        return response, None
                    b = bytearray()
                    async for chunk in response.aiter_bytes():
                        if len(b) + len(chunk) > 32 * 1024 * 1024:
                            raise ValueError("Source too large")
                        b.extend(chunk)
                    return response, bytes(b)

            r, content = await asyncio.wait_for(bounded(), 55)
            if r.status_code in (429, 503):
                limiter.set("arxiv:cooldown", 1, ex=retry_seconds(r))
            r.raise_for_status()
            return content


async def query(**kwargs):
    return list(
        atom(await request("https://export.arxiv.org/api/query?" + urlencode(kwargs)))
    )


def checkpoint(key, **info):
    with Session.begin() as s:
        s.merge(Job(key=key, info=dict(info, time=time.time())))


def previous(key):
    with Session() as s:
        j = s.get(Job, key)
        return j.info if j else {}


def commit(docs):
    with Session.begin() as s:
        return [d["id"] for d in docs if save(s, d)]


async def run(kind="rss", term="", start=""):
    key = kind + ":" + (term or start)
    meta = {}
    token = ""
    if kind == "atom":
        return commit(
            await query(
                search_query=term,
                max_results=100,
                sortBy="submittedDate",
                sortOrder="descending",
            )
        )
    if kind == "rss":
        changed = []
        for cat in categories:
            if not re.fullmatch("[A-Za-z.-]+", cat):
                raise ValueError("Invalid category")
            stamp = datetime.date.today().isoformat()
            cached = previous("rss:" + cat)
            if cached.get("day") == stamp:
                continue
            docs = list(
                announcements(await request("https://rss.arxiv.org/rss/" + cat))
            )
            changed += commit(docs)
            checkpoint("rss:" + cat, day=stamp, count=len(docs))
        return changed
    elif kind == "oai":
        return await harvest(start)
    raise ValueError("Unknown source")


def raw_records(raw):
    root = xml.fromstring(raw)
    err = root.find("{*}error")
    if err is not None and err.get("code") != "noRecordsMatch":
        raise ValueError(err.get("code"))
    docs = []
    for r in root.findall(".//{*}record"):
        h = r.find("{*}header")
        i = identifier(field(h, "identifier").split(":")[-1])[0]
        if h.get("status") == "deleted":
            docs.append(dict(id=i, deleted=True))
            continue
        e = r.find(".//{*}arXivRaw")
        versions = e.findall("{*}version")
        if not versions:
            raise ValueError("Missing OAI version")
        dates = [
            parsedate_to_datetime(field(v, "date")).date().isoformat() for v in versions
        ]
        authors = re.split(r",\s+|\s+and\s+", field(e, "authors"))
        cats = field(e, "categories").split() or ["unclassified"]
        docs.append(
            dict(
                id=i,
                version=int(versions[-1].get("version").lstrip("v")),
                title=field(e, "title"),
                authors=authors,
                abstract=field(e, "abstract"),
                categories=cats,
                date=dates[0],
                updated=dates[-1],
                versions=dates,
                doi=field(e, "doi"),
                journal=field(e, "journal-ref"),
                license=field(e, "license"),
                source="arXivRaw",
                withdrawn=bool(
                    re.search(
                        r"withdrawn by|paper has been withdrawn",
                        field(e, "abstract") + " " + field(e, "comments"),
                        re.I,
                    )
                ),
            )
        )
    return docs, clean(root.findtext(".//{*}resumptionToken"))


def store_page(raw, key, old):
    from db import Paper

    docs, token = raw_records(raw)
    changed = []
    with Session.begin() as s:
        for d in docs:
            if d.get("deleted"):
                p = s.get(Paper, d["id"])
                if not p:
                    continue
                d = dict(p.data, withdrawn=True)
            if save(s, d):
                changed.append(d["id"])
        s.merge(
            Job(
                key=key,
                info=dict(
                    token=token,
                    done=not token,
                    total=old.get("total", 0) + len(docs),
                    changed=len(changed),
                    time=time.time(),
                ),
            )
        )
    return changed


async def harvest(start=""):
    key = "oai:" + start
    old = previous(key)
    if old.get("done"):
        return []
    params = {"verb": "ListRecords"}
    if old.get("token"):
        params["resumptionToken"] = old["token"]
    else:
        params["metadataPrefix"] = "arXivRaw"
        if start:
            params["from"] = datetime.date.fromisoformat(start).isoformat()
    raw = await request("https://oaipmh.arxiv.org/oai?" + urlencode(params))
    try:
        return store_page(raw, key, old)
    except ValueError as exc:
        if str(exc) == "badResumptionToken":
            checkpoint(key, done=False)
        raise


async def lookup(term, offset=0):
    from db import Paper

    term = re.sub(
        r"^(?:arxiv:|https?://(?:www\.)?arxiv.org/(?:abs|pdf)/)",
        "",
        term.strip(),
        flags=re.I,
    ).removesuffix(".pdf")
    try:
        i, v = identifier(term)
    except ValueError:
        words = re.findall(r"[\w.-]+", term)[:12]
        if not words:
            raise ValueError("Empty search")
        docs = await query(
            search_query=" AND ".join("all:" + w for w in words),
            start=offset,
            max_results=20,
            sortBy="relevance",
        )
        commit(docs)
        with Session() as s:
            return [s.get(Paper, d["id"]).data for d in docs]
    with Session() as s:
        p = s.get(Paper, i)
        if p and p.version:
            return [p.data]
    raw = await request(
        "https://oaipmh.arxiv.org/oai?"
        + urlencode(
            dict(
                verb="GetRecord",
                metadataPrefix="arXivRaw",
                identifier="oai:arXiv.org:" + i,
            )
        )
    )
    docs, _ = raw_records(raw)
    docs = [d for d in docs if d["id"] == i and not d.get("deleted")]
    commit(docs)
    return docs
