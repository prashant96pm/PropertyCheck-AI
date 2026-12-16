# 5. API specification

Interactive OpenAPI: `GET /api/docs` (Swagger UI), schema at `/api/openapi.json`. All app endpoints are under `/api`; authenticate with the `pc_session` cookie (set by login) or `Authorization: Bearer <jwt>`. Public B2B endpoints use `X-API-Key`.

Every property, record and assessment response carries `is_mock` / `based_on_mock_data`.

## App API (session)
| Method & path | Description |
|---|---|
| POST /auth/register | `{name,email,password,account_type,organization_name?}` → token + user (business types create an org; creator is org_admin) |
| POST /auth/login · POST /auth/logout · GET/PATCH /auth/me | Session |
| GET /health · GET /meta/coverage · GET /meta/record-types · GET /meta/ai | Public metadata |
| GET /dashboard | Personal stats and recent checks |
| POST /properties/retrieve | `{state,district,village,survey_no,taluk?,khata_no?,force_refresh?}` → property + records |
| GET /properties/search | `q,state,district,village,survey_no,owner,khata_no,ulpin,lat,lng,radius_m,bbox,limit,offset` |
| GET /properties/map?bbox= | GeoJSON FeatureCollection |
| GET /properties/{id} | Property, state record names, latest assessment, watch state |
| GET /properties/{id}/records?types=EC,ROR | Records (ROR/RTC/7/12 aliases map to the state's RoR) |
| POST /properties/{id}/refresh | Re-fetch from connector |
| GET /properties/{id}/title-chain?years=30 | Chain analysis |
| GET /properties/{id}/encumbrances · /litigation | Charges, cases |
| POST /properties/{id}/assess?use_ai=true · GET /properties/{id}/assessment | Risk & fraud |
| POST /properties/{id}/verify-owner `{claimed_owner}` · GET /properties/{id}/verifications | Ownership |
| GET /properties/{id}/nearby?radius_m= | Nearby parcels |
| POST /documents (multipart file, property_id?) · GET /documents · GET/DELETE /documents/{id} | Document intelligence |
| POST /properties/{id}/reports · GET /reports · GET /reports/{id} · GET /reports/{id}/pdf | Reports |
| POST/DELETE /reports/{id}/share · GET /shared/{token} · GET /shared/{token}/pdf | Share links (public read) |
| GET/POST /assistant/conversations · GET/DELETE /assistant/conversations/{id} | Conversations |
| POST /assistant/conversations/{id}/messages `{content}` | BhuVani turn → `{message:{content,citations,tool_calls}}` |
| GET/POST /assistant/memory · DELETE /assistant/memory/{id} | Memory |
| GET /watchlist · POST/DELETE /watchlist/{pid} · POST /watchlist/{pid}/check | Watchlist |
| GET /notifications · POST /notifications/read-all | Alerts |
| GET /org · POST /org/members | Organisation |
| GET /org/dashboard · GET /org/government/insights | Dashboards |
| GET/POST /org/cases · PATCH /org/cases/{id} | Loan / legal / review files |
| GET/POST /org/api-keys · DELETE /org/api-keys/{id} | Keys (plaintext shown once) |
| GET/POST /org/webhooks · DELETE /org/webhooks/{id} | Webhooks |
| POST /org/bulk (CSV) · GET /org/bulk · GET /org/bulk/{id} · GET /org/bulk/{id}/results.csv | Bulk |
| GET /admin/stats · GET/PATCH /admin/users · GET/PATCH /admin/organizations · GET /admin/audit | Admin |

## Public API v1 (X-API-Key, scoped, rate-limited per key)
| Endpoint | Scope | Body |
|---|---|---|
| GET /v1/coverage | records:read | |
| POST /v1/records/retrieve | records:read | `{state,district,village,survey_no,taluk?,record_types?}` |
| POST /v1/title-chain?years=30 | records:read | parcel |
| POST /v1/risk | risk:read | parcel |
| POST /v1/verify-owner | verify:write | parcel + `claimed_owner` (fires `verification.completed`) |
| POST /v1/reports | reports:write | parcel → report id + share URL |
| POST /v1/bulk · GET /v1/bulk/{job_id} | bulk:write | `{parcels:[…≤1000]}` (fires `bulk_job.completed`) |

Errors: `400` validation, `401` missing/invalid key, `403` scope, `404`, `415` upload type, `429` rate limit (`Retry-After`), `502` record source unavailable.

### Webhook delivery
`POST <your url>` with JSON `{"event": "...", "data": {...}}`, headers `X-PropertyCheck-Event`, `X-PropertyCheck-Signature: hex(HMAC_SHA256(secret, raw_body))`.

## Partner connector contract (for authorised providers)
`POST {PARTNER_API_BASE_URL}/v1/parcels/lookup` with `Authorization: Bearer {PARTNER_API_KEY}` and body `{state_code, district, taluk, village, survey_no, khata_no}`. Response:
```json
{
  "taluk": "...", "khata_no": "...", "ulpin": "...", "address": "...", "pincode": "...", "land_use": "...", "area_sqm": 1234.5,
  "current_owner": "...", "polygon": [[lng, lat], ...],
  "records": [{"record_type": "EC", "local_name": "...", "source_office": "...", "source_reference": "...", "period_from": "YYYY-MM-DD", "period_to": "YYYY-MM-DD", "data": {}}],
  "transfers": [{"seq": 1, "transfer_date": "YYYY-MM-DD", "transfer_type": "Sale deed", "from_party": "...", "to_party": "...", "deed_no": "...", "registration_office": "...", "consideration_inr": 0, "guideline_value_inr": 0, "area_sqm": 0, "mutated": true}],
  "encumbrances": [{"kind": "mortgage", "holder": "...", "amount_inr": 0, "created_on": "...", "released_on": null, "deed_no": "...", "status": "active"}],
  "litigation": [{"court": "...", "case_no": "...", "case_type": "...", "parties": "...", "status": "pending", "filed_on": "...", "next_hearing": null}]
}
```
