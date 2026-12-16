"""Property watchlist: re-fetch records on a schedule, describe what changed, and notify watchers."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.connectors.base import ConnectorError
from app.core.config import get_settings
from app.models import Notification, Property, User, Watch
from app.services import analysis
from app.services import records as rs
from app.services.webhooks import dispatch


def take_snapshot(db: Session, prop: Property) -> dict:
    ra = analysis.latest_assessment(db, prop.id)
    return {
        "owner": prop.current_owner,
        "transfers": [t.deed_no or f"{t.transfer_date}:{t.to_party}" for t in rs.get_transfers(db, prop)],
        "active_encumbrances": [f"{e.kind}|{e.holder}|{e.deed_no}" for e in rs.get_encumbrances(db, prop) if e.status == "active"],
        "pending_cases": [c.case_no for c in rs.get_litigation(db, prop) if c.status == "pending"],
        "grade": ra.grade if ra else None,
        "score": ra.score if ra else None,
    }


def describe_changes(before: dict | None, after: dict) -> list[str]:
    if not before:
        return []
    out: list[str] = []
    if before.get("owner") != after.get("owner"):
        out.append(f"Owner of record changed from {before.get('owner') or 'unknown'} to {after.get('owner') or 'unknown'}.")
    new_deeds = [d for d in after["transfers"] if d not in before.get("transfers", [])]
    if new_deeds:
        out.append(f"New registered transfer(s): {', '.join(new_deeds)}.")
    added = [e for e in after["active_encumbrances"] if e not in before.get("active_encumbrances", [])]
    released = [e for e in before.get("active_encumbrances", []) if e not in after["active_encumbrances"]]
    for e in added:
        kind, holder, deed = e.split("|")
        out.append(f"New {kind} in favour of {holder} (deed {deed}).")
    for e in released:
        kind, holder, _ = e.split("|")
        out.append(f"{kind.title()} in favour of {holder} is no longer active.")
    new_cases = [c for c in after["pending_cases"] if c not in before.get("pending_cases", [])]
    if new_cases:
        out.append(f"New pending court case(s): {', '.join(new_cases)}.")
    closed = [c for c in before.get("pending_cases", []) if c not in after["pending_cases"]]
    if closed:
        out.append(f"Case(s) no longer pending: {', '.join(closed)}.")
    if before.get("grade") and after.get("grade") and before["grade"] != after["grade"]:
        out.append(f"Risk grade moved from {before['grade']} ({before['score']}) to {after['grade']} ({after['score']}).")
    return out


def _refresh_and_diff(db: Session, prop: Property) -> tuple[Property, dict]:
    prop = rs.refresh_property(db, prop)
    analysis.run_assessment(db, prop, None, use_ai=False)
    return prop, take_snapshot(db, prop)


def _notify(db: Session, w: Watch, prop: Property, changes: list[str]) -> Notification:
    n = Notification(user_id=w.user_id, property_id=prop.id, kind="record_change",
                     title=f"Change detected: Sy. No. {prop.survey_no}, {prop.village}", body=" ".join(changes))
    db.add(n)
    return n


def check_watch(db: Session, w: Watch) -> Notification | None:
    """Re-check one watched property now and notify this watcher if anything changed."""
    prop = db.get(Property, w.property_id)
    before = w.snapshot or take_snapshot(db, prop)
    prop, after = _refresh_and_diff(db, prop)
    changes = describe_changes(before, after)
    w.snapshot, w.snapshot_hash, w.last_error = after, rs.snapshot_hash(db, prop), None
    w.last_checked_at = datetime.now(timezone.utc)
    note = _notify(db, w, prop, changes) if changes else None
    db.commit()
    return note


def run_due_checks(db: Session, now: datetime | None = None) -> dict:
    """Re-check every property with an active watch not checked within the interval.

    Each property is fetched once per run however many people watch it, and every watcher gets
    the changes measured against their own last snapshot. A failing source is recorded on the
    watch and retried on the next run.
    """
    s = get_settings()
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=s.watch_check_interval_hours)
    watches = list(db.scalars(select(Watch).where(Watch.active.is_(True), or_(Watch.last_checked_at.is_(None), Watch.last_checked_at < cutoff))
                              .order_by(Watch.last_checked_at.asc().nulls_first())))
    by_prop: dict[str, list[Watch]] = {}
    for w in watches:
        by_prop.setdefault(w.property_id, []).append(w)
    stats = {"properties": 0, "watches": 0, "notifications": 0, "errors": 0}
    for prop_id, ws in list(by_prop.items())[: s.watch_max_properties_per_run]:
        prop = db.get(Property, prop_id)
        if prop is None:
            continue
        befores = {w.id: (w.snapshot or take_snapshot(db, prop)) for w in ws}
        try:
            prop, after = _refresh_and_diff(db, prop)
        except ConnectorError as e:
            db.rollback()
            for w in ws:
                w = db.get(Watch, w.id)
                w.last_error = str(e)[:300]
                w.last_checked_at = now
            db.commit()
            stats["errors"] += 1
            continue
        h = rs.snapshot_hash(db, prop)
        for w in ws:
            changes = describe_changes(befores[w.id], after)
            w.snapshot, w.snapshot_hash, w.last_error, w.last_checked_at = after, h, None, now
            stats["watches"] += 1
            if changes:
                _notify(db, w, prop, changes)
                stats["notifications"] += 1
                user = db.get(User, w.user_id)
                if user and user.org_id:
                    dispatch(db, user.org_id, "watch.changed", {"property_id": prop.id, "survey_no": prop.survey_no, "village": prop.village,
                                                                "changes": changes, "is_mock": prop.is_mock})
        db.commit()
        stats["properties"] += 1
    return stats
