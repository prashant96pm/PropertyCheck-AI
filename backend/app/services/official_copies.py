"""Official copies of land records, ordered from Landeed and read with our document intelligence.

Flow: list what can be ordered for a property's state (free) → find the address in the product's
own list (free) → the user checks the fields and confirms the price → we save the order with a
fresh search_log_uuid, then make the one paid call → poll for free until it settles → download the
file inside its one-hour link window, store it as a Document and run OCR + extraction on it.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.connectors import landeed as ld
from app.connectors.states import STATES
from app.core.config import get_settings
from app.models import Document, OfficialCopy, Property, User

log = logging.getLogger("propertycheck")

OPEN = ("sending", "processing")


class CopyError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def _start_of_day() -> datetime:
    now = datetime.now(timezone.utc)
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def status() -> dict:
    s = get_settings()
    m = ld.mode()
    return {"provider": "landeed", "mode": m, "is_mock": m == "mock" or not ld.paid_allowed(), "paid_allowed": ld.paid_allowed(), "lookups_live": m == "live", "enabled": m != "off", "states": sorted(ld.live_states()) if m != "off" else [],
            "price_per_document_paise": ld.price_per_document_paise(), "max_amount_paise": s.landeed_max_amount_paise,
            "daily_budget_paise": s.landeed_daily_budget_paise, "key_set": bool(s.landeed_api_key)}


def options_for(prop: Property) -> dict:
    """What can be ordered for this property, with fields pre-filled from it. No network call."""
    st = status()
    products = []
    if st["enabled"] and prop.state_code in ld.live_states():
        for choice in ld.PRODUCTS.get(prop.state_code, ()):
            info = ld.product_info(choice.code)
            if not info or info["status"] != "ready":
                continue
            products.append({
                "code": choice.code, "kind": choice.kind, "name": info["name"], "expected_minutes": info.get("expected_minutes"),
                "address": info.get("address"), "one_of": info.get("one_of"), "price_paise": st["price_per_document_paise"],
                "fields": [{k: f.get(k) for k in ("name", "label", "required", "type", "choices", "from_list", "filled_by_list")} for f in info["fields"]],
                "defaults": ld.default_fields(prop.state_code, choice.code, prop.survey_no),
            })
    state = STATES.get(prop.state_code)
    q = ", ".join(x for x in (prop.village, prop.taluk, prop.district) if x)
    return {**st, "state_code": prop.state_code, "state": state.name if state else prop.state, "address_query": q, "products": products,
            "kinds_offered": sorted({p["kind"] for p in products})}


def _product_for(prop: Property, code: str) -> tuple[ld.ProductChoice, dict]:
    if ld.mode() == "off":
        raise CopyError(503, "not_enabled", "Official copies are not turned on.")
    if prop.state_code not in ld.live_states():
        raise CopyError(422, "state_not_offered", "Official copies are not offered for this state.")
    choice = next((c for c in ld.PRODUCTS.get(prop.state_code, ()) if c.code == code), None)
    info = ld.product_info(code) if choice else None
    if not choice or not info or info["status"] != "ready":
        raise CopyError(422, "unknown_product", "This document is not offered for this property's state.")
    return choice, info


def _client(force_mock: bool = False) -> ld.LandeedClient:
    return ld.LandeedClient(force_mock=force_mock)


def _wrap(e: ld.LandeedError) -> CopyError:
    messages = {
        "rate_limited": "Too many requests to the records service. Try again in a minute.",
        "source_unavailable": "The government source is not answering right now. Try again later.",
        "insufficient_balance": "The records wallet is out of credit. An admin needs to top it up.",
        "access_suspended": "Access to the records service is suspended. An admin needs to check the account.",
        "invalid_key": "The records service key is not valid. An admin needs to check it.",
        "missing_key": "The records service key is not set.",
        "price_exceeds_max_amount": "The price is above the limit set for this site.",
    }
    status = 503 if e.retryable else (402 if e.code == "insufficient_balance" else 502 if e.status in (0, 401, 403) else 422)
    return CopyError(status, e.code, messages.get(e.code, e.detail or "The records service refused the request."))


def search_addresses(prop: Property, code: str, q: str) -> dict:
    _product_for(prop, code)
    c = _client()
    try:
        return {**c.addresses(code, q), "is_mock": c.is_mock}
    except ld.LandeedError as e:
        raise _wrap(e) from e
    finally:
        c.close()


def list_options(prop: Property, code: str, list_name: str, address_id: int | None, q: str | None) -> dict:
    _, info = _product_for(prop, code)
    if list_name not in (info.get("lists") or []):
        raise CopyError(422, "unknown_list", "This document has no such pick-list.")
    c = _client()
    try:
        return {**c.options(code, list_name, address_id, q), "is_mock": c.is_mock}
    except ld.LandeedError as e:
        raise _wrap(e) from e
    finally:
        c.close()


def _validate_fields(info: dict, fields: dict) -> dict:
    allowed = {f["name"]: f for f in info["fields"]}
    clean: dict[str, str | int] = {}
    for k, v in (fields or {}).items():
        if k not in allowed:
            raise CopyError(422, "invalid_field", f"'{k}' is not an input of this document.")
        if v is None or str(v).strip() == "":
            continue
        sv = str(v).strip()
        if len(sv) > 300:
            raise CopyError(422, "invalid_field", f"'{k}' is too long.")
        clean[k] = int(sv) if allowed[k].get("type") == "integer" and sv.lstrip("-").isdigit() else sv
    missing = [f["label"] or f["name"] for f in info["fields"] if f.get("required") and f["name"] not in clean]
    if missing:
        raise CopyError(422, "missing_field", "Fill in: " + "; ".join(missing))
    if info.get("one_of") and not any(n in clean for n in info["one_of"]):
        raise CopyError(422, "missing_field", "Fill in one of: " + ", ".join(info["one_of"]))
    return clean


def spent_today(db: Session) -> int:
    return int(db.scalar(select(func.coalesce(func.sum(OfficialCopy.charged_paise), 0)).where(
        OfficialCopy.created_at >= _start_of_day(), OfficialCopy.is_mock.is_(False))) or 0)


def held_today(db: Session) -> int:
    """Charged plus the price of live orders that have not settled yet."""
    open_live = db.scalar(select(func.coalesce(func.sum(OfficialCopy.price_paise), 0)).where(
        OfficialCopy.created_at >= _start_of_day(), OfficialCopy.is_mock.is_(False), OfficialCopy.status.in_(OPEN))) or 0
    return spent_today(db) + int(open_live)


def place_order(db: Session, user: User, prop: Property, code: str, address_id: int | None, address_display: str | None, fields: dict,
                confirm_price_paise: int) -> OfficialCopy:
    s = get_settings()
    choice, info = _product_for(prop, code)
    clean = _validate_fields(info, fields)
    if info.get("address") and not address_id:
        raise CopyError(422, "missing_address", "Choose the village from the list first.")
    price = ld.price_per_document_paise()
    if confirm_price_paise != price:
        raise CopyError(409, "price_changed", "The price has changed. Check it and confirm again.")
    if price > s.landeed_max_amount_paise:
        raise CopyError(422, "price_exceeds_max_amount", "The price is above the limit set for this site.")
    is_mock = not ld.paid_allowed()  # paid calls blocked: the stand-in answers, nothing is charged
    since = _start_of_day()
    mine = db.scalar(select(func.count()).select_from(OfficialCopy).where(OfficialCopy.user_id == user.id, OfficialCopy.created_at >= since)) or 0
    if mine >= s.landeed_user_daily_orders:
        raise CopyError(429, "daily_limit", "You have reached today's limit of official copies.")
    if not is_mock and held_today(db) + price > s.landeed_daily_budget_paise:
        raise CopyError(429, "budget_reached", "Today's spending limit for official copies has been reached.")

    order = OfficialCopy(user_id=user.id, property_id=prop.id, product=code, kind=choice.kind, address_id=address_id,
                         address_display=(address_display or "")[:300] or None, fields=clean, search_log_uuid=str(uuid.uuid4()),
                         status="sending", price_paise=price, is_mock=is_mock)
    db.add(order)
    db.commit()  # saved with its uuid before the paid call, so a retry is never charged twice
    send(db, order)
    return order


def send(db: Session, order: OfficialCopy) -> OfficialCopy:
    """Make (or safely repeat) the paid POST for an order that is still 'sending'. Sample orders go to the stand-in."""
    c = _client(force_mock=order.is_mock)
    try:
        order.attempts += 1
        try:
            data = c.create_request(order.product, order.address_id, order.fields, order.search_log_uuid, max_amount=order.price_paise,
                                    wait=get_settings().landeed_wait_seconds)
        except ld.LandeedError as e:
            if e.retryable and e.code != "search_not_started" and order.attempts < 4:
                order.failure = e.detail
                db.commit()  # stays 'sending'; the poller retries with the same uuid
                return order
            order.status, order.outcome, order.failure = "failed", e.code, _wrap(e).message
            order.settled_at = datetime.now(timezone.utc)
            db.commit()
            return order
        _apply(db, order, data, c)
        return order
    finally:
        c.close()


def refresh(db: Session, order: OfficialCopy) -> OfficialCopy:
    """Free: read the request again. Also fetches a fresh file link if the copy was not stored yet."""
    if order.status == "sending":
        return send(db, order)
    if order.status != "processing" and not (order.outcome == "found" and not order.document_id):
        return order
    c = _client(force_mock=order.is_mock)
    try:
        _apply(db, order, c.get_request(order.search_log_uuid), c)
    except ld.LandeedError as e:
        if not e.retryable:
            log.warning("official copy %s: %s", order.id, e.code)
    finally:
        c.close()
    return order


def _apply(db: Session, order: OfficialCopy, data: dict, c: ld.LandeedClient) -> None:
    order.status = data.get("status") or order.status
    order.outcome = data.get("outcome")
    failure = data.get("failure") or {}
    order.failure = failure.get("message") if isinstance(failure, dict) else None
    billing = data.get("billing") or {}
    if order.status != "processing":
        # A practice (mock) order never costs anything, whatever the stand-in reports.
        order.charged_paise = int(billing.get("charged") or 0) if order.outcome == "found" and not order.is_mock else 0
        order.settled_at = order.settled_at or datetime.now(timezone.utc)
    db.commit()
    if order.outcome == "found" and not order.document_id:
        files = (data.get("document") or {}).get("files") or []
        if files:
            _store_file(db, order, files[0], c)


def _store_file(db: Session, order: OfficialCopy, f: dict, c: ld.LandeedClient) -> None:
    from app.services.documents import process_document

    from app.services import copy_facts

    if order.is_mock:
        # Practice mode: a sample copy built from the property's own sample records, so reading it round-trips.
        content, mime = copy_facts.sample_copy_pdf(db, order), "application/pdf"
    else:
        try:
            content, mime = c.download(f["url"])
        except ld.LandeedError as e:
            log.warning("official copy %s: download failed (%s); a later read gives a fresh link", order.id, e.code)
            return
    s = get_settings()
    folder = s.storage_dir / "official-copies" / order.property_id
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{order.product}_{order.search_log_uuid[:8]}.pdf" if mime == "application/pdf" else f"{order.product}_{order.search_log_uuid[:8]}"
    path = folder / name
    path.write_bytes(content)
    label = ("SAMPLE " if order.is_mock else "") + (f.get("name") or name)
    doc = Document(user_id=order.user_id, property_id=order.property_id, filename=label[:300], mime_type=mime, size_bytes=len(content), storage_path=str(path))
    db.add(doc)
    db.flush()
    order.document_id = doc.id
    db.commit()
    try:
        doc = process_document(db, doc, content)
        copy_facts.read_copy(db, order, doc.extracted_text or "")
    except Exception:  # reading is best effort; the stored copy stays
        db.rollback()
        log.exception("official copy %s: reading the copy failed", order.id)


def poll_open(db: Session, limit: int = 100) -> dict:
    """For a scheduler: settle orders still sending or processing, and store any found copy not stored yet."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=2)
    q = select(OfficialCopy).where(OfficialCopy.created_at >= cutoff, (OfficialCopy.status.in_(OPEN)) |
                                   ((OfficialCopy.outcome == "found") & OfficialCopy.document_id.is_(None))).limit(limit)
    done = 0
    for order in db.scalars(q):
        refresh(db, order)
        done += 1
    return {"checked": done}


