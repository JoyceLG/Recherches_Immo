"""Exécution d'une collecte : connecteur → stockage → journal → état de la source."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from recherches_immo.connectors.base import CollectContext, CollectResult, ConnectorError
from recherches_immo.connectors.registry import get_connector
from recherches_immo.core.config import Settings, get_settings
from recherches_immo.core.logging import get_logger
from recherches_immo.domain.enums import JobStatus, JobTrigger
from recherches_immo.domain.models import JobRun, Source
from recherches_immo.pipeline.ingest import ingest_listings, is_message_processed, record_messages

log = get_logger(__name__)

JOB_COLLECT = "collect"


def run_source(
    session_factory: sessionmaker[Session],
    source_id: int,
    trigger: JobTrigger = JobTrigger.SCHEDULE,
    settings: Settings | None = None,
) -> JobRun:
    settings = settings or get_settings()
    with session_factory() as session:
        source = session.get(Source, source_id)
        if source is None:
            raise ValueError(f"Source {source_id} introuvable")
        run = JobRun(
            job=JOB_COLLECT,
            source_id=source.id,
            trigger=trigger,
            status=JobStatus.RUNNING,
            started_at=datetime.now(UTC),
        )
        session.add(run)
        session.commit()
        run_id, code = run.id, source.code
        connector_key, config = source.connector, dict(source.config or {})

    log.info("collect.start", source=code, trigger=trigger.value)
    result: CollectResult | None = None
    error: str | None = None
    try:
        connector = get_connector(connector_key)(config)
        with session_factory() as lookup:
            ctx = CollectContext(
                settings=settings,
                source_code=code,
                is_message_processed=lambda mid: is_message_processed(lookup, mid),
            )
            result = connector.collect(ctx)
    except ConnectorError as exc:
        error = str(exc)
    except Exception as exc:
        log.exception("collect.crash", source=code)
        error = f"{type(exc).__name__}: {exc}"

    with session_factory() as session:
        run = session.get_one(JobRun, run_id)
        source = session.get_one(Source, source_id)
        now = datetime.now(UTC)
        source.last_run_at = now
        if result is not None:
            stats = ingest_listings(session, source_id, result.listings, now=now)
            record_messages(session, source_id, result.messages)
            run.items_found, run.items_new, run.items_updated = (
                stats.found,
                stats.new,
                stats.updated,
            )
            run.status = JobStatus.PARTIAL if result.warnings else JobStatus.SUCCESS
            run.message = "\n".join(result.warnings)[:4000] or None
            source.last_success_at = now
            source.last_error = None
            source.consecutive_failures = 0
        else:
            run.status = JobStatus.FAILED
            run.message = (error or "Erreur inconnue")[:4000]
            source.last_error = run.message
            source.consecutive_failures += 1
            if source.consecutive_failures >= settings.source_max_failures and source.enabled:
                source.enabled = False
                source.auto_disabled = True
                log.warning("collect.auto_disabled", source=code)
        run.finished_at = now
        session.commit()
        log.info(
            "collect.end",
            source=code,
            status=run.status.value,
            found=run.items_found,
            new=run.items_new,
            updated=run.items_updated,
        )
        session.refresh(run)
        session.expunge(run)
        return run


def trial_collect(
    session: Session, source: Source, settings: Settings | None = None
) -> CollectResult:
    """Collecte d'essai (une page, quelques e-mails), sans rien enregistrer."""
    settings = settings or get_settings()
    connector = get_connector(source.connector)(dict(source.config or {}))
    ctx = CollectContext(
        settings=settings,
        source_code=source.code,
        dry_run=True,
        is_message_processed=lambda _mid: False,
    )
    return connector.collect(ctx)


def due_sources(session: Session, now: datetime | None = None) -> list[Source]:
    now = now or datetime.now(UTC)
    sources = session.scalars(select(Source).where(Source.enabled.is_(True))).all()
    return [
        s
        for s in sources
        if s.last_run_at is None or (now - s.last_run_at).total_seconds() >= s.interval_minutes * 60
    ]
