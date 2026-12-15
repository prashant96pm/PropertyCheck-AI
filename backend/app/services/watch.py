"""Property watchlist: re-fetch records and notify on changes."""
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models import Notification, Property, Watch
from app.services import records as rs


def check_watch(db: Session, w: Watch) -> Notification | None:
    prop = db.get(Property, w.property_id)
    before_owner = prop.current_owner
    before = w.snapshot_hash or rs.snapshot_hash(db, prop)
    prop = rs.refresh_property(db, prop)
    after = rs.snapshot_hash(db, prop)
    w.last_checked_at = datetime.now(timezone.utc)
    w.snapshot_hash = after
    note = None
    if after != before:
        body = "Records changed since the last check."
        if prop.current_owner != before_owner:
            body += f" Owner of record changed from {before_owner} to {prop.current_owner}."
        note = Notification(user_id=w.user_id, property_id=prop.id, kind="record_change", title=f"Change detected: Sy. No. {prop.survey_no}, {prop.village}", body=body)
        db.add(note)
    db.commit()
    return note
