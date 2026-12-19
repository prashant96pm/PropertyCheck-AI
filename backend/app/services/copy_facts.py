"""Turn an official copy (a PDF of a land record) into facts the risk engine uses.

1. extract(): read the copy's text into a small, kind-specific structure. Gemini does this when it
   is on; otherwise a rules reader handles copies written as "Label: value" lines (practice-mode
   copies, and some state portals). A copy nothing could read is marked needs_review and left out.
2. apply_to_property(): the newest readable copy of each kind replaces what the connector gave for
   that kind: the revenue record and owner (ROR), the deed and charge history (EC), court cases
   (COURT_CASES) and mutation status (MUTATION). It also marks EC and court cases as checked. It runs
   again after every record refresh, so copies are never lost when the connector data is reloaded.

Every row made from a copy carries the copy's is_mock flag and points back to it.
"""
from __future__ import annotations

import io
import json
import re
from datetime import date, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.ai import llm
from app.connectors.base import ALL_DATASETS
from app.connectors.mock import MOCK_NOTICE
from app.connectors.states import STATES, local_name
from app.models import Encumbrance, LandRecord, LitigationCase, OfficialCopy, OwnershipTransfer, Property

MORTGAGE_WORDS = ("mortgage", "hypothecation", "charge", "lien", "equitable", "deposit of title")
RELEASE_WORDS = ("release", "discharge", "reconveyance", "satisfaction", "redemption")

SCHEMAS = {
    "ROR": '{"owners": [string], "extent": string|null, "land_classification": string|null, "government_land": boolean|null, '
           '"liabilities": [string], "survey_no": string|null}',
    "EC": '{"period_from": "YYYY-MM-DD"|null, "period_to": "YYYY-MM-DD"|null, "nil_encumbrance": boolean, "entries": [{"date": "YYYY-MM-DD", '
          '"nature": string, "executant": string, "claimant": string, "document_no": string, "consideration_inr": number|null}]}',
    "COURT_CASES": '{"none_found": boolean, "cases": [{"case_no": string, "court": string, "case_type": string, "parties": string, '
                   '"status": "pending"|"disposed", "filed_on": "YYYY-MM-DD"|null, "next_hearing": "YYYY-MM-DD"|null}]}',
    "MUTATION": '{"entries": [{"mutation_no": string|null, "date": "YYYY-MM-DD"|null, "from_party": string, "to_party": string, '
                '"basis": string|null, "status": "certified"|"pending"}]}',
}


def _d(v) -> date | None:
    if not v or not isinstance(v, str):
        return None
    v = v.strip()[:10]
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(v, fmt).date()
        except ValueError:
            continue
    return None


def _int(v) -> int | None:
    try:
        return int(float(str(v).replace(",", ""))) if v not in (None, "", "-") else None
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------
def _lines(text: str, label: str) -> list[str]:
    return [m.group(1).strip() for m in re.finditer(rf"(?im)^\s*{label}\s*:\s*(.+?)\s*$", text)]


def _parts(line: str, n: int) -> list[str]:
    p = [x.strip() for x in line.split("|")]
    return (p + [""] * n)[:n]


