"""Public REST API for B2B integrations (X-API-Key)."""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field

from app.connectors.base import ConnectorError, NoLiveSourceError
from app.connectors.registry import coverage
from app.core.deps import ApiClient, require_scope
from app.db import get_db
from app.models import BulkJob, Property
from app.services import analysis, bulk
from app.services import records as rs
from app.services import reports as rsvc
from app.services.webhooks import dispatch
from sqlalchemy.orm import Session

router = APIRouter(prefix="/v1", tags=["public-api"])


class ParcelIn(BaseModel):
    state: str
    district: str
    village: str
    survey_no: str
    taluk: str | None = None
    record_types: list[str] | None = None


class VerifyIn(ParcelIn):
    claimed_owner: str = Field(min_length=2)


class BulkIn(BaseModel):
    parcels: list[dict] = Field(min_length=1, max_length=1000)


def _get(db, client, body: ParcelIn) -> Property:
    try:
        return rs.retrieve_property(db, rs.normalise_query(body.state, body.district, body.village, body.survey_no, body.taluk))
    except rs.RetrievalError as e:
        raise HTTPException(400, str(e))
    except NoLiveSourceError as e:
        raise HTTPException(422, str(e))
    except (ConnectorError, LookupError) as e:
        raise HTTPException(502, str(e))


@router.get("/coverage")
def api_coverage(client: ApiClient = Depends(require_scope("records:read"))):
    return {"states": coverage()}


@router.post("/records/retrieve")
def api_retrieve(body: ParcelIn, client: ApiClient = Depends(require_scope("records:read")), db: Session = Depends(get_db)):
    prop = _get(db, client, body)
    return {"property": rs.serialize_property(prop), "records": [rs.serialize_record(r) for r in rs.get_records(db, prop, body.record_types)]}


@router.post("/title-chain")
def api_title_chain(body: ParcelIn, years: int = 30, client: ApiClient = Depends(require_scope("records:read")), db: Session = Depends(get_db)):
    prop = _get(db, client, body)
    ror = next(iter(rs.get_records(db, prop, ["ROR"])), None)
    return {"property_id": prop.id, "is_mock": prop.is_mock, **analysis.analyse_title_chain(rs.get_transfers(db, prop), (ror.data or {}).get("owner") if ror else None, years),
            "encumbrances": [rs.serialize_encumbrance(e) for e in rs.get_encumbrances(db, prop)], "litigation": [rs.serialize_litigation(c) for c in rs.get_litigation(db, prop)]}


@router.post("/risk")
def api_risk(body: ParcelIn, client: ApiClient = Depends(require_scope("risk:read")), db: Session = Depends(get_db)):
    prop = _get(db, client, body)
    return analysis.serialize_assessment(analysis.run_assessment(db, prop, None, use_ai=False))


@router.post("/verify-owner")
def api_verify(body: VerifyIn, client: ApiClient = Depends(require_scope("verify:write")), db: Session = Depends(get_db)):
    prop = _get(db, client, body)
    v = analysis.verify_ownership(db, prop, body.claimed_owner, None, client.org.id)
    out = {"verification_id": v.id, "property_id": prop.id, "result": v.result, "match_score": v.match_score, **v.details}
    dispatch(db, client.org.id, "verification.completed", out)
    return out


@router.post("/reports")
def api_report(body: ParcelIn, client: ApiClient = Depends(require_scope("reports:write")), db: Session = Depends(get_db)):
    prop = _get(db, client, body)
    r = rsvc.generate_report(db, prop, None)
    token = rsvc.share(db, r)
    return {"report_id": r.id, "share_token": token, "pdf_path": f"/api/shared/{token}/pdf", **rsvc.serialize_report(r)}


@router.post("/bulk")
def api_bulk(body: BulkIn, background: BackgroundTasks, client: ApiClient = Depends(require_scope("bulk:write")), db: Session = Depends(get_db)):
    rows = [{k.lower(): str(v) for k, v in r.items()} for r in body.parcels]
    for r in rows:
        if not all(k in r for k in bulk.REQUIRED):
            raise HTTPException(400, f"Each parcel needs {bulk.REQUIRED}")
    job = BulkJob(org_id=client.org.id, rows=rows, total=len(rows))
    db.add(job)
    db.commit()
    background.add_task(bulk.run_job, job.id)
    return {"job_id": job.id, "status": job.status, "total": job.total}


@router.get("/bulk/{job_id}")
def api_bulk_status(job_id: str, client: ApiClient = Depends(require_scope("bulk:write")), db: Session = Depends(get_db)):
    j = db.get(BulkJob, job_id)
    if not j or j.org_id != client.org.id:
        raise HTTPException(404, "Job not found")
    return {"job_id": j.id, "status": j.status, "total": j.total, "processed": j.processed, "failed": j.failed, "results": j.results}
