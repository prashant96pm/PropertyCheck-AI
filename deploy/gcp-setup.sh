#!/usr/bin/env bash
# One-time Google Cloud setup for PropertyCheck AI on Cloud Run. Run from Cloud Shell or any machine
# with gcloud signed in as a project owner. Every step skips what already exists, so re-running is safe.
#
#   PROJECT=my-project ./deploy/gcp-setup.sh base           # APIs, registry, database, bucket, secrets, accounts
#   PROJECT=my-project ./deploy/gcp-setup.sh deploy         # build and deploy (runs deploy/cloudbuild.yaml)
#   PROJECT=my-project ./deploy/gcp-setup.sh schedule       # daily watchlist re-check (after the first deploy)
#   PROJECT=my-project DOMAIN=app.example.in ./deploy/gcp-setup.sh domain   # HTTPS load balancer for your domain
#   PROJECT=my-project ./deploy/gcp-setup.sh secret SUREPASS_API_TOKEN      # add/rotate an optional secret (asks for the value)
#
# Settings (environment variables): PROJECT (required), REGION (asia-south1), DB_TIER (db-custom-1-3840),
# ADMIN_EMAILS, WEB_ORIGIN, SAMPLE_DATA (false), AI_ENABLED (false), and the site operator details
# SITE_OPERATOR_NAME, SITE_CONTACT_EMAIL, SITE_GRIEVANCE_OFFICER, SITE_ADDRESS, SITE_JURISDICTION.
set -euo pipefail

PROJECT="${PROJECT:?set PROJECT to your Google Cloud project id}"
REGION="${REGION:-asia-south1}"
DB_INSTANCE="${DB_INSTANCE:-pc-db}"
DB_TIER="${DB_TIER:-db-custom-1-3840}"
BUCKET="${BUCKET:-${PROJECT}-pc-storage}"
REPO=propertycheck
BACKEND_SA="pc-backend@${PROJECT}.iam.gserviceaccount.com"
DEPLOYER_SA="pc-deployer@${PROJECT}.iam.gserviceaccount.com"
SCHEDULER_SA="pc-scheduler@${PROJECT}.iam.gserviceaccount.com"
SQL_CONN="${PROJECT}:${REGION}:${DB_INSTANCE}"
G="gcloud --project=${PROJECT} --quiet"

exists() { "$@" >/dev/null 2>&1; }
say() { printf '\n== %s\n' "$*"; }
rand() { openssl rand -hex 32; }

add_secret() {  # name, value (from stdin when value is "-")
  local name="$1" value="$2"
  if ! exists $G secrets describe "$name"; then
    $G secrets create "$name" --replication-policy=user-managed --locations="$REGION"
  fi
  if [ "$value" = "-" ]; then $G secrets versions add "$name" --data-file=-; else printf '%s' "$value" | $G secrets versions add "$name" --data-file=-; fi
  $G secrets add-iam-policy-binding "$name" --member="serviceAccount:${BACKEND_SA}" --role=roles/secretmanager.secretAccessor >/dev/null
}

