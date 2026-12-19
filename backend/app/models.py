"""SQLAlchemy ORM models (PostgreSQL + PostGIS)."""
import uuid
from datetime import date, datetime, timezone

from geoalchemy2 import Geometry
from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _id(prefix: str):
    return lambda: f"{prefix}_{uuid.uuid4().hex[:16]}"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


ORG_TYPES = ("individual", "bank", "nbfc", "legal", "government", "developer", "enterprise")
ROLES = ("user", "analyst", "org_admin", "admin")


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_id("org"))
    name: Mapped[str] = mapped_column(String(200))
    org_type: Mapped[str] = mapped_column(String(20), default="individual")
    plan: Mapped[str] = mapped_column(String(20), default="free")
    monthly_quota: Mapped[int] = mapped_column(Integer, default=100)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    users: Mapped[list["User"]] = relationship(back_populates="organization")


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_id("usr"))
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str | None] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20), default="user")
    org_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id", ondelete="SET NULL"), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    preferred_language: Mapped[str] = mapped_column(String(8), default="en")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    organization: Mapped[Organization | None] = relationship(back_populates="users")


class ApiKey(Base):
    __tablename__ = "api_keys"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_id("key"))
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    prefix: Mapped[str] = mapped_column(String(20), index=True)
    key_hash: Mapped[str] = mapped_column(String(128), unique=True)
    scopes: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    environment: Mapped[str] = mapped_column(String(10), default="sandbox")
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Webhook(Base):
    __tablename__ = "webhooks"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_id("whk"))
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    url: Mapped[str] = mapped_column(String(500))
    secret: Mapped[str] = mapped_column(String(80))
    events: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_status: Mapped[str | None] = mapped_column(String(80))


class Property(Base):
    """A land parcel / property, identified by its revenue coordinates."""

    __tablename__ = "properties"
    __table_args__ = (
        UniqueConstraint("state_code", "district", "village", "survey_no", name="uq_property_revenue_id"),
        Index("ix_properties_owner_trgm", "current_owner", postgresql_using="gin", postgresql_ops={"current_owner": "gin_trgm_ops"}),
        Index("ix_properties_address_trgm", "address", postgresql_using="gin", postgresql_ops={"address": "gin_trgm_ops"}),
    )
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_id("prop"))
    ulpin: Mapped[str | None] = mapped_column(String(20), index=True)
    state_code: Mapped[str] = mapped_column(String(4), index=True)
    state: Mapped[str] = mapped_column(String(60))
    district: Mapped[str] = mapped_column(String(80), index=True)
    taluk: Mapped[str | None] = mapped_column(String(80))
    village: Mapped[str] = mapped_column(String(120))
    survey_no: Mapped[str] = mapped_column(String(40), index=True)
    khata_no: Mapped[str | None] = mapped_column(String(40))
    address: Mapped[str | None] = mapped_column(Text)
    pincode: Mapped[str | None] = mapped_column(String(6))
    land_use: Mapped[str | None] = mapped_column(String(40))
    area_sqm: Mapped[float | None] = mapped_column(Float)
    current_owner: Mapped[str | None] = mapped_column(String(300))
    geom = mapped_column(Geometry("POLYGON", srid=4326), nullable=True)
    centroid = mapped_column(Geometry("POINT", srid=4326), nullable=True)
    data_source: Mapped[str] = mapped_column(String(40), default="mock")
    is_mock: Mapped[bool] = mapped_column(Boolean, default=True)
    # Which datasets the source checked (ROR, EC, LITIGATION). Missing ones are "not checked", not "clean".
    datasets_checked: Mapped[list | None] = mapped_column(JSONB)
    last_refreshed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    records: Mapped[list["LandRecord"]] = relationship(back_populates="property", cascade="all, delete-orphan")


