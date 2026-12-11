from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import ValidationError
from sqlalchemy import select

from recherches_immo.api.deps import AdminUser, CurrentUser, DbSession
from recherches_immo.connectors.base import ConnectorError
from recherches_immo.connectors.registry import all_connectors, get_connector
from recherches_immo.domain.models import JobRequest, Source
from recherches_immo.schemas.job import JobRequestOut, SourceTestResult
from recherches_immo.schemas.source import ConnectorInfo, SourceCreate, SourceOut, SourceUpdate
from recherches_immo.services.collect import JOB_COLLECT, trial_collect

router = APIRouter(prefix="/sources", tags=["sources"])


def _validated_config(connector: str, config: dict[str, Any]) -> dict[str, Any]:
    try:
        cls = get_connector(connector)
    except KeyError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    try:
        return cls.validate_config(config)
    except ValidationError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            [{"loc": ["config", *e["loc"]], "msg": e["msg"]} for e in exc.errors()],
        ) from exc


def _get(db: DbSession, source_id: int) -> Source:
    source = db.get(Source, source_id)
    if source is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Source introuvable.")
    return source


@router.get("/connectors", response_model=list[ConnectorInfo])
def list_connectors(_user: CurrentUser) -> list[ConnectorInfo]:
    return [
        ConnectorInfo(
            key=c.key,
            kind=c.kind,
            label=c.label,
            description=c.description,
            config_schema=c.config_model.model_json_schema(),
        )
        for c in all_connectors()
    ]


@router.get("", response_model=list[SourceOut])
def list_sources(db: DbSession, _user: CurrentUser) -> list[Source]:
    return list(db.scalars(select(Source).order_by(Source.kind, Source.name)))


@router.post("", response_model=SourceOut, status_code=status.HTTP_201_CREATED)
def create_source(body: SourceCreate, db: DbSession, _admin: AdminUser) -> Source:
    if db.scalar(select(Source.id).where(Source.code == body.code)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce code de source existe déjà.")
    data = body.model_dump()
    data["config"] = _validated_config(body.connector, body.config)
    if get_connector(body.connector).kind != body.kind:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Type de source incohérent.")
    source = Source(**data)
    db.add(source)
    db.commit()
    return source


@router.patch("/{source_id}", response_model=SourceOut)
def update_source(source_id: int, body: SourceUpdate, db: DbSession, _admin: AdminUser) -> Source:
    source = _get(db, source_id)
    changes = body.model_dump(exclude_unset=True)
    if "config" in changes and changes["config"] is not None:
        changes["config"] = _validated_config(source.connector, changes["config"])
    for key, value in changes.items():
        if value is not None or key in ("website", "notes"):
            setattr(source, key, value)
    if changes.get("enabled"):
        source.auto_disabled = False
        source.consecutive_failures = 0
    db.commit()
    return source


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_source(source_id: int, db: DbSession, _admin: AdminUser) -> None:
    db.delete(_get(db, source_id))
    db.commit()


@router.post("/{source_id}/run", response_model=JobRequestOut, status_code=status.HTTP_202_ACCEPTED)
def request_run(source_id: int, db: DbSession, user: CurrentUser) -> JobRequest:
    """Demande au worker de collecter cette source dès que possible."""
    source = _get(db, source_id)
    req = JobRequest(job=JOB_COLLECT, source_id=source.id, requested_by=user.id)
    db.add(req)
    db.commit()
    return req


@router.post("/{source_id}/test", response_model=SourceTestResult)
def test_source(source_id: int, db: DbSession, _admin: AdminUser) -> SourceTestResult:
    """Collecte d'essai, sans enregistrement, pour valider une configuration."""
    source = _get(db, source_id)
    try:
        result = trial_collect(db, source)
    except ConnectorError as exc:
        return SourceTestResult(ok=False, items=0, sample=[], message=str(exc))
    sample = [item.to_payload() for item in result.listings[:5]]
    for item in sample:
        item.pop("description", None)
    return SourceTestResult(
        ok=bool(result.listings),
        items=len(result.listings),
        sample=sample,
        message="\n".join(result.warnings)
        or (None if result.listings else "Aucune annonce trouvée."),
    )
