"""Runs the stages in order.

run_ingestion -> run_stage -> run_<name>_stage -> process_<name>, then store_<name>

The result, the gaps and stage_done are saved in one transaction, so a failed run resumes at that stage.
Stage 1 (register) happens at upload, in services/document_service.py.
"""
import logging
import time
import uuid

from langsmith import trace
from sqlalchemy.orm import Session

from uepp.repositories.documents import select_document
from uepp.repositories.gaps import save_gaps
from uepp.repositories.models import IngestionRun
from uepp.repositories.runs import (
    select_run, update_run_claim, update_run_failed, update_run_released, update_stage_done,
)
from uepp.core.errors import Conflict, NotFound
from uepp.core.ids import make_id
from uepp.core.logging import TIMER, collect_stage_logs, get_logger
from uepp.core.tenant import Scope, ownership
from uepp.core.tracing import attach_log, attach_usage
from uepp.ingestion.context import Services, StageContext
from uepp.ingestion.stages.stage2_segment import process_segment, store_segment
from uepp.ingestion.stages.stage3a_concepts import process_concepts, store_concepts
from uepp.ingestion.stages.stage3b_tag import process_tags, store_tags
from uepp.ingestion.stages.stage3c_queue import process_queue
from uepp.ingestion.stages.stage4_pairs import process_pairs, store_pairs
from uepp.ingestion.stages.stage5_relationships import process_relationships, store_relationships
from uepp.ingestion.stages.stage6_finalize import process_finalize
from uepp.schemas.enums import RunStatus, Stage

log = get_logger(__name__)

STAGE_NAMES = {
    Stage.SEGMENT: "segment", Stage.CONCEPTS: "concepts", Stage.TAG: "tag", Stage.QUEUE: "queue",
    Stage.PAIRS: "pairs", Stage.RELATIONSHIPS: "relationships", Stage.FINALIZE: "finalize",
}

def remaining_stages(stage_done: str | None) -> list[Stage]:
    """The stages after the last one that was completed."""
    done = Stage(stage_done) if stage_done else Stage.REGISTER
    stages = list(Stage)
    return stages[stages.index(done) + 1 :]


def run_ingestion(services: Services, scope: Scope, run_id: str, *, force: bool = False,
                  stop_after: str | None = None) -> IngestionRun:
    """Run or resume a document from the first stage not yet done."""
    run = get_run(services, scope, run_id)
    if run.status == RunStatus.COMPLETE:
        return run 

    run = claim_run(services, run, force)
    document = get_document(services, run)
    for stage in remaining_stages(run.stage_done):
        run_stage(StageContext(services, document, run, stage))
        if stage == stop_after:
            release_run(services, run)
            break
    return get_run(services, scope, run_id)


def get_run(services: Services, scope: Scope, run_id: str) -> IngestionRun:
    with services.db.session() as session:
        run = select_run(session, scope, run_id)
    if not run:
        raise NotFound("Run not found")
    return run


def claim_run(services: Services, run: IngestionRun, force: bool) -> IngestionRun:
    """Mark the run as ours, so that no other worker processes it at the same time."""
    token = uuid.uuid4().hex
    stale_minutes = services.config.ingestion["run"]["stale_after_minutes"]
    with services.db.session() as session:
        claimed = update_run_claim(session, run.tenant_id, run.run_id, token, stale_minutes, force)
    if not claimed:
        raise Conflict("The run is already in progress")
    return claimed


def get_document(services: Services, run: IngestionRun) -> dict:
    with services.db.session() as session:
        return select_document(session, Scope(run.tenant_id), run.document_id)


def release_run(services: Services, run: IngestionRun) -> None:
    with services.db.session() as session:
        update_run_released(session, run.tenant_id, run.run_id, run.claim_token)


def run_stage(ctx: StageContext) -> None:
    """Run one stage, and record the failure if it raises."""
    try:
        log.debug("run %s: stage %s", ctx.run.run_id, ctx.stage)
        start = time.perf_counter()
        db_start = ctx.services.db.seconds, ctx.services.db.sessions
        # Each stage is its own LangSmith trace: one trace for a whole document passes LangSmith's 100,000-run limit.
        # The stage's log lines go on its trace too, the error ones included.
        with trace(trace_name(ctx), "chain", parent="ignore",
                   metadata={"run_id": ctx.run.run_id, "document_id": ctx.run.document_id,
                             "document": document_name(ctx.document), "stage": ctx.stage},
                   tags=[f"run:{ctx.run.run_id}", f"stage:{ctx.stage}"]) as stage_trace, \
                collect_stage_logs() as lines:
            try:
                dispatch_stage(ctx)
                print_stage_time(ctx, start, db_start)
            except Exception:
                log.exception("run %s failed at stage %s", ctx.run.run_id, ctx.stage)
                raise
            finally:
                attach_usage(stage_trace, ctx.usage, ctx.config.models["provider"])
                attach_log(stage_trace, lines)
    except Exception as exc:
        mark_failed(ctx, exc)
        raise


def document_name(document: dict) -> str:
    """The manual's short name, else its title without the .pdf."""
    name = document.get("short_name") or document.get("title") or str(document.get("document_id"))
    return name[:-4] if name.lower().endswith(".pdf") else name


def trace_name(ctx: StageContext) -> str:
    """The stage trace's name in LangSmith: <manual>_<stage>, e.g. "HDM_concepts"."""
    return f"{document_name(ctx.document)}_{STAGE_NAMES.get(ctx.stage, ctx.stage)}"