def serialize(o: OfficialCopy) -> dict:
    info = ld.product_info(o.product) or {}
    return {"id": o.id, "property_id": o.property_id, "provider": o.provider, "product": o.product, "name": info.get("name", o.product),
            "kind": o.kind, "address_id": o.address_id, "address_display": o.address_display, "fields": o.fields, "status": o.status,
            "outcome": o.outcome, "failure": o.failure, "price_paise": o.price_paise, "charged_paise": o.charged_paise,
            "document_id": o.document_id, "is_mock": o.is_mock, "created_at": o.created_at.isoformat(),
            "facts_status": o.facts_status, "facts": {k: v for k, v in (o.facts or {}).items() if not k.startswith("_")} or None,
            "read_by": (o.facts or {}).get("_method"),
            "settled_at": o.settled_at.isoformat() if o.settled_at else None}


def admin_summary(db: Session) -> dict:
    st = status()
    out: dict = {**st, "spent_today_paise": spent_today(db), "orders_today": db.scalar(select(func.count()).select_from(OfficialCopy).where(OfficialCopy.created_at >= _start_of_day())) or 0,
                 "wallet": None, "wallet_error": None}
    if st["enabled"]:
        c = _client()
        try:
            out["wallet"] = c.wallet()
        except ld.LandeedError as e:
            out["wallet_error"] = _wrap(e).message
        finally:
            c.close()
    recent = db.scalars(select(OfficialCopy).order_by(OfficialCopy.created_at.desc()).limit(20))
    out["recent"] = [serialize(o) for o in recent]
    return out


