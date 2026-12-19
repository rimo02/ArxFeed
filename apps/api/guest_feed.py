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


def prepare():
    issue=edition()
    date=issue["day"]
    provider=env("GUEST_AI_PROVIDER")
    model=env("GUEST_AI_MODEL")
    key=env("GUEST_AI_KEY")
    cap=min(SIZE,max(0,int(env("GUEST_AI_DAILY") or 0)))
    if today()!=date or not key or not model or cap < 1:
        return
    with Session.begin() as s:
        for prefix in ("guest-work:","guest-call:","guest-edition:"):
            s.query(Job).filter(Job.key.startswith(prefix),Job.key<prefix+date).delete(synchronize_session=False)
    attempted = completed = 0
    for i,p in enumerate(issue["items"]):
        if today()!=date:
            break
        # Unique durable reservations prevent duplicate jobs across workers or restarts.
        with Session.begin() as s:
            marker="guest-work:"+date+":"+str(i)
            if s.get(Job,marker):
                continue
            s.add(Job(key=marker,info={"id":p["id"]}))
            try:
                s.flush()
            except IntegrityError:
                s.rollback()
                continue
        try:
            if (not key or not model or provider not in ("openai","gemini","anthropic")
                or p.get("analysis",{}).get("scope")!="Excerpts" or today()!=date):
                continue
            for slot in range(cap):
                try:
                    with Session.begin() as s:
                        s.add(Job(key=f"guest-call:{date}:{slot}",info={"id":p["id"]}))
                    break
                except IntegrityError:
                    continue
            else:
                continue
            attempted += 1
            analysis,used=asyncio.run(novelty.detailed(p,provider,model,key))
            with Session.begin() as s:
                row=s.get(Job,PREFIX+date,with_for_update=True)
                items=list(row.info["items"])
                items[i]=dict(items[i],analysis=analysis)
                row.info=dict(row.info,items=items)
                paper=s.get(Paper,p["id"],with_for_update=True)
                if paper and paper.version==p["version"] and not paper.data.get("analysis"):
                    paper.data=dict(paper.data,analysis=analysis)
            completed += 1
        except Exception as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            reason = type(exc).__name__
            if status and "user location is not supported" in exc.response.text.lower():
                reason = "unsupported_location"
            logging.warning("Daily analysis %s: %s HTTP %s",p["id"],reason,status)
            with Session.begin() as s:
                failure=s.get(Job,marker)
                failure.info=dict(failure.info,error=reason,status=status)
            if status in (400, 401, 403, 404, 429):
                break
    if attempted and not completed:
        raise RuntimeError("No daily AI analyses were saved")


if __name__ == "__main__":
    import discovery
    discovery.refresh()
    prepare()
