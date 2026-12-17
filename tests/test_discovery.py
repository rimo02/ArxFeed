from test_core import c
from db import Session, Paper, save
import httpx, time, datetime
import discovery as d
from ingestion import previous, checkpoint


def record(i):
    return dict(
        id=i,
        version=1,
        title="Test topic " + i,
        authors=["Smith"],
        categories=["math.NT"],
        date=datetime.date.today().isoformat(),
        abstract="We propose a test method. Results show an effect.",
    )


def test_search_coalesces_repeated_queries(c, monkeypatch):
    calls = []

    def fetch(term, offset, direct):
        calls.append(offset)
        rows = [record("0000.01234")]
        d.ar.commit(rows)
        return rows, True

    monkeypatch.setattr(d, "fetch", fetch)
    first = c.get("/api/v1/live?q=topic").json()
    second = c.get("/api/v1/live?q=TOPIC").json()
    assert first["next"] == 20 and second["cached"] and calls == [0]
    assert first["items"][0]["analysis"]["scope"] == "Excerpts"


def test_search_throttle(c, monkeypatch):
    calls = []

    async def throttle(*args):
        calls.append(1)
        httpx.Response(
            429,
            headers={"Retry-After": "900"},
            request=httpx.Request("GET", "https://export.arxiv.org"),
        ).raise_for_status()

    monkeypatch.setattr(d.ar, "lookup", throttle)
    monkeypatch.setattr(d, "alternate", lambda *a: ([record("0000.01235")], False))
    for term in ["alpha", "beta"]:
        assert c.get("/api/v1/live?q=" + term).json()["source"] == "OpenAlex"
    assert len(calls) == 1 and previous("live:atom")["until"] > time.time() + 890
    checkpoint("live:atom", until=0)


def test_recent_pipeline(c, monkeypatch):
    from contextlib import nullcontext

    monkeypatch.setattr(d, "lock", lambda *a: nullcontext())
    calls = []

    def page(start, token):
        calls.append(token)
        if token:
            return [record("0000.01237")], ""
        return [record("0000.01236")], "more"

    monkeypatch.setattr(d, "recent_page", page)
    d.refresh()
    d.refresh()
    assert calls == [None, "more"]
    assert previous(d.LATEST)["total"] == 2
    with Session() as s:
        assert (
            s.get(Paper, "0000.01236").data["prepared"]["new"]
            == "We propose a test method."
        )
    snapshot = c.get("/api/v1/feed/latest").json()["snapshot"]
    with Session.begin() as s:
        save(s, record("0000.01238"))
    assert "0000.01238" not in [
        p["id"]
        for p in c.get("/api/v1/feed/latest", params=dict(snapshot=snapshot)).json()[
            "items"
        ]
    ]


def test_filter_arxiv_locations():
    doc = dict(
        locations=[dict(landing_page_url="https://example.org/abs/1902.07243")],
        title="Title",
        publication_date="2019-02-28",
    )
    assert d.convert(doc) is None
    doc["locations"][0]["landing_page_url"] = "http://arxiv.org/abs/1902.07243"
    assert d.convert(doc)["id"] == "1902.07243"
