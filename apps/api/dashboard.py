"""Read-only owner metrics. Never serialize ORM rows, job payloads or identity tokens."""
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
import httpx
from sqlalchemy import select, func, text
from db import User, Paper, Event, PaperView, Job, pg, env


def executions():
    resource = env("WORKER_RESOURCE_ID")
    if not resource or not env("IDENTITY_ENDPOINT"):
        return None
    try:
        with httpx.Client(timeout=5, trust_env=False) as client:
            token = client.get(env("IDENTITY_ENDPOINT"), headers={
                "X-IDENTITY-HEADER": env("IDENTITY_HEADER")},
                params={"api-version": "2019-08-01", "resource": "https://management.azure.com/",
                        "client_id": env("WORKER_READER_CLIENT_ID")}).raise_for_status().json()["access_token"]
            entries = client.get("https://management.azure.com" + resource + "/executions",
                params={"api-version":"2024-03-01"},
                headers={"Authorization": "Bearer " + token}).raise_for_status().json()["value"]
        return [dict(id=e["name"], status=e["properties"]["status"],
                     start=e["properties"].get("startTime"), end=e["properties"].get("endTime"),
                     scheduled=e["properties"]["template"]["containers"][0].get("command") == ["python","guest_feed.py"])
                for e in entries[:12]]
    except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError):
        return None


def report(s):
    now = datetime.now(timezone.utc)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=29)
    days = {(start + timedelta(days=i)).date().isoformat(): dict(added=0, views=0, active=0,
             summaries=None, requests=None, failures=None, retries=None, papers=None, excerpts=None)
             for i in range(30)}
    before = time.monotonic()
    s.execute(text("SELECT 1"))
    ping = round((time.monotonic()-before)*1000, 1)
    size = s.scalar(text("SELECT pg_database_size(current_database())")) if pg else None
    total, newest = s.execute(select(func.count(Paper.id), func.max(Paper.date))).one()
    users = s.scalar(select(func.count(User.id)).where(User.name.isnot(None)))
    added = func.floor((Paper.added-start.timestamp()) / 86400)
    for offset, n in s.execute(select(added, func.count()).where(Paper.added>=start.timestamp()).group_by(added)):
        if 0 <= offset < 30:
            days[(start+timedelta(days=int(offset))).date().isoformat()]["added"] = n
    for day, views, active in s.execute(select(PaperView.day, func.count(), func.count(func.distinct(PaperView.user)))
            .where(PaperView.day >= min(days)).group_by(PaperView.day)):
        if day in days:
            days[day].update(views=views, active=active)
    for entry in s.scalars(select(Job).where(Job.key.like("daily-v2:%"), Job.key >= "daily-v2:"+min(days))):
        day = entry.key.split(":")[1]
        if day not in days:
            continue
        data = entry.info
        analyses = [p.get("analysis") or {} for p in data["items"]]
        done = sum(bool(a.get("provider") == "gemini" and a.get("new") and
                        a.get("claims", {}).get("innovation")) for a in analyses)
        days[day].update(summaries=done, papers=len(analyses),
                         excerpts=sum(a.get("scope") == "Excerpts" for a in analyses),
                         requests=data.get("requests"), failures=data.get("failures"), retries=data.get("retries"))
    def top(column, *where):
        n = func.count().label("n")
        rows = s.execute(select(column, n).where(*where).group_by(column).order_by(n.desc(),column).limit(8))
        return [dict(id=i, count=count) for i,count in rows]
    popular = {"views": top(PaperView.paper)}
    for label, kind in (("likes","like"), ("saves","bookmark")):
        popular[label] = top(Event.target, Event.kind==kind)
    titles = dict(s.execute(select(Paper.id, Paper.data["title"].as_string())
                  .where(Paper.id.in_({r["id"] for group in popular.values() for r in group}))).all())
    for group in popular.values():
        for r in group:
            r["title"] = titles.get(r["id"], "Paper no longer available")
    topics = Counter()
    for cats,n in s.execute(select(Paper.data["categories"],func.count()).join(PaperView, PaperView.paper==Paper.id)
            .where(PaperView.day >= (now.date()-timedelta(days=6)).isoformat())
            .group_by(Paper.id)):
        for cat in cats or []:
            topics[cat] += n
    last = s.get(Job, "live:announcements")
    refresh = last.info if last else {}
    first = s.scalar(select(func.min(PaperView.day)))
    s.rollback()
    return dict(asOf=now.isoformat(), indexed=total, newest=newest, registered=users,
                databaseBytes=size, ping=ping, firstView=first, updated=refresh.get("updated"),
                sourceDown=bool(refresh.get("unavailable")), popular=popular,
                topics=topics.most_common(8), days=[dict(day=k, **v) for k,v in days.items()],
                runs=executions())
