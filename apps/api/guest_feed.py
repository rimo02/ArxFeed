"""A single UTC edition for anonymous For You readers, independent of events."""
import asyncio
import datetime
import hashlib
import logging
import time

from sqlalchemy.exc import IntegrityError

from db import Job, Paper, Session, Source, env, select
from excerpts import preview
import novelty
import sources


def today():
    return datetime.datetime.now(datetime.timezone.utc).date().isoformat()


def select_edition(s, date):
    recent = list(s.scalars(select(Paper).order_by(Paper.date.desc(), Paper.id).limit(1200)))
    featured = s.scalars(select(Paper).where(
        Paper.data["analysis"]["scope"].as_string().is_not(None)
    ).order_by(Paper.date.desc(), Paper.id).limit(100))
    images = set(s.scalars(select(Source.paper).where(Source.figure["page"].as_integer().is_not(None))))
    papers = {x.id:x.data for x in [*recent,*featured] if x.id!="schanuel"
              and not x.data.get("withdrawn") and x.data.get("abstract") and x.data.get("categories")}
    def quality(p):
        reading = preview(p).get("analysis",{})
        groups = reading.get("claims",{})
        jitter = int(hashlib.sha256((date+p["id"]).encode()).hexdigest()[:6],16)/2**24
        return (2*(p["id"] in images)+sources.licensed(p)+
                sum(bool(groups.get(k)) for k in ("innovation","method","results"))+3*jitter)

    chosen = []
    fields = set()
    def field(p):
        return p["categories"][0].split(".")[0]
    def add(p):
        chosen.append(p)
        fields.add(field(p))
    if "2305.14314" in papers:
        add(papers.pop("2305.14314"))
    ranked = sorted(papers.values(),key=quality,reverse=True)
    for p in ranked:
        if len(chosen)>=8:
            break
        if field(p) not in fields:
            add(p)
    for p in ranked:
        if len(chosen)>=8:
            break
        if p not in chosen:
            add(p)
    return [preview(p) for p in chosen]


def edition():
    date=today()
    key="guest-edition:"+date
    with Session() as s:
        existing=s.get(Job,key)
        if existing:
            return existing.info
        info=dict(day=date,items=select_edition(s,date),created=time.time())
        s.add(Job(key=key,info=info))
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            return s.get(Job,key).info
        return info


def page(cursor,limit):
    issue=edition()
    items=issue["items"]
    return dict(guestEdition=issue["day"],total=len(items),items=items[cursor:cursor+limit],
                next=cursor+limit if cursor+limit<len(items) else None)


def prepare():
    issue=edition()
    date=issue["day"]
    provider=env("GUEST_AI_PROVIDER")
    model=env("GUEST_AI_MODEL")
    key=env("GUEST_AI_KEY")
    cap=min(8,max(0,int(env("GUEST_AI_DAILY") or 0)))
    with Session.begin() as s:
        for prefix in ("guest-work:","guest-call:","guest-edition:"):
            s.query(Job).filter(Job.key.startswith(prefix),Job.key<prefix+date).delete(synchronize_session=False)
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
            if sources.licensed(p) and p["id"]!="2305.14314":
                sources.source(p)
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
            analysis,used=asyncio.run(novelty.detailed(p,provider,model,key))
            with Session.begin() as s:
                row=s.get(Job,"guest-edition:"+date,with_for_update=True)
                items=list(row.info["items"])
                items[i]=dict(items[i],analysis=analysis)
                row.info=dict(row.info,items=items)
                paper=s.get(Paper,p["id"],with_for_update=True)
                if paper and paper.version==p["version"] and not paper.data.get("analysis"):
                    paper.data=dict(paper.data,analysis=analysis)
        except Exception:
            logging.warning("Guest preparation skipped for %s",p["id"])
