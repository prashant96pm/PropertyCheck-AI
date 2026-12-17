#!/bin/sh
# Container start-up for the API.
#   RUN_MIGRATIONS=true (default)  run `alembic upgrade head` first. Safe with several instances:
#                                  migrations hold a Postgres advisory lock.
#   SEED_DEMO_DATA=true            load the labelled sample dataset (never in production).
#   WEB_CONCURRENCY=N              uvicorn worker processes (default 2).
# Pass a command (e.g. `migrate`, `watch`, `seed`) to run a one-off task instead of the server.
set -e

case "$1" in
  migrate) exec alembic upgrade head ;;
  watch)   exec python -m app.jobs.watch_runner ;;
  seed)    exec python -m app.seed ;;
  "")      ;;
  *)       exec "$@" ;;
esac

if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
  alembic upgrade head
fi
if [ "${SEED_DEMO_DATA:-false}" = "true" ]; then
  if [ "${ENVIRONMENT:-development}" = "production" ]; then
    echo "SEED_DEMO_DATA is ignored in production" >&2
  else
    python -m app.seed
  fi
fi

log_args=""
[ "${LOG_FORMAT:-text}" = "json" ] && log_args="--log-config log-config.json"
# shellcheck disable=SC2086
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" \
  --workers "${WEB_CONCURRENCY:-2}" --proxy-headers --forwarded-allow-ips='*' --no-server-header $log_args
