"""Document intelligence: text extraction, classification, field extraction and cross-checks against records."""
from __future__ import annotations

import io
import json
import re
import unicodedata

from sqlalchemy.orm import Session

from app.ai import llm
from app.connectors.states import STATES
from app.models import Document, Property
from app.services import records as rs
from app.services.analysis import names_match

DOC_KEYWORDS = {
    "SALE_DEED": ["sale deed", "deed of sale", "vendor", "purchaser", "vendee", "consideration", "विक्रय पत्र", "बैनामा", "विक्रेता", "क्रेता", "खरेदीखत"],
    "EC": ["encumbrance certificate", "form no. 15", "form 15", "form 16", "nil encumbrance", "भार प्रमाणपत्र", "ऋणभार", "ಋಣಭಾರ"],
    "RTC": ["record of rights", "pahani", "rtc", "tenancy and crops", "ಪಹಣಿ", "ಹಕ್ಕು ಪತ್ರ"],
    "SATBARA": ["7/12", "satbara", "saat bara", "village form vii", "सातबारा", "७/१२", "गाव नमुना"],
    "PATTA": ["patta", "chitta", "பட்டா", "சிட்டா"],
    "KHATAUNI": ["khatauni", "खतौनी"],
    "JAMABANDI": ["jamabandi", "fard", "जमाबंदी", "फर्द"],
    "KHATA": ["khata", "property card", "assessment", "e-khata"],
    "MUTATION": ["mutation", "dakhil kharij", "ferfar", "दाखिल खारिज", "नामांतरण", "फेरफार"],
    "GPA": ["general power of attorney", "power of attorney"],
    "TAX_RECEIPT": ["tax receipt", "property tax paid"],
}

PATTERNS = {
    "survey_no": r"(?:survey|sy\.?|s\.?\s?no\.?|gut|khasra)\s*(?:no\.?|number)?\s*[:.]?\s*([0-9][0-9A-Za-z/\-]*)",
    "registration_no": r"(?:document|doc\.?|registration|deed)\s*(?:no\.?|number)\s*[:.]?\s*([A-Z0-9][A-Z0-9/\-]+)",
    "date": r"\b(\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|\d{4}-\d{2}-\d{2})\b",
    "amount_inr": r"(?:rs\.?|inr|₹)\s*([0-9][0-9,]*(?:\.\d+)?)",
    "khata_no": r"khata\s*(?:no\.?|number)?\s*[:.]?\s*([0-9][0-9A-Za-z/\-]*)",
    "village": r"(?:village|grama|gaon|mouza)\s*[:\-]\s*([A-Za-z][A-Za-z ]{1,40}?)\s*(?:,|\n|$)|\b([A-Z][a-z]{2,30})[ \t]+village\b",
    "area": r"([0-9][0-9,.]*)\s*(sq\.?\s?(?:ft|feet|m|mt|meters|yards)|acres?|guntas?|hectares?|cents?)",
}
PARTY_PATTERNS = {
    "vendor": r"(?i:vendor|executant|seller)s?\s*[:\-]?\s*(?i:shri\.?\s|sri\.?\s|smt\.?\s|mr\.?\s|mrs\.?\s)?\s*([A-Z][A-Za-z.]+(?:[ \t]+[A-Z][A-Za-z.]+){0,3})",
    "purchaser": r"(?i:purchaser|vendee|claimant|buyer)s?\s*[:\-]?\s*(?i:shri\.?\s|sri\.?\s|smt\.?\s|mr\.?\s|mrs\.?\s)?\s*([A-Z][A-Za-z.]+(?:[ \t]+[A-Z][A-Za-z.]+){0,3})",
    "owner": r"(?i:owner|pattadar|khatedar|occupant)(?:'s)?\s*(?i:name)?\s*[:\-]\s*(?i:shri\.?\s|sri\.?\s|smt\.?\s)?\s*([A-Z][A-Za-z.]+(?:[ \t]+[A-Z][A-Za-z.]+){0,3})",
}


# Tesseract language packs to try, in order. Only installed ones are used (see Dockerfile).
OCR_LANGS = ["eng", "hin", "mar", "kan", "tel", "tam", "guj", "ben", "asm", "mal", "ori", "pan"]  # Konkani uses the Devanagari packs