def dispatch_stage(ctx: StageContext) -> None:
    if ctx.stage == Stage.SEGMENT:
        run_segment_stage(ctx)
    elif ctx.stage == Stage.CONCEPTS:
        run_concepts_stage(ctx)
    elif ctx.stage == Stage.TAG:
        run_tag_stage(ctx)
    elif ctx.stage == Stage.QUEUE:
        run_queue_stage(ctx)
    elif ctx.stage == Stage.PAIRS:
        run_pairs_stage(ctx)
    elif ctx.stage == Stage.RELATIONSHIPS:
        run_relationships_stage(ctx)
    elif ctx.stage == Stage.FINALIZE:
        run_finalize_stage(ctx)


def run_segment_stage(ctx: StageContext) -> None:
    result = process_segment(ctx)
    with ctx.services.db.session() as session:
        store_segment(session, ctx, result)
        finish_stage(session, ctx)


def run_concepts_stage(ctx: StageContext) -> None:
    result = process_concepts(ctx)
    with ctx.services.db.session() as session:
        store_concepts(session, ctx, result)
        finish_stage(session, ctx)


def run_tag_stage(ctx: StageContext) -> None:
    result = process_tags(ctx)
    with ctx.services.db.session() as session:
        store_tags(session, ctx, result)
        finish_stage(session, ctx)


def run_queue_stage(ctx: StageContext) -> None:
    process_queue(ctx)
    with ctx.services.db.session() as session:
        finish_stage(session, ctx)


def run_pairs_stage(ctx: StageContext) -> None:
    rows = process_pairs(ctx)
    with ctx.services.db.session() as session:
        store_pairs(session, ctx, rows)
        finish_stage(session, ctx)


def run_relationships_stage(ctx: StageContext) -> None:
    result = process_relationships(ctx)
    with ctx.services.db.session() as session:
        store_relationships(session, ctx, result)
        finish_stage(session, ctx)


def run_finalize_stage(ctx: StageContext) -> None:
    process_finalize(ctx)
    with ctx.services.db.session() as session:
        finish_stage(session, ctx)


def print_stage_time(ctx: StageContext, start: float, db_start: tuple[float, int]) -> None:
    """A stage's total time and where it went. print, not log, so that the lines start with the marks."""
    stage, total = ctx.stage, time.perf_counter() - start
    bar = ("=" if stage == Stage.QUEUE else "$") * 20
    timer = logging.getLogger(TIMER)            # the log file and the stage's trace get the same lines
    for line in [f"{bar} {STAGE_NAMES[stage]} stage total time: {total:.2f} s {bar}",
                 *stage_breakdown(ctx, total, db_start)]:
        print(line, flush=True)
        timer.info(line)
    log.info("run %s stage %s: %.1f s", ctx.run.run_id, STAGE_NAMES[stage], total)


def stage_breakdown(ctx: StageContext, total: float, db_start: tuple[float, int]) -> list[str]:
    """Lines saying how many seconds went to the database, to waiting for the AI, and to everything else.

    AI steps of one stage may run at the same time, so their seconds can add up to more than the total.
    """
    db = ctx.services.db
    db_seconds, sessions = db.seconds - db_start[0], db.sessions - db_start[1]
    ai = {k[3:]: v for k, v in ctx.times.items() if k.startswith("ai:")}
    work = {k: v for k, v in ctx.times.items() if not k.startswith("ai:")}
    ai_seconds = sum(v[1] for v in ai.values())
    lines = [f"    database: {db_seconds:.1f} s in {sessions} sessions | AI questions: {ai_seconds:.1f} s"
             f" (may overlap) | rest: code, waiting, search copy"]
    tokens: dict[str, list[int]] = {}
    for (step, _model), entry in ctx.usage.items():
        count = tokens.setdefault(step, [0, 0])
        count[0] += entry["tokens"].get("input_tokens", 0)
        count[1] += entry["tokens"].get("output_tokens", 0)
    for name, (calls, seconds) in sorted(ai.items(), key=lambda kv: -kv[1][1]):
        used = f"  tokens in {tokens[name][0]:,} out {tokens[name][1]:,}" if name in tokens else ""
        lines.append(f"    ai   {name:34s} {calls:5d} calls  {seconds:7.1f} s{used}")
    for name, (calls, seconds) in sorted(work.items(), key=lambda kv: -kv[1][1]):
        lines.append(f"    work {name:34s} {calls:5d} x      {seconds:7.1f} s")
    return lines


def finish_stage(session: Session, ctx: StageContext) -> None:
    """Called inside the stage's transaction, after its rows are written."""
    store_gaps(session, ctx)
    mark_stage_done(session, ctx)


def store_gaps(session: Session, ctx: StageContext) -> None:
    run_id, document = ctx.run.run_id, ctx.document
    rows = [{
        "gap_id": make_id(run_id, g.kind, g.step if g.kind == "invalid_ai_output" else "", g.subject_id),
        **ownership(document), "document_id": document["document_id"],
        "stage": g.stage, "step": g.step, "kind": g.kind, "subject_id": g.subject_id, "detail": g.detail,
    } for g in ctx.gaps]
    save_gaps(session, ctx.tenant, rows, update=False)


def mark_stage_done(session: Session, ctx: StageContext) -> None:
    status = RunStatus.COMPLETE if ctx.stage == Stage.FINALIZE else RunStatus.RUNNING
    if not update_stage_done(session, ctx.tenant, ctx.run.run_id, ctx.run.claim_token, ctx.stage, status):
        raise Conflict("The run was taken over by another worker")


def mark_failed(ctx: StageContext, exc: Exception) -> None:
    error = f"{type(exc).__name__}: {exc}"
    with ctx.services.db.session() as session:
        update_run_failed(session, ctx.tenant, ctx.run.run_id, ctx.run.claim_token, ctx.stage, error)
