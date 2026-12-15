"""Bulk verification jobs (CSV upload / API)."""
import csv
import io
import logging
from datetime import datetime, timezone

from app.db import SessionLocal
from app.models import BulkJob
from app.services import analysis
from app.services import records as rs
from app.services.webhooks import dispatch

log = logging.getLogger("propertycheck.bulk")
REQUIRED = ("state", "district", "village", "survey_no")
MAX_ROWS = 1000


def parse_csv(content: bytes) -> list[dict]:
    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
    rows = []
    for row in reader:
        clean = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        rows.append(clean)
        if len(rows) > MAX_ROWS:
            raise ValueError(f"Maximum {MAX_ROWS} rows per job")
    if rows and not all(k in rows[0] for k in REQUIRED):
        raise ValueError(f"CSV must have columns: {', '.join(REQUIRED)} (optional: claimed_owner, reference)")
    return rows


def run_job(job_id: str) -> None:
    db = SessionLocal()
    try:
        job = db.get(BulkJob, job_id)
        job.status = "running"
        db.commit()
        results = []
        for i, row in enumerate(job.rows):
            try:
                q = rs.normalise_query(row["state"], row["district"], row["village"], row["survey_no"], row.get("taluk"))
                prop = rs.retrieve_property(db, q, job.user_id)
                ra = analysis.run_assessment(db, prop, job.user_id, use_ai=False)
                res = {"row": i + 1, "reference": row.get("reference"), "property_id": prop.id, "owner_of_record": prop.current_owner,
                       "risk_score": ra.score, "grade": ra.grade, "verdict": ra.verdict, "is_mock": prop.is_mock, "status": "ok"}
                if row.get("claimed_owner"):
                    v = analysis.verify_ownership(db, prop, row["claimed_owner"], job.user_id, job.org_id)
                    res["ownership"] = v.result
                results.append(res)
            except Exception as e:  # keep going; report per-row failures
                db.rollback()
                job = db.get(BulkJob, job_id)
                job.failed += 1
                results.append({"row": i + 1, "reference": row.get("reference"), "status": "error", "error": str(e)})
            job.processed = i + 1
            job.results = list(results)
            db.commit()
        job.status = "completed"
        job.finished_at = datetime.now(timezone.utc)
        db.commit()
        dispatch(db, job.org_id, "bulk_job.completed", {"job_id": job.id, "total": job.total, "failed": job.failed})
    except Exception:
        log.exception("Bulk job %s crashed", job_id)
        db.rollback()
        job = db.get(BulkJob, job_id)
        if job:
            job.status = "failed"
            db.commit()
    finally:
        db.close()


def results_csv(job: BulkJob) -> str:
    buf = io.StringIO()
    cols = ["row", "reference", "status", "property_id", "owner_of_record", "ownership", "risk_score", "grade", "verdict", "is_mock", "error"]
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    for r in job.results:
        w.writerow(r)
    return buf.getvalue()
