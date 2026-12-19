"""Landeed Property API (Alpha): official copies of land records, as files.

Docs: https://web.landeed.com/developers/docs. Base URL https://api.landeed.com/api/v1/developer.

Unlike the other connectors this one does not return a structured parcel bundle. Each request
fetches one document (RTC, 7/12, EC, court cases, mutation ...) live from the government source and
returns a PDF. A request costs money (price_per_document_paise, refunded unless the document is
found), so the app only places one after the user has seen the price and confirmed it.

Free calls: the product catalogue, address search, pick-list options, polling a request, wallet and
usage. Paid calls: POST /document-requests (and POST /resolve, which this app never uses).

Modes (LANDEED_MODE):
  live  real API, needs LANDEED_API_KEY
  mock  a local stand-in that answers with the example responses from Landeed's docs
        (data/landeed_doc_examples.json) and sample files stamped "NOT A GOVERNMENT RECORD".
        No network, no cost. Used for demos and every test.
  off   no official copies
The default is live when a key is set, mock when sample data is on, otherwise off.

Paid calls are blocked unless LANDEED_ALLOW_PAID_REQUESTS=true. While blocked, even in live mode,
every document request goes to the stand-in (documentation data, no charge) and is labelled as a
sample; only the free lookups reach Landeed.
"""
from __future__ import annotations

import copy
import io
import json
import re
import uuid
import zlib
from dataclasses import dataclass
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

import httpx

from app.core.config import get_settings

CATALOGUE_FILE = Path(__file__).parent / "data" / "landeed_products.json"
EXAMPLES_FILE = Path(__file__).parent / "data" / "landeed_doc_examples.json"
MOCK_HOST = "mock.landeed.invalid"

# Our state codes → Landeed's.
STATE_PREFIX = {
    "KA": "ka", "MH": "mh", "TN": "tn", "TG": "ts", "AP": "ap", "GJ": "gj", "RJ": "rj", "UP": "up", "MP": "mp", "HR": "hr",
    "WB": "wb", "KL": "kl", "OD": "od", "BR": "bh", "JH": "jh", "CG": "cg", "UK": "uk", "GA": "ga", "AS": "as", "DL": "dl",
}

# What each kind of copy tells the risk engine about.
KINDS = ("ROR", "EC", "COURT_CASES", "MUTATION")


@dataclass(frozen=True)
class ProductChoice:
    code: str
    kind: str
    survey_fields: tuple[str, ...] = ()  # fields we pre-fill with the property's survey number


# Products used for each of our states: the ready ones that match our datasets. Codes and fields come
# from the free catalogue (data/landeed_products.json). Survey fields are pre-filled from the property.
PRODUCTS: dict[str, tuple[ProductChoice, ...]] = {
    "KA": (ProductChoice("ka.rtc", "ROR", ("entered_survey_no",)), ProductChoice("ka.ec", "EC", ("property_number",)),
           ProductChoice("ka.revenue_court_cases", "COURT_CASES", ("survey_no",)), ProductChoice("ka.mutation_register", "MUTATION", ("entered_survey_no",))),
    "MH": (ProductChoice("mh.seven_by_12", "ROR", ("entered_survey_no",)), ProductChoice("mh.ferfar", "MUTATION")),
    "TN": (ProductChoice("tn.patta_by_survey", "ROR", ("survey_no",)), ProductChoice("tn.ec_by_survey", "EC", ("survey_no",))),
    "TG": (ProductChoice("ts.ec_by_survey", "EC", ("survey_number",)),),
    "AP": (ProductChoice("ap.adangal_by_survey", "ROR", ("survey_lp_no",)), ProductChoice("ap.ec_by_survey", "EC", ("survey_number",)),
           ProductChoice("ap.land_disputes", "COURT_CASES", ("survey_number",))),
    "GJ": (ProductChoice("gj.satbar", "ROR", ("survey_no",)), ProductChoice("gj.ferfar", "MUTATION", ("survey_no",))),
    "RJ": (ProductChoice("rj.old_jamabandi_by_khasra", "ROR", ("khasra_no",)),),
    "UP": (ProductChoice("up.khasra_khatauni", "ROR", ("khasra_no",)), ProductChoice("up.revenue_court_cases", "COURT_CASES", ("khasra_no",))),
    "MP": (ProductChoice("mp.khasra", "ROR", ("parcel_no",)),),
    "HR": (ProductChoice("hr.jamabandi_by_khewat", "ROR"),),
    "WB": (ProductChoice("wb.ror_by_plot", "ROR", ("plot_no",)),),
    "KL": (ProductChoice("kl.tax_dues_ownership", "ROR", ("survey_no",)), ProductChoice("kl.transaction_report", "MUTATION", ("survey_no",))),
    "OD": (ProductChoice("od.unique_plot_id", "ROR", ("plot_no",)),),
    "BR": (ProductChoice("bh.jamabandi_by_plot", "ROR", ("plot_no",)),),
    "JH": (ProductChoice("jh.ror", "ROR"), ProductChoice("jh.revenue_court_cases", "COURT_CASES", ("plot_no",))),
    "CG": (ProductChoice("cg.khasra_detail", "ROR", ("khasra_number",)), ProductChoice("cg.mutation_status", "MUTATION", ("khasra_number",))),
    "UK": (ProductChoice("uk.ror_by_khasra", "ROR", ("khasra_no",)),),
    "GA": (ProductChoice("ga.property_register", "ROR", ("survey_no",)),),
    "AS": (ProductChoice("as.jamabandi_by_dag", "ROR", ("dag_no",)),),
    "DL": (ProductChoice("dl.disputed_properties", "COURT_CASES"),),
}


