from db import *
from ingestion import run, redis, checkpoint, previous
from novelty import generate, PROMPT_VERSION
from celery import Celery
from functools import lru_cache
import asyncio, datetime

queue = Celery("worker", broker=env("REDIS_URL", "redis://localhost:6379/0"))
queue.conf.beat_schedule = {
    "all-categories": dict(task="worker.incremental", schedule=300.0),
    "pending": dict(task="worker.pending", schedule=1800.0),
}
queue.conf.worker_prefetch_multiplier = 1


@lru_cache
def encoder():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(env("EMBED_MODEL"), trust_remote_code=False)


def encode(texts):
    return encoder().encode(texts, normalize_embeddings=True).tolist()


retry = dict(
    autoretry_for=(Exception,),
    retry_backoff=30,
    retry_jitter=True,
    max_retries=int(env("RETRIES", "3")),
)


@queue.task(**retry)
def incremental():
    import discovery

    discovery.refresh()
    pending.delay()


@queue.task(**retry)
def ingest(kind="rss", term="", start=""):
    checkpoint("current", status="running", source=kind)
    try:
        changed = asyncio.run(run(kind, term, start))
        checkpoint("current", status="finished", changed=len(changed))
        pending.delay()
        if kind == "oai" and previous("oai:" + start).get("token"):
            ingest.delay(kind, term, start)
    except Exception as e:
        checkpoint("current", status="error", error=type(e).__name__)
        raise


@queue.task(**retry)
def pending():
    with Session.begin() as s:
        if env("EMBED_MODEL"):
            batch = s.scalars(select(Paper).where(Paper.vec == None).limit(64)).all()
            if batch:
                for p, v in zip(batch, encode([p.body for p in batch])):
                    p.vec = v
        if env("AI_MODEL") and (env("AI_KEY") or env("AI_PROVIDER") == "ollama"):
            for p in s.scalars(
                select(Paper)
                .where(Paper.data["analysis"]["scope"].as_string() == None)
                .order_by(Paper.date.desc())
                .limit(100)
            ):
                if not p.data.get("withdrawn"):
                    analyze.delay(p.id)


@queue.task(**retry)
def analyze(i):
    r = redis()
    with r.lock("analysis:" + i, timeout=160, blocking_timeout=150):
        with Session() as s:
            p = s.get(Paper, i)
            if not p or p.data.get("analysis") or p.data.get("withdrawn"):
                return
            d = p.data
        day = str(datetime.date.today())
        calls = "calls:" + day
        count = r.incr(calls)
        r.expire(calls, 172800)
        if count > int(env("DAILY_AI_CALLS", "0")):
            return
        try:
            from sources import source

            doc = source(d)
            a, used = asyncio.run(generate(d, doc.passages if doc else None))
            if not a:
                return
            with Session.begin() as s:
                p = s.get(Paper, i, with_for_update=True)
                if p.version == d["version"]:
                    p.data = dict(p.data, analysis=a)
            total = r.incrby("tokens:" + day, used)
            checkpoint(
                "usage:" + day,
                requests=count,
                reported_tokens=total,
                estimated_cost=(
                    total * float(env("USD_PER_MILLION", "0")) / 1000000
                    if env("USD_PER_MILLION")
                    else None
                ),
            )
            checkpoint("analysis:" + i, status="complete", prompt=PROMPT_VERSION)
        except Exception as e:
            checkpoint("analysis:" + i, status="error", error=type(e).__name__)
            raise


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("source", choices=["rss", "atom", "oai"])
    parser.add_argument("--term", default="cat:cs.LG")
    parser.add_argument("--start", default="")
    args = parser.parse_args()
    init()
    print(
        ingest.delay(
            args.source,
            args.term if args.source == "atom" else "",
            args.start if args.source == "oai" else "",
        ).id
    )
