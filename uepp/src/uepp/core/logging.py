import logging
from contextlib import contextmanager
from contextvars import ContextVar
from logging.handlers import RotatingFileHandler
from pathlib import Path

# Their INFO lines are one per HTTP request, which buries everything else.
QUIET_LOGGERS = ("httpx", "httpx2", "uvicorn.access")
FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"
# The stage timer lines. They are printed to the terminal as they are, so this logger only feeds the file
# and the stage's trace.
TIMER = "uepp.timer"
# uvicorn's own logger does not pass its lines up to the root, so the file is added to it as well.
FILE_LOGGERS = ("", "uvicorn", TIMER)
# Collected per stage. The AI thread pools copy the context, so their lines land in the right stage
# even when two documents run at once.
_stage_lines: ContextVar[list[str] | None] = ContextVar("uepp_stage_lines", default=None)


class _StageCollector(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        lines = _stage_lines.get()
        # LangSmith's own warnings are about sending the trace, so they do not go into it.
        if lines is not None and not record.name.startswith("langsmith"):
            lines.append(self.format(record))


def configure_logging(log_file: Path | None = None) -> None:
    """Log to the terminal and, when a path is given, to that file too (10 files of 10 MB at most)."""
    logging.basicConfig(level=logging.INFO, format=FORMAT)
    for name in QUIET_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
    timer = logging.getLogger(TIMER)
    timer.setLevel(logging.INFO)
    timer.propagate = False
    for name in ("", TIMER):
        logger = logging.getLogger(name)
        if not any(isinstance(h, _StageCollector) for h in logger.handlers):
            collector = _StageCollector()
            collector.setFormatter(logging.Formatter(FORMAT))
            logger.addHandler(collector)
    if log_file:
        add_log_file(Path(log_file))


def add_log_file(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    target = str(path.resolve())
    for name in FILE_LOGGERS:
        logger = logging.getLogger(name)
        if any(getattr(h, "baseFilename", None) == target for h in logger.handlers):
            continue                          # already logging there
        handler = RotatingFileHandler(target, maxBytes=10 * 1024 * 1024, backupCount=10, encoding="utf-8")
        handler.setFormatter(logging.Formatter(FORMAT))
        logger.addHandler(handler)


@contextmanager
def collect_stage_logs():
    """The log lines written while the block runs, from any thread it starts."""
    lines: list[str] = []
    token = _stage_lines.set(lines)
    try:
        yield lines
    finally:
        _stage_lines.reset(token)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