base() {
  say "Enabling APIs"
  $G services enable run.googleapis.com sqladmin.googleapis.com artifactregistry.googleapis.com cloudbuild.googleapis.com \
    secretmanager.googleapis.com cloudscheduler.googleapis.com storage.googleapis.com aiplatform.googleapis.com compute.googleapis.com

  say "Artifact Registry repository"
  exists $G artifacts repositories describe "$REPO" --location="$REGION" ||
    $G artifacts repositories create "$REPO" --repository-format=docker --location="$REGION"

  say "Service accounts"
  for sa in pc-backend pc-deployer pc-scheduler; do
    exists $G iam service-accounts describe "${sa}@${PROJECT}.iam.gserviceaccount.com" ||
      $G iam service-accounts create "$sa" --display-name="PropertyCheck ${sa#pc-}"
  done
  for role in roles/cloudsql.client roles/aiplatform.user roles/logging.logWriter; do
    $G projects add-iam-policy-binding "$PROJECT" --member="serviceAccount:${BACKEND_SA}" --role="$role" --condition=None >/dev/null
  done
  for role in roles/run.admin roles/artifactregistry.writer roles/logging.logWriter roles/storage.objectViewer; do
    $G projects add-iam-policy-binding "$PROJECT" --member="serviceAccount:${DEPLOYER_SA}" --role="$role" --condition=None >/dev/null
  done
  $G iam service-accounts add-iam-policy-binding "$BACKEND_SA" --member="serviceAccount:${DEPLOYER_SA}" --role=roles/iam.serviceAccountUser >/dev/null

  say "Cloud SQL (PostgreSQL 16) with daily backups and point-in-time recovery"
  if ! exists $G sql instances describe "$DB_INSTANCE"; then
    # Backups start at 20:30 UTC = 02:00 IST. 14 daily backups and 7 days of transaction logs are kept.
    $G sql instances create "$DB_INSTANCE" --database-version=POSTGRES_16 --edition=ENTERPRISE --tier="$DB_TIER" \
      --region="$REGION" --availability-type=zonal --storage-type=SSD --storage-size=10 --storage-auto-increase \
      --backup-start-time=20:30 --enable-point-in-time-recovery --retained-backups-count=14 --retained-transaction-log-days=7 \
      --maintenance-window-day=SUN --maintenance-window-hour=21 --deletion-protection
  fi
  exists $G sql databases describe propertycheck --instance="$DB_INSTANCE" || $G sql databases create propertycheck --instance="$DB_INSTANCE"

  if ! exists $G secrets describe pc-database-url; then
    local pw; pw="$(rand)"
    exists $G sql users describe pc --instance="$DB_INSTANCE" && $G sql users set-password pc --instance="$DB_INSTANCE" --password="$pw" ||
      $G sql users create pc --instance="$DB_INSTANCE" --password="$pw"
    add_secret pc-database-url "postgresql+psycopg://pc:${pw}@/propertycheck?host=/cloudsql/${SQL_CONN}"
  fi
  exists $G secrets describe pc-jwt-secret || add_secret pc-jwt-secret "$(rand)"

  say "Storage bucket for uploads and reports (private)"
  exists $G storage buckets describe "gs://${BUCKET}" ||
    $G storage buckets create "gs://${BUCKET}" --location="$REGION" --uniform-bucket-level-access --public-access-prevention
  $G storage buckets add-iam-policy-binding "gs://${BUCKET}" --member="serviceAccount:${BACKEND_SA}" --role=roles/storage.objectAdmin >/dev/null

  say "Done. Next: PROJECT=${PROJECT} $0 deploy"
}

deploy() {
  local tag; tag="$(git rev-parse --short HEAD 2>/dev/null || date +%Y%m%d%H%M)"
  $G builds submit --region="$REGION" --config deploy/cloudbuild.yaml --service-account="projects/${PROJECT}/serviceAccounts/${DEPLOYER_SA}" \
    --substitutions="^;^_REGION=${REGION};_SQL_INSTANCE=${SQL_CONN};_BACKEND_SA=${BACKEND_SA};_BUCKET=${BUCKET};_TAG=${tag};_ADMIN_EMAILS=${ADMIN_EMAILS:-};_WEB_ORIGIN=${WEB_ORIGIN:-};_SAMPLE_DATA=${SAMPLE_DATA:-false};_AI_ENABLED=${AI_ENABLED:-false};_SITE_OPERATOR=${SITE_OPERATOR_NAME:-};_SITE_EMAIL=${SITE_CONTACT_EMAIL:-};_SITE_GRIEVANCE_OFFICER=${SITE_GRIEVANCE_OFFICER:-};_SITE_ADDRESS=${SITE_ADDRESS:-};_SITE_JURISDICTION=${SITE_JURISDICTION:-}" .
}

schedule() {
  say "Daily watchlist re-check at 06:30 IST"
  $G run jobs add-iam-policy-binding propertycheck-watch --region="$REGION" --member="serviceAccount:${SCHEDULER_SA}" --role=roles/run.invoker >/dev/null
  local uri="https://run.googleapis.com/v2/projects/${PROJECT}/locations/${REGION}/jobs/propertycheck-watch:run"
  if exists $G scheduler jobs describe pc-watch --location="$REGION"; then
    $G scheduler jobs update http pc-watch --location="$REGION" --schedule="30 6 * * *" --time-zone="Asia/Kolkata" --uri="$uri"
  else
    $G scheduler jobs create http pc-watch --location="$REGION" --schedule="30 6 * * *" --time-zone="Asia/Kolkata" \
      --uri="$uri" --http-method=POST --oauth-service-account-email="$SCHEDULER_SA"
  fi
}

