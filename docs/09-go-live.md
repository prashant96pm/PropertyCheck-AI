# 9. Go-live guide

This guide takes PropertyCheck AI from the repository to a public HTTPS site. Pick one of two hosting
routes. Both run the same Docker images and the same database schema, so you can start on one and move
to the other later with a database backup and restore.

| | **Route A: one server** | **Route B: Google Cloud Run** |
|---|---|---|
| Best for | Launch, pilots, up to a few thousand users a day | Growth, traffic spikes, no server upkeep |
| What runs | Docker Compose on one VM: Postgres, API, web, Caddy (HTTPS), scheduler, backups | Cloud Run (API, web, jobs), Cloud SQL, Cloud Storage, Secret Manager, Cloud Scheduler |
| HTTPS and domain | Caddy, automatic Let's Encrypt | Google-managed certificate on a load balancer |
| Backups | Nightly `pg_dump` to disk (copy it off the server) | Cloud SQL daily backups and point-in-time recovery |
| Rough monthly cost | ₹1,500–3,500 for a 2 vCPU / 4 GB VM | ₹5,000–9,000 (Cloud SQL, 1 warm instance each, load balancer) |
| Effort | 30–45 minutes | 1–2 hours the first time |

Costs are estimates for light traffic in Mumbai (asia-south1) and change with usage and provider pricing.
Check your provider's pricing calculator before you commit.

## Before you start (both routes)

1. **A domain.** For example `propertycheck.example.in`. You need access to its DNS settings.
2. **Admin email.** The address that should become platform admin when it signs up. In production the
   first user is *not* made admin automatically.
3. **Data source decision.** In production, sample data is off. A state with no live connector shows
   "no live source" instead of records. That is the honest default. You have two options:
   - Connect Surepass before launch (see [docs/07-integrations.md](07-integrations.md)), or
   - Run a **staging** site with `SAMPLE_DATA_ENABLED=true`. Every sample record stays labelled as
     sample data in the UI, the PDFs and the API.
4. **AI.** BhuVani runs on the built-in rules engine by default (`AI_ENABLED=false`). To turn on Gemini,
   follow [11-turn-on-gemini.md](11-turn-on-gemini.md).
5. **Operator details and legal pages.** The privacy policy, terms and contact pages show who runs the
   site from `SITE_OPERATOR_NAME`, `SITE_CONTACT_EMAIL`, `SITE_GRIEVANCE_OFFICER`, `SITE_ADDRESS` and
   `SITE_JURISDICTION`. India's DPDP Act expects a named contact for privacy grievances. The policy and
   terms text in `web/src/components/legal/LegalDoc.tsx` is a starting draft: have a lawyer review it,
   and change `LEGAL_UPDATED` whenever the wording changes.
6. **Translations.** The 12 Indian-language packs were machine-drafted. Have native speakers review the
   languages you launch with, using the review kit in [10-translation-review.md](10-translation-review.md).

Secrets are never typed into chat, committed to Git, or baked into images. They live in
`deploy/production.env` on the server (Route A) or in Secret Manager (Route B).

---

## Route A: one server with Docker Compose

### A1. Create the server

Any provider works (Google Compute Engine, AWS Lightsail, DigitalOcean, Hetzner, a local data centre).
Use Ubuntu 24.04 LTS with at least 2 vCPU, 4 GB RAM and 40 GB disk. Open ports 22, 80 and 443 only.

Install Docker:
```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER && newgrp docker
```

### A2. Point the domain at the server

Add a DNS **A record** for your domain with the server's public IP. Wait until
`dig +short propertycheck.example.in` prints that IP. Caddy needs this to get the certificate.

### A3. Get the code and fill in the settings

```bash
git clone https://github.com/prashant96pm/PropertyCheck-AI.git propertycheck && cd propertycheck
cp deploy/production.env.example deploy/production.env
chmod 600 deploy/production.env
nano deploy/production.env
```

Fill in `DOMAIN`, `BOOTSTRAP_ADMIN_EMAILS` and the `SITE_*` operator details. Generate each secret with `openssl rand -hex 32` and paste
it in for `POSTGRES_PASSWORD`, `JWT_SECRET` and `CRON_SECRET`. Leave the Surepass and AI lines empty for now.
`deploy/production.env` is gitignored, so it never leaves the server.

