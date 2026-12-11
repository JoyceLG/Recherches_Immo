from datetime import UTC, datetime, timedelta
from typing import Any, ClassVar

import pytest
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from recherches_immo.connectors import registry
from recherches_immo.connectors.base import (
    CollectContext,
    CollectResult,
    Connector,
    ConnectorError,
    RawListing,
)
from recherches_immo.core.config import get_settings
from recherches_immo.core.db import get_sessionmaker
from recherches_immo.domain.enums import JobStatus, JobTrigger, SourceKind
from recherches_immo.domain.models import JobRequest, JobRun, Listing, Source
from recherches_immo.services.collect import due_sources, run_source
from recherches_immo.worker import scheduler
from tests.helpers import make_source


class _FakeConfig(BaseModel):
    mode: str = "ok"


class FakeConnector(Connector):
    key = "fake"
    kind = SourceKind.SCRAPER
    label = "Faux"
    description = "Pour les tests"
    config_model = _FakeConfig
    config: _FakeConfig
    calls: ClassVar[int] = 0

    def collect(self, ctx: CollectContext) -> CollectResult:
        FakeConnector.calls += 1
        if self.config.mode == "fail":
            raise ConnectorError("Site indisponible")
        if self.config.mode == "crash":
            raise RuntimeError("bug")
        warnings = ["1 carte ignorée"] if self.config.mode == "partial" else []
        return CollectResult(
            listings=[RawListing(external_id="a", price=100000), RawListing(external_id="b")],
            warnings=warnings,
        )


@pytest.fixture(autouse=True)
def _fake_connector(monkeypatch: pytest.MonkeyPatch) -> None:
    registry.all_connectors()  # charge les connecteurs intégrés
    monkeypatch.setitem(registry._REGISTRY, "fake", FakeConnector)
    FakeConnector.calls = 0


def _source(db: Session, mode: str = "ok", **kw: Any) -> Source:
    return make_source(db, connector="fake", config={"mode": mode}, **kw)


def test_successful_run(db: Session) -> None:
    source = _source(db)
    run = run_source(get_sessionmaker(), source.id)
    assert run.status == JobStatus.SUCCESS
    assert (run.items_found, run.items_new) == (2, 2)
    db.refresh(source)
    assert source.last_success_at is not None and source.last_error is None
    assert db.scalar(select(Listing).where(Listing.external_id == "a")) is not None

    run = run_source(get_sessionmaker(), source.id)
    assert (run.items_new, run.items_updated) == (0, 0)


def test_partial_run_keeps_warnings(db: Session) -> None:
    run = run_source(get_sessionmaker(), _source(db, "partial").id)
    assert run.status == JobStatus.PARTIAL
    assert run.message == "1 carte ignorée"


@pytest.mark.parametrize("mode", ["fail", "crash"])
def test_failures_auto_disable_source(db: Session, mode: str) -> None:
    source = _source(db, mode)
    for _ in range(get_settings().source_max_failures):
        run = run_source(get_sessionmaker(), source.id)
        assert run.status == JobStatus.FAILED
    db.refresh(source)
    assert source.enabled is False and source.auto_disabled is True
    assert source.last_error and (
        "Site indisponible" in source.last_error or "bug" in source.last_error
    )


def test_due_sources(db: Session) -> None:
    now = datetime.now(UTC)
    never = _source(db, code="jamais")
    recent = _source(db, code="recente", last_run_at=now - timedelta(minutes=10))
    old = _source(db, code="ancienne", last_run_at=now - timedelta(minutes=61))
    _source(db, code="inactive", enabled=False)
    due = {s.code for s in due_sources(db, now)}
    assert due == {never.code, old.code}
    assert recent.code not in due


def test_worker_processes_manual_requests_once(db: Session) -> None:
    source = _source(db, last_run_at=datetime.now(UTC))
    db.add_all([JobRequest(job="collect", source_id=source.id) for _ in range(2)])
    db.commit()
    assert scheduler.process_manual_requests() == 1
    assert FakeConnector.calls == 1
    run = db.scalars(select(JobRun)).one()
    assert run.trigger == JobTrigger.MANUAL
    assert scheduler.process_manual_requests() == 0


def test_worker_marks_interrupted_runs(db: Session) -> None:
    db.add(JobRun(job="collect", trigger=JobTrigger.SCHEDULE, status=JobStatus.RUNNING))
    db.commit()
    scheduler.mark_interrupted_runs()
    db.expire_all()
    assert db.scalars(select(JobRun)).one().status == JobStatus.FAILED
