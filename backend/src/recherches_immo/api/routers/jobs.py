from fastapi import APIRouter, Query
from sqlalchemy import select

from recherches_immo.api.deps import CurrentUser, DbSession
from recherches_immo.domain.models import JobRequest, JobRun
from recherches_immo.schemas.job import JobRequestOut, JobRunOut

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("/runs", response_model=list[JobRunOut])
def list_runs(
    db: DbSession,
    _user: CurrentUser,
    source_id: int | None = None,
    limit: int = Query(default=50, ge=1, le=500),
) -> list[JobRun]:
    stmt = select(JobRun).order_by(JobRun.started_at.desc()).limit(limit)
    if source_id is not None:
        stmt = stmt.where(JobRun.source_id == source_id)
    return list(db.scalars(stmt))


@router.get("/pending", response_model=list[JobRequestOut])
def list_pending(db: DbSession, _user: CurrentUser) -> list[JobRequest]:
    return list(
        db.scalars(
            select(JobRequest)
            .where(JobRequest.picked_at.is_(None))
            .order_by(JobRequest.requested_at)
        )
    )
