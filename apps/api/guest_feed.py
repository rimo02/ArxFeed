"""A single UTC edition for anonymous For You readers, independent of events."""
import asyncio
import datetime
import logging
import time

from sqlalchemy.exc import IntegrityError

from db import Job, Paper, Session, env, select
from excerpts import preview
import novelty


def today():
    return datetime.datetime.now(datetime.timezone.utc).date().isoformat()


SIZE = 35
PREFIX = "daily-v2:"


def select_edition(s, date):
    recent = s.scalars(select(Paper).where(Paper.date <= date)
                       .order_by(Paper.date.desc(), Paper.id.desc()).limit(2000))
    seen = set()
    for old in s.scalars(select(Job).where(Job.key.startswith(PREFIX), Job.key < PREFIX+date)
                         .order_by(Job.key.desc()).limit(30)):
        seen.update(p["id"] for p in old.info["items"])
    chosen = []
    for row in recent:
        p = row.data
        if (p["id"] in seen or p["id"] == "schanuel" or p.get("withdrawn")
                or not p.get("abstract") or not p.get("categories")):
            continue
        if (datetime.date.fromisoformat(date)-datetime.date.fromisoformat(row.date)).days > 7:
            if chosen or seen:
                break
            # During an upstream outage use the newest indexed week.
            date = row.date
        chosen.append(preview(p))
        if len(chosen) == SIZE:
            break
    return chosen


def edition():
    date=today()
    key=PREFIX+date
    with Session() as s:
        existing=s.get(Job,key)
        if existing:
            return existing.info
        info=dict(day=date,items=select_edition(s,date),created=time.time())
        if not info["items"]:
            prior = s.scalar(select(Job).where(Job.key.startswith(PREFIX), Job.key < key)
                             .order_by(Job.key.desc()).limit(1))
            return prior.info if prior else info
        s.add(Job(key=key,info=info))
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            return s.get(Job,key).info
        return info


def page(cursor,limit,archive=False):
    issue=edition()
    items=list(issue["items"])
    if archive:
        with Session() as s:
            for old in s.scalars(select(Job).where(Job.key.startswith(PREFIX), Job.key < PREFIX+issue["day"])
                                 .order_by(Job.key.desc()).limit(29)):
                items.extend(old.info["items"])
    return dict(guestEdition=issue["day"],total=len(items),items=items[cursor:cursor+limit],
                next=cursor+limit if cursor+limit<len(items) else None)


def verified(p):
    a = p.get("analysis") or {}
    return bool(a.get("provider") and a.get("new", "").strip()
                and a.get("scope") in ("Abstract", "PDF excerpts")
                and a.get("claims", {}).get("innovation"))


def progress(row):
    items = row.info["items"]
    done = sum(map(verified, items))
    stats = dict(verified=done, target=SIZE, papers=len(items),
                 requests=row.info.get("requests", 0), complete=done == SIZE)
    row.info = dict(row.info, coverage=stats)
    return stats


def reserve(date, cap):
    # Serialize short reservations, never hold a database lock during generation.
    with Session.begin() as s:
        row = s.get(Job, PREFIX + date, with_for_update=True)
        prefix = "guest-call:" + date + ":"
        used = s.query(Job).filter(Job.key.startswith(prefix)).count()
        if used >= cap or today() != date:
            return None
        candidates = []
        for i, p in enumerate(row.info["items"]):
            if verified(p):
                continue
            marker = "guest-work:" + date + ":" + str(i)
            work = s.get(Job, marker)
            info = work.info if work else {}
            n = info.get("attempts", 0)
            if n < 3 and info.get("lease", 0) <= time.time() and not info.get("fatal"):
                candidates.append((n, i, p, marker))
        if not candidates:
            return None
        n, i, p, marker = min(candidates)
        info = dict(id=p["id"], attempts=n + 1, lease=time.time() + 180)
        s.merge(Job(key=marker, info=info))
        s.add(Job(key=prefix + str(used), info={"id": p["id"]}))
        row.info = dict(row.info, requests=used + 1,
                        retries=row.info.get("retries", 0) + int(n > 0),
                        failures=row.info.get("failures", 0))
        progress(row)
        return i, p, marker, n


def prepare():
    date = edition()["day"]
    provider, model, key = (env("GUEST_AI_" + k) for k in ("PROVIDER", "MODEL", "KEY"))
    cap = max(0, min(45, int(env("GUEST_AI_DAILY") or 0)))
    if not key or not model or not cap:
        return
    if date != today() or date < (env("GUEST_AI_START") or ""):
        raise RuntimeError("No eligible daily edition")
    if provider not in ("openai", "gemini", "anthropic"):
        raise RuntimeError("Unsupported publisher provider")
    with Session.begin() as s:
        for prefix in ("guest-work:", "guest-call:", "guest-edition:"):
            s.query(Job).filter(Job.key.startswith(prefix), Job.key < prefix + date).delete(synchronize_session=False)
    failures = 0
    while task := reserve(date, cap):
        i, p, marker, n = task
        try:
            analysis, _ = asyncio.run(novelty.detailed(p, provider, model, key, concise=bool(n)))
            if not verified({"analysis": analysis}) or analysis["provider"] != provider:
                raise ValueError("Missing verified analysis")
        except Exception as exc:
            response = getattr(exc, "response", None)
            status = getattr(response, "status_code", None)
            reason = type(exc).__name__
            if status and "user location is not supported" in response.text.lower():
                reason = "unsupported_location"
            fatal = status in (400, 401, 403, 404) or reason == "unsupported_location"
            logging.warning("Daily analysis %s: %s HTTP %s", p["id"], reason, status)
            with Session.begin() as s:
                work = s.get(Job, marker)
                row = s.get(Job, PREFIX + date, with_for_update=True)
                row.info = dict(row.info, failures=row.info.get("failures", 0) + 1)
                work.info = dict(work.info, error=reason, status=status, lease=0, fatal=fatal)
            if fatal:
                break
            failures += 1
            retry = response.headers.get("Retry-After", "") if status else ""
            delay = max(2 ** min(failures, 5), 30 if status == 429 else 0)
            if retry.isdigit():
                delay = max(delay, int(retry))
            if delay > 300:
                break
            time.sleep(delay)
            continue
        failures = 0
        with Session.begin() as s:
            row = s.get(Job, PREFIX + date, with_for_update=True)
            items = list(row.info["items"])
            if items[i]["id"] != p["id"]:
                raise RuntimeError("Edition changed during generation")
            items[i] = dict(items[i], analysis=analysis)
            row.info = dict(row.info, items=items)
            work = s.get(Job, marker)
            work.info = dict(work.info, lease=0, saved=True)
            progress(row)
            paper = s.get(Paper, p["id"], with_for_update=True)
            if paper and paper.version == p["version"] and not paper.data.get("analysis"):
                paper.data = dict(paper.data, analysis=analysis)
        if provider == "gemini" and i < SIZE - 1:
            time.sleep(6)
    with Session.begin() as s:
        stats = progress(s.get(Job, PREFIX + date, with_for_update=True))
    print("Daily coverage", date, stats, flush=True)
    return stats


if __name__ == "__main__":
    import discovery
    discovery.refresh()
    result = prepare()
    if not result or not result["complete"]:
        raise RuntimeError("Incomplete daily AI coverage")