def rules_extract(kind: str, text: str) -> dict:
    """Reads copies written as 'Label: value' lines. Returns {} when it finds nothing it trusts."""
    if kind == "ROR":
        owners = _lines(text, "Owner")
        if not owners:
            return {}
        gl = (_lines(text, "Government land") or [""])[0].lower()
        return {"owners": owners, "extent": (_lines(text, "Extent") or [None])[0], "land_classification": (_lines(text, "Land classification") or [None])[0],
                "government_land": gl.startswith("y") if gl else None, "liabilities": _lines(text, "Liability"), "survey_no": (_lines(text, "Survey no") or [None])[0]}
    if kind == "EC":
        entries = []
        for line in _lines(text, "Entry"):
            dt, nature, ex, cl, doc, amt = _parts(line, 6)
            if _d(dt):
                entries.append({"date": _d(dt).isoformat(), "nature": nature, "executant": ex, "claimant": cl, "document_no": doc, "consideration_inr": _int(amt)})
        nil = bool(re.search(r"(?i)\bnil encumbrance\b|\bno encumbrance", text))
        if not entries and not nil:
            return {}
        period = (_lines(text, "Period") or [""])[0]
        m = re.findall(r"\d{4}-\d{2}-\d{2}|\d{2}[-/.]\d{2}[-/.]\d{4}", period)
        return {"period_from": _d(m[0]).isoformat() if m and _d(m[0]) else None, "period_to": _d(m[-1]).isoformat() if len(m) > 1 and _d(m[-1]) else None,
                "nil_encumbrance": nil and not entries, "entries": entries}
    if kind == "COURT_CASES":
        cases = []
        for line in _lines(text, "Case"):
            no, court, ctype, parties, status, filed, nxt = _parts(line, 7)
            if no:
                cases.append({"case_no": no, "court": court, "case_type": ctype, "parties": parties, "status": "disposed" if "dispos" in status.lower() else "pending",
                              "filed_on": _d(filed).isoformat() if _d(filed) else None, "next_hearing": _d(nxt).isoformat() if _d(nxt) else None})
        none = bool(re.search(r"(?i)no (?:court )?cases? (?:found|pending|recorded)", text))
        if not cases and not none:
            return {}
        return {"none_found": none and not cases, "cases": cases}
    if kind == "MUTATION":
        entries = []
        for line in _lines(text, "Mutation"):
            no, dt, frm, to, basis, status = _parts(line, 6)
            if frm or to:
                entries.append({"mutation_no": no or None, "date": _d(dt).isoformat() if _d(dt) else None, "from_party": frm, "to_party": to,
                                "basis": basis or None, "status": "pending" if "pend" in status.lower() else "certified"})
        return {"entries": entries} if entries else {}
    return {}


def ai_extract(kind: str, text: str, state_name: str) -> dict:
    if not llm.enabled() or kind not in SCHEMAS:
        return {}
    raw = llm.generate(
        f"This is an official copy of a land record from {state_name}, India ({kind}). Extract it as JSON with exactly this shape: {SCHEMAS[kind]}. "
        "Copy names, numbers and dates as the document writes them; convert dates to YYYY-MM-DD. Use null or [] when something is not in the "
        "document. Never guess or invent entries.\n\nDOCUMENT TEXT:\n" + text[:30000],
        json_mode=True,
    )
    try:
        out = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        return {}
    return out if isinstance(out, dict) else {}


def extract(kind: str, text: str, state_name: str) -> tuple[dict, str]:
    """Returns (facts, method). method is gemini, rules or none."""
    if not text.strip():
        return {}, "none"
    facts = ai_extract(kind, text, state_name)
    if facts and any(facts.get(k) for k in ("owners", "entries", "cases", "nil_encumbrance", "none_found")):
        return facts, "gemini"
    facts = rules_extract(kind, text)
    return (facts, "rules") if facts else ({}, "none")


def read_copy(db: Session, order: OfficialCopy, text: str) -> None:
    """Extract facts from a stored copy and apply them to its property."""
    prop = db.get(Property, order.property_id)
    if not prop:
        return
    facts, method = extract(order.kind, text, STATES[prop.state_code].name if prop.state_code in STATES else prop.state)
    order.facts = {**facts, "_method": method} if facts else {"_method": method}
    order.facts_status = "applied" if facts else "needs_review"
    db.commit()
    if facts:
        apply_to_property(db, prop)
        db.commit()


# ---------------------------------------------------------------------------
# Applying facts
# ---------------------------------------------------------------------------
def _latest_by_kind(db: Session, prop: Property) -> dict[str, OfficialCopy]:
    rows = db.scalars(select(OfficialCopy).where(OfficialCopy.property_id == prop.id, OfficialCopy.outcome == "found",
                                                 OfficialCopy.facts_status == "applied").order_by(OfficialCopy.created_at))
    return {o.kind: o for o in rows}  # newest wins


def _record(prop: Property, o: OfficialCopy, record_type: str, local_name: str, data: dict, period_from=None, period_to=None) -> LandRecord:
    return LandRecord(property_id=prop.id, record_type=record_type, local_name=f"{local_name} (official copy)", status="ready", source="landeed",
                      source_office="Landeed: copy from the state's own system" if not o.is_mock else "Practice mode: sample copy",
                      source_reference=o.search_log_uuid, period_from=period_from, period_to=period_to,
                      data={**({"disclaimer": MOCK_NOTICE} if o.is_mock else {}), **data, "official_copy_id": o.id, "document_id": o.document_id, "extracted_by": (o.facts or {}).get("_method")},
                      is_mock=o.is_mock, requested_by=o.user_id)


