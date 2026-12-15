"""Connector interface for land-record sources.

A connector turns a parcel query into a normalised bundle with provenance. Every
item carries `is_mock` so the UI, reports and API can never present synthetic
data as a government record.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date


# Kinds of data a connector can cover: revenue record, encumbrance certificate (transfers and
# charges), court cases.
ALL_DATASETS = ("ROR", "EC", "LITIGATION")


@dataclass
class ParcelQuery:
    state_code: str
    district: str
    village: str
    survey_no: str
    taluk: str | None = None
    khata_no: str | None = None


@dataclass
class RecordPayload:
    record_type: str
    local_name: str
    source_office: str
    source_reference: str
    data: dict
    period_from: date | None = None
    period_to: date | None = None
    status: str = "ready"


@dataclass
class TransferPayload:
    seq: int
    transfer_date: date
    transfer_type: str
    from_party: str
    to_party: str
    deed_no: str
    registration_office: str
    consideration_inr: int | None
    guideline_value_inr: int | None
    area_sqm: float
    mutated: bool = True


@dataclass
class EncumbrancePayload:
    kind: str
    holder: str
    amount_inr: int | None
    created_on: date
    released_on: date | None
    deed_no: str
    status: str


@dataclass
class LitigationPayload:
    court: str
    case_no: str
    case_type: str
    parties: str
    status: str
    filed_on: date
    next_hearing: date | None


@dataclass
class ParcelBundle:
    query: ParcelQuery
    source: str
    is_mock: bool
    taluk: str | None
    khata_no: str | None
    ulpin: str | None
    address: str
    pincode: str | None
    land_use: str
    area_sqm: float
    current_owner: str
    polygon: list[tuple[float, float]] | None  # (lng, lat) ring, closed
    records: list[RecordPayload] = field(default_factory=list)
    transfers: list[TransferPayload] = field(default_factory=list)
    encumbrances: list[EncumbrancePayload] = field(default_factory=list)
    litigation: list[LitigationPayload] = field(default_factory=list)
    # Which kinds of data the source actually checked. An empty list of encumbrances means
    # "none found" only if "EC" is here; otherwise it means "not checked".
    datasets_checked: set[str] = field(default_factory=lambda: set(ALL_DATASETS))


class ConnectorError(Exception):
    pass


class NotConfiguredError(ConnectorError):
    pass


class NoLiveSourceError(ConnectorError):
    """No authorised live source covers this state, and sample data is turned off."""


class LandRecordConnector(ABC):
    id: str = "base"
    display_name: str = "Base"
    is_mock: bool = False

    @abstractmethod
    def supports(self, state_code: str) -> bool: ...

    @abstractmethod
    def fetch_parcel(self, query: ParcelQuery) -> ParcelBundle: ...

    def status(self) -> dict:
        return {"id": self.id, "name": self.display_name, "is_mock": self.is_mock, "configured": True}