@lru_cache
def catalogue() -> dict:
    return json.loads(CATALOGUE_FILE.read_text(encoding="utf-8"))


@lru_cache
def doc_examples() -> dict:
    return json.loads(EXAMPLES_FILE.read_text(encoding="utf-8"))


def paid_allowed() -> bool:
    """True only when live mode is on and paid document requests were explicitly allowed."""
    return mode() == "live" and bool(get_settings().landeed_allow_paid_requests)


def product_info(code: str) -> dict | None:
    return next((p for p in catalogue()["products"] if p["code"] == code), None)


def price_per_document_paise() -> int:
    return int(catalogue()["price_per_document_paise"])


def split_survey(survey_no: str) -> tuple[str, str, str]:
    """42/1 → ("42", "*", "1"); 30/A/4 → ("30", "A", "4"); 12 → ("12", "*", "*"). Karnataka's survey/surnoc/hissa."""
    parts = [p.strip() for p in re.split(r"[/*\-]", survey_no or "") if p.strip()]
    survey = parts[0] if parts else ""
    if len(parts) >= 3:
        return survey, parts[1], parts[2]
    if len(parts) == 2:
        return survey, "*", parts[1]
    return survey, "*", "*"


def default_fields(state_code: str, code: str, survey_no: str) -> dict[str, str]:
    """Fields we can fill in from the property. The user checks and completes the rest."""
    choice = next((c for c in PRODUCTS.get(state_code, ()) if c.code == code), None)
    if not choice:
        return {}
    out: dict[str, str] = {}
    survey, surnoc, hissa = split_survey(survey_no)
    for f in choice.survey_fields:
        out[f] = survey if code in ("ka.rtc", "ka.revenue_court_cases", "ka.mutation_register", "mh.seven_by_12") else survey_no
    if code == "ka.rtc":
        out.update(selected_surnoc=surnoc, selected_hissa=hissa)
    elif code == "ka.revenue_court_cases":
        out.update(surnoc=surnoc, hissa=hissa)
    elif code == "ka.ec":
        out["property_number"] = f"{survey}*{hissa}" if surnoc == "*" else f"{survey}/{surnoc}"  # Kaveri: 12*3, 12/3 or 12**
    elif code == "tn.patta_by_survey":
        out["land_type"] = "1"
    elif code == "tn.ec_by_survey":
        out.update(start_date="2004-01-01", end_date=date.today().isoformat())
    return out


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------
class LandeedError(Exception):
    """An error answer from the API, in its problem shape (status, code, title, detail)."""

    def __init__(self, status: int, code: str, detail: str, retry_after: int | None = None):
        super().__init__(detail or code)
        self.status, self.code, self.detail, self.retry_after = status, code, detail, retry_after

    @property
    def retryable(self) -> bool:
        return self.status in (429, 503) or self.code in ("rate_limited", "source_unavailable", "search_not_started", "network")


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------
def mode() -> str:
    s = get_settings()
    m = (s.landeed_mode or "").strip().lower()
    if m in ("live", "mock", "off"):
        return "off" if m == "live" and not s.landeed_api_key else m
    if s.landeed_api_key:
        return "live"
    return "mock" if s.sample_data else "off"