class LandRecord(Base):
    """A retrieved record (EC, RTC, 7/12, Khata, Sale deed, ...) with provenance."""

    __tablename__ = "land_records"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_id("rec"))
    property_id: Mapped[str] = mapped_column(ForeignKey("properties.id", ondelete="CASCADE"), index=True)
    record_type: Mapped[str] = mapped_column(String(30), index=True)
    local_name: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(20), default="ready")  # ready | pending | unavailable | failed
    source: Mapped[str] = mapped_column(String(40))
    source_office: Mapped[str | None] = mapped_column(String(200))
    source_reference: Mapped[str | None] = mapped_column(String(120))
    period_from: Mapped[date | None] = mapped_column(Date)
    period_to: Mapped[date | None] = mapped_column(Date)
    data: Mapped[dict] = mapped_column(JSONB, default=dict)
    is_mock: Mapped[bool] = mapped_column(Boolean, default=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    requested_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    property: Mapped[Property] = relationship(back_populates="records")


class OwnershipTransfer(Base):
    __tablename__ = "ownership_transfers"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_id("trf"))
    property_id: Mapped[str] = mapped_column(ForeignKey("properties.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    transfer_date: Mapped[date] = mapped_column(Date)
    transfer_type: Mapped[str] = mapped_column(String(40))
    from_party: Mapped[str] = mapped_column(String(300))
    to_party: Mapped[str] = mapped_column(String(300))
    deed_no: Mapped[str | None] = mapped_column(String(60))
    registration_office: Mapped[str | None] = mapped_column(String(200))
    consideration_inr: Mapped[int | None] = mapped_column(BigInteger)
    guideline_value_inr: Mapped[int | None] = mapped_column(BigInteger)
    area_sqm: Mapped[float | None] = mapped_column(Float)
    mutated: Mapped[bool] = mapped_column(Boolean, default=True)
    source_record_id: Mapped[str | None] = mapped_column(ForeignKey("land_records.id", ondelete="SET NULL"))
    is_mock: Mapped[bool] = mapped_column(Boolean, default=True)


class Encumbrance(Base):
    __tablename__ = "encumbrances"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_id("enc"))
    property_id: Mapped[str] = mapped_column(ForeignKey("properties.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30))  # mortgage | lien | attachment | lease | agreement_to_sell
    holder: Mapped[str] = mapped_column(String(200))
    amount_inr: Mapped[int | None] = mapped_column(BigInteger)
    created_on: Mapped[date] = mapped_column(Date)
    released_on: Mapped[date | None] = mapped_column(Date)
    deed_no: Mapped[str | None] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(20), default="active")
    is_mock: Mapped[bool] = mapped_column(Boolean, default=True)


class LitigationCase(Base):
    __tablename__ = "litigation_cases"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_id("lit"))
    property_id: Mapped[str] = mapped_column(ForeignKey("properties.id", ondelete="CASCADE"), index=True)
    court: Mapped[str] = mapped_column(String(200))
    case_no: Mapped[str] = mapped_column(String(80))
    case_type: Mapped[str] = mapped_column(String(80))
    parties: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20))  # pending | disposed
    filed_on: Mapped[date] = mapped_column(Date)
    next_hearing: Mapped[date | None] = mapped_column(Date)
    is_mock: Mapped[bool] = mapped_column(Boolean, default=True)


