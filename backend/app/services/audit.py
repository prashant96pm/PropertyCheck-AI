from sqlalchemy.orm import Session

from app.models import AuditLog


def audit(db: Session, action: str, actor_id: str | None = None, org_id: str | None = None, target: str | None = None, ip: str | None = None, **meta) -> None:
    db.add(AuditLog(action=action, actor_id=actor_id, org_id=org_id, target=target, ip=ip, meta=meta))
    db.commit()
