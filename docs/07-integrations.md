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
