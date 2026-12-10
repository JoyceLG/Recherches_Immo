from datetime import datetime

from pydantic import BaseModel

from recherches_immo.domain.enums import JobStatus, JobTrigger
from recherches_immo.schemas.common import ORMModel


class JobRunOut(ORMModel):
    id: int
    job: str
    source_id: int | None
    trigger: JobTrigger
    status: JobStatus
    started_at: datetime
    finished_at: datetime | None
    items_found: int
    items_new: int
    items_updated: int
    message: str | None


class JobRequestOut(ORMModel):
    id: int
    job: str
    source_id: int | None
    requested_at: datetime


class SourceTestResult(BaseModel):
    ok: bool
    items: int
    sample: list[dict[str, object]]
    message: str | None = None
