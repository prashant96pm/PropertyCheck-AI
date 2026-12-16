# 7. Land-record integrations: what is live and how to go live

**Current status: no live government integration is configured. All states serve clearly labelled sample data.** This is shown on `/coverage`, in every API response (`is_mock`), in the UI banner and as a PDF watermark.

## Why the v2 scrapers were removed
The previous codebase automated state portals and solved their CAPTCHAs (2Captcha / OCR). CAPTCHAs exist to keep automated clients out, so bypassing them is not an authorised integration and exposes the business to legal and blocking risk. v3 drops that code.

## Authorised routes to live data
| Route | What it typically gives | What you need |
|---|---|---|
| State revenue / registration department partnership | RoR (RTC, 7/12, Patta …), mutation, EC / registered-document search, certified copies | MoU or empanelment with the state department; often per-state |
| API Setu / DigiLocker (where a state publishes land records as an issuer) | Citizen-consented RoR documents | Requester onboarding on API Setu / DigiLocker partner programme; user consent flow |
| Licensed data providers / aggregators | Multi-state records under contract | Commercial agreement; confirm their own authorisation per state |
| eCourts data services | Case status by party / case number | Access per eCourts terms for data services |
| CERSAI | Registered security interests | Reporting-entity or authorised search access |
| Citizen upload | Documents the user already holds | Already supported via Document intelligence |

## How to switch a state to live
1. Obtain access through one of the routes above.
2. Expose it through the partner contract in `05-api-spec.md` (or add a dedicated connector class implementing `LandRecordConnector` in `backend/app/connectors/`).
3. Set `PARTNER_API_BASE_URL`, `PARTNER_API_KEY`, `PARTNER_API_STATES=KA,MH,…`.
4. `connector_for()` now prefers the live connector for those states; `/coverage` shows them as Live and `is_mock` becomes `false` for newly retrieved parcels. Refresh existing parcels to replace sample records.

## Surepass

[Surepass](https://surepass.io/land-record-check-api/) is a licensed aggregator with state land-record lookups (Karnataka, Telangana, Gujarat, Madhya Pradesh, Uttarakhand and others, depending on the plan), land-record monitoring, and an eCourts search. `backend/app/connectors/surepass.py` implements it.

| Setting | Meaning |
|---|---|
| `SUREPASS_API_TOKEN` | Bearer token from the Surepass dashboard. Store it in Secret Manager in production. |
| `SUREPASS_BASE_URL` | Defaults to `https://kyc-api.surepass.io/api/v1`. Confirm against your plan's docs. |
| `SUREPASS_LAND_RECORD_PATH` | Path of the land-record API on your plan. The connector is off until this is set. |
| `SUREPASS_LAND_STATES` | State codes enabled on your plan, e.g. `KA,TG,GJ,MP,UK`. |
| `SUREPASS_ECOURTS_PATH` | Optional. Enables the court-case search for the owners of record. |

What it covers: the revenue record (owners, khata, land type, area) and, if eCourts is enabled, court cases. It does not return an encumbrance certificate or registered-deed history. Each property stores `datasets_checked`; anything not checked becomes a risk factor (`EC_NOT_CHECKED`, `LITIGATION_NOT_CHECKED`), the verdict can never be CLEAR, and the property page says those sections are not verified.

eCourts results are searched by owner name, which over-matches common names. A case is kept only when a party name closely matches an owner (token-sort ratio ≥ 0.9) and the court district, when given, is the parcel's district.

The request and response field names in `_land_request`, `_parse_land` and `_parse_cases` follow Surepass's usual conventions and must be checked against the docs for your plan before go-live.

## Turning sample data off

`SAMPLE_DATA_ENABLED=false` (the default when `ENVIRONMENT=production`) removes the mock connector. A state with no live source then returns HTTP 422 "No live land-record source is connected for <state> yet", `/coverage` marks it "Not connected", and lookup is disabled for it in the UI.
