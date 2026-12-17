"""Every AI step: ctx.ask_ai -> ask_model -> model.invoke.

Invalid output is retried once, then reported to the caller, who logs a processing gap.
Provider errors propagate so the stage fails and can be resumed.
"""
import json
from dataclasses import dataclass
from typing import Callable

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import Runnable
from openai import LengthFinishReasonError
from pydantic import BaseModel

from uepp.llm.prompts.common import BATCH_RULES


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


def batch_of(step: AIStep, name: str, schema: type[BaseModel]) -> AIStep:
    """The same question about many items. Each answer is checked afterwards with the single step's rules."""
    def validate(payload: dict, out: BaseModel) -> None:
        require(out.results, "the answer has no results")

    return AIStep(name, schema, step.system + BATCH_RULES, validate)


def feedback_system(step: AIStep, error: str) -> SystemMessage:
    """The same instructions, plus what was wrong with the last answer, so the retry is not a blind repeat."""
    return SystemMessage(
        f"{step.system}\n\nYour previous answer was rejected: {error[:500]}\n"
        "Answer the same question again. Copy every quote exactly from the text, character for character, "
        "and use only the ids you were given.")


def ask_model(step: AIStep, model: Runnable, payload: dict) -> StepResult:
    """Ask the model one question. A bad answer is asked for once more, with the reason it was rejected."""
    question = HumanMessage(json.dumps(payload, ensure_ascii=False))
    messages = [SystemMessage(step.system), question]
    error = None
    for _attempt in range(2):
        try:
            answer = model.invoke(messages, config={"run_name": step.name})   # <-- THE AI CALL
        except LengthFinishReasonError:
            error = "the answer was cut off at max_tokens"
            messages = [feedback_system(step, error), question]
            continue
        parsed = answer.get("parsed")
        if parsed is None:
            error = f"no parsable output: {answer.get('parsing_error')}"
            messages = [feedback_system(step, error), question]
            continue
        try:
            step.validate(payload, parsed)
        except InvalidOutput as exc:
            error = str(exc)
            messages = [feedback_system(step, error), question]
            continue
        return StepResult(payload, parsed)
    return StepResult(payload, None, error)
