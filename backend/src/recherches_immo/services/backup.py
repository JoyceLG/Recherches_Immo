"""Sauvegarde quotidienne de la base (pg_dump, format custom), avec rotation."""

import os
import subprocess
from datetime import datetime
from pathlib import Path

from sqlalchemy.engine import make_url

from recherches_immo.core.config import Settings, get_settings
from recherches_immo.core.logging import get_logger

log = get_logger(__name__)


def backup_database(settings: Settings | None = None) -> Path:
    settings = settings or get_settings()
    url = make_url(settings.database_url)
    target_dir = Path(settings.backup_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"immo-{datetime.now():%Y%m%d-%H%M}.dump"
    env = {**os.environ, "PGPASSWORD": url.password or ""}
    cmd = [
        "pg_dump",
        "--format=custom",
        "--no-owner",
        f"--file={target}",
        f"--host={url.host}",
        f"--port={url.port or 5432}",
        f"--username={url.username}",
        str(url.database),
    ]
    subprocess.run(cmd, env=env, check=True, capture_output=True, timeout=1800)  # noqa: S603
    dumps = sorted(target_dir.glob("immo-*.dump"))
    for old in dumps[: max(0, len(dumps) - settings.backup_keep)]:
        old.unlink(missing_ok=True)
    log.info("backup.done", file=str(target), size=target.stat().st_size)
    return target
