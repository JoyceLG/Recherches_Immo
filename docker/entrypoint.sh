#!/bin/sh
# Rôles : web (API + front), worker (collectes planifiées), cli (commandes d'administration).
set -e

wait_for_db() {
    python - <<'PY'
import sys, time
from sqlalchemy import create_engine, text
from recherches_immo.core.config import get_settings
engine = create_engine(get_settings().database_url)
for attempt in range(60):
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        sys.exit(0)
    except Exception as exc:  # noqa: BLE001
        print(f"En attente de la base de données ({exc.__class__.__name__})…", flush=True)
        time.sleep(2)
sys.exit("Base de données injoignable.")
PY
}

role="${1:-web}"
[ $# -gt 0 ] && shift

case "$role" in
    web)
        wait_for_db
        recherches-immo migrate
        recherches-immo seed
        exec uvicorn recherches_immo.api.app:create_app --factory \
            --host 0.0.0.0 --port 8000 --workers 1 \
            --proxy-headers --forwarded-allow-ips="${FORWARDED_ALLOW_IPS:-*}" \
            --no-server-header
        ;;
    worker)
        wait_for_db
        recherches-immo wait-schema
        exec python -m recherches_immo.worker
        ;;
    cli)
        exec recherches-immo "$@"
        ;;
    *)
        exec "$role" "$@"
        ;;
esac
