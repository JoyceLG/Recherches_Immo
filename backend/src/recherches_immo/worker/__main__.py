"""Point d'entrée du worker : python -m recherches_immo.worker"""

import signal
import sys
from types import FrameType

from recherches_immo.core.logging import configure_logging, get_logger
from recherches_immo.worker.scheduler import build_scheduler, mark_interrupted_runs


def main() -> None:
    configure_logging()
    log = get_logger("worker")
    mark_interrupted_runs()
    scheduler = build_scheduler()

    def _stop(signum: int, _frame: FrameType | None) -> None:
        log.info("worker.stop", signal=signum)
        scheduler.shutdown(wait=False)
        sys.exit(0)

    signal.signal(signal.SIGTERM, _stop)
    log.info("worker.start")
    scheduler.start()


if __name__ == "__main__":
    main()