domain() {
  local domain="${DOMAIN:?set DOMAIN, e.g. app.example.in}"
  say "HTTPS load balancer for ${domain} in front of propertycheck-web"
  exists $G compute addresses describe pc-ip --global || $G compute addresses create pc-ip --global
  exists $G compute network-endpoint-groups describe pc-web-neg --region="$REGION" ||
    $G compute network-endpoint-groups create pc-web-neg --region="$REGION" --network-endpoint-type=serverless --cloud-run-service=propertycheck-web
  if ! exists $G compute backend-services describe pc-web-backend --global; then
    $G compute backend-services create pc-web-backend --global --load-balancing-scheme=EXTERNAL_MANAGED
    $G compute backend-services add-backend pc-web-backend --global --network-endpoint-group=pc-web-neg --network-endpoint-group-region="$REGION"
  fi
  exists $G compute url-maps describe pc-url-map --global || $G compute url-maps create pc-url-map --global --default-service=pc-web-backend
  exists $G compute ssl-certificates describe pc-cert --global || $G compute ssl-certificates create pc-cert --global --domains="$domain"
  exists $G compute target-https-proxies describe pc-https-proxy --global ||
    $G compute target-https-proxies create pc-https-proxy --global --url-map=pc-url-map --ssl-certificates=pc-cert
  exists $G compute forwarding-rules describe pc-https --global ||
    $G compute forwarding-rules create pc-https --global --load-balancing-scheme=EXTERNAL_MANAGED --address=pc-ip --target-https-proxy=pc-https-proxy --ports=443
  # Plain http on port 80 redirects to https.
  if ! exists $G compute url-maps describe pc-http-redirect --global; then
    printf 'name: pc-http-redirect\ndefaultUrlRedirect:\n  redirectResponseCode: MOVED_PERMANENTLY_DEFAULT\n  httpsRedirect: true\n' |
      $G compute url-maps import pc-http-redirect --global --source=/dev/stdin
  fi
  exists $G compute target-http-proxies describe pc-http-proxy --global ||
    $G compute target-http-proxies create pc-http-proxy --global --url-map=pc-http-redirect
  exists $G compute forwarding-rules describe pc-http --global ||
    $G compute forwarding-rules create pc-http --global --load-balancing-scheme=EXTERNAL_MANAGED --address=pc-ip --target-http-proxy=pc-http-proxy --ports=80
  local ip; ip="$($G compute addresses describe pc-ip --global --format='value(address)')"
  say "Add a DNS A record: ${domain} -> ${ip}. The certificate turns ACTIVE 15-60 minutes after DNS resolves."
  echo "Then redeploy with WEB_ORIGIN=https://${domain} so the API accepts that origin."
}

secret() {
  local env="${1:?usage: $0 secret ENV_NAME (e.g. SUREPASS_API_TOKEN, GOOGLE_OAUTH_CLIENT_ID)}"
  local name; name="pc-$(echo "$env" | tr '[:upper:]_' '[:lower:]-')"
  read -r -s -p "Value for ${env} (input hidden): " value; echo
  [ -n "$value" ] || { echo "empty value, nothing changed"; exit 1; }
  printf '%s' "$value" | add_secret "$name" -
  $G run services update propertycheck-api --region="$REGION" --update-secrets="${env}=${name}:latest"
  $G run jobs update propertycheck-watch --region="$REGION" --update-secrets="${env}=${name}:latest"
  echo "${env} is set from Secret Manager (${name}) on the API and the watchlist job."
}

case "${1:-}" in
  base) base ;;
  deploy) deploy ;;
  schedule) schedule ;;
  domain) domain ;;
  secret) shift; secret "$@" ;;
  *) sed -n '2,13p' "$0"; exit 1 ;;
esac
