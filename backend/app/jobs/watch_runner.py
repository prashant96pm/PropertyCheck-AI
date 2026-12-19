"""Run due watchlist re-checks (and settle open official-copy orders) once and exit. Schedule it with cron, Cloud Scheduler + Cloud Run Jobs, etc."""
import json

from app.db import SessionLocal
from app.services.official_copies import poll_open
from app.services.watch import run_due_checks


def main() -> None:
    with SessionLocal() as db:
        print(json.dumps({**run_due_checks(db), "official_copies": poll_open(db)}))


if __name__ == "__main__":
    main()
