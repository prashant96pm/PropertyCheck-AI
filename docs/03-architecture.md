# 3. System architecture

```mermaid
flowchart LR
  subgraph Client
    B[Browser: Next.js 16 app\nReact 19 · TypeScript · Tailwind 4 · Leaflet]
  end
  subgraph Web["web (Node, Cloud Run)"]
    N[Next.js server\n/api/* rewrite → backend]
  end
  subgraph API["backend (FastAPI, Cloud Run)"]
    R[Routers: auth · properties · documents · reports\nassistant · watchlist · org · admin · public v1]
    S[Services: records · analysis (title chain, risk, fraud, verify)\ndocuments · reports (PDF) · search · bulk · webhooks · audit]
    A[AI: BhuVani agent (tools + memory)\nllm.py → Gemini on Vertex AI]
    C[Connectors: PartnerApiConnector (authorised)\nMockConnector (labelled sample)]
  end
  DB[(PostgreSQL 16 + PostGIS + pg_trgm)]
  ST[(Object storage: uploads, PDFs)]
  V[Vertex AI Gemini]
  P[Authorised land-record provider]
  B --> N --> R --> S --> DB
  S --> ST
  S --> A --> V
  S --> C --> P
  R -. webhooks .-> X[Customer systems]
```

## Key decisions
| Decision | Why |
|---|---|
| Same-origin `/api` rewrite from Next.js | httpOnly session cookie without CORS; one public hostname. |
| Sync SQLAlchemy 2 + psycopg 3 in FastAPI threadpool | Simple, robust transactions; good enough until > ~200 RPS per instance. |
| PostGIS geometry (SRID 4326) + geography casts | Accurate metre-based radius search; GiST-indexed bbox. |
| Deterministic risk engine, AI only for narrative and extraction | Explainability and auditability for lenders; works with AI disabled. |
| Connector abstraction with mock fallback | Live integrations can be added per state without touching the product; mock never masquerades as real. |
| Security controls | bcrypt passwords; SHA-256-hashed, scoped API keys; per-key rate limit; login throttling; webhook SSRF guard (https + public IPs only, re-checked at send, no redirects); production config guards; audit log. |
| Background tasks for bulk jobs | No extra infra for MVP; swap for Cloud Tasks / Pub/Sub workers when volume requires (see deployment doc). |

## Request flow: "check a property"
1. `POST /api/properties/retrieve` → `normalise_query` → `find_property` (cache) or `connector_for(state).fetch_parcel` → persist property, records, transfers, encumbrances, litigation.
2. `POST /api/properties/{id}/assess` → `compute_risk` (title chain, encumbrances, litigation, revenue, fraud, document cross-checks) → optional Gemini summary → `risk_assessments` row.
3. UI renders verdict, factors with evidence, chain timeline, map; user can ask BhuVani, verify an owner, generate a PDF or add to a case.

## Repository layout
```
backend/   FastAPI app (app/), Alembic migrations, tests/, Dockerfile
web/       Next.js app (src/app, src/components, src/lib), Dockerfile
docs/      REA analysis, PRD, architecture, schema, API, AI, integrations, deployment
deploy/    Cloud Build config
legacy/    PropertyCheck v2 (CRA + MongoDB), kept for reference
```
