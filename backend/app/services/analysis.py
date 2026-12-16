"""Title-chain analysis, legal risk scoring, fraud detection and ownership verification.

The engine is deterministic and explainable: every factor carries the record that
triggered it. Gemini (when enabled) only writes the narrative summary on top.
"""
from __future__ import annotations

from datetime import date, timedelta

from rapidfuzz import fuzz
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.states import STATES
from app.connectors.base import ALL_DATASETS
from app.models import Document, LandRecord, OwnershipTransfer, Property, RiskAssessment, Verification
from app.services import records as rs

TODAY = date.today


def names_match(a: str | None, b: str | None, threshold: int = 85) -> float:
    if not a or not b:
        return 0.0
    return fuzz.token_sort_ratio(a.lower(), b.lower()) / 100.0


def _ev(rec: LandRecord | None, note: str | None = None) -> dict:
    if not rec:
        return {"note": note} if note else {}
    return {"record_type": rec.record_type, "local_name": rec.local_name, "reference": rec.source_reference, "office": rec.source_office, "is_mock": rec.is_mock, **({"note": note} if note else {})}


# ---------------------------------------------------------------------------
def analyse_title_chain(transfers: list[OwnershipTransfer], ror_owner: str | None, years: int = 30) -> dict:
    links, breaks, gaps = [], [], []
    for i, t in enumerate(transfers):
        link = {"seq": t.seq, "date": t.transfer_date.isoformat(), "type": t.transfer_type, "from": t.from_party, "to": t.to_party, "deed_no": t.deed_no,
                "office": t.registration_office, "consideration_inr": t.consideration_inr, "guideline_value_inr": t.guideline_value_inr,
                "mutated": t.mutated, "continuous": True}
        if i > 0:
            prev = transfers[i - 1]
            score = names_match(prev.to_party, t.from_party)
            if score < 0.85:
                link["continuous"] = False
                breaks.append({"seq": t.seq, "expected_seller": prev.to_party, "actual_seller": t.from_party, "deed_no": t.deed_no, "similarity": round(score, 2)})
            gap_years = (t.transfer_date - prev.transfer_date).days / 365.25
            if gap_years > 12:
                gaps.append({"after_seq": prev.seq, "years": round(gap_years, 1)})
        links.append(link)
    window_start = TODAY() - timedelta(days=int(365.25 * years))
    covered_from = transfers[0].transfer_date if transfers else None
    covers_window = bool(covered_from and covered_from <= window_start + timedelta(days=365 * 2))
    last_buyer = transfers[-1].to_party if transfers else None
    owner_consistent = names_match(last_buyer, ror_owner) >= 0.85 if last_buyer and ror_owner else None
    complete = covers_window and not breaks
    score = 100 - 35 * len(breaks) - (20 if not covers_window else 0) - (15 if owner_consistent is False else 0) - 5 * len(gaps)
    return {
        "years_requested": years, "window_start": window_start.isoformat(), "covered_from": covered_from.isoformat() if covered_from else None,
        "covers_window": covers_window, "total_transfers": len(transfers), "links": links, "breaks": breaks, "long_gaps": gaps,
        "current_owner_per_chain": last_buyer, "current_owner_per_ror": ror_owner, "owner_consistent": owner_consistent,
        "complete": complete, "completeness_score": max(0, min(100, score)),
    }


# ---------------------------------------------------------------------------
SEVERITY_POINTS = {"critical": 40, "high": 22, "medium": 10, "low": 4}


def _factor(code, title, severity, detail, evidence=None, params=None):
    """A risk factor. `detail` is the English text; `params` carries the same facts so the UI can phrase
    the detail in the user's language (template key: detail.<code>)."""
    return {"code": code, "title": title, "severity": severity, "points": SEVERITY_POINTS[severity], "detail": detail,
            "params": params or {}, "evidence": evidence or []}


def grade_for(score: int) -> tuple[str, str]:
    if score < 20:
        return "LOW", "CLEAR"
    if score < 45:
        return "MEDIUM", "CONDITIONAL"
    if score < 70:
        return "HIGH", "NOT_RECOMMENDED"
    return "CRITICAL", "NOT_RECOMMENDED"


