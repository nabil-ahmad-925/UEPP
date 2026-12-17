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
from uepp.ingestion.chains.base import AIStep, StepResult, ask_model
from uepp.llm.embeddings import Embedder
from uepp.llm.factory import ConfigLLMFactory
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

    def gap(self, step: str, kind: str, subject_id: str, detail: str) -> None:
        self.gaps.append(Gap(self.stage, step, kind, subject_id, detail[:1000]))

    def ask_ai(self, step: AIStep, payloads: list[dict], subject: str, record_gaps: bool = True) -> list[StepResult]:
        """Ask the model about every payload. Answers that stay invalid become processing gaps."""
        if not payloads:
            return []
        model = self.services.llm.structured(step.name, step.schema)
        # Several questions at a time. Like Python's ThreadPoolExecutor, but threads keep the tracing context.
        start = time.perf_counter()
        with ContextThreadPoolExecutor(max_workers=self.config.models["batch_concurrency"]) as pool:
            traced = self.config.ingestion.get("tracing", {}).get("ai_calls_per_step", 25)
            results = list(pool.map(partial(ask_traced, step, model, traced), list(enumerate(payloads))))   # same order as payloads
        self.add_time(f"ai:{step.name}", time.perf_counter() - start, len(payloads))

        if record_gaps:
            for result in results:
                if result.output is None:
                    self.gap(step.name, "invalid_ai_output", str(result.input[subject]), result.error or "invalid output")
        return results


def ask_traced(step: AIStep, model, traced: int, numbered: tuple[int, dict]) -> StepResult:
    """Ask one question. Only the first `traced` questions of a step are sent to LangSmith.

    A document makes thousands of questions per step, and LangSmith stops a trace at 100,000 runs.
    """
    index, payload = numbered
    if index < traced:
        return ask_model(step, model, payload)
    with tracing_context(enabled=False):
        return ask_model(step, model, payload)
