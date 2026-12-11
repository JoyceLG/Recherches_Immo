"""Planificateur du worker.

Les fréquences sont stockées en base (sources.interval_minutes) : une tâche « tick » vérifie chaque
minute ce qui est dû et traite les demandes manuelles. Une seule exécution à la fois, pour rester
sobre en mémoire sur le NAS.
"""

from datetime import UTC, datetime

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select, update

from recherches_immo.core.config import get_settings
from recherches_immo.core.db import get_sessionmaker
from recherches_immo.core.logging import get_logger
from recherches_immo.domain.enums import JobStatus, JobTrigger
from recherches_immo.domain.models import JobRequest, JobRun
from recherches_immo.services.backup import backup_database
from recherches_immo.services.collect import JOB_COLLECT, due_sources, run_source
from recherches_immo.services.properties import run_processing

log = get_logger(__name__)


def process_manual_requests() -> int:
    factory = get_sessionmaker()
    with factory() as session:
        requests = session.scalars(
            select(JobRequest)
            .where(JobRequest.picked_at.is_(None))
            .order_by(JobRequest.requested_at)
        ).all()
        todo: list[int] = []
        for req in requests:
            req.picked_at = datetime.now(UTC)
            if req.job == JOB_COLLECT and req.source_id is not None and req.source_id not in todo:
                todo.append(req.source_id)
        session.commit()
    for source_id in todo:
        run_source(factory, source_id, trigger=JobTrigger.MANUAL)
    return len(todo)


def run_due_sources() -> int:
    factory = get_sessionmaker()
    with factory() as session:
        ids = [s.id for s in due_sources(session)]
    for source_id in ids:
        run_source(factory, source_id, trigger=JobTrigger.SCHEDULE)
    return len(ids)


def tick() -> None:
    try:
        process_manual_requests()
        run_due_sources()
    except Exception:
        log.exception("worker.tick_failed")
    try:
        # Annonces nouvelles ou modifiées → biens et recherches (aussitôt après les collectes).
        run_processing(get_sessionmaker())
    except Exception:
        log.exception("worker.processing_failed")


def mark_interrupted_runs() -> None:
    """Au démarrage : les exécutions restées « en cours » ont été interrompues (redémarrage)."""
    with get_sessionmaker()() as session:
        session.execute(
            update(JobRun)
            .where(JobRun.status == JobStatus.RUNNING)
            .values(
                status=JobStatus.FAILED,
                finished_at=datetime.now(UTC),
                message="Interrompu (redémarrage du worker).",
            )
        )
        session.commit()


def backup_job() -> None:
    try:
        backup_database()
    except Exception:
        log.exception("backup.failed")


def build_scheduler() -> BlockingScheduler:
    settings = get_settings()
    scheduler = BlockingScheduler(
        timezone=settings.timezone,
        job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": 300},
        executors={"default": {"type": "threadpool", "max_workers": 1}},
    )
    scheduler.add_job(tick, "interval", minutes=1, id="tick", next_run_time=datetime.now(UTC))
    scheduler.add_job(backup_job, CronTrigger(hour=settings.backup_hour, minute=17), id="backup")
    return scheduler