def live_states() -> set[str]:
    """States whose copies may be ordered. LANDEED_STATES narrows it; empty means every mapped state."""
    raw = {c.strip().upper() for c in get_settings().landeed_states.split(",") if c.strip()}
    return (raw & set(PRODUCTS)) if raw else set(PRODUCTS)


class LandeedClient:
    def __init__(self, transport: httpx.BaseTransport | None = None, force_mock: bool = False):
        s = get_settings()
        self.mode = "mock" if force_mock else mode()
        self.is_mock = self.mode == "mock"
        if self.is_mock:
            transport = transport or MockTransport()
            base = f"https://{MOCK_HOST}/api/v1/developer"
            key = "lk_mock"
        else:
            base = s.landeed_base_url.rstrip("/")
            key = s.landeed_api_key or ""
        self.http = httpx.Client(base_url=base, transport=transport, timeout=s.landeed_timeout_seconds,
                                 headers={"Authorization": f"Bearer {key}", "Accept": "application/json", "User-Agent": "PropertyCheckAI/1"})

    def close(self) -> None:
        self.http.close()

    def _call(self, method: str, path: str, *, params: dict | None = None, body: dict | None = None, wait: int | None = None,
              timeout: float | None = None) -> dict:
        headers = {"Prefer": f"wait={min(max(wait, 0), 60)}"} if wait else {}
        try:
            r = self.http.request(method, path, params=params, json=body, headers=headers,
                                  timeout=timeout or (self.http.timeout.read or 30) + (wait or 0))
        except httpx.HTTPError as e:
            raise LandeedError(0, "network", f"Could not reach Landeed: {e.__class__.__name__}") from e
        if r.status_code >= 400:
            try:
                p = r.json()
            except ValueError:
                p = {}
            ra = r.headers.get("Retry-After")
            raise LandeedError(r.status_code, p.get("code") or f"http_{r.status_code}", p.get("detail") or p.get("title") or r.text[:200],
                               int(ra) if ra and ra.isdigit() else None)
        return r.json()

    # Free ------------------------------------------------------------------
    def addresses(self, product: str, q: str) -> dict:
        return self._call("GET", "/addresses", params={"product": product, "q": q[:200]})

    def options(self, product: str, list_name: str, address_id: int | None, q: str | None = None) -> dict:
        params: dict[str, Any] = {"product": product, "list": list_name}
        if address_id is not None:
            params["address_id"] = address_id
        if q:
            params["q"] = q[:200]
        return self._call("GET", "/options", params=params)

    def get_request(self, search_log_uuid: str) -> dict:
        return self._call("GET", f"/document-requests/{search_log_uuid}")

    def wallet(self) -> dict:
        return self._call("GET", "/wallet")

    def usage(self) -> dict:
        return self._call("GET", "/usage")

    def download(self, url: str) -> tuple[bytes, str]:
        try:
            req = self.http.build_request("GET", url)
            req.headers.pop("Authorization", None)  # signed link: needs no key, and the key must not leave for another host
            r = self.http.send(req, follow_redirects=True)
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise LandeedError(0, "download_failed", f"Could not download the file: {e.__class__.__name__}") from e
        return r.content, r.headers.get("content-type", "application/pdf").split(";")[0]

    # Paid ------------------------------------------------------------------
    def create_request(self, product: str, address_id: int | None, fields: dict, search_log_uuid: str, max_amount: int, wait: int = 30) -> dict:
        """POST /document-requests. Costs the document price when found. Same uuid + same body is a safe retry."""
        if not self.is_mock and not paid_allowed():
            raise LandeedError(0, "paid_calls_blocked", "Paid requests are turned off (LANDEED_ALLOW_PAID_REQUESTS).")
        body: dict[str, Any] = {"product": product, "fields": fields, "search_log_uuid": search_log_uuid, "max_amount": max_amount}
        if address_id is not None:
            body["address_id"] = address_id
        return self._call("POST", "/document-requests", body=body, wait=wait)


# ---------------------------------------------------------------------------
# Mock: answers like the API, never touches the network, every file says SAMPLE.
# ---------------------------------------------------------------------------
_MOCK_REQUESTS: dict[str, dict] = {}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def sample_pdf(title: str, lines: list[str]) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    w, h = A4
    c.setFont("Helvetica-Bold", 14)
    c.drawString(50, h - 60, "SAMPLE DOCUMENT - NOT A GOVERNMENT RECORD")
    c.setFont("Helvetica", 10)
    c.drawString(50, h - 78, "Demo file from PropertyCheck AI's offline stand-in, built from the Landeed docs' examples. No live search was made.")
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, h - 110, title)
    c.setFont("Helvetica", 11)
    y = h - 135
    for line in lines:
        c.drawString(50, y, line)
        y -= 18
    c.save()
    return buf.getvalue()


