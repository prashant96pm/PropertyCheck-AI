"""Surepass connector (licensed data aggregator, https://surepass.io).

Surepass exposes state land-record lookups (owner and parcel details from the state's revenue
record) and an eCourts search. It does not, as far as its public product pages show, return an
encumbrance certificate or registered-deed history, so bundles from this connector report
datasets_checked = {"ROR"} (plus "LITIGATION" when the eCourts call succeeds). The risk engine
treats the missing EC as "not checked", never as "no encumbrances".

Request and response field names below follow Surepass's usual conventions
(Authorization: Bearer <token>, JSON body, response {"success", "status_code", "data"}).
They are provisional until checked against the docs for the APIs on your plan:
SUREPASS_LAND_RECORD_PATH and SUREPASS_ECOURTS_PATH come from those docs, and
_land_request / _parse_land / _parse_cases are the only places that need adjusting.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

import httpx

from app.connectors.base import (
    ConnectorError,
    LandRecordConnector,
    LitigationPayload,
    NotConfiguredError,
    ParcelBundle,
    ParcelQuery,
    RecordPayload,
)
from app.connectors.states import STATES
from app.core.config import get_settings
from rapidfuzz import fuzz


def names_match(a: str, b: str) -> float:
    return fuzz.token_sort_ratio(a.lower(), b.lower()) / 100.0 if a and b else 0.0


def _first(d: dict, *keys: str) -> Any:
    for k in keys:
        v = d.get(k)
        if v not in (None, "", [], {}):
            return v
    return None


def _date(v: Any) -> date | None:
    if not v or not isinstance(v, str):
        return None
    v = v.strip()[:10]
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(v, fmt).date()
        except ValueError:
            continue
    return None


def _owner_names(data: dict) -> list[str]:
    owners = _first(data, "owner_details", "owners", "owner_names", "khatedar_details", "land_owners")
    names: list[str] = []
    if isinstance(owners, list):
        for o in owners:
            if isinstance(o, str):
                names.append(o)
            elif isinstance(o, dict):
                n = _first(o, "owner_name", "name", "khatedar_name")
                if n:
                    names.append(str(n))
    single = _first(data, "owner_name", "owner")
    if isinstance(single, str) and single not in names:
        names.append(single)
    return [n.strip() for n in names if n and n.strip()]


def _area_sqm(data: dict) -> float:
    for key, factor in (("area_sqm", 1.0), ("area_in_sqm", 1.0), ("area_hectare", 10000.0), ("area_in_hectare", 10000.0),
                        ("area_acre", 4046.856), ("area_in_acres", 4046.856)):
        v = data.get(key)
        try:
            if v not in (None, ""):
                return float(v) * factor
        except (TypeError, ValueError):
            continue
    return 0.0


class SurepassConnector(LandRecordConnector):
    id = "surepass"
    display_name = "Surepass (licensed aggregator)"
    is_mock = False

    def __init__(self):
        s = get_settings()
        self.token = s.surepass_api_token
        self.base_url = s.surepass_base_url.rstrip("/")
        self.land_path = s.surepass_land_record_path
        self.ecourts_path = s.surepass_ecourts_path
        self.timeout = s.surepass_timeout_seconds
        self.states = {c.strip().upper() for c in s.surepass_land_states.split(",") if c.strip()}

    @property
    def configured(self) -> bool:
        return bool(self.token and self.land_path)

    def supports(self, state_code: str) -> bool:
        return self.configured and state_code in self.states

    def status(self) -> dict:
        missing = [n for n, v in (("SUREPASS_API_TOKEN", self.token), ("SUREPASS_LAND_RECORD_PATH", self.land_path),
                                  ("SUREPASS_LAND_STATES", self.states)) if not v]
        return {**super().status(), "configured": self.configured and bool(self.states), "states": sorted(self.states),
                "ecourts": bool(self.ecourts_path), "missing_settings": missing,
                "datasets": ["ROR"] + (["LITIGATION"] if self.ecourts_path else [])}

    # ------------------------------------------------------------------
    def _post(self, path: str, body: dict) -> dict:
        try:
            r = httpx.post(f"{self.base_url}/{path.lstrip('/')}", json=body, timeout=self.timeout,
                           headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"})
        except httpx.HTTPError as e:
            raise ConnectorError(f"Surepass request failed: {e.__class__.__name__}") from e
        try:
            j = r.json()
        except ValueError:
            j = {}
        if r.status_code == 401 or r.status_code == 403:
            raise ConnectorError("Surepass rejected the API token")
        if r.status_code == 404 or (r.status_code == 422 and j):
            raise ConnectorError(j.get("message") or "Surepass found no record for these details")
        if r.status_code >= 400 or j.get("success") is False:
            raise ConnectorError(f"Surepass error {r.status_code}: {j.get('message') or 'unknown'}")
        return j

    @staticmethod
    def _land_request(q: ParcelQuery) -> dict:
        state = STATES[q.state_code]
        body = {"state": state.name, "district": q.district, "taluk": q.taluk or "", "village": q.village, "survey_number": q.survey_no}
        if q.khata_no:
            body["khata_number"] = q.khata_no
        return body

    @staticmethod
    def _parse_land(q: ParcelQuery, j: dict) -> tuple[dict, list[str]]:
        data = j.get("data") or {}
        if not isinstance(data, dict):
            data = {"items": data}
        return data, _owner_names(data)

    @staticmethod
    def _parse_cases(j: dict) -> list[dict]:
        data = j.get("data") or {}
        cases = data if isinstance(data, list) else _first(data, "cases", "case_details", "results") or []
        return [c for c in cases if isinstance(c, dict)]

    def _litigation(self, q: ParcelQuery, owners: list[str]) -> tuple[list[LitigationPayload], bool]:
        """Search eCourts by owner name. Name searches over-match, so keep a case only when a party name
        closely matches an owner and, where the court's district is given, it matches the parcel's."""
        if not self.ecourts_path or not owners:
            return [], False
        out: list[LitigationPayload] = []
        state = STATES[q.state_code]
        for owner in owners[:3]:
            j = self._post(self.ecourts_path, {"name": owner, "state": state.name, "district": q.district})
            for c in self._parse_cases(j):
                parties = " v. ".join(str(p) for p in (_first(c, "petitioner", "petitioners") or "", _first(c, "respondent", "respondents") or "") if p) \
                    or str(_first(c, "parties", "party_name") or "")
                if not any(names_match(owner, part.strip()) >= 0.9 for part in parties.replace(" v. ", "|").replace(",", "|").split("|") if part.strip()):
                    continue
                court_district = str(_first(c, "district", "court_district") or "")
                if court_district and court_district.lower() != q.district.lower():
                    continue
                status = str(_first(c, "case_status", "status") or "").lower()
                out.append(LitigationPayload(
                    court=str(_first(c, "court_name", "court", "establishment") or "Court (eCourts)"),
                    case_no=str(_first(c, "case_number", "cnr_number", "cnr", "case_no") or "unknown"),
                    case_type=str(_first(c, "case_type", "type") or "Case"),
                    parties=parties,
                    status="disposed" if "dispos" in status else "pending",
                    filed_on=_date(_first(c, "filing_date", "registration_date", "filed_on")) or date.today(),
                    next_hearing=_date(_first(c, "next_hearing_date", "next_date")),
                ))
        seen, unique = set(), []
        for c in out:
            if c.case_no not in seen:
                seen.add(c.case_no)
                unique.append(c)
        return unique, True

    def fetch_parcel(self, query: ParcelQuery) -> ParcelBundle:
        if not self.configured:
            raise NotConfiguredError("Surepass is not configured")
        state = STATES[query.state_code]
        j = self._post(self.land_path, self._land_request(query))
        data, owners = self._parse_land(query, j)
        if not owners and not data:
            raise ConnectorError("Surepass returned no land record for these details")
        reference = str(_first(data, "client_id", "request_id", "reference_id") or _first(j, "client_id", "request_id") or "")
        records = [RecordPayload(
            record_type=state.ror_type, local_name=state.ror_name, source_office=f"{state.revenue_portal} via Surepass",
            source_reference=reference or f"{query.survey_no}/{query.village}",
            data={"owner": ", ".join(owners) if owners else None, "owners": owners, "survey_no": query.survey_no,
                  "khata_no": _first(data, "khata_number", "khata_no", "khewat_number", "account_number"),
                  "land_use": _first(data, "land_type", "land_use", "land_classification"), "raw": data},
        )]
        litigation, lit_checked = [], False
        try:
            litigation, lit_checked = self._litigation(query, owners)
        except ConnectorError:
            lit_checked = False  # land record is still useful; risk engine reports litigation as not checked
        datasets = {"ROR"} | ({"LITIGATION"} if lit_checked else set())
        return ParcelBundle(
            query=query, source=self.id, is_mock=False, taluk=query.taluk or _first(data, "taluk", "tehsil", "mandal"),
            khata_no=query.khata_no or _first(data, "khata_number", "khata_no", "khewat_number"),
            ulpin=_first(data, "ulpin", "bhu_aadhar"), address=f"Sy. No. {query.survey_no}, {query.village}, {query.district}, {state.name}",
            pincode=None, land_use=str(_first(data, "land_type", "land_use", "land_classification") or "Unknown"),
            area_sqm=_area_sqm(data), current_owner=", ".join(owners), polygon=None,
            records=records, litigation=litigation, datasets_checked=datasets,
        )