### A4. Start everything

```bash
docker compose -f docker-compose.prod.yml --env-file deploy/production.env up -d --build
docker compose -f docker-compose.prod.yml --env-file deploy/production.env ps
```

All services should show `running`, and `backend` and `web` should show `healthy` within about a minute.
The first build takes 5–10 minutes.

### A5. Check it

```bash
curl -s https://propertycheck.example.in/api/health
# {"status":"ok","database":true,"ai":"disabled","version":"3.0.0","environment":"production"}
```

Open the site, sign up with the admin email, and confirm you see the Admin menu.

### A6. Day-to-day

| Task | Command (from the `propertycheck` folder) |
|---|---|
| Logs | `docker compose -f docker-compose.prod.yml --env-file deploy/production.env logs -f backend` |
| Update to the latest code | `git pull && docker compose -f docker-compose.prod.yml --env-file deploy/production.env up -d --build` |
| Back up now | `docker compose -f docker-compose.prod.yml --env-file deploy/production.env exec backup /backup.sh once` |
| Run the watchlist check now | `docker compose -f docker-compose.prod.yml --env-file deploy/production.env exec backend ./docker-entrypoint.sh watch` |
| Restore a backup | See the top of `deploy/backup/restore.sh` |

Migrations run on their own when the backend starts. They take a database lock, so restarts and extra
instances never run them twice.

**Backups.** The `backup` service writes a `pg_dump` to `deploy/backups/` every night at 02:30 IST and keeps
14 days. A backup on the same disk does not survive losing the disk, so also copy that folder off the
server every day. Use rclone to Google Drive or S3, or your provider's disk snapshots. Test a restore
once before launch.

**Uploads and reports** live in the `storage` Docker volume. Include it in your snapshots.

---

## Route B: Google Cloud Run

You need the `gcloud` CLI signed in as a project owner (Cloud Shell has it already) and a Google Cloud
project with billing turned on. `deploy/gcp-setup.sh` does the setup. Each step skips what already
exists, so you can safely run it again.

### B1. One-time setup

```bash
git clone https://github.com/prashant96pm/PropertyCheck-AI.git propertycheck && cd propertycheck
export PROJECT=your-project-id
./deploy/gcp-setup.sh base
```

This creates:

- **APIs and image storage.** It enables the APIs and creates an Artifact Registry repository.
- **Service accounts**, each with only the access it needs:
  - `pc-backend` runs the API;
  - `pc-deployer` runs the builds;
  - `pc-scheduler` triggers the daily job.
- **Database.** A Cloud SQL Postgres 16 instance named `pc-db` with deletion protection, daily backups
  at 02:00 IST (14 kept) and 7 days of point-in-time recovery.
- **Secrets.** A random database password and a JWT secret, stored only in Secret Manager.
- **File storage.** A private Cloud Storage bucket for uploads and reports.

### B2. Deploy

```bash
ADMIN_EMAILS=you@example.com SITE_OPERATOR_NAME="Your Company Pvt Ltd" SITE_CONTACT_EMAIL=support@example.in \
  SITE_GRIEVANCE_OFFICER="Full Name" SITE_ADDRESS="Street, City, State PIN" SITE_JURISDICTION=Bengaluru \
  ./deploy/gcp-setup.sh deploy
```

Cloud Build runs these steps in order:

1. Builds the API image.
2. Runs database migrations as a one-off Cloud Run job. If a migration fails, the build stops before
   anything goes live.
3. Deploys `propertycheck-api` with the storage bucket mounted.
4. Deploys the `propertycheck-watch` job.
5. Builds the web image against the API's URL and deploys `propertycheck-web`.

The last lines of the output print the web URL (`https://propertycheck-web-….a.run.app`). The site works
on that URL straight away.

For a staging project with labelled sample data, add `SAMPLE_DATA=true` to the deploy command.

### B3. Schedule the watchlist check

```bash
./deploy/gcp-setup.sh schedule
```

This runs the watchlist re-check every day at 06:30 IST. Cloud Scheduler starts the job with its own
service account, so no shared secret is needed.

### B4. Your domain

