from datetime import datetime

from pydantic import BaseModel, Field

from recherches_immo.schemas.common import ORMModel
from recherches_immo.schemas.criteria import NotifySettings, SearchCriteria


class SearchOut(ORMModel):
    id: int
    name: str
    owner_id: int | None
    active: bool
    criteria: SearchCriteria
    check_interval_minutes: int
    source_ids: list[int] | None
    notify: NotifySettings
    last_checked_at: datetime | None
    created_at: datetime
    updated_at: datetime


class SearchCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    active: bool = True
    criteria: SearchCriteria
    check_interval_minutes: int = Field(default=120, ge=15, le=10080)
    source_ids: list[int] | None = None
    notify: NotifySettings = NotifySettings()


class SearchUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    active: bool | None = None
    criteria: SearchCriteria | None = None
    check_interval_minutes: int | None = Field(default=None, ge=15, le=10080)
    source_ids: list[int] | None = None
    notify: NotifySettings | None = None
