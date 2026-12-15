from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db import get_db
from app.models import Conversation, Document, Notification, Property, Report, RiskAssessment, User, Watch
from app.services import records as rs

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard")
def dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    recent_ids = [pid for (pid,) in db.execute(select(RiskAssessment.property_id).where(RiskAssessment.requested_by == user.id)
                                               .group_by(RiskAssessment.property_id).order_by(func.max(RiskAssessment.created_at).desc()).limit(8)).all()]
    recent = []
    for pid in recent_ids:
        p = db.get(Property, pid)
        ra = db.scalar(select(RiskAssessment).where(RiskAssessment.property_id == pid).order_by(RiskAssessment.created_at.desc()).limit(1))
        recent.append({**rs.serialize_property(p, brief=True), "risk": {"score": ra.score, "grade": ra.grade, "verdict": ra.verdict}})
    count = lambda stmt: db.scalar(stmt) or 0  # noqa: E731
    return {
        "user": {"name": user.name, "role": user.role, "org_type": user.organization.org_type if user.organization else "individual"},
        "totals": {
            "properties_checked": count(select(func.count(func.distinct(RiskAssessment.property_id))).where(RiskAssessment.requested_by == user.id)),
            "reports": count(select(func.count(Report.id)).where(Report.user_id == user.id)),
            "documents": count(select(func.count(Document.id)).where(Document.user_id == user.id)),
            "watching": count(select(func.count(Watch.id)).where(Watch.user_id == user.id, Watch.active.is_(True))),
            "conversations": count(select(func.count(Conversation.id)).where(Conversation.user_id == user.id)),
            "unread_notifications": count(select(func.count(Notification.id)).where(Notification.user_id == user.id, Notification.read.is_(False))),
        },
        "recent": recent,
    }
