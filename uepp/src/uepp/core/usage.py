"""Token counts of AI calls, added up per step and model.

LangSmith gets only a sample of the calls, so its cost is a sample too. The counts here cover every call,
and the stage trace gets the tokens of the calls it did not see (core/tracing.attach_usage).
"""


def add_tokens(total: dict, usage: dict) -> None:
    """Add one usage record (input_tokens, output_tokens, ... and their *_details) into total, in place."""
    for key, value in usage.items():
        if isinstance(value, dict):
            add_tokens(total.setdefault(key, {}), value)
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            total[key] = total.get(key, 0) + value


def answer_usage(raw) -> tuple[str, dict] | None:
    """(model, tokens) of one model answer, or None when the answer does not say."""
    usage = getattr(raw, "usage_metadata", None)
    if not usage:
        return None
    model = (getattr(raw, "response_metadata", None) or {}).get("model_name") or "unknown"
    return model, dict(usage)
