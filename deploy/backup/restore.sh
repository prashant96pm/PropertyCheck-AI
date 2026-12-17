#!/bin/sh
# Restore a backup made by backup.sh. This REPLACES the current database contents.
#   docker compose -f docker-compose.prod.yml --env-file deploy/production.env stop backend web
#   docker compose -f docker-compose.prod.yml --env-file deploy/production.env run --rm backup /restore.sh /backups/propertycheck-<time>.dump
#   docker compose -f docker-compose.prod.yml --env-file deploy/production.env start backend web
set -eu
file="${1:?usage: restore.sh /backups/propertycheck-<time>.dump}"
: "${PGHOST:=db}" "${PGUSER:=pc}" "${PGDATABASE:=propertycheck}"
export PGHOST PGUSER PGDATABASE
echo "restoring $file into $PGDATABASE on $PGHOST"
pg_restore --clean --if-exists --no-owner --dbname="$PGDATABASE" "$file"
echo "restore finished"
