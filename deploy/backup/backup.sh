#!/bin/sh
# Nightly pg_dump of the PropertyCheck database, kept for BACKUP_KEEP_DAYS days.
# Runs inside the "backup" service of docker-compose.prod.yml. Files land in ./deploy/backups on the host.
# Copy that folder off the server too (rclone, rsync, or your provider's snapshots): a backup on the
# same disk does not survive the loss of the disk.
set -eu
: "${PGHOST:=db}" "${PGUSER:=pc}" "${PGDATABASE:=propertycheck}" "${BACKUP_KEEP_DAYS:=14}" "${BACKUP_AT:=21:00}" "${BACKUP_DIR:=/backups}"
export PGHOST PGUSER PGDATABASE

dump() {
  ts=$(date -u +%Y%m%dT%H%M%SZ)
  out="$BACKUP_DIR/propertycheck-$ts.dump"
  pg_dump --format=custom --no-owner --file="$out.part" && mv "$out.part" "$out"
  echo "backup written: $out ($(du -h "$out" | cut -f1))"
  find "$BACKUP_DIR" -name 'propertycheck-*.dump' -mtime +"$BACKUP_KEEP_DAYS" -print -delete
}

if [ "${1:-}" = "once" ]; then dump; exit 0; fi

echo "backups every day at $BACKUP_AT UTC (02:30 IST by default), kept $BACKUP_KEEP_DAYS days"
while true; do
  now=$(date -u +%s)
  next=$(date -u -d "$(date -u +%Y-%m-%d) $BACKUP_AT" +%s)
  [ "$next" -le "$now" ] && next=$((next + 86400))
  sleep $((next - now))
  dump || echo "backup FAILED" >&2
done