Cloud Run's built-in domain mapping isn't offered in Mumbai, so the script puts a Google load balancer
with a managed certificate in front of the web service:

```bash
DOMAIN=propertycheck.example.in ./deploy/gcp-setup.sh domain
```

1. Add the DNS A record that the command prints.
2. Wait for the certificate to turn active. It takes 15–60 minutes after DNS resolves. Check with
   `gcloud compute ssl-certificates describe pc-cert --global`.
3. Redeploy so the API accepts the domain:
   `WEB_ORIGIN=https://propertycheck.example.in ADMIN_EMAILS=you@example.com ./deploy/gcp-setup.sh deploy`

### B5. Optional secrets

Add or rotate a secret like this. The value is asked for with hidden input, and it goes only to Secret Manager:
```bash
./deploy/gcp-setup.sh secret SUREPASS_API_TOKEN
./deploy/gcp-setup.sh secret GOOGLE_OAUTH_CLIENT_ID
```
Set non-secret Surepass settings (`SUREPASS_LAND_RECORD_PATH`, `SUREPASS_LAND_STATES`) in the Cloud Run
console under *Edit & deploy new revision → Variables*, or with `gcloud run services update --update-env-vars`.

### B6. Day-to-day

| Task | How |
|---|---|
| Deploy a new version | `./deploy/gcp-setup.sh deploy` (same variables as before) |
| Logs | Cloud Console → Cloud Run → service → Logs. Logs are JSON, so you can filter by `severity`. |
| Roll back | Cloud Run → service → Revisions → send 100% of traffic to the previous revision |
| Restore the database | Cloud SQL → `pc-db` → Backups → Restore, or *Clone* to a point in time |
| Run the watchlist check now | `gcloud run jobs execute propertycheck-watch --region asia-south1` |

---

## Health checks and monitoring

| Endpoint | Meaning | Use it for |
|---|---|---|
| `GET /api/health/live` | The API process is up. It makes no database call. | Container liveness (Docker `HEALTHCHECK`) |
| `GET /api/health` | The database answers. Returns **503** when it doesn't, plus the version and environment. | Uptime monitors, load balancers |

Point a free uptime monitor (UptimeRobot, Better Stack, or Google Cloud Monitoring uptime checks) at
`https://your-domain/api/health` and have it email you on failure.

## What production mode enforces

`ENVIRONMENT=production` is set by both routes. In production:

- **Secrets.** The API refuses to start without a random `JWT_SECRET` of at least 32 characters.
  `CRON_SECRET`, if set, must be at least 24 characters.
- **Cookies and HTTPS.** The API refuses to start unless `COOKIE_SECURE=true`, so session cookies are
  only sent over HTTPS. Responses carry HSTS.
- **No demo data.** Demo accounts and demo seeding are refused. The first user is not made admin; only
  `BOOTSTRAP_ADMIN_EMAILS` are.
- **Sample data is off** unless `SAMPLE_DATA_ENABLED=true`. When it is on, every sample record stays
  labelled.
- **Security headers.** Pages and API responses send `nosniff`, `X-Frame-Options: DENY`, a strict
  referrer policy and a permissions policy.
- **Private database.** Route A publishes no database port. Route B reaches the database only through
  the Cloud SQL connector.
- **JSON logs.** Logs are written one JSON object per line (`LOG_FORMAT=json`), ready for log search.

## Launch checklist

- [ ] Domain resolves and `https://…/api/health` returns `"status":"ok"`
- [ ] Admin email signs up and sees the Admin menu
- [ ] Data source decided (Surepass connected, or a staging site with labelled samples)
- [ ] A backup was taken **and restored once** to a scratch database
- [ ] Uptime monitor set on `/api/health`
- [ ] Watchlist schedule set (Route A: the `scheduler` service; Route B: `gcp-setup.sh schedule`)
- [ ] Translations reviewed for the languages you launch with
- [ ] `SITE_*` operator details set, so the privacy, terms and contact pages name you and your grievance officer
- [ ] Privacy policy and terms reviewed by a lawyer (draft text is in `web/src/components/legal/LegalDoc.tsx`)
- [ ] Google sign-in client ID set, if you want the Google button
- [ ] Search engines: submit `https://your-domain/sitemap.xml` in Google Search Console
