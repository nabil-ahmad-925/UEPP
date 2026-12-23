import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import partial

from langchain_core.runnables.config import ContextThreadPoolExecutor
from langsmith import tracing_context

from uepp.config.settings import AppConfig, Settings
from uepp.core.db import Database
from uepp.core.storage import Storage
from uepp.core.tenant import Scope
from uepp.core.usage import add_tokens
from uepp.ingestion import answer_cache
from uepp.ingestion.chains.base import AIStep, StepResult, ask_model
from uepp.llm.embeddings import Embedder
from uepp.llm.factory import ConfigLLMFactory
from uepp.repositories.answer_cache import save_answers, select_answers
from uepp.repositories.models import IngestionRun
from uepp.schemas.ingestion import Gap
from uepp.tools.bm25_paradedb import BM25Index


@dataclass
class Services:
    settings: Settings
    config: AppConfig
    db: Database
    storage: Storage
    llm: ConfigLLMFactory
    embedder: Embedder
    bm25: BM25Index


@dataclass
class StageContext:
    """One stage of one run: what it works on, and the gaps it found."""

    services: Services
    document: dict
    run: IngestionRun
    stage: str
    gaps: list[Gap] = field(default_factory=list)
    resolved_references: list[str] = field(default_factory=list)   # gap subjects that now have a link
    times: dict[str, list] = field(default_factory=dict)   # label -> [calls, seconds]: the stage timer
    # (step, model) -> {"calls", "untraced_calls", "tokens", "untraced_tokens"}: what the AI questions used
    usage: dict[tuple[str, str], dict] = field(default_factory=dict)
    trace_slots: int | None = None    # AI questions this stage may still send to LangSmith
    _time_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    @property
    def tenant(self) -> str:
        return self.document["tenant_id"]

    @property
    def scope(self) -> Scope:
        return Scope.for_document(self.document)

    @property
    def config(self) -> AppConfig:
        return self.services.config

    def add_time(self, label: str, seconds: float, calls: int = 1) -> None:
        with self._time_lock:
            entry = self.times.setdefault(label, [0, 0.0])
            entry[0] += calls
            entry[1] += seconds

    @contextmanager
    def timed(self, label: str):
        """Time a block of work for the stage timer. Use "ai:<step>" for AI questions."""
        start = time.perf_counter()
        try:
            yield
        finally:
            self.add_time(label, time.perf_counter() - start)

    def reuse_answers(self, step: AIStep, payloads: list[dict], results: list) -> list[str] | None:
        """Fill `results` with saved answers to the same questions. Returns the questions' keys (None: cache off)."""
        if not self.config.models.get("answer_cache", False):
            return None
        models = answer_cache.models_of(self.config.models, step.name)
        keys = [answer_cache.answer_key(self.tenant, step, models, p) for p in payloads]
        with self.services.db.session() as session:
            saved = select_answers(session, self.tenant, list(set(keys)))
        for i, key in enumerate(keys):
            if key in saved:
                results[i] = answer_cache.reuse(step, payloads[i], saved[key])
        reused = sum(1 for r in results if r is not None)
        if reused:
            self.add_time(f"answers reused: {step.name}", 0.0, reused)
        return keys

    def keep_answers(self, step: AIStep, answered: list[tuple[str, StepResult]]) -> None:
        rows = {key: {"cache_key": key, "tenant_id": self.tenant, "document_id": self.document["document_id"],
                      "step": step.name, "model": ",".join(sorted(r.usage)) or "unknown",
                      "answer": r.output.model_dump(mode="json")}
                for key, r in answered if r.output is not None}
        if rows:
            with self.services.db.session() as session:
                save_answers(session, list(rows.values()))


    def take_trace_slots(self, wanted: int) -> int:
        """How many of these questions may go to LangSmith. A stage sends at most ai_calls_per_stage in all."""
        with self._time_lock:
            if self.trace_slots is None:
                self.trace_slots = self.config.ingestion.get("tracing", {}).get("ai_calls_per_stage", 25)
            taken = min(wanted, self.trace_slots)
            self.trace_slots -= taken
            return taken

    def add_usage(self, step: str, results: list[StepResult]) -> None:
        with self._time_lock:
            for result in results:
                for model, tokens in result.usage.items():
                    entry = self.usage.setdefault((step, model), {"calls": 0, "untraced_calls": 0,
                                                                  "tokens": {}, "untraced_tokens": {}})
                    entry["calls"] += 1
                    add_tokens(entry["tokens"], tokens)
                    if not result.traced:
                        entry["untraced_calls"] += 1
                        add_tokens(entry["untraced_tokens"], tokens)

    def gap(self, step: str, kind: str, subject_id: str, detail: str) -> None:
        self.gaps.append(Gap(self.stage, step, kind, subject_id, detail[:1000]))

    def ask_ai(self, step: AIStep, payloads: list[dict], subject: str, record_gaps: bool = True) -> list[StepResult]:
        """Ask the model about every payload. Answers that stay invalid become processing gaps."""
        if not payloads:
            return []
        results: list[StepResult | None] = [None] * len(payloads)
        keys = self.reuse_answers(step, payloads, results)
        asked = [i for i, result in enumerate(results) if result is None]
        if asked:
            model = self.services.llm.structured(step.name, step.schema)
            # Several questions at a time. Like Python's ThreadPoolExecutor, but threads keep the tracing context.
            start = time.perf_counter()
            traced = self.take_trace_slots(len(asked))
            # Answers are saved every so often while the step runs, so a stage that stops halfway keeps them.
            saver = _AnswerSaver(self, step, keys)

            def ask(numbered: tuple[int, dict]) -> StepResult:
                result = ask_traced(step, model, traced, numbered)
                saver.add(asked[numbered[0]], result)
                return result

            try:
                with ContextThreadPoolExecutor(max_workers=self.config.models["batch_concurrency"]) as pool:
                    answers = list(pool.map(ask, list(enumerate(payloads[i] for i in asked))))
            finally:
                saver.flush()
            for i, answer in zip(asked, answers):
                results[i] = answer
            self.add_time(f"ai:{step.name}", time.perf_counter() - start, len(asked))
            self.add_usage(step.name, answers)

        # A few rejected requests are passing faults and become gaps below. Many mean the requests themselves are wrong
        # (a setting, the schema, the model), and the stage stops so it can be fixed and resumed.
        rejected = [r for r in results if r.rejected]
        allowed = max(2, int(len(payloads) * self.config.models.get("max_rejected_share", 0.05)))
        if len(rejected) > allowed:
            raise RuntimeError(f"{step.name}: the provider rejected {len(rejected)} of {len(payloads)} requests; "
                               f"first: {rejected[0].error}")

        if record_gaps:
            for result in results:
                if result.output is None:
                    self.gap(step.name, "invalid_ai_output", str(result.input[subject]), result.error or "invalid output")
        return results


