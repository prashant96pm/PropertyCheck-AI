# 2. Product requirements: PropertyCheck AI v3

## Vision
Anyone transacting in Indian property (buyer, lender, lawyer, official) can see who owns a parcel, what is owed on it, whether the title is clean, and why, in minutes, with every fact traceable to a record.

## Personas
| Persona | Job to be done | Key surfaces |
|---|---|---|
| Home buyer / owner | "Is this plot safe to buy? Is the seller the real owner?" | Search, property page, BhuVani, report, watchlist |
| Bank / NBFC credit officer | Verify collateral before sanction; monitor portfolio | Lending workspace (cases, grade mix, exposure), bulk, API, webhooks |
| Advocate / law firm | Draft title opinions quickly with evidence | Legal workspace (matters), title chain, records annexure, document intelligence |
| Government officer | Spot dispute hotspots, data-quality issues | Government workspace (district hotspots), coverage |
| Platform / developer | Embed verification | Public API, keys, webhooks, OpenAPI |
| Platform admin | Run the service | Admin (users, orgs, plans, audit, connectors) |

## Functional requirements (all implemented)
1. **Auth**: email/password (bcrypt), JWT in httpOnly SameSite=Lax cookie or Bearer header; roles user / analyst / org_admin / admin; organisation accounts by type (bank, nbfc, legal, government, developer, enterprise). First registered user becomes platform admin.
2. **Search**: state/district/village/survey, owner (trigram fuzzy), khata, ULPIN, free text, radius (PostGIS geography) and bounding box; map view.
3. **Retrieval**: per-state connector; records EC, RoR, Khata, sale deed, mutation, survey sketch with provenance; refresh on demand.
4. **Title chain**: configurable window (13/30/40 years); continuity, breaks, long gaps, RoR-vs-deed owner consistency, mutation status, completeness score.
5. **Risk & fraud**: explainable factor list with severity, points and source evidence; score 0-100; grade LOW/MEDIUM/HIGH/CRITICAL; verdict CLEAR/CONDITIONAL/NOT_RECOMMENDED; data-completeness confidence; optional Gemini narrative.
6. **Ownership verification**: claimed name vs each source; MATCH / PARTIAL / NO_MATCH.
7. **BhuVani assistant**: multi-turn chat, tool use, citations, mock disclosure, memory facts, property-scoped history.
8. **Document intelligence**: upload PDF/image/text → text (pdfplumber / Gemini OCR / Tesseract) → doc type → fields → cross-checks → feeds fraud engine.
9. **Reports**: PDF (verdict, factors, chain, encumbrances, litigation, fraud, annexure, disclaimer, SAMPLE watermark), JSON snapshot, revocable share link.
10. **Watchlist**: snapshot hash, manual "check now", notifications.
11. **B2B**: case files per org type, dashboards, bulk CSV (≤1,000 rows), scoped API keys, webhooks.
12. **Admin**: stats, users/roles/activation, orgs/plans, audit log, connector status.

## Non-functional
- Data honesty: `is_mock` propagated end to end; no unlabelled synthetic data.
- Security: hashed passwords and API keys, scoped keys, per-key rate limit, audit log, security headers, upload type/size limits, no secrets in code.
- Performance: GiST indexes on geometry, GIN trigram on owner and address; retrieval is cached per parcel.
- Availability: AI is optional; every AI feature has a deterministic fallback.
- Accessibility & responsiveness: keyboard-usable forms, text labels on all colour-coded states, mobile layout.

## Success metrics (to instrument)
Time to verdict < 2 min; % of verdicts with ≥ 80% data completeness; API p95 < 800 ms for cached parcels; report share-link opens; B2B bulk throughput.