class RiskAssessment(Base):
    __tablename__ = "risk_assessments"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_id("risk"))
    property_id: Mapped[str] = mapped_column(ForeignKey("properties.id", ondelete="CASCADE"), index=True)
    requested_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    score: Mapped[int] = mapped_column(Integer)  # 0 (clean) .. 100 (severe)
    grade: Mapped[str] = mapped_column(String(10))
    verdict: Mapped[str] = mapped_column(String(30))
    confidence: Mapped[float] = mapped_column(Float)
    factors: Mapped[list] = mapped_column(JSONB, default=list)
    fraud_signals: Mapped[list] = mapped_column(JSONB, default=list)
    title_chain_summary: Mapped[dict] = mapped_column(JSONB, default=dict)
    ai_summary: Mapped[str | None] = mapped_column(Text)
    method: Mapped[str] = mapped_column(String(20), default="rules")
    based_on_mock_data: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class Verification(Base):
    __tablename__ = "verifications"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_id("ver"))
    property_id: Mapped[str] = mapped_column(ForeignKey("properties.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    org_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id", ondelete="SET NULL"), index=True)
    claimed_owner: Mapped[str] = mapped_column(String(300))
    result: Mapped[str] = mapped_column(String(20))  # MATCH | PARTIAL | NO_MATCH
    match_score: Mapped[float] = mapped_column(Float)
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_id("doc"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    property_id: Mapped[str | None] = mapped_column(ForeignKey("properties.id", ondelete="SET NULL"), index=True)
    filename: Mapped[str] = mapped_column(String(300))
    mime_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    storage_path: Mapped[str] = mapped_column(String(500))
    doc_type: Mapped[str] = mapped_column(String(30), default="UNKNOWN")
    status: Mapped[str] = mapped_column(String(20), default="processed")
    extracted_text: Mapped[str | None] = mapped_column(Text)
    extracted_fields: Mapped[dict] = mapped_column(JSONB, default=dict)
    cross_checks: Mapped[list] = mapped_column(JSONB, default=list)
    ai_summary: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Report(Base):
    __tablename__ = "reports"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_id("rpt"))
    property_id: Mapped[str] = mapped_column(ForeignKey("properties.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    risk_assessment_id: Mapped[str | None] = mapped_column(ForeignKey("risk_assessments.id", ondelete="SET NULL"))
    share_token: Mapped[str | None] = mapped_column(String(64), unique=True)
    pdf_path: Mapped[str] = mapped_column(String(500))
    snapshot: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_id("cnv"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    property_id: Mapped[str | None] = mapped_column(ForeignKey("properties.id", ondelete="SET NULL"), index=True)
    title: Mapped[str] = mapped_column(String(200), default="New conversation")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    messages: Mapped[list["Message"]] = relationship(back_populates="conversation", cascade="all, delete-orphan", order_by="Message.created_at")


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_id("msg"))
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(12))  # user | assistant
    content: Mapped[str] = mapped_column(Text)
    tool_calls: Mapped[list] = mapped_column(JSONB, default=list)
    citations: Mapped[list] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class MemoryFact(Base):
    """Long-lived facts the assistant remembers for a user, optionally scoped to a property."""

    __tablename__ = "memory_facts"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_id("mem"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    property_id: Mapped[str | None] = mapped_column(ForeignKey("properties.id", ondelete="CASCADE"), index=True)
    fact: Mapped[str] = mapped_column(Text)
    source_conversation_id: Mapped[str | None] = mapped_column(ForeignKey("conversations.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Watch(Base):
    __tablename__ = "watches"
    __table_args__ = (UniqueConstraint("user_id", "property_id", name="uq_watch"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_id("wch"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    property_id: Mapped[str] = mapped_column(ForeignKey("properties.id", ondelete="CASCADE"))
    snapshot_hash: Mapped[str | None] = mapped_column(String(64))
    snapshot: Mapped[dict | None] = mapped_column(JSONB)  # summary used to describe what changed
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_error: Mapped[str | None] = mapped_column(String(300))
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_id("ntf"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    property_id: Mapped[str | None] = mapped_column(ForeignKey("properties.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    # {"title": {code, params}, "changes": [{code, params, text}]}: lets the app show the alert in each user's language
    data: Mapped[dict | None] = mapped_column(JSONB)
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class BulkJob(Base):
    __tablename__ = "bulk_jobs"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_id("job"))
    org_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued | running | completed | failed
    total: Mapped[int] = mapped_column(Integer, default=0)
    processed: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    rows: Mapped[list] = mapped_column(JSONB, default=list)
    results: Mapped[list] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CaseFile(Base):
    """Org workflow item: a loan application, legal matter or government review attached to a property."""

    __tablename__ = "case_files"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_id("case"))
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    property_id: Mapped[str] = mapped_column(ForeignKey("properties.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30))  # loan | legal_opinion | gov_review | acquisition
    reference: Mapped[str] = mapped_column(String(80))
    applicant_name: Mapped[str] = mapped_column(String(200))
    amount_inr: Mapped[int | None] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(30), default="open")
    risk_grade: Mapped[str | None] = mapped_column(String(10))
    notes: Mapped[str | None] = mapped_column(Text)
    assigned_to: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    actor_id: Mapped[str | None] = mapped_column(String(40), index=True)
    org_id: Mapped[str | None] = mapped_column(String(40), index=True)
    action: Mapped[str] = mapped_column(String(60), index=True)
    target: Mapped[str | None] = mapped_column(String(80))
    meta: Mapped[dict] = mapped_column(JSONB, default=dict)
    ip: Mapped[str | None] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class ApiUsage(Base):
    __tablename__ = "api_usage"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    org_id: Mapped[str] = mapped_column(String(40), index=True)
    api_key_id: Mapped[str | None] = mapped_column(String(40))
    endpoint: Mapped[str] = mapped_column(String(200))
    status_code: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class OfficialCopy(Base):
    """One request for an official copy of a land record from a paid provider (Landeed).

    The row is written, with its search_log_uuid, before the paid call, so a retry after a
    timeout re-sends the same id and is never charged twice."""
    __tablename__ = "official_copies"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_id("ocp"))
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    property_id: Mapped[str] = mapped_column(ForeignKey("properties.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(20), default="landeed")
    product: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(20))  # ROR | EC | COURT_CASES | MUTATION
    address_id: Mapped[int | None] = mapped_column(BigInteger)
    address_display: Mapped[str | None] = mapped_column(String(300))
    fields: Mapped[dict] = mapped_column(JSONB, default=dict)
    search_log_uuid: Mapped[str] = mapped_column(String(64), unique=True)
    status: Mapped[str] = mapped_column(String(20), default="sending")  # sending | processing | completed | failed
    outcome: Mapped[str | None] = mapped_column(String(40))  # found | no_record | source_unavailable | ...
    failure: Mapped[str | None] = mapped_column(Text)
    price_paise: Mapped[int] = mapped_column(Integer, default=0)
    charged_paise: Mapped[int] = mapped_column(Integer, default=0)
    document_id: Mapped[str | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"))
    facts: Mapped[dict | None] = mapped_column(JSONB)  # what was read from the copy (see services/copy_facts.py)
    facts_status: Mapped[str | None] = mapped_column(String(20))  # applied | needs_review
    is_mock: Mapped[bool] = mapped_column(Boolean, default=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
