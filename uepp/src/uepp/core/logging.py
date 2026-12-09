import logging

# Their INFO lines are one per HTTP request, which buries everything else.
QUIET_LOGGERS = ("httpx", "httpx2", "uvicorn.access")


def configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    for name in QUIET_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