# ---------------------------------------------------------------------------
# Place finder for the records search (free calls only: GET /addresses and GET /options)
# ---------------------------------------------------------------------------
def _ror_product(state_code: str) -> tuple[ld.ProductChoice, dict]:
    if ld.mode() == "off":
        raise CopyError(503, "not_enabled", "The official village list is not turned on.")
    for choice in ld.PRODUCTS.get(state_code, ()):
        info = ld.product_info(choice.code)
        if choice.kind == "ROR" and info and info["status"] == "ready":
            return choice, info
    raise CopyError(404, "no_place_list", "There is no official village list for this state yet.")


def _place(addr: dict, levels: list[str]) -> dict:
    display = (addr.get("display") or "").strip()
    sample = display.endswith("(sample)")
    parts = [p.strip() for p in display.removesuffix("(sample)").split(",") if p.strip()]
    village = parts[0] if parts else ""
    # display runs from the smallest level to the largest, e.g. "Village, Hobli, Taluk, District"
    district = parts[-1] if len(parts) >= 3 or (len(parts) == 2 and levels[-1:] == ["district"]) else None
    taluk = parts[-2] if len(parts) >= 3 else (parts[1] if len(parts) == 2 and district is None else None)
    return {"address_id": addr.get("address_id"), "display": display, "village": village, "taluk": taluk, "district": district,
            "level": addr.get("level"), "is_sample": sample}