def ask_traced(step: AIStep, model, traced: int, numbered: tuple[int, dict]) -> StepResult:
    """Ask one question. Only the first `traced` questions are sent to LangSmith (see take_trace_slots).

    A document makes thousands of questions per step, and LangSmith stops a trace at 100,000 runs.
    """
    index, payload = numbered
    if index < traced:
        return ask_model(step, model, payload)
    with tracing_context(enabled=False):
        result = ask_model(step, model, payload)
    result.traced = False
    return result


class _AnswerSaver:
    """Collects a step's valid answers from the worker threads and saves them in groups."""

    EVERY = 200

    def __init__(self, ctx: "StageContext", step: AIStep, keys: list[str] | None):
        self.ctx, self.step, self.keys = ctx, step, keys
        self.waiting: list[tuple[str, StepResult]] = []
        self.lock = threading.Lock()

    def add(self, index: int, result: StepResult) -> None:
        if self.keys is None or result.output is None:
            return
        with self.lock:
            self.waiting.append((self.keys[index], result))
            if len(self.waiting) < self.EVERY:
                return
            ready, self.waiting = self.waiting, []
        self.ctx.keep_answers(self.step, ready)

    def flush(self) -> None:
        with self.lock:
            ready, self.waiting = self.waiting, []
        if ready:
            self.ctx.keep_answers(self.step, ready)