def compute_risk(db: Session, prop: Property) -> dict:
    recs = {r.record_type: r for r in rs.get_records(db, prop)}
    state = STATES[prop.state_code]
    ror = recs.get(state.ror_type)
    ec = recs.get("EC")
    khata = recs.get("KHATA")
    transfers = rs.get_transfers(db, prop)
    encs = rs.get_encumbrances(db, prop)
    lits = rs.get_litigation(db, prop)
    docs = list(db.scalars(select(Document).where(Document.property_id == prop.id)))
    ror_owner = (ror.data or {}).get("owner") if ror else prop.current_owner
    chain = analyse_title_chain(transfers, ror_owner)

    factors: list[dict] = []
    fraud: list[dict] = []
    checked = set(prop.datasets_checked) if prop.datasets_checked is not None else set(ALL_DATASETS)
    not_checked = sorted(set(ALL_DATASETS) - checked)

    # Data the source did not cover. Absence of evidence is never treated as a clean result.
    if "EC" not in checked:
        factors.append(_factor("EC_NOT_CHECKED", "Encumbrance certificate not checked", "high",
                               "The live source returned no encumbrance certificate or deed history, so mortgages, charges and the 30-year "
                               "title chain could not be verified. Obtain a certified EC from the Sub-Registrar.", [_ev(ror)]))
    if "LITIGATION" not in checked:
        factors.append(_factor("LITIGATION_NOT_CHECKED", "Court cases not checked", "medium",
                               "No court-case search was run for the owners of record. Search eCourts before relying on this report.", [_ev(ror)]))

    # Title chain
    for b in chain["breaks"]:
        factors.append(_factor("CHAIN_BREAK", "Break in title chain", "critical",
                               f"Deed {b['deed_no']} was executed by '{b['actual_seller']}', but the previous recorded owner is '{b['expected_seller']}'.", [_ev(ec)],
                               {"deed_no": b["deed_no"], "seller": b["actual_seller"], "owner": b["expected_seller"]}))
        fraud.append({"code": "SELLER_NOT_OWNER", "severity": "critical", "detail": f"Seller in deed {b['deed_no']} does not match the prior owner of record. Possible impersonation or forged link.",
                      "params": {"deed_no": b["deed_no"]}, "evidence": [_ev(ec)]})
    if "EC" in checked and not chain["covers_window"]:
        factors.append(_factor("SHORT_CHAIN", "Title chain shorter than 30 years", "medium", f"Records start {chain['covered_from'] or 'nowhere'}; 30-year search window begins {chain['window_start']}.", [_ev(ec)],
                               {"from": chain["covered_from"] or "-", "window": chain["window_start"]}))
    for g in chain["long_gaps"]:
        factors.append(_factor("LONG_GAP", "Long gap between transfers", "low", f"{g['years']} years with no recorded transfer after deed #{g['after_seq']}.", [_ev(ec)], {"years": g["years"], "seq": g["after_seq"]}))
    if chain["owner_consistent"] is False:
        factors.append(_factor("OWNER_MISMATCH", "Revenue record owner differs from last purchaser", "high",
                               f"{state.ror_name} shows '{ror_owner}' but the latest deed conveys to '{chain['current_owner_per_chain']}'. Mutation may be pending.", [_ev(ror), _ev(recs.get('SALE_DEED'))],
                               {"record": state.ror_name, "owner": ror_owner, "buyer": chain["current_owner_per_chain"]}))
    if transfers and not transfers[-1].mutated:
        factors.append(_factor("MUTATION_PENDING", "Mutation not certified", "medium", f"Mutation for deed {transfers[-1].deed_no} is pending.", [_ev(recs.get('MUTATION'))], {"deed_no": transfers[-1].deed_no}))
    if khata and ror_owner and names_match((khata.data or {}).get("owner"), ror_owner) < 0.85:
        factors.append(_factor("KHATA_MISMATCH", "Municipal record owner mismatch", "medium", f"{khata.local_name} owner '{khata.data.get('owner')}' differs from {state.ror_name} owner.", [_ev(khata), _ev(ror)],
                               {"record": khata.local_name, "owner": (khata.data or {}).get("owner"), "ror": state.ror_name}))

    # Encumbrances
    active = [e for e in encs if e.status == "active"]
    for e in active:
        factors.append(_factor("ACTIVE_MORTGAGE", "Active mortgage / charge", "high", f"{e.kind.title()} in favour of {e.holder} for INR {e.amount_inr:,} since {e.created_on.isoformat()} (deed {e.deed_no}) is not released.", [_ev(ec)],
                               {"kind": e.kind, "holder": e.holder, "amount": e.amount_inr, "date": e.created_on.isoformat(), "deed_no": e.deed_no}))
    for t in transfers[1:]:
        for e in encs:
            if e.created_on < t.transfer_date and (e.released_on is None or e.released_on > t.transfer_date):
                fraud.append({"code": "SOLD_WHILE_MORTGAGED", "severity": "high", "detail": f"Deed {t.deed_no} on {t.transfer_date} was registered while mortgage {e.deed_no} to {e.holder} was outstanding.",
                              "params": {"deed_no": t.deed_no, "date": t.transfer_date.isoformat(), "mortgage": e.deed_no, "holder": e.holder}, "evidence": [_ev(ec)]})

    # Litigation
    for c in lits:
        if c.status == "pending":
            factors.append(_factor("PENDING_LITIGATION", "Pending litigation", "critical", f"{c.case_type} {c.case_no} at {c.court}; parties: {c.parties}. Next hearing {c.next_hearing}.", [{"record_type": "COURT", "reference": c.case_no, "office": c.court, "is_mock": c.is_mock}],
                                   {"case_type": c.case_type, "case_no": c.case_no, "court": c.court, "parties": c.parties, "next": c.next_hearing.isoformat() if c.next_hearing else "-"}))
        else:
            factors.append(_factor("PAST_LITIGATION", "Disposed litigation on record", "low", f"{c.case_type} {c.case_no} (disposed).", [{"record_type": "COURT", "reference": c.case_no, "office": c.court, "is_mock": c.is_mock}],
                                   {"case_type": c.case_type, "case_no": c.case_no}))

    # Revenue / tax
    if ror and (ror.data or {}).get("government_land"):
        factors.append(_factor("GOVT_LAND", "Classified as government land", "critical", "Revenue record marks this parcel as government land.", [_ev(ror)]))
    if khata and (khata.data or {}).get("property_tax_due_inr"):
        factors.append(_factor("TAX_DUES", "Property tax arrears", "low", f"INR {khata.data['property_tax_due_inr']:,} property tax outstanding.", [_ev(khata)], {"amount": khata.data["property_tax_due_inr"]}))
    if prop.land_use and "Agricultural" in prop.land_use:
        factors.append(_factor("AGRI_LAND", "Agricultural land", "low", "Purchase may be restricted for non-agriculturists in some states; conversion needed for non-agricultural use.", [_ev(ror)]))

    # Fraud: valuation & transaction pattern
    for i, t in enumerate(transfers):
        if t.consideration_inr and t.guideline_value_inr and t.consideration_inr < 0.7 * t.guideline_value_inr:
            fraud.append({"code": "UNDERVALUED", "severity": "high", "detail": f"Deed {t.deed_no}: consideration INR {t.consideration_inr:,} is {t.consideration_inr / t.guideline_value_inr:.0%} of guideline value INR {t.guideline_value_inr:,}.", "evidence": [_ev(ec)],
                          "params": {"deed_no": t.deed_no, "consideration": t.consideration_inr, "pct": f"{t.consideration_inr / t.guideline_value_inr:.0%}", "guideline": t.guideline_value_inr}})
        if i > 0 and (t.transfer_date - transfers[i - 1].transfer_date).days < 365 and "Sale" in t.transfer_type:
            fraud.append({"code": "RAPID_RESALE", "severity": "medium", "detail": f"Resold within {(t.transfer_date - transfers[i - 1].transfer_date).days} days (deed {t.deed_no}).", "evidence": [_ev(ec)],
                          "params": {"days": (t.transfer_date - transfers[i - 1].transfer_date).days, "deed_no": t.deed_no}})
        if "GPA" in t.transfer_type or "Power of Attorney" in t.transfer_type:
            fraud.append({"code": "GPA_SALE", "severity": "medium", "detail": f"Deed {t.deed_no} executed through a GPA holder. Verify the power of attorney is registered and was valid.", "evidence": [_ev(ec)], "params": {"deed_no": t.deed_no}})
    deed_nos = [t.deed_no for t in transfers if t.deed_no]
    if len(deed_nos) != len(set(deed_nos)):
        fraud.append({"code": "DUPLICATE_DEED", "severity": "critical", "detail": "The same deed number appears more than once in the chain.", "evidence": [_ev(ec)]})

    # Uploaded document cross-checks
    for d in docs:
        for chk in d.cross_checks or []:
            if chk.get("status") == "mismatch":
                fraud.append({"code": "DOC_MISMATCH", "severity": "high", "detail": f"Uploaded {d.doc_type} '{d.filename}': {chk['field']} '{chk.get('document_value')}' does not match records ('{chk.get('record_value')}').", "evidence": [{"record_type": "UPLOAD", "reference": d.id}],
                              "params": {"doc_type": d.doc_type, "filename": d.filename, "field": chk["field"], "doc_value": chk.get("document_value"), "rec_value": chk.get("record_value")}})

    for f in fraud:
        factors.append(_factor(f"FRAUD_{f['code']}", "Fraud signal: " + f["code"].replace("_", " ").title(), f["severity"], f["detail"], f["evidence"], f.get("params")))

    score = min(100, sum(f["points"] for f in factors))
    grade, verdict = grade_for(score)
    if not_checked and verdict == "CLEAR":
        verdict = "CONDITIONAL"
    expected = {"EC", state.ror_type, "KHATA", "SALE_DEED", "MUTATION"}
    available = {k for k, r in recs.items() if r.status == "ready"}
    confidence = round((0.5 + 0.5 * len(expected & available) / len(expected)) * (1 - 0.15 * len(not_checked)), 2)
    return {
        "score": score, "grade": grade, "verdict": verdict, "confidence": confidence,
        "factors": sorted(factors, key=lambda f: -f["points"]), "fraud_signals": fraud, "title_chain": chain,
        "based_on_mock_data": prop.is_mock, "records_missing": sorted(expected - available), "datasets_not_checked": not_checked,
    }


