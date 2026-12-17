"""Property watchlist: re-fetch records on a schedule, describe what changed, and notify watchers."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.connectors.base import ConnectorError
from app.core.config import get_settings
from app.i18n import Translator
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


def change_items(before: dict | None, after: dict) -> list[dict]:
    """What changed between two snapshots, as {code, params, text} items.

    `code` and `params` let each user read the alert in their own language (templates alert.<code>);
    `text` is the English sentence used in webhooks and as the fallback.
    """
    if not before:
        return []
    out: list[dict] = []

    def add(code: str, **params):
        out.append({"code": code, "params": params})

    if before.get("owner") != after.get("owner"):
        add("OWNER_CHANGED", **{"from": before.get("owner"), "to": after.get("owner")})
    new_deeds = [d for d in after["transfers"] if d not in before.get("transfers", [])]
    if new_deeds:
        add("NEW_TRANSFERS", deeds=", ".join(new_deeds))
    added = [e for e in after["active_encumbrances"] if e not in before.get("active_encumbrances", [])]
    released = [e for e in before.get("active_encumbrances", []) if e not in after["active_encumbrances"]]
    for e in added:
        kind, holder, deed = e.split("|")
        add("ENCUMBRANCE_ADDED", kind=kind, holder=holder, deed=deed)
    for e in released:
        kind, holder, _ = e.split("|")
        add("ENCUMBRANCE_RELEASED", kind=kind, holder=holder)
    new_cases = [c for c in after["pending_cases"] if c not in before.get("pending_cases", [])]
    if new_cases:
        add("CASES_FILED", cases=", ".join(new_cases))
    closed = [c for c in before.get("pending_cases", []) if c not in after["pending_cases"]]
    if closed:
        add("CASES_CLOSED", cases=", ".join(closed))
    if before.get("grade") and after.get("grade") and before["grade"] != after["grade"]:
        add("GRADE_CHANGED", from_grade=before["grade"], from_score=before["score"], to_grade=after["grade"], to_score=after["score"])
    for item in out:
        item["text"] = render_change(item, "en")
    return out


def render_change(item: dict, lang: str = "en") -> str:
    """One change as a sentence in `lang` (the web app renders the same templates client-side)."""
    t = Translator(lang)
    p, code = dict(item["params"]), item["code"]
    if code == "OWNER_CHANGED":
        p["from"], p["to"] = p.get("from") or t("alert.unknown"), p.get("to") or t("alert.unknown")
    if "kind" in p:
        if t.lang == "en":
            p["kind"] = p["kind"].title() if code == "ENCUMBRANCE_RELEASED" else p["kind"]
        else:
            p["kind"] = t(f"kind.{p['kind']}", None, p["kind"])
    for g in ("from_grade", "to_grade"):
        if g in p:
            p[g] = t(f"grade.{p[g]}", None, p[g])
    return t(f"alert.{code}", p, item.get("text", code))


def describe_changes(before: dict | None, after: dict) -> list[str]:
    return [i["text"] for i in change_items(before, after)]


def _refresh_and_diff(db: Session, prop: Property) -> tuple[Property, dict]:
    prop = rs.refresh_property(db, prop)
    analysis.run_assessment(db, prop, None, use_ai=False)
    return prop, take_snapshot(db, prop)


def _notify(db: Session, w: Watch, prop: Property, items: list[dict]) -> Notification:
    title = {"code": "title", "params": {"survey_no": prop.survey_no, "village": prop.village}}
    n = Notification(user_id=w.user_id, property_id=prop.id, kind="record_change", title=Translator("en")("alert.title", title["params"]),
                     body=" ".join(i["text"] for i in items), data={"title": title, "changes": items})
    db.add(n)
    return n


def check_watch(db: Session, w: Watch) -> Notification | None:
    """Re-check one watched property now and notify this watcher if anything changed."""
    prop = db.get(Property, w.property_id)
    before = w.snapshot or take_snapshot(db, prop)
    prop, after = _refresh_and_diff(db, prop)
    changes = change_items(before, after)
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
            changes = change_items(befores[w.id], after)
            w.snapshot, w.snapshot_hash, w.last_error, w.last_checked_at = after, h, None, now
            stats["watches"] += 1
            if changes:
                _notify(db, w, prop, changes)
                stats["notifications"] += 1
                user = db.get(User, w.user_id)
                if user and user.org_id:
                    dispatch(db, user.org_id, "watch.changed", {"property_id": prop.id, "survey_no": prop.survey_no, "village": prop.village,
                                                                "changes": [c["text"] for c in changes], "items": changes,
                                                                "is_mock": prop.is_mock})
        db.commit()
        stats["properties"] += 1
    return stats
