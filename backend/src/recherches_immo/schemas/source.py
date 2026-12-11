from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from recherches_immo.domain.enums import SourceKind
from recherches_immo.schemas.common import ORMModel


class SourceOut(ORMModel):
    id: int
    code: str
    name: str
    kind: SourceKind
    connector: str
    website: str | None
    enabled: bool
    interval_minutes: int
    config: dict[str, Any]
    notes: str | None
    last_run_at: datetime | None
    last_success_at: datetime | None
    last_error: str | None
    consecutive_failures: int
    auto_disabled: bool


class SourceCreate(BaseModel):
    code: str = Field(pattern=r"^[a-z0-9_]{2,64}$")
    name: str = Field(min_length=1, max_length=120)
    kind: SourceKind
    connector: str
    website: str | None = Field(default=None, max_length=255)
    enabled: bool = False
    interval_minutes: int = Field(default=240, ge=15, le=10080)
    config: dict[str, Any] = {}
    notes: str | None = None


class SourceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    website: str | None = Field(default=None, max_length=255)
    enabled: bool | None = None
    interval_minutes: int | None = Field(default=None, ge=15, le=10080)
    config: dict[str, Any] | None = None
    notes: str | None = None


class ConnectorInfo(BaseModel):
    key: str
    kind: SourceKind
    label: str
    description: str
    config_schema: dict[str, Any]