class MockTransport(httpx.BaseTransport):
    def handle_request(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.split("/developer", 1)[-1]
        q = dict(request.url.params)
        if request.url.path.startswith("/files/"):
            rid = request.url.path.rsplit("/", 1)[-1].removesuffix(".pdf")
            req = _MOCK_REQUESTS.get(rid)
            if not req:
                return httpx.Response(404)
            info = product_info(req["product"]) or {"name": req["product"]}
            lines = [f"Product: {req['product']}", f"Address id: {req['address_id']}"] + [f"{k}: {v}" for k, v in req["fields"].items()]
            lines += ["Owner: Sample Owner (synthetic)", f"Search id: {rid}"]
            return httpx.Response(200, content=sample_pdf(info["name"], lines), headers={"content-type": "application/pdf"})
        ex = doc_examples()
        if request.method == "GET" and path == "/addresses":
            text = q.get("q", "").strip()
            words = [w.strip() for w in text.split(",") if w.strip()] if "," in text else [w for w in text.split() if w]
            if not words:
                return _problem(422, "invalid_request", "q is required")
            pinfo = product_info(q.get("product", ""))
            if not pinfo:
                return _problem(422, "unknown_product", "No such product")
            body = copy.deepcopy(ex["addresses"])  # the docs' example answer, pointed at the place asked for
            display = ", ".join(w.title() for w in words[:3])
            body["address"].update(address_id=zlib.crc32(f"{q['product']}|{display.lower()}".encode()) % 9_000_000 + 1_000_000,
                                   display=f"{display} (sample)", list=(pinfo.get("address") or {}).get("list"),
                                   level=(pinfo.get("address") or {}).get("level", "village"))
            return httpx.Response(200, json=body)
        if request.method == "GET" and path == "/options":
            return httpx.Response(200, json=ex["options"])  # the docs' example: 12, 12/1, 12/2
        if request.method == "GET" and path == "/wallet":
            return httpx.Response(200, json=ex["wallet"])
        if request.method == "GET" and path == "/usage":
            return httpx.Response(200, json=ex["usage"])
        if request.method == "GET" and path == "/document-requests":
            return httpx.Response(200, json={"document_requests": list(_MOCK_REQUESTS.values()) + ex["document_requests"]["document_requests"]})
        if request.method == "POST" and path == "/document-requests":
            body = json.loads(request.content or b"{}")
            pinfo = product_info(body.get("product", ""))
            if not pinfo:
                return _problem(422, "unknown_product", "No such product")
            price = price_per_document_paise()
            if body.get("max_amount") is not None and body["max_amount"] < price:
                return _problem(400, "price_exceeds_max_amount", "The price is higher than max_amount")
            rid = body.get("search_log_uuid") or str(uuid.uuid4())
            known = _MOCK_REQUESTS.get(rid)
            if known:
                same = known["product"] == body["product"] and known["fields"] == body.get("fields") and known["address_id"] == body.get("address_id")
                return httpx.Response(200, json=known) if same else _problem(409, "search_log_uuid_reused", "Used for a different request")
            values = " ".join(str(v) for v in (body.get("fields") or {}).values())
            found = "999" not in values  # a number with 999 in it plays "no record found"
            req = copy.deepcopy(ex["document_request_completed"])  # the docs' example answer for this request
            req.update(search_log_uuid=rid, product=body["product"], address_id=body.get("address_id"), fields=body.get("fields") or {},
                       resolution_id=None, created_at=_now(), settled_at=_now())
            if found:
                req["document"]["files"][0].update(url=f"https://{MOCK_HOST}/files/{rid}.pdf", name=f"{body['product']}.pdf")
            else:
                req.update(outcome="no_record", document=None)
                req["billing"]["charged"] = 0
            _MOCK_REQUESTS[rid] = req
            return httpx.Response(200, json=req)
        if request.method == "GET" and path.startswith("/document-requests/"):
            req = _MOCK_REQUESTS.get(path.rsplit("/", 1)[-1])
            return httpx.Response(200, json=req) if req else _problem(422, "not_found", "No such request")
        return _problem(404, "not_found", "Not in the mock")


def _problem(status: int, code: str, detail: str) -> httpx.Response:
    return httpx.Response(status, json={"status": status, "code": code, "title": code.replace("_", " "), "detail": detail, "problems": [], "context": {}})
