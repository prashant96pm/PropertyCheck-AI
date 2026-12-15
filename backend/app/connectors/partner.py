"""Authorised partner API connector.

Calls an HTTP API operated by an authorised data provider (for example a state
department's partner API, an API Setu issuer integration, or a licensed land-record
aggregator under contract). It is disabled unless PARTNER_API_BASE_URL and
PARTNER_API_KEY are set, and it never scrapes public portals or solves CAPTCHAs.

Expected contract (documented in docs/api-spec.md, "Partner connector contract"):
POST {base}/v1/parcels/lookup  {state_code, district, taluk, village, survey_no, khata_no}
-> JSON matching ParcelBundle fields (records, transfers, encumbrances, litigation).
"""
from __future__ import annotations

from datetime import date

import httpx

from app.connectors.base import (
    EncumbrancePayload,
    LandRecordConnector,
    LitigationPayload,
    NotConfiguredError,
    ParcelBundle,
    ParcelQuery,
    RecordPayload,
    TransferPayload,
    ConnectorError,
)
from app.core.config import get_settings


def _d(v):
    return date.fromisoformat(v) if v else None


class PartnerApiConnector(LandRecordConnector):
    id = "partner_api"
    display_name = "Authorised partner API"
    is_mock = False

    def __init__(self):
        s = get_settings()
        self.base_url = s.partner_api_base_url
        self.api_key = s.partner_api_key
        self.states = {c.strip().upper() for c in s.partner_api_states.split(",") if c.strip()}

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.api_key)

    def supports(self, state_code: str) -> bool:
        return self.configured and state_code in self.states

    def status(self) -> dict:
        return {**super().status(), "configured": self.configured, "states": sorted(self.states)}

    def fetch_parcel(self, query: ParcelQuery) -> ParcelBundle:
        if not self.configured:
            raise NotConfiguredError("Partner API credentials are not configured")
        try:
            r = httpx.post(f"{self.base_url.rstrip('/')}/v1/parcels/lookup", json=query.__dict__,
                           headers={"Authorization": f"Bearer {self.api_key}"}, timeout=30)
            r.raise_for_status()
            j = r.json()
        except httpx.HTTPError as e:
            raise ConnectorError(f"Partner API error: {e}") from e
        return ParcelBundle(
            query=query, source=self.id, is_mock=False, taluk=j.get("taluk"), khata_no=j.get("khata_no"), ulpin=j.get("ulpin"),
            address=j.get("address", ""), pincode=j.get("pincode"), land_use=j.get("land_use", "Unknown"), area_sqm=float(j.get("area_sqm") or 0),
            current_owner=j.get("current_owner", ""), polygon=[tuple(p) for p in j["polygon"]] if j.get("polygon") else None,
            records=[RecordPayload(x["record_type"], x["local_name"], x["source_office"], x["source_reference"], x.get("data", {}), _d(x.get("period_from")), _d(x.get("period_to")), x.get("status", "ready")) for x in j.get("records", [])],
            transfers=[TransferPayload(x["seq"], _d(x["transfer_date"]), x["transfer_type"], x["from_party"], x["to_party"], x.get("deed_no", ""), x.get("registration_office", ""), x.get("consideration_inr"), x.get("guideline_value_inr"), x.get("area_sqm") or 0, x.get("mutated", True)) for x in j.get("transfers", [])],
            encumbrances=[EncumbrancePayload(x["kind"], x["holder"], x.get("amount_inr"), _d(x["created_on"]), _d(x.get("released_on")), x.get("deed_no", ""), x.get("status", "active")) for x in j.get("encumbrances", [])],
            litigation=[LitigationPayload(x["court"], x["case_no"], x["case_type"], x["parties"], x["status"], _d(x["filed_on"]), _d(x.get("next_hearing"))) for x in j.get("litigation", [])],
        )
