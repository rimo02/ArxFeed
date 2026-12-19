import os, json, time, secrets, pathlib, re, math, collections
from dotenv import load_dotenv
from sqlalchemy import (
    Column,
    String,
    Float,
    JSON,
    Integer,
    ForeignKey,
    Text,
    create_engine,
    select,
    Index,
    text,
    func,
)
from sqlalchemy.orm import declarative_base, sessionmaker
from pgvector.sqlalchemy import Vector

load_dotenv()
env = os.getenv
engine = create_engine(
    env("DATABASE_URL", "sqlite:///paperflow.db"),
    pool_pre_ping=True,
    connect_args=(
        {} if env("DATABASE_URL", "").startswith("postgresql") else {"timeout": 45}
    ),
)
pg = engine.name == "postgresql"
Session = sessionmaker(engine, expire_on_commit=False)
Base = declarative_base()


class Paper(Base):
    __tablename__ = "papers"
    id = Column(String, primary_key=True)
    date = Column(String, index=True)
    version = Column(Integer)
    data = Column(JSON)
    body = Column(Text)
    vec = Column(Vector(384) if pg else JSON)
    added = Column(Float, default=time.time, index=True)


class Version(Base):
    __tablename__ = "paper_versions"
    id = Column(ForeignKey("papers.id"), primary_key=True)
    version = Column(Integer, primary_key=True)
    data = Column(JSON)


class User(Base):
    __tablename__ = "users"
    id = Column(String, primary_key=True, default=lambda: secrets.token_hex(16))
    name = Column(String, unique=True)
    password = Column(String)
    prefs = Column(JSON, default=dict)


class Login(Base):
    __tablename__ = "sessions"
    token = Column(String, primary_key=True)
    user = Column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires = Column(Float)


class Event(Base):
    __tablename__ = "user_interactions"
    user = Column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    kind = Column(String, primary_key=True)
    target = Column(String, primary_key=True)
    value = Column(String)
    stamp = Column(Float, default=time.time, onupdate=time.time, index=True)


Index("events_target", Event.target, Event.kind)


class PaperView(Base):
    """One view per reader, paper and UTC date."""
    __tablename__ = "paper_views"
    day = Column(String, primary_key=True)
    user = Column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    paper = Column(ForeignKey("papers.id", ondelete="CASCADE"), primary_key=True)


class Job(Base):
    __tablename__ = "ingestion_jobs"
    key = Column(String, primary_key=True)
    info = Column(JSON)


class Credential(Base):
    __tablename__ = "provider_credentials"
    user = Column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    provider = Column(String, nullable=False)
    model = Column(String, nullable=False)
    secret = Column(Text, nullable=False)
    daily = Column(Integer, nullable=False)
    automatic = Column(Integer, nullable=False)
    generation = Column(String, default=lambda: secrets.token_hex(12))


class Usage(Base):
    __tablename__ = "provider_usage"
    user = Column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    day = Column(String, primary_key=True)
    calls = Column(Integer, default=0)
    tokens = Column(Integer, default=0)


class Breakdown(Base):
    __tablename__ = "private_analyses"
    user = Column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    paper = Column(ForeignKey("papers.id"), primary_key=True)
    version = Column(Integer, primary_key=True)
    config = Column(String, primary_key=True)
    status = Column(String, nullable=False)
    result = Column(JSON)
    stamp = Column(Float, default=time.time)


class Source(Base):
    __tablename__ = "paper_sources"
    paper = Column(ForeignKey("papers.id"), primary_key=True)
    version = Column(Integer, primary_key=True)
    passages = Column(JSON)
    figure = Column(JSON)
    image = Column(__import__("sqlalchemy").LargeBinary)
    stamp = Column(Float, default=time.time)


def save(s, d):
    i = d["id"]
    p = s.get(Paper, i)
    if p and (
        p.version > d["version"]
        or (p.version == d["version"] and not d.get("withdrawn"))
    ):
        return False
    if not p:
        p = Paper(id=i)
        s.add(p)
    d.setdefault("primary", d["categories"][0])
    if i != "schanuel":
        d.setdefault("url", "https://arxiv.org/abs/" + i)
        d.setdefault("pdf", "https://arxiv.org/pdf/" + i)
    p.date = d["date"]
    p.version = d["version"]
    from excerpts import preview

    p.data = d if d.get("analysis") else dict(d, prepared=preview(d).get("analysis"))
    p.body = " ".join(
        [
            i,
            d["title"],
            *d["authors"],
            *d["categories"],
            d["abstract"],
            *d.get("analysis", {}).get("tags", []),
        ]
    ).lower()
    p.vec = None
    s.flush()
    s.merge(Version(id=i, version=p.version, data=d))
    return True


