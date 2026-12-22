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


LOG_LIMIT = 100_000   # characters of log per stage trace; the full log is in the log file


def attach_log(run, lines: list[str]) -> None:
    """Put a stage's log lines on its trace, as metadata: masking hides inputs and outputs, not metadata.

    The lines hold ids, counts, timings and errors, not document text.
    """
    if run is None or not lines or not hasattr(run, "add_metadata"):
        return
    text = "\n".join(lines)
    if len(text) > LOG_LIMIT:
        text = "... (earlier lines are in the log file)\n" + text[-LOG_LIMIT:]
    run.add_metadata({"log": text, "log_lines": len(lines)})


def attach_usage(run, usage: dict[tuple[str, str], dict], provider: str) -> None:
    """Make the stage trace's cost the cost of every AI call, not just of the sampled ones.

    For each step and model, the tokens of the calls that were not traced go on one extra LLM run under the
    stage. LangSmith prices it by the model name, as it prices the traced calls, so the stage cost adds up
    to the real cost. The stage also gets every step's totals as metadata.
    """
    from langsmith.utils import tracing_is_enabled

    if run is None or not usage or not hasattr(run, "create_child"):
        return
    totals = {}
    for (step, model), entry in sorted(usage.items()):
        tokens = entry["tokens"]
        totals[f"{step} | {model}"] = {"calls": entry["calls"], "input_tokens": tokens.get("input_tokens", 0),
                                       "output_tokens": tokens.get("output_tokens", 0)}
        if not entry["untraced_calls"] or not tracing_is_enabled():
            continue
        calls = entry["untraced_calls"]
        child = run.create_child(f"{step}: tokens of {calls} untraced calls", "llm",
                                 inputs={"untraced_calls": calls},
                                 extra={"metadata": {"ls_model_name": model, "ls_provider": provider,
                                                     "untraced_calls": calls}})
        child.set(usage_metadata=_usage_fields(entry["untraced_tokens"]))
        child.end(outputs={"untraced_calls": calls})
        child.post()
    run.add_metadata({"ai_usage": totals})


def _usage_fields(tokens: dict) -> dict:
    allowed = ("input_tokens", "output_tokens", "total_tokens", "input_token_details", "output_token_details")
    return {k: v for k, v in tokens.items() if k in allowed}
