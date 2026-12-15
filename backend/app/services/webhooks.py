import ipaddress
import json
import logging
import socket
from urllib.parse import urlparse

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import sign_webhook
from app.models import Webhook

log = logging.getLogger("propertycheck.webhooks")


class UnsafeWebhookUrl(ValueError):
    pass


def validate_webhook_url(url: str) -> None:
    """Block SSRF: require https and a host that resolves only to public addresses."""
    from app.core.config import get_settings

    u = urlparse(url)
    if get_settings().allow_private_webhook_urls:
        return
    if u.scheme != "https" or not u.hostname:
        raise UnsafeWebhookUrl("Webhook URL must use https")
    try:
        infos = socket.getaddrinfo(u.hostname, u.port or 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror as e:
        raise UnsafeWebhookUrl(f"Cannot resolve {u.hostname}") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise UnsafeWebhookUrl("Webhook URL must resolve to a public address")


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
            validate_webhook_url(h.url)  # re-check at send time (DNS may have changed)
            r = httpx.post(h.url, content=body, timeout=10, follow_redirects=False, headers={"Content-Type": "application/json", "X-PropertyCheck-Event": event,
                                                                   "X-PropertyCheck-Signature": sign_webhook(h.secret, body)})
            h.last_status = f"{r.status_code}"
        except UnsafeWebhookUrl as e:
            h.last_status = f"blocked: {e}"
        except httpx.HTTPError as e:
            h.last_status = f"error: {type(e).__name__}"
            log.warning("Webhook %s failed: %s", h.id, e)
        n += 1
    db.commit()
    return n
