# 1. REA analysis of the reference product (Landeed)

REA = **Research → Explore → Analyze**. Scope: publicly accessible pages only (landeed.com marketing and product pages, the Terra entry page, the public App Store listing). No login-gated areas were accessed, no code or assets were copied, and nothing in PropertyCheck AI reuses Landeed branding, copy or design.

Sources reviewed (15 Dec 2026): landeed.com (home), /products/retrieval-procurement, /products/ai-reports-verification, /products/api-mcp, /products/land-intelligence, /labs/aitsr, web.landeed.com/terra (metadata only; the page is a client app with no public content), and the iOS App Store listing for the Landeed app.

## 1.1 Research: what the product is

| Area | Observed capability |
|---|---|
| Positioning | "OS for ownership": retrieval, registration, AI verification and land intelligence for Indian property. Claims 28 states, 1,500+ official sources, 400+ products. |
| Consumer app | Search by survey no., owner, address or map pin; EC, Patta/Chitta (TN), 7/12 & 8A (MH), RTC/Pahani (KA), Adangal/ROR-1B (TS/AP), guideline value, property card, survey map; watchlist with ownership/mutation updates; property-tax and utility bill payment; DigiLocker linking; multilingual UI; "Terra" voice/AI search; upload a photo of an old document to fetch related records. |
| Retrieval & procurement | Search → Retrieve (at source where online, counter collection where offline) → Deliver structured data + source PDFs. Each record shows office, document number and date read. |
| AI reports & verification | Go / no-go verdict on ownership and marketability with conditions; sections: ownership (EC period), chain of title (deeds linked), encumbrance, litigation; per-field confidence; JSON + signed PDF; escalation to legal experts. |
| AITSR | 30-year AI title search: title chain, encumbrances, litigation (eCourts), revenue records (RTC/mutation/khata) cross-checked with chain, advocate-signed opinion. Process: Retrieve → Read → Reason → Sign → Deliver. |
| Terra | AI assistant ("Ask Terra about a property"); Terra MCP server with read-only tools: resolve_property, check_coverage, get_ownership, get_encumbrances, list_transactions, search_litigation, get_land_classification, get_source_document. Each finding cites office, document no. and retrieval date; gaps are declared. Terra Black = deep-research mode (beta). |
| API | `POST /v1/orders` (state, document, sro, hobli, village, survey_no, years) → 202 → webhook `order.fulfilled`. Scoped API keys per team/environment; OAuth 2.1 for agents; bulk uploads; status page. Access is sales-gated. |
| Land intelligence | Portfolio monitoring and alerts, rental benchmarking, downtime management (details not public). |
| Segments | Developers, banks & NBFCs, retail/quick-commerce, law firms, land aggregators, government. |

## 1.2 Explore: workflows reconstructed

1. **Lookup**: user chooses state → district → taluk/mandal/hobli → village → survey/khata no. (or owner/address/map) → record list with statuses (Ready / Fetching).
2. **Verification**: records read → title chain built → encumbrance and litigation checks → verdict + conditions → PDF/JSON.
3. **Monitoring**: property added to watchlist → periodic re-read → notification on change.
4. **B2B**: API key → order/retrieve → webhook → dashboard; bulk upload for portfolios.
5. **Assistant**: natural-language question → tool calls over records → cited answer.

## 1.3 Analyze: requirements derived

| # | Requirement | PropertyCheck AI implementation |
|---|---|---|
| R1 | Pan-India parcel lookup with state-specific record names | `connectors/states.py` (22 states/UTs, RoR names, portals), `POST /api/properties/retrieve`, search UI |
| R2 | EC, RoR (RTC / 7/12 / Patta / Khatauni …), Khata, sale deed, mutation, survey sketch | `land_records` table; mock + partner connectors |
| R3 | Provenance on every record | `source_office`, `source_reference`, `retrieved_at`, `is_mock` on every row and API response |
| R4 | Ownership verification | `POST /properties/{id}/verify-owner` (RoR vs municipal record vs last deed, fuzzy match) |
| R5 | 30-year title chain with gap/break detection | `services/analysis.analyse_title_chain` |
| R6 | Legal risk verdict with conditions and confidence | `compute_risk` → score 0-100, grade, verdict CLEAR / CONDITIONAL / NOT_RECOMMENDED |
| R7 | Fraud detection | undervaluation vs guideline, rapid resale, GPA sale, seller-not-owner, sale while mortgaged, duplicate deed, uploaded-document mismatch |
| R8 | AI assistant with tools, citations, gap declaration | `ai/agent.py` (BhuVani): Gemini function calling over 9 tools; deterministic fallback |
| R9 | Persistent memory | `conversations`, `messages`, `memory_facts`; prior conversations on the same property injected into context |
| R10 | Document intelligence | `services/documents.py`: PDF text / Gemini OCR, classification, field extraction, cross-checks |
| R11 | Reports (PDF + JSON + share) | `services/reports.py`, `/api/reports`, `/shared/{token}` |
| R12 | Maps | PostGIS polygons + centroids, radius / bbox search, Leaflet UI |
| R13 | Watchlist & alerts | `watches`, `notifications`, snapshot hashing |
| R14 | B2B dashboards (bank, NBFC, legal, government) | `/api/org/*`, case files, portfolio risk, district hotspots |
| R15 | Public API, scoped keys, bulk, webhooks | `/api/v1/*`, `api_keys` (SHA-256 hashed), `bulk_jobs`, HMAC-signed webhooks |
| R16 | Admin | `/api/admin/*`: users, roles, orgs/plans, audit log, connector status |

## 1.4 Deliberate differences

- **No scraping or CAPTCHA solving.** The previous PropertyCheck v2 code solved government-portal CAPTCHAs (2Captcha/OCR). That is not an authorised integration and was removed. Live data comes only through a configured authorised provider (see `07-integrations.md`).
- **Honest sample data.** Without an authorised source, records are generated deterministically, stamped `is_mock=true`, watermarked in PDFs and bannered in the UI.
- **Out of scope for now:** registration execution, field-officer procurement, bill payments, advocate-signed opinions (these need licensed operations, not software).