def apply_to_property(db: Session, prop: Property) -> list[str]:
    """Let the newest readable copy of each kind replace the connector's data for that kind. Returns the kinds applied."""
    copies = _latest_by_kind(db, prop)
    if not copies:
        return []
    db.flush()  # write anything pending (e.g. a fresh connector bundle) before replacing parts of it
    state = STATES[prop.state_code]
    checked = set(prop.datasets_checked or [])
    applied = []

    if (o := copies.get("ROR")):
        f = o.facts or {}
        owners = [x for x in f.get("owners") or [] if x]
        db.execute(delete(LandRecord).where(LandRecord.property_id == prop.id, LandRecord.record_type == state.ror_type))
        db.add(_record(prop, o, state.ror_type, state.ror_name, {
            "owner": ", ".join(owners) or None, "owners": owners, "extent": f.get("extent"), "land_classification": f.get("land_classification"),
            "government_land": bool(f.get("government_land")), "liabilities": f.get("liabilities") or [], "survey_no": f.get("survey_no") or prop.survey_no}))
        if owners:
            prop.current_owner = ", ".join(owners)
        checked.add("ROR")
        applied.append("ROR")

    if (o := copies.get("EC")):
        f = o.facts or {}
        entries = sorted([e for e in f.get("entries") or [] if _d(e.get("date"))], key=lambda e: e["date"])
        db.execute(delete(OwnershipTransfer).where(OwnershipTransfer.property_id == prop.id))  # they point at the old EC record
        db.execute(delete(Encumbrance).where(Encumbrance.property_id == prop.id))
        db.execute(delete(LandRecord).where(LandRecord.property_id == prop.id, LandRecord.record_type == "EC"))
        db.add(_record(prop, o, "EC", local_name(state, "EC"), {
            "period": f"{f.get('period_from') or '-'} to {f.get('period_to') or '-'}", "entries": entries, "nil_encumbrance": not entries},
            _d(f.get("period_from")), _d(f.get("period_to"))))
        db.flush()
        ec_rec = db.scalar(select(LandRecord).where(LandRecord.property_id == prop.id, LandRecord.record_type == "EC"))
        releases = [e for e in entries if any(w in (e.get("nature") or "").lower() for w in RELEASE_WORDS)]
        seq = 0
        for e in entries:
            nature = (e.get("nature") or "").lower()
            if any(w in nature for w in RELEASE_WORDS):
                continue
            if any(w in nature for w in MORTGAGE_WORDS):
                holder = e.get("claimant") or "-"
                rel = next((r for r in releases if r["date"] >= e["date"] and (
                    (e.get("document_no") and (r.get("document_no") or "").startswith(e["document_no"])) or
                    (holder and holder.lower() in ((r.get("executant") or "") + " " + (r.get("claimant") or "")).lower()))), None)
                db.add(Encumbrance(property_id=prop.id, kind="mortgage", holder=holder, amount_inr=_int(e.get("consideration_inr")), created_on=_d(e["date"]),
                                   released_on=_d(rel["date"]) if rel else None, deed_no=e.get("document_no") or "-", status="released" if rel else "active", is_mock=o.is_mock))
                continue
            seq += 1
            db.add(OwnershipTransfer(property_id=prop.id, seq=seq, transfer_date=_d(e["date"]), transfer_type=e.get("nature") or "Transfer",
                                     from_party=e.get("executant") or "-", to_party=e.get("claimant") or "-", deed_no=e.get("document_no") or "-",
                                     registration_office="", consideration_inr=_int(e.get("consideration_inr")), guideline_value_inr=None,
                                     area_sqm=prop.area_sqm or 0, mutated=True, source_record_id=ec_rec.id if ec_rec else None, is_mock=o.is_mock))
        checked.add("EC")
        applied.append("EC")

    if (o := copies.get("COURT_CASES")):
        f = o.facts or {}
        db.execute(delete(LitigationCase).where(LitigationCase.property_id == prop.id))
        for c in f.get("cases") or []:
            filed = _d(c.get("filed_on"))
            if not c.get("case_no"):
                continue
            db.add(LitigationCase(property_id=prop.id, court=c.get("court") or "-", case_no=c["case_no"], case_type=c.get("case_type") or "Case",
                                  parties=c.get("parties") or "-", status="disposed" if c.get("status") == "disposed" else "pending",
                                  filed_on=filed or date.today(), next_hearing=_d(c.get("next_hearing")), is_mock=o.is_mock))
        checked.add("LITIGATION")
        applied.append("COURT_CASES")

    if (o := copies.get("MUTATION")):
        f = o.facts or {}
        entries = f.get("entries") or []
        db.execute(delete(LandRecord).where(LandRecord.property_id == prop.id, LandRecord.record_type == "MUTATION"))
        db.add(_record(prop, o, "MUTATION", "Mutation Extract", {"entries": [
            {"date": e.get("date"), "from": e.get("from_party"), "to": e.get("to_party"), "basis": e.get("basis"), "status": e.get("status")} for e in entries]}))
        db.flush()
        transfers = list(db.scalars(select(OwnershipTransfer).where(OwnershipTransfer.property_id == prop.id).order_by(OwnershipTransfer.seq)))
        for t in transfers:
            m = next((e for e in entries if e.get("basis") and e["basis"] == t.deed_no), None)
            if m:
                t.mutated = m.get("status") != "pending"
        if transfers and any(e.get("status") == "pending" for e in entries) and not any(e.get("basis") for e in entries):
            transfers[-1].mutated = False  # pending entry with no deed reference: treat the latest transfer as not mutated
        applied.append("MUTATION")

    prop.datasets_checked = sorted(checked & set(ALL_DATASETS))
    db.flush()
    return applied


