"""Run due watchlist re-checks once and exit. Schedule it with cron, Cloud Scheduler + Cloud Run Jobs, etc."""
import json

from app.db import SessionLocal
from app.services.watch import run_due_checks


def main() -> None:
    with SessionLocal() as db:
        print(json.dumps(run_due_checks(db)))


if __name__ == "__main__":
    main()
