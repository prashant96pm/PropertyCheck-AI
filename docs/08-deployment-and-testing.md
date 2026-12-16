# 8. Deployment and testing

## Local (Docker)
```bash
cp backend/.env.example backend/.env   # optional: add GEMINI_API_KEY or GOOGLE_CLOUD_PROJECT
docker compose up --build
# web: http://localhost:3000   API docs: http://localhost:8000/api/docs
```
The backend container runs `alembic upgrade head` and seeds demo data on first start (`SEED_DEMO_DATA=true`). Demo logins (password `Demo@12345`): buyer@, bank@, nbfc@, legal@, gov@, admin@ `propertycheck.demo`.

## Local (without Docker)
```bash
# Postgres 16 with PostGIS running; database "propertycheck"
cd backend && python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/alembic upgrade head && .venv/bin/python -m app.seed
.venv/bin/uvicorn app.main:app --reload --port 8000
cd ../web && npm install && npm run dev   # API_URL defaults to http://localhost:8000
```

## Google Cloud (Cloud Run + Cloud SQL + Vertex AI)
1. Cloud SQL for PostgreSQL 16; enable the `postgis` and `pg_trgm` extensions (both are supported on Cloud SQL).
2. Secret Manager: `pc-database-url` (`postgresql+psycopg://USER:PASS@/propertycheck?host=/cloudsql/PROJECT:REGION:INSTANCE`), `pc-jwt-secret`.
3. Service account for the backend with `roles/cloudsql.client`, `roles/aiplatform.user`, `roles/secretmanager.secretAccessor`.
4. `gcloud builds submit --config deploy/cloudbuild.yaml --substitutions=_REGION=asia-south1,_SQL_INSTANCE=PROJECT:asia-south1:pc-db`
5. Map a domain to the `propertycheck-web` service. `ENVIRONMENT=production` (set in cloudbuild.yaml) refuses to start without a 32+ character `JWT_SECRET` and `COOKIE_SECURE=true`, disables demo seeding and first-user-admin; set `BOOTSTRAP_ADMIN_EMAILS` to the email(s) that should become platform admins on sign-up.
6. Storage: `STORAGE_DIR` is local disk by default; for multiple instances mount a Cloud Storage bucket (Cloud Run volume mount) at the same path.
7. For heavy bulk volume, move `bulk.run_job` to Cloud Tasks / a worker service (the function is already self-contained).

## Scheduled watchlist re-checks
Watched properties are re-fetched once every `WATCH_CHECK_INTERVAL_HOURS` (default 24). Each property is fetched once per run, however many people watch it. Every watcher gets an in-app alert describing what changed: owner, new transfers, new or released mortgages, new or closed court cases, and a change in risk grade. Org watchers also get a signed `watch.changed` webhook. If a source fails, the error shows on the watchlist and the check retries on the next run.

- Cloud Run: set `CRON_SECRET` (in Secret Manager), then create a Cloud Scheduler job, for example hourly: `POST https://<api>/api/internal/watch/run`, header `X-Cron-Secret: <secret>`. Only properties that are due get checked.
- Anywhere else: run `python -m app.jobs.watch_runner` from cron.
- Admins can trigger a run with `POST /api/admin/watch/run`.

## Google sign-in
Create an OAuth client ID (type "Web application") in Google Cloud Console → APIs & Services → Credentials. Add the web app's URL under *Authorized JavaScript origins*, then set `GOOGLE_OAUTH_CLIENT_ID` on the backend. The "Sign in with Google" button appears automatically once it's set. The backend verifies the ID token's signature, audience and issuer, and only accepts verified email addresses. A Google account whose email matches an existing account signs into that account.

## Languages
The UI is available in English and the official languages of every covered state: Hindi, Bengali, Marathi, Telugu, Tamil, Gujarati, Kannada, Malayalam, Odia, Punjabi, Assamese and Konkani. Pick one from the header switcher; the choice is saved per user, and each language loads on demand. A property page offers its state's language in one click. When Gemini is enabled, BhuVani replies in the user's language. Record data (names, numbers) is never translated. The strings in `web/src/lib/locales/` were machine-drafted; have native speakers review them before launch.

## OCR
Scanned PDFs and photos are read with Gemini when it's enabled. Otherwise Tesseract reads them, using every installed Indian language pack (the backend image installs Hindi, Marathi, Kannada, Telugu, Tamil, Gujarati, Bengali, Malayalam, Odia and Punjabi). Images are auto-rotated, upscaled and contrast-stretched first, and Indian-script digits are normalised before field extraction.

## Tests
| Suite | Command | Covers |
|---|---|---|
| Backend (pytest, real PostGIS) | `cd backend && .venv/bin/pytest -q` | auth, retrieval, state record names, search (fuzzy, radius, bbox), title chain, risk & fraud paths, ownership, BhuVani fallback + memory, document cross-checks, PDF + share links, watchlist, org cases, API keys + scopes + revocation, public API, bulk (API + CSV), admin RBAC |
| Frontend type-check & build | `cd web && npx tsc --noEmit && npm run build` | All routes compile and prerender |
| CI | `.github/workflows/ci.yml` | Both of the above on every push / PR |

Results at hand-off: **36 backend tests passing** (incl. security: webhook SSRF blocking, login throttling, production secret guard); Next.js production build passing; browser walkthrough (landing, demo login, bank workspace, search + retrieve, property tabs, BhuVani, bulk, developers, coverage, admin, government workspace, mobile) completed with no runtime errors. The Dockerfiles and Cloud Build pipeline were written but not built in the development sandbox (its network blocks Debian package mirrors), so run `docker compose up --build` once locally to confirm.