def template_summary(prop: Property, risk: dict) -> str:
    v = {"CLEAR": "No material defects were found", "CONDITIONAL": "The title appears transferable subject to the conditions below",
         "NOT_RECOMMENDED": "Material defects were found; do not proceed until they are cured"}[risk["verdict"]]
    top = "; ".join(list(dict.fromkeys(f["title"] for f in risk["factors"]))[:4]) or "none"
    chain = risk["title_chain"]
    if "EC" in risk.get("datasets_not_checked", []):
        chain_text = "not checked (no encumbrance certificate from a live source)"
    else:
        chain_text = (f"{chain['total_transfers']} transfers traced from {chain['covered_from']}, "
                      f"{'continuous' if not chain['breaks'] else str(len(chain['breaks'])) + ' break(s)'}")
    s = f"{v}. Risk score {risk['score']}/100 ({risk['grade']}). Title chain: {chain_text}. Key issues: {top}."
    if prop.is_mock:
        s += " This assessment is based on SAMPLE (mock) data and is not a legal opinion."
    return s


def run_assessment(db: Session, prop: Property, user_id: str | None, use_ai: bool = True) -> RiskAssessment:
    from app.ai import llm

    risk = compute_risk(db, prop)
    summary, method = None, "rules"
    if use_ai and llm.enabled():
        summary = llm.generate(
            "You are an Indian property title analyst. Write a concise (120-180 words) due-diligence summary for a buyer or lender, "
            "covering the verdict, title chain, encumbrances, litigation and fraud signals, and the conditions to clear each defect. "
            "Use only the facts below; do not invent records. "
            + ("State clearly that the data is SAMPLE/mock data. " if prop.is_mock else "")
            + f"\nProperty: {prop.address}\nRisk JSON: {risk}",
        )
        if summary:
            method = "rules+gemini"
    ra = RiskAssessment(property_id=prop.id, requested_by=user_id, score=risk["score"], grade=risk["grade"], verdict=risk["verdict"],
                        confidence=risk["confidence"], factors=risk["factors"], fraud_signals=risk["fraud_signals"],
                        title_chain_summary=risk["title_chain"], ai_summary=summary or template_summary(prop, risk), method=method,
                        based_on_mock_data=prop.is_mock)
    db.add(ra)
    db.commit()
    db.refresh(ra)
    return ra


