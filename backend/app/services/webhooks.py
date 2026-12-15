import json
import logging

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import sign_webhook
from app.models import Webhook

log = logging.getLogger("propertycheck.webhooks")


def dispatch(db: Session, org_id: str | None, event: str, payload: dict) -> int:
    """Deliver an event to the org's subscribed webhooks. Returns deliveries attempted."""
    if not org_id:
        return 0
    hooks = db.scalars(select(Webhook).where(Webhook.org_id == org_id, Webhook.active.is_(True)))
    n = 0
    for h in hooks:
        if h.events and event not in h.events and "*" not in h.events:
            continue
        body = json.dumps({"event": event, "data": payload}, default=str).encode()
        try:
            r = httpx.post(h.url, content=body, timeout=10, headers={"Content-Type": "application/json", "X-PropertyCheck-Event": event,
                                                                   "X-PropertyCheck-Signature": sign_webhook(h.secret, body)})
            h.last_status = f"{r.status_code}"
        except httpx.HTTPError as e:
            h.last_status = f"error: {type(e).__name__}"
            log.warning("Webhook %s failed: %s", h.id, e)
        n += 1
    db.commit()
    return n
