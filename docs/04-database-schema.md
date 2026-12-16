# 4. Database schema (PostgreSQL 16 + PostGIS)

Source of truth: `backend/app/models.py`; migration: `backend/alembic/versions/a185b7e24efd_initial_schema.py`. Extensions: `postgis`, `pg_trgm`.

```mermaid
erDiagram
  organizations ||--o{ users : has
  organizations ||--o{ api_keys : owns
  organizations ||--o{ webhooks : owns
  organizations ||--o{ case_files : owns
  organizations ||--o{ bulk_jobs : runs
  properties ||--o{ land_records : has
  properties ||--o{ ownership_transfers : has
  properties ||--o{ encumbrances : has
  properties ||--o{ litigation_cases : has
  properties ||--o{ risk_assessments : scored_by
  properties ||--o{ verifications : verified_by
  properties ||--o{ reports : reported_in
  properties ||--o{ documents : attached
  properties ||--o{ case_files : referenced_by
  users ||--o{ conversations : has
  conversations ||--o{ messages : contains
  users ||--o{ memory_facts : remembers
  users ||--o{ watches : watches
  users ||--o{ notifications : receives
```

| Table | Purpose | Notable columns / indexes |
|---|---|---|
| organizations | B2B tenant | org_type (individual, bank, nbfc, legal, government, developer, enterprise), plan, monthly_quota |
| users | Accounts | email (unique), password_hash (bcrypt), role (user, analyst, org_admin, admin), org_id, is_active |
| api_keys | Public API credentials | prefix, key_hash (SHA-256, unique), scopes[], environment, revoked_at |
| webhooks | Event delivery | url, secret (HMAC), events[], last_status |
| properties | Parcel | unique (state_code, district, village, survey_no); ulpin; current_owner (GIN trigram); address (GIN trigram); geom POLYGON 4326 (GiST); centroid POINT 4326 (GiST); data_source; is_mock |
| land_records | Retrieved record | record_type (EC, RTC, SATBARA, PATTA, ROR_1B, ADANGAL, KHATAUNI, JAMABANDI, KHASRA, KHATIAN, THANDAPER, REGISTER_II, FORM_I_XIV, KHATA, SALE_DEED, MUTATION, SURVEY_SKETCH), local_name, source_office, source_reference, period_from/to, data JSONB, is_mock |
| ownership_transfers | Title chain links | seq, transfer_date, transfer_type, from_party, to_party, deed_no, registration_office, consideration_inr, guideline_value_inr, mutated |
| encumbrances | Charges | kind, holder, amount_inr, created_on, released_on, status |
| litigation_cases | Court cases | court, case_no, case_type, parties, status, next_hearing |
| risk_assessments | Scored verdicts | score, grade, verdict, confidence, factors JSONB, fraud_signals JSONB, title_chain_summary JSONB, ai_summary, method, based_on_mock_data |
| verifications | Owner checks | claimed_owner, result, match_score, details JSONB, org_id |
| documents | Uploads | storage_path, doc_type, extracted_text, extracted_fields JSONB, cross_checks JSONB, ai_summary |
| reports | PDF reports | pdf_path, snapshot JSONB (immutable copy of what the PDF shows), share_token (unique) |
| conversations / messages | BhuVani chat | messages.tool_calls JSONB, messages.citations JSONB |
| memory_facts | Long-term memory | user_id, optional property_id, fact |
| watches / notifications | Monitoring | snapshot_hash, last_checked_at / kind, read |
| bulk_jobs | Batch verification | rows JSONB, results JSONB, processed, failed, status |
| case_files | Loan / matter / review | kind, reference, applicant_name, amount_inr, status, risk_grade |
| audit_logs | Security audit | action, actor_id, org_id, target, meta JSONB, ip |
| api_usage | Metering | org_id, api_key_id, endpoint, status_code |

## Spatial queries used
- Radius: `ST_DWithin(centroid::geography, ST_MakePoint(lng,lat)::geography, radius_m)` ordered by `ST_Distance`.
- Viewport: `ST_Intersects(geom, ST_MakeEnvelope(minLng,minLat,maxLng,maxLat,4326))`.
- Nearby parcels: distance from the subject parcel's centroid.