# ---------------------------------------------------------------------------
# Practice-mode copies
# ---------------------------------------------------------------------------
def sample_copy_pdf(db: Session, order: OfficialCopy) -> bytes:
    """A practice-mode copy built from the property's own sample records, so reading it round-trips.
    Stamped as a sample on every page."""
    from app.connectors.landeed import product_info
    from app.services import records as rs

    prop = db.get(Property, order.property_id)
    state = STATES[prop.state_code]
    recs = {r.record_type: r for r in rs.get_records(db, prop)}
    lines: list[str] = [f"Survey no: {prop.survey_no}", f"Village: {prop.village}", f"District: {prop.district}"]
    if order.kind == "ROR":
        ror = (recs.get(state.ror_type).data if recs.get(state.ror_type) else {}) or {}
        for name in [x.strip() for x in (ror.get("owner") or prop.current_owner or "").split(",") if x.strip()]:
            lines.append(f"Owner: {name}")
        lines += [f"Extent: {ror.get('extent_sqm') or prop.area_sqm} sq.m", f"Land classification: {ror.get('land_classification') or prop.land_use}",
                  f"Government land: {'Yes' if ror.get('government_land') else 'No'}"] + [f"Liability: {x}" for x in ror.get("liabilities") or []]
    elif order.kind == "EC":
        ec = (recs.get("EC").data if recs.get("EC") else {}) or {}
        lines.append(f"Period: {ec.get('period') or '-'}")
        entries = ec.get("entries") or []
        lines += [f"Entry: {e.get('date')} | {e.get('nature')} | {e.get('executant')} | {e.get('claimant')} | {e.get('document_no')} | {e.get('consideration_inr') or ''}" for e in entries]
        if not entries:
            lines.append("Nil encumbrance")
    elif order.kind == "COURT_CASES":
        cases = rs.get_litigation(db, prop)
        lines += [f"Case: {c.case_no} | {c.court} | {c.case_type} | {c.parties} | {c.status} | {c.filed_on} | {c.next_hearing or ''}" for c in cases]
        if not cases:
            lines.append("No cases found")
    elif order.kind == "MUTATION":
        mut = (recs.get("MUTATION").data if recs.get("MUTATION") else {}) or {}
        lines += [f"Mutation: - | {e.get('date')} | {e.get('from')} | {e.get('to')} | {e.get('basis')} | {e.get('status')}" for e in mut.get("entries") or []]
    title = (product_info(order.product) or {}).get("name", order.product)
    return _pdf(title, lines)


def _pdf(title: str, lines: list[str]) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    w, h = A4

    def header():
        c.setFont("Helvetica-Bold", 13)
        c.drawString(40, h - 50, "SAMPLE DOCUMENT - NOT A GOVERNMENT RECORD")
        c.setFont("Helvetica", 9)
        c.drawString(40, h - 66, "Practice mode: built from this property's sample records. No live search was made and nothing was charged.")
        c.setFont("Helvetica-Bold", 11)
        c.drawString(40, h - 92, title[:90])
        c.setFont("Helvetica", 8)

    header()
    y = h - 115
    for line in lines:
        if y < 50:
            c.showPage()
            header()
            y = h - 115
        c.drawString(40, y, line[:175])
        y -= 14
    c.save()
    return buf.getvalue()
