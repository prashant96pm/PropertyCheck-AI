# PropertyCheck AI

Property intelligence for India: search land records across states, retrieve EC / RoR (RTC, 7/12, Patta, Khatauni …) / Khata / sale deed / mutation / survey sketch, trace a 30-year title chain, score legal risk and fraud, verify owners, read documents with AI, ask **BhuVani** (an AI property assistant with memory), and download verification reports. Includes B2B workspaces for banks, NBFCs, law firms and government, a scoped public API, bulk verification, webhooks and admin.

> **Data honesty.** No live government integration is configured yet. In development every state serves deterministic, clearly labelled **sample data** (`is_mock: true`, UI banner, PDF watermark). In production sample data is off unless `SAMPLE_DATA_ENABLED=true`, so a state without a live connector says so instead of showing records. See [docs/07-integrations.md](docs/07-integrations.md) for authorised routes to live data.

## Stack
- **Web:** Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4, Leaflet
- **API:** FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16 + PostGIS + pg_trgm
- **AI:** Gemini via Vertex AI (`google-genai`), with deterministic fallbacks
- **Reports:** ReportLab PDF · **Deploy:** Docker, Cloud Run, Cloud SQL, Cloud Build · **CI:** GitHub Actions

## Quick start
```bash
docker compose up --build
# http://localhost:3000  ·  API docs http://localhost:8000/api/docs
```
Demo logins (password `Demo@12345`): `buyer@`, `bank@`, `nbfc@`, `legal@`, `gov@`, `admin@propertycheck.demo`. Before sharing a demo link, read [docs/13-share-a-demo.md](docs/13-share-a-demo.md). Manual setup without Docker: [docs/08-deployment-and-testing.md](docs/08-deployment-and-testing.md).

To enable Gemini: set `GOOGLE_CLOUD_PROJECT` (+ ADC) or `GEMINI_API_KEY` in `backend/.env` (see `backend/.env.example`).

## Documentation
1. [REA analysis of the reference product](docs/01-rea-analysis.md)
2. [Product requirements](docs/02-prd.md)
3. [Architecture](docs/03-architecture.md)
4. [Database schema](docs/04-database-schema.md)
5. [API specification](docs/05-api-spec.md)
6. [AI agents and BhuVani](docs/06-ai-agents.md)
7. [Integrations: live vs sample data](docs/07-integrations.md)
8. [Deployment and testing](docs/08-deployment-and-testing.md)
9. [Go-live guide: hosting, HTTPS, backups](docs/09-go-live.md)

## Layout
```
backend/   FastAPI app, connectors, services, AI agent, Alembic, tests
web/       Next.js app
docs/      Blueprint and specifications
deploy/    Cloud Build pipeline, GCP setup script, Caddy config, backup scripts
legacy/    PropertyCheck v2 (React CRA + MongoDB), kept for reference
```

## Tests
```bash
cd backend && .venv/bin/pytest -q        # 36 tests against a real PostGIS database
cd web && npx tsc --noEmit && npm run build
```

PropertyCheck AI provides information, not legal advice.
