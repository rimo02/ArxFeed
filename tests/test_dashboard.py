import time
from test_core import c
from db import Login, User, Session
from main import digest


def test_dashboard_owner_only(c, monkeypatch):
    monkeypatch.setenv("ADMIN_GOOGLE_SUB", "123456")
    monkeypatch.setenv("ADMIN_KEY", "unused")
    monkeypatch.delenv("IDENTITY_ENDPOINT", raising=False)
    path = "/api/v1/admin/"
    for suffix in ("dashboard", "access", "jobs", "ingestion/status"):
        assert c.get(path+suffix, headers={"Authorization":"Bearer unused"}).status_code == 403
    assert c.post(path+"ingestion/trigger").status_code == 404
    c.get("/api/v1/profile")
    token = digest(c.cookies.get("pf"))
    assert c.get(path+"dashboard").status_code == 403
    for name in ("google:654321", "github:123456", "owner@example.com", "google:123456"):
        with Session.begin() as s:
            u = s.get(User, s.get(Login, token).user)
            u.name = name
        assert c.get(path+"access").status_code == (200 if name == "google:123456" else 403)
    assert c.get("/api/v1/profile").json()["owner"]
    paper = c.get("/api/v1/feed/latest").json()["items"][0]["id"]
    for _ in range(2):
        c.post("/api/v1/views", json={"paper":paper}).raise_for_status()
    result = c.get(path+"dashboard")
    assert result.status_code == 200 and "no-store" in result.headers["cache-control"]
    data = result.json()
    assert data["days"][-1]["views"] == 1 and data["days"][-1]["active"] == 1
    assert len(data["days"]) == 30 and data["popular"]["views"][0]["id"] == paper
    assert "google:123456" not in result.text
    monkeypatch.delenv("ADMIN_GOOGLE_SUB")
    assert c.get(path+"dashboard").status_code == 403
    monkeypatch.setenv("ADMIN_GOOGLE_SUB", "123456")
    with Session.begin() as s:
        s.get(Login, token).expires = time.time() - 5
    assert c.get(path+"dashboard").status_code == 403
