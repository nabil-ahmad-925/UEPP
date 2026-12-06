"""Every AI step: ctx.ask_ai -> ask_model -> model.invoke.

Invalid output is retried once, then reported to the caller, who logs a processing gap.
Provider errors propagate so the stage fails and can be resumed.
"""
import json
from dataclasses import dataclass
from typing import Callable

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import Runnable
from pydantic import BaseModel


class InvalidOutput(Exception):
    pass


@dataclass(frozen=True)
class AIStep:
    name: str
    schema: type[BaseModel]
    system: str
    validate: Callable[[dict, BaseModel], None]  # raises InvalidOutput


@dataclass
class StepResult:
    input: dict
    output: BaseModel | None
    error: str | None = None


def require(condition: object, message: str) -> None:
    if not condition:
        raise InvalidOutput(message)


def ask_model(step: AIStep, model: Runnable, payload: dict) -> StepResult:
    """Ask the model one question. A bad answer is asked for once more."""
    messages = [SystemMessage(step.system), HumanMessage(json.dumps(payload, ensure_ascii=False))]
    error = None
    for _attempt in range(2):
        answer = model.invoke(messages, config={"run_name": step.name})   # <-- THE AI CALL
        parsed = answer.get("parsed")
        if parsed is None:
            error = f"no parsable output: {answer.get('parsing_error')}"
            continue
        try:
            step.validate(payload, parsed)
        except InvalidOutput as exc:
            error = str(exc)
            continue
        return StepResult(payload, parsed)
    return StepResult(payload, None, error)
