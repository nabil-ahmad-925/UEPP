"""Every AI step: ctx.ask_ai -> ask_model -> model.invoke.

Invalid output is retried once, then reported to the caller, who logs a processing gap.
A request the provider rejects (HTTP 400) is also asked once more and then reported, so one bad call does not end the
stage; ctx.ask_ai still fails the stage when many are rejected. Other provider errors (key, quota, connection after the
client's own retries and the fallback model) propagate, so the stage fails and can be resumed.
"""
import importlib
import json
from dataclasses import dataclass, field
from typing import Callable

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import Runnable
from openai import LengthFinishReasonError
from pydantic import BaseModel

from uepp.core.usage import add_tokens, answer_usage
from uepp.llm.prompts.common import BATCH_RULES


class InvalidOutput(Exception):
    pass


def _rejected_request_errors() -> tuple[type[BaseException], ...]:
    """The "bad request" (HTTP 400) error of each installed provider SDK."""
    errors = []
    for module in ("openai", "anthropic"):
        try:
            errors.append(importlib.import_module(module).BadRequestError)
        except (ImportError, AttributeError):
            pass
    return tuple(errors)


REJECTED_REQUEST = _rejected_request_errors()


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
    rejected: bool = False     # the provider refused the request itself; no answer was given
    usage: dict = field(default_factory=dict)   # model -> tokens, all attempts together
    traced: bool = True        # sent to LangSmith; the stage trace gets the tokens of the others
    reused: bool = False       # a saved answer to the same question (ingestion/answer_cache.py); no AI call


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
    error, rejected = None, False
    usage: dict = {}
    for _attempt in range(2):
        try:
            answer = model.invoke(messages, config={"run_name": step.name})   # <-- THE AI CALL
            counted = answer_usage(answer.get("raw")) if isinstance(answer, dict) else None
            if counted:
                add_tokens(usage.setdefault(counted[0], {}), counted[1])
        except LengthFinishReasonError:
            error, rejected = "the answer was cut off at max_tokens", False
            messages = [feedback_system(step, error), question]
            continue
        except REJECTED_REQUEST as exc:
            # Often a passing fault at the provider: the same question is sent again as it was.
            error, rejected = f"the provider rejected the request: {exc}"[:500], True
            continue
        rejected = False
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
        return StepResult(payload, parsed, usage=usage)
    return StepResult(payload, None, error, rejected, usage)