def find_places(state_code: str, q: str) -> dict:
    """Look a village up in the state's official list. Free: no document is requested."""
    q = (q or "").strip()
    if len(q) < 2:
        raise CopyError(422, "query_too_short", "Type at least 2 letters of the village name.")
    choice, info = _ror_product(state_code)
    levels = (info.get("address") or {}).get("levels") or []
    c = _client()
    try:
        r = c.addresses(choice.code, q)
    except ld.LandeedError as e:
        raise _wrap(e) from e
    finally:
        c.close()
    found = ([r["address"]] if r.get("address") else []) + list(r.get("candidates") or [])
    places = [_place(a, levels) for a in found if isinstance(a, dict) and a.get("address_id")]
    return {"match": r.get("match"), "places": places[:20], "message": r.get("message"), "product": choice.code,
            "survey_list": bool(info.get("lists")), "is_mock": c.is_mock}


def survey_numbers(state_code: str, address_id: int, q: str | None) -> dict:
    """Survey numbers recorded for a village, where the state's list has them (for example Maharashtra). Free."""
    choice, info = _ror_product(state_code)
    lists = info.get("lists") or []
    if not lists:
        return {"options": [], "available": False, "is_mock": ld.mode() == "mock"}
    c = _client()
    try:
        r = c.options(choice.code, lists[0], address_id, q)
    except ld.LandeedError as e:
        raise _wrap(e) from e
    finally:
        c.close()
    return {"options": (r.get("options") or [])[:200], "available": True, "is_mock": c.is_mock}
