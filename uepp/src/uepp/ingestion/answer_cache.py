"""Reuse a valid AI answer when exactly the same question is asked again.

The key covers everything that shapes the answer: the tenant, the step, its instructions, the answer format,
the models it may use and the question itself. Change any of them and the question is asked again.
Only answers that passed the step's checks are kept, and a kept answer is checked again before it is reused.
"""
import json

from uepp.core.ids import sha256_bytes
from uepp.ingestion.chains.base import AIStep, InvalidOutput, StepResult

VERSION = 1   # raise to ignore every saved answer


def models_of(models_config: dict, step: str) -> list[str]:
    """The model of the step's tier and of every fallback tier after it."""
    names, tier = [], models_config["steps"][step]
    while tier:
        spec = models_config["tiers"][tier]
        names.append(spec["model"])
        tier = spec.get("fallback")
    return names


def answer_key(tenant: str, step: AIStep, models: list[str], payload: dict) -> str:
    question = [VERSION, tenant, step.name, step.system, step.schema.model_json_schema(), models, payload]
    return sha256_bytes(json.dumps(question, sort_keys=True, ensure_ascii=False, default=str).encode())


def reuse(step: AIStep, payload: dict, answer: dict) -> StepResult | None:
    """The saved answer as a result, or None when it no longer fits the format or the step's checks."""
    try:
        output = step.schema.model_validate(answer)
        step.validate(payload, output)
    except (InvalidOutput, ValueError):
        return None
    return StepResult(payload, output, reused=True)