def latest_assessment(db: Session, prop_id: str) -> RiskAssessment | None:
    return db.scalar(select(RiskAssessment).where(RiskAssessment.property_id == prop_id).order_by(RiskAssessment.created_at.desc()).limit(1))


def serialize_assessment(ra: RiskAssessment) -> dict:
    return {"id": ra.id, "property_id": ra.property_id, "score": ra.score, "grade": ra.grade, "verdict": ra.verdict, "confidence": ra.confidence,
            "factors": ra.factors, "fraud_signals": ra.fraud_signals, "title_chain": ra.title_chain_summary, "summary": ra.ai_summary,
            "method": ra.method, "based_on_mock_data": ra.based_on_mock_data, "created_at": ra.created_at.isoformat()}


# ---------------------------------------------------------------------------
def verify_ownership(db: Session, prop: Property, claimed_owner: str, user_id: str | None, org_id: str | None) -> Verification:
    recs = {r.record_type: r for r in rs.get_records(db, prop)}
    state = STATES[prop.state_code]
    checks = []
    sources = [(state.ror_name, (recs.get(state.ror_type).data or {}).get("owner") if recs.get(state.ror_type) else None),
               ("Municipal record", (recs.get("KHATA").data or {}).get("owner") if recs.get("KHATA") else None),
               ("Latest sale deed (purchaser)", (recs.get("SALE_DEED").data or {}).get("purchaser") if recs.get("SALE_DEED") else None)]
    for name, owner in sources:
        if owner:
            s = names_match(claimed_owner, owner)
            checks.append({"source": name, "owner_of_record": owner, "similarity": round(s, 2), "match": s >= 0.85})
    best = max((c["similarity"] for c in checks), default=0.0)
    matches = sum(1 for c in checks if c["match"])
    result = "MATCH" if checks and matches == len(checks) else "PARTIAL" if matches else "NO_MATCH"
    v = Verification(property_id=prop.id, user_id=user_id, org_id=org_id, claimed_owner=claimed_owner, result=result, match_score=best,
                     details={"checks": checks, "is_mock": prop.is_mock})
    db.add(v)
    db.commit()
    db.refresh(v)
    return v
