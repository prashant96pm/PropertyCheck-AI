import hmac

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import get_current_user, require_admin
from app.db import get_db
from app.connectors.base import ConnectorError
from app.models import Notification, Property, User, Watch
from app.services import records as rs
from app.services.watch import check_watch, run_due_checks, take_snapshot

router = APIRouter(tags=["watchlist"])


@router.get("/watchlist")
def watchlist(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(Watch, Property).join(Property, Property.id == Watch.property_id).where(Watch.user_id == user.id, Watch.active.is_(True))).all()
    return [{"id": w.id, "property": rs.serialize_property(p, brief=True), "last_checked_at": w.last_checked_at.isoformat() if w.last_checked_at else None,
             "last_error": w.last_error, "created_at": w.created_at.isoformat()} for w, p in rows]


@router.post("/watchlist/{property_id}")
def add_watch(property_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prop = db.get(Property, property_id)
    if not prop:
        raise HTTPException(404, "Property not found")
    w = db.scalar(select(Watch).where(Watch.user_id == user.id, Watch.property_id == property_id))
    if w:
        w.active = True
        w.snapshot = take_snapshot(db, prop)
    else:
        w = Watch(user_id=user.id, property_id=property_id, snapshot_hash=rs.snapshot_hash(db, prop), snapshot=take_snapshot(db, prop))
        db.add(w)
    db.commit()
    return {"id": w.id, "watching": True}


@router.delete("/watchlist/{property_id}")
def remove_watch(property_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    w = db.scalar(select(Watch).where(Watch.user_id == user.id, Watch.property_id == property_id))
    if w:
        w.active = False
        db.commit()
    return {"watching": False}


@router.post("/watchlist/{property_id}/check")
def check_now(property_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    w = db.scalar(select(Watch).where(Watch.user_id == user.id, Watch.property_id == property_id, Watch.active.is_(True)))
    if not w:
        raise HTTPException(404, "Not watching this property")
    try:
        n = check_watch(db, w)
    except ConnectorError as e:
        raise HTTPException(502, f"Record source unavailable: {e}")
    return {"changed": n is not None, "notification": {"title": n.title, "body": n.body, "data": n.data} if n else None}


@router.get("/notifications")
def notifications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id).order_by(Notification.created_at.desc()).limit(50))
    return [{"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "data": n.data, "read": n.read, "property_id": n.property_id, "created_at": n.created_at.isoformat()} for n in rows]


@router.post("/notifications/read-all")
def read_all(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.execute(update(Notification).where(Notification.user_id == user.id).values(read=True))
    db.commit()
    return {"ok": True}


@router.post("/internal/watch/run", include_in_schema=False)
def scheduled_run(x_cron_secret: str | None = Header(None), db: Session = Depends(get_db)):
    """Entry point for Cloud Scheduler / cron. Disabled unless CRON_SECRET is set."""
    secret = get_settings().cron_secret
    if not secret:
        raise HTTPException(404, "Not found")
    if not x_cron_secret or not hmac.compare_digest(x_cron_secret, secret):
        raise HTTPException(403, "Forbidden")
    from app.services.official_copies import poll_open

    return {**run_due_checks(db), "official_copies": poll_open(db)}


@router.post("/admin/watch/run")
def admin_run(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return run_due_checks(db)
