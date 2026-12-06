from dataclasses import dataclass, field
from functools import partial

from langchain_core.runnables.config import ContextThreadPoolExecutor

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

    @property
    def tenant(self) -> str:
        return self.document["tenant_id"]

    @property
    def scope(self) -> Scope:
        return Scope.for_document(self.document)

    @property
    def config(self) -> AppConfig:
        return self.services.config

    def gap(self, step: str, kind: str, subject_id: str, detail: str) -> None:
        self.gaps.append(Gap(self.stage, step, kind, subject_id, detail[:1000]))

    def ask_ai(self, step: AIStep, payloads: list[dict], subject: str, record_gaps: bool = True) -> list[StepResult]:
        """Ask the model about every payload. Answers that stay invalid become processing gaps."""
        if not payloads:
            return []
        model = self.services.llm.structured(step.name, step.schema)
        # Several questions at a time. Like Python's ThreadPoolExecutor, but threads keep the tracing context.
        with ContextThreadPoolExecutor(max_workers=self.config.models["batch_concurrency"]) as pool:
            results = list(pool.map(partial(ask_model, step, model), payloads))   # same order as payloads

        if record_gaps:
            for result in results:
                if result.output is None:
                    self.gap(step.name, "invalid_ai_output", str(result.input[subject]), result.error or "invalid output")
        return results