def normalise_digits(text: str) -> str:
    """Map Devanagari, Kannada, Telugu, Gujarati, Bengali and other Indian-script digits to 0-9."""
    return "".join(str(unicodedata.digit(ch)) if not ch.isascii() and ch.isdigit() else ch for ch in text)

MAX_OCR_PAGES = 15


def _ocr_langs() -> str | None:
    try:
        import pytesseract

        installed = set(pytesseract.get_languages(config=""))
    except Exception:
        return None
    langs = [l for l in OCR_LANGS if l in installed]
    return "+".join(langs) if langs else None


def _prepare(img):
    """Grayscale, fix camera orientation, upscale small scans and stretch contrast. Big gains on phone photos."""
    from PIL import ImageOps

    img = ImageOps.exif_transpose(img).convert("L")
    if img.width < 1600:
        scale = 1600 / img.width
        img = img.resize((int(img.width * scale), int(img.height * scale)))
    return ImageOps.autocontrast(img, cutoff=1)


def _tesseract(images) -> tuple[str, str] | None:
    langs = _ocr_langs()
    if not langs:
        return None
    import pytesseract

    pages = [pytesseract.image_to_string(_prepare(im), lang=langs, config="--psm 3") for im in images]
    return "\n\f".join(pages), f"tesseract:{langs}"


def _pdf_images(data: bytes):
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(data)
    try:
        for i in range(min(len(pdf), MAX_OCR_PAGES)):
            yield pdf[i].render(scale=300 / 72).to_pil()
    finally:
        pdf.close()


def extract_text(data: bytes, mime: str, filename: str) -> tuple[str, str]:
    """Return (text, method). Order: embedded PDF text, Gemini OCR, Tesseract OCR (Indian languages)."""
    name = filename.lower()
    if mime == "application/pdf" or name.endswith(".pdf"):
        try:
            import pdfplumber

            with pdfplumber.open(io.BytesIO(data)) as pdf:
                text = "\n".join((p.extract_text() or "") for p in pdf.pages[:40])
            if len(text.strip()) > 40:
                return text, "pdf-text"
        except Exception:
            pass
        if llm.enabled():
            t = llm.generate_with_parts([llm.image_part(data, "application/pdf"), "Transcribe all text in this document verbatim (any Indian language). Translate nothing."])
            if t:
                return t, "gemini-ocr"
        try:
            r = _tesseract(_pdf_images(data))
            if r and r[0].strip():
                return r
        except Exception:
            pass
        return "", "unreadable"
    if mime.startswith("image/"):
        if llm.enabled():
            t = llm.generate_with_parts([llm.image_part(data, mime), "Transcribe all text in this property document verbatim (any Indian language). Translate nothing."])
            if t:
                return t, "gemini-ocr"
        try:
            from PIL import Image

            r = _tesseract([Image.open(io.BytesIO(data))])
            if r:
                return r
        except Exception:
            pass
        return "", "ocr-unavailable"
    try:
        return data.decode("utf-8"), "text"
    except UnicodeDecodeError:
        return data.decode("latin-1", errors="ignore"), "text"