def init():
    if pg:
        with engine.begin() as c:
            c.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    if not pg:
        with engine.connect() as c:
            c.exec_driver_sql("PRAGMA journal_mode=WAL")
    Base.metadata.create_all(engine)
    if pg:
        with engine.begin() as c:
            c.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS paper_search ON papers USING gin(to_tsvector('english',body))"
                )
            )
            c.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS paper_vectors ON papers USING hnsw(vec vector_cosine_ops)"
                )
            )
    with Session.begin() as s:
        if not s.get(Job, "starter52"):
            from schanuel import record

            save(s, record)
            from editorial import enrich

            for d in json.loads(
                pathlib.Path(__file__).with_name("starter.json").read_text()
            ):
                save(s, enrich(d))
            s.add(Job(key="starter52", info={"time": time.time()}))
        if not s.get(Job, "recent"):
            for d in json.loads(
                pathlib.Path(__file__).with_name("announcements.json").read_text()
            ):
                save(s, d)
            s.add(Job(key="recent", info={"time": time.time()}))


def tokens(d):
    return set(
        d["categories"]
        + d["authors"]
        + d.get("analysis", {}).get("tags", [])
        + [
            w
            for w in re.findall("[a-z]{5,}", d["title"].lower())
            if w not in ("using", "learning", "models")
        ]
    )


def interests(s, user, reset):
    import numpy as np

    rows = s.execute(
        select(Paper.vec, Event.kind, Event.stamp)
        .join(Event, Event.target == Paper.id)
        .where(
            Event.user == user,
            Event.stamp > reset,
            Event.kind.in_(["like", "bookmark", "read", "hide"]),
            Paper.vec != None,
        )
        .order_by(Event.stamp.desc())
        .limit(500)
    )
    short = np.zeros(384)
    long = np.zeros(384)
    for vec, kind, stamp in rows:
        signal = (
            np.asarray(vec) * {"like": 3, "bookmark": 4, "read": 1, "hide": -5}[kind]
        )
        age = max(0, time.time() - stamp) / 86400
        short += signal * math.exp(-age / 7)
        long += signal * math.exp(-age / 180)

    def unit(a):
        return a / max(1e-9, np.linalg.norm(a))

    return unit(0.4 * unit(short) + 0.6 * unit(long))


def rank(items, state, mode, pop, semantic=None, suggestions=None):
    from recommender import scores
    neural = scores(items, state) if mode=="for-you" else {}
    if neural and suggestions is not None:
        seen = set().union(*(state.get(k,{}) for k in ("like","read","bookmark","hide")))
        for key in sorted(neural,key=neural.get,reverse=True):
            if key in seen or items[key].get("withdrawn"):
                continue
            code = items[key]["categories"][0]
            if code not in suggestions:
                suggestions.append(code)
            if len(suggestions)==5:
                break
    profile = collections.Counter()
    for i, d in items.items():
        for k, w in [("like", 3), ("bookmark", 4), ("read", 1), ("hide", -5)]:
            if i in state.get(k, {}):
                profile.update({t: w for t in tokens(d)})
    follows = set(state.get("follow", {}))
    weights = json.loads(env("RANK_WEIGHTS", "[0.30,0.20,0.15,0.15,0.10,0.10]"))
    out = []
    for i, d in items.items():
        tags = tokens(d)
        match = tags & follows
        if mode == "following" and not match:
            continue
        if mode == "saved" and i not in state.get("bookmark", {}):
            continue
        if mode == "implementable" and not d.get("analysis", {}).get("build"):
            continue
        if mode == "trending" and not pop.get(i):
            continue
        if d.get("withdrawn"):
            continue
        if mode == "for-you" and i in state.get("hide", {}):
            continue
        signal = sum(profile[t] for t in tags)
        evidence = bool(d.get("analysis"))
        fresh = 1 / (
            1
            + max(
                0, time.time() - time.mktime(time.strptime(d["date"][:10], "%Y-%m-%d"))
            )
            / 31536000
        )
        explore = not match and not signal
        relevance = math.tanh(signal / 8)
        if semantic and i in semantic:
            relevance = 0.4 * relevance + 0.6 * semantic[i]
        score = sum(
            a * b
            for a, b in zip(
                weights,
                [relevance, fresh, bool(match), bool(signal > 0), evidence, explore],
            )
        ) - 0.35 * (i in state.get("read", {}))
        if neural:
            score += 0.55 * neural[i]
        if not profile and not follows and not semantic and not neural:
            score = int(evidence) + int(i == "1706.03762") + 2 * int(i == "2305.14314")
        if mode == "trending":
            score = pop[i]
        if mode == "discover":
            score = explore - signal * 0.01
        if mode == "high-potential":
            score = evidence + fresh
        reason = (
            "Following " + next(iter(match))
            if match
            else (
                "Related to your reading activity"
                if signal > 0
                else "Explore a research direction"
            )
        )
        if neural and not match and neural[i] > .2:
            reason = "Neural match based on your reading activity"
        out.append((score, dict(d, reason=reason)))
    out.sort(key=lambda r: -r[0])
    result = []
    while out:
        j = 0
        if (
            mode in ("for-you", "discover")
            and len(result) > 1
            and result[-1]["categories"][0] == result[-2]["categories"][0]
        ):
            j = next(
                (
                    n
                    for n, (_, d) in enumerate(out[:10])
                    if d["categories"][0] != result[-1]["categories"][0]
                ),
                0,
            )
        result.append(out.pop(j)[1])
    return result
