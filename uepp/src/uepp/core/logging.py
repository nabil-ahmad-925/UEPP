import logging
import time
from contextlib import contextmanager


def configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)


@contextmanager
def timed(log: logging.Logger, label: str):
    """Logs the start and the duration of a block, also when it raises."""
    start = time.perf_counter()
    log.info("TIMING start  %s", label)
    try:
        yield
    finally:
        log.info("TIMING end    %s: %.2f s", label, time.perf_counter() - start)