def classify(text: str) -> str:
    t = text.lower()
    scores = {k: sum(t.count(w) for w in words) for k, words in DOC_KEYWORDS.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "UNKNOWN"


def extract_fields(text: str) -> dict:
    text = normalise_digits(text)
    out: dict = {}
    for k, p in PATTERNS.items():
        found = re.findall(p, text, re.I)
        if found:
            vals = [" ".join(x for x in f if x).strip() if isinstance(f, tuple) else f for f in found]
            if k == "village":
                vals = [v for v in vals if v.lower() not in {"the", "said", "this", "same", "that", "revenue"}]
                if not vals:
                    continue
            out[k] = vals[0] if k not in ("date", "amount_inr") else vals[:5]
    for k, p in PARTY_PATTERNS.items():
        mm = re.search(p, text)
        if mm:
            out[k] = mm.group(1).strip().rstrip(".")
    return out


def ai_extract(text: str) -> tuple[dict, str | None, str | None]:
    if not llm.enabled() or not text.strip():
        return {}, None, None
    raw = llm.generate(
        "Extract structured data from this Indian property document. Return JSON with keys: doc_type (SALE_DEED, EC, RTC, SATBARA, PATTA, "
        "KHATAUNI, JAMABANDI, KHATA, MUTATION, GPA, TAX_RECEIPT, UNKNOWN), survey_no, khata_no, registration_no, registration_date, vendor, purchaser, "
        "owner, consideration_inr (number), area, village, district, state, red_flags (list of strings: alterations, missing stamps, inconsistent dates...), "
        "summary (2-3 sentences). Use null when absent. Do not guess.\n\nDOCUMENT:\n" + text[:30000],
        json_mode=True,
    )
    if not raw:
        return {}, None, None
    try:
        j = json.loads(raw)
    except json.JSONDecodeError:
        return {}, None, None
    summary = j.pop("summary", None)
    dtype = j.pop("doc_type", None)
    return {k: v for k, v in j.items() if v not in (None, "", [])}, dtype, summary


def cross_check(db: Session, prop: Property, fields: dict) -> list[dict]:
    checks = []
    state = STATES[prop.state_code]
    recs = {r.record_type: r for r in rs.get_records(db, prop)}
    if fields.get("survey_no"):
        ok = fields["survey_no"].upper().strip() == prop.survey_no.upper()
        checks.append({"field": "survey_no", "document_value": fields["survey_no"], "record_value": prop.survey_no, "status": "match" if ok else "mismatch"})
    deed = recs.get("SALE_DEED")
    ror = recs.get(state.ror_type)
    transfers = rs.get_transfers(db, prop)
    if fields.get("purchaser") and deed:
        rec_buyers = [t.to_party for t in transfers]
        best = max((names_match(fields["purchaser"], b) for b in rec_buyers), default=0)
        checks.append({"field": "purchaser", "document_value": fields["purchaser"], "record_value": ", ".join(rec_buyers[-2:]), "status": "match" if best >= 0.85 else "mismatch"})
    if fields.get("owner") and ror:
        s = names_match(fields["owner"], ror.data.get("owner"))
        checks.append({"field": "owner", "document_value": fields["owner"], "record_value": ror.data.get("owner"), "status": "match" if s >= 0.85 else "mismatch"})
    if fields.get("registration_no"):
        known = {t.deed_no for t in transfers}
        checks.append({"field": "registration_no", "document_value": fields["registration_no"], "record_value": "registered deeds in EC",
                       "status": "match" if fields["registration_no"] in known else "not_found"})
    return checks


def process_document(db: Session, doc: Document, data: bytes) -> Document:
    text, method = extract_text(data, doc.mime_type, doc.filename)
    fields = extract_fields(text)
    ai_fields, ai_type, ai_summary = ai_extract(text)
    fields.update(ai_fields)
    fields["_extraction_method"] = method + ("+gemini" if ai_fields else "")
    doc.extracted_text = text[:200000]
    doc.doc_type = ai_type or classify(text)
    doc.extracted_fields = fields
    doc.ai_summary = ai_summary or (f"{doc.doc_type.replace('_', ' ').title()} detected. Extracted: " + ", ".join(f"{k}={v}" for k, v in fields.items() if not k.startswith("_") and not isinstance(v, list))[:400] if text else "No text could be extracted from this file.")
    doc.status = "processed" if text else "needs_review"
    if doc.property_id:
        prop = db.get(Property, doc.property_id)
        doc.cross_checks = cross_check(db, prop, fields) if prop else []
    db.commit()
    db.refresh(doc)
    return doc


def serialize_document(d: Document, include_text: bool = False) -> dict:
    out = {"id": d.id, "property_id": d.property_id, "filename": d.filename, "mime_type": d.mime_type, "size_bytes": d.size_bytes, "doc_type": d.doc_type,
           "status": d.status, "extracted_fields": d.extracted_fields, "cross_checks": d.cross_checks, "ai_summary": d.ai_summary, "created_at": d.created_at.isoformat()}
    if include_text:
        out["extracted_text"] = d.extracted_text
    return out
