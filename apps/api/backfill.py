"""One-off metadata backfill for the Azure PostgreSQL catalog."""
from datetime import date, timedelta
from sqlalchemy.dialects.postgresql import insert
from db import Paper, Version, Session, Job
from urllib.parse import urlencode
import httpx
from ingestion import raw_records
from ingestion import previous, checkpoint

TARGET = 25000
KEY = "arxfeed:backfill-25k"


def fill():
    state = previous(KEY)
    start = state.get("start") or (date.today() - timedelta(days=35)).isoformat()
    token = state.get("token")
    for _ in range(110):
        with Session() as s:
            count = s.query(Paper).count()
        if count >= TARGET or state.get("finished"):
            break
        params = {"verb": "ListRecords"}
        if token:
            params["resumptionToken"] = token
        else:
            params.update(metadataPrefix="arXivRaw", **{"from": start})
        time.sleep(5)
        response = httpx.get("https://oaipmh.arxiv.org/oai?" + urlencode(params),
                             headers={"User-Agent": "ArxFeed/1.0 (https://arxfeed.vercel.app)"}, timeout=60)
        response.raise_for_status()
        records, token = raw_records(response.content)
        rows = []
        for d in records:
            if (d.get("deleted") or d.get("withdrawn") or not d.get("abstract")
                    or not d.get("title") or d["date"] < start):
                continue
            i = d["id"]
            d.update(primary=d["categories"][0], url="https://arxiv.org/abs/"+i,
                     pdf="https://arxiv.org/pdf/"+i)
            body = " ".join([i, d["title"], *d["authors"], *d["categories"], d["abstract"]])
            rows.append(dict(id=i, date=d["date"], version=d["version"], data=d, body=body.lower()))
        with Session.begin() as s:
            for j in range(0, len(rows), 100):
                batch = rows[j:j+min(100, TARGET-count)]
                if not batch:
                    break
                ids = set(s.scalars(insert(Paper).values(batch).on_conflict_do_nothing().returning(Paper.id)))
                count += len(ids)
                if ids:
                    versions = [dict(id=r["id"], version=r["version"], data=r["data"])
                                for r in batch if r["id"] in ids]
                    s.execute(insert(Version).values(versions).on_conflict_do_nothing())
        checkpoint(KEY, start=start, token=token, indexed=count, finished=not token)
        if not token:
            break


def report(status):
    with Session.begin() as s:
        row = s.get(Job, "live:announcements", with_for_update=True)
        if row:
            row.info = dict(row.info, catalog=status)


if __name__ == "__main__":
    import time
    for attempt in range(4):
        try:
            report("indexing")
            fill()
            report("finished")
            break
        except Exception as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            report(type(exc).__name__ + "-" + str(status))
            if attempt == 3 or not (status in (429, 503) or "Timeout" in type(exc).__name__):
                raise
            time.sleep(90)
