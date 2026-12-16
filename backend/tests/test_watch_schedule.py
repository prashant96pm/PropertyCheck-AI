"""Scheduled watchlist re-checks."""
from datetime import date, datetime, timedelta, timezone

from app.connectors.base import ConnectorError, EncumbrancePayload
from app.connectors.mock import MockConnector
from app.core.config import get_settings
from app.db import SessionLocal
from app.models import Watch
from app.services import records as rs
from app.services.watch import describe_changes, run_due_checks


class ChangedConnector(MockConnector):
    def fetch_parcel(self, q):
        b = super().fetch_parcel(q)
        b.current_owner = "New Owner Name"
        b.encumbrances.append(EncumbrancePayload("mortgage", "Test Bank Ltd", 2500000, date(2026, 12, 1), None, "MORT-2026-1", "active"))
        return b


class BrokenConnector(MockConnector):
    def fetch_parcel(self, q):
        raise ConnectorError("source down")


def _watched_property(client, headers, survey):
    r = client.post("/api/properties/retrieve", headers=headers, json={"state": "Gujarat", "district": "Ahmedabad", "village": "Bopal", "survey_no": survey})
    pid = r.json()["property"]["id"]
    assert client.post(f"/api/watchlist/{pid}", headers=headers).status_code == 200
    return pid


def _make_due(pid):
    with SessionLocal() as db:
        for w in db.query(Watch).filter(Watch.property_id == pid):
            w.last_checked_at = datetime.now(timezone.utc) - timedelta(days=2)
        db.commit()


def test_scheduled_run_notifies_with_details(client, user_headers, bank_headers, monkeypatch):
    pid = _watched_property(client, user_headers, "301")
    assert client.post(f"/api/watchlist/{pid}", headers=bank_headers).status_code == 200
    _make_due(pid)

    monkeypatch.setattr(rs, "connector_for", lambda code: ChangedConnector())
    with SessionLocal() as db:
        stats = run_due_checks(db)
    assert stats["properties"] >= 1 and stats["notifications"] >= 2 and stats["errors"] == 0

    for h in (user_headers, bank_headers):
        notes = [n for n in client.get("/api/notifications", headers=h).json() if n["property_id"] == pid]
        assert notes and "Owner of record changed" in notes[0]["body"] and "New mortgage in favour of Test Bank Ltd" in notes[0]["body"]

    # Not due again until the interval passes: a second run doesn't notify again
    with SessionLocal() as db:
        run_due_checks(db)
    notes = [n for n in client.get("/api/notifications", headers=user_headers).json() if n["property_id"] == pid]
    assert len(notes) == 1


def test_scheduled_run_records_source_errors(client, user_headers, monkeypatch):
    pid = _watched_property(client, user_headers, "302")
    _make_due(pid)
    monkeypatch.setattr(rs, "connector_for", lambda code: BrokenConnector())
    with SessionLocal() as db:
        stats = run_due_checks(db)
    assert stats["errors"] >= 1
    row = next(w for w in client.get("/api/watchlist", headers=user_headers).json() if w["property"]["id"] == pid)
    assert row["last_error"] == "source down"


def test_cron_endpoint_requires_secret(client, admin_headers, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "cron_secret", None)
    assert client.post("/api/internal/watch/run").status_code == 404
    monkeypatch.setattr(s, "cron_secret", "s3cret-value")
    assert client.post("/api/internal/watch/run", headers={"X-Cron-Secret": "wrong"}).status_code == 403
    r = client.post("/api/internal/watch/run", headers={"X-Cron-Secret": "s3cret-value"})
    assert r.status_code == 200 and "properties" in r.json()
    assert client.post("/api/admin/watch/run", headers=admin_headers).status_code == 200


def test_describe_changes_release_and_grade():
    before = {"owner": "A", "transfers": ["D1"], "active_encumbrances": ["mortgage|SBI|M1"], "pending_cases": ["C1"], "grade": "HIGH", "score": 60}
    after = {"owner": "A", "transfers": ["D1"], "active_encumbrances": [], "pending_cases": [], "grade": "LOW", "score": 10}
    text = " ".join(describe_changes(before, after))
    assert "no longer active" in text and "no longer pending" in text and "from HIGH (60) to LOW (10)" in text
    assert describe_changes(after, after) == []
