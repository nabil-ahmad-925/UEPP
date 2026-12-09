"""Ask about many items in one call.

A passage that several items share is sent once per call. An item the batch answers badly, or not at
all, is asked again on its own, so a bad batch loses nothing.
"""
from uepp.ingestion.chains.base import AIStep, InvalidOutput, StepResult
from uepp.ingestion.context import StageContext


def chunked(items: list, size: int) -> list[list]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def ask_in_batches(ctx: StageContext, single: AIStep, batch: AIStep, payloads: list[dict], subject: str,
                   size: int) -> list[StepResult]:
    """Like ctx.ask_ai(single, ...), with `size` items per call. Results are in the order of `payloads`."""
    if size <= 1 or len(payloads) <= 1:
        return ctx.ask_ai(single, payloads, subject)
    unique = {p[subject]: p for p in payloads}
    # Items that use the same passages go into the same call, so those passages are sent once.
    ordered = sorted(unique.values(), key=lambda p: sorted(share_passages(p, {})[1]))
    batches = [build_batch(chunk, subject) for chunk in chunked(ordered, size)]

    results: dict[str, StepResult] = {}
    # Gaps are only recorded for the one-at-a-time retry, which is the last attempt.
    for answer in ctx.ask_ai(batch, batches, "batch_id", record_gaps=False):
        for output in answer.output.results if answer.output else []:
            payload = unique.get(getattr(output, subject))
            if payload and is_valid(single, payload, output):
                results[payload[subject]] = StepResult(payload, output)

    unanswered = [p for key, p in unique.items() if key not in results]
    for result in ctx.ask_ai(single, unanswered, subject):
        results[result.input[subject]] = result
    return [results[p[subject]] for p in payloads]


def is_valid(step: AIStep, payload: dict, output) -> bool:
    try:
        step.validate(payload, output)
    except InvalidOutput:
        return False
    return True


def build_batch(payloads: list[dict], subject: str) -> dict:
    passages: dict[str, str] = {}
    items = []
    for payload in payloads:
        item, found = share_passages(payload, passages)
        items.append(item)
    return {"batch_id": payloads[0][subject], "passages": passages, "items": items}


def share_passages(value, passages: dict[str, str]):
    """A copy of `value` with each `sources` list reduced to node ids. Returns (copy, the ids it uses)."""
    used: set[str] = set()

    def strip(item):
        if not isinstance(item, dict):
            return item
        copy = {}
        for key, inner in item.items():
            if key == "sources":
                for source in inner:
                    passages[source["node_id"]] = source["text"]
                    used.add(source["node_id"])
                copy[key] = [source["node_id"] for source in inner]
            else:
                copy[key] = strip(inner)
        return copy

    return strip(value), used
