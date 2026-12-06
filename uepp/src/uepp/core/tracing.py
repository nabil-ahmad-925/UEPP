"""LangSmith setup. Tracing is a no-op unless LANGSMITH_TRACING and an API key are set."""
import os

from dotenv import load_dotenv
from langsmith import traceable as _traceable

from uepp.config.settings import get_settings


def configure_tracing() -> None:
    load_dotenv()  # exports provider and LangSmith keys from .env; existing variables win
    if get_settings().trace_mask:
        # Assigned, not defaulted: an existing "false" must not switch masking off.
        for name in ("LANGSMITH_HIDE_INPUTS", "LANGSMITH_HIDE_OUTPUTS",
                     "LANGCHAIN_HIDE_INPUTS", "LANGCHAIN_HIDE_OUTPUTS"):
            os.environ[name] = "true"


def _hide(_: object) -> dict:
    return {"masked": True}


def traceable(func):
    """@traceable with masking applied to function inputs and outputs when configured."""
    if get_settings().trace_mask:
        return _traceable(name=func.__qualname__, process_inputs=_hide, process_outputs=_hide)(func)
    return _traceable(name=func.__qualname__)(func)
