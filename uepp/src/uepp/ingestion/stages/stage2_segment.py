"""Stage 2: segment into nodes, classify requirements, build indexes (steps 5 to 18)."""
import json
from dataclasses import dataclass

from langchain_core.runnables.config import ContextThreadPoolExecutor
from sqlalchemy.orm import Session

from uepp.repositories.clauses import save_authority_models, save_clauses
from uepp.repositories.plans import save_plans, select_plans
from uepp.repositories.nodes import save_nodes, save_pages, save_repairs, update_bm25_synced, update_embeddings
from uepp.core.ids import make_id, sha256_bytes
from uepp.core.tracing import traceable
from uepp.core.tenant import ownership
from uepp.ingestion.chains.base import StepResult
from uepp.ingestion.batching import ask_in_batches
from uepp.ingestion.chains import check_rule_wording, classify_node_role, discover_authority_model, plan_concepts
from uepp.ingestion.batching import chunked
from uepp.ingestion.context import StageContext
from uepp.schemas.enums import AuthorityStatus, ExtractionMethod, GapKind, NodeKind, Step
from uepp.schemas.ingestion import Entry, NodeDraft, Page, Plan, TableNote
from uepp.schemas.llm.plan_concepts import PageConceptsOutput
from uepp.schemas.rows import AuthorityModelRow, ClauseRow, PageRow, RepairRow, SourceNodeRow
from uepp.services import classification_service as classification
from uepp.services import index_service
from uepp.services.date_service import inherit_missing_dates
from uepp.services.analysis_service import analysis_level
from uepp.services.pdf_service import extract_pages
from uepp.services.concept_plan_service import page_payloads, planning_entries, spans_from_answers, table_notes
from uepp.services.segmentation_service import build_nodes, possible_text_tables
from uepp.services.skip_service import describe, pages_to_skip
from uepp.services.text_service import (
    cell_spans, explicit_references, modal_words, repair_text, style_spans, table_json, text_of,
)


@dataclass
class SegmentResult:
    pages: list[dict]
    nodes: list[dict]
    repairs: list[dict]
    clauses: list[dict]
    authority: dict
    embeddings: list[tuple[str, list[float]]]


def process_segment(ctx: StageContext) -> SegmentResult:
    pages = read_pdf(ctx)
    skipped = skip_pages(ctx, pages)
    inherit_dates(ctx, pages, skipped)
    page_rows = build_page_rows(ctx, pages, skipped)
    plan = plan_nodes(ctx, [p for p in pages if p.pdf_page not in skipped])
    with ctx.timed("build nodes"):
        nodes, repairs = build_node_rows(ctx, plan)
    add_section_details(ctx, nodes)
    # Independent of each other (the authority input uses node text, never roles), so asked at the same time.
    with ContextThreadPoolExecutor(max_workers=2) as pool:
        roles_job = pool.submit(add_roles, ctx, nodes)
        authority_job = pool.submit(discover_authority, ctx, nodes)
        roles_job.result()
        authority = authority_job.result()
    clauses = check_wording(ctx, nodes, classify_clauses(ctx, nodes, authority))
    cross_check = cross_check_clauses(ctx, clauses)

    clause_rows = build_clause_rows(ctx, clauses)
    authority_row = build_authority_row(ctx, authority, cross_check)
    with ctx.timed("embeddings (OpenAI)"):
        embeddings = index_service.build_embeddings(ctx.services, nodes)

    return SegmentResult(
        pages=page_rows,
        nodes=nodes,
        repairs=repairs,
        clauses=clause_rows,
        authority=authority_row,
        embeddings=embeddings,
    )


def store_segment(session: Session, ctx: StageContext, result: SegmentResult) -> None:
    tenant = ctx.tenant
    with ctx.timed("save pages"):
        save_pages(session, tenant, result.pages)
    with ctx.timed("save nodes"):
        save_nodes(session, tenant, result.nodes)
    with ctx.timed("save repair log"):
        save_repairs(session, tenant, result.repairs)
    with ctx.timed("save clauses"):
        save_clauses(session, tenant, result.clauses)
        save_authority_models(session, tenant, [result.authority])
    with ctx.timed("save embeddings"):
        update_embeddings(session, tenant, ctx.services.embedder.name, result.embeddings)
    # Written last: if ParadeDB fails, this transaction rolls back and the run resumes here.
    with ctx.timed("search copy (ParadeDB)"):
        index_service.build_bm25_index(ctx.services, tenant, result.nodes)
        update_bm25_synced(session, tenant, [n["node_id"] for n in result.nodes])


def document_columns(ctx: StageContext) -> dict:
    """The columns every stage 2 row shares."""
    document = ctx.document
    return {**ownership(document), "document_id": document["document_id"], "edition": document["edition"]}


# --- Pages ---


def read_pdf(ctx: StageContext) -> list[Page]:
    with ctx.timed("read PDF: download"):
        data = ctx.services.storage.load(ctx.document["storage_path"])
    with ctx.timed("read PDF: extract pages"):
        return extract_pages(data, ctx.config.ingestion)


def skip_pages(ctx: StageContext, pages: list[Page]) -> dict[int, str]:
    """The cover, contents and blank pages make no nodes. Their text stays in the page rows."""
    skipped = pages_to_skip(pages, ctx.config.ingestion["skip_pages"])
    if skipped:
        ctx.gap(Step.EXTRACT_PAGES_READING_ORDER, GapKind.PAGES_SKIPPED, ctx.document["document_id"],
                f"{len(skipped)} page(s) make no nodes: {describe(skipped)}")
    return skipped


def inherit_dates(ctx: StageContext, pages: list[Page], skipped: dict[int, str]) -> None:
    """Pages that print no date take the date their neighbours agree on. Each one is recorded."""
    window = ctx.config.ingestion["date_inherit_window"]
    for number, date, before, after in inherit_missing_dates(pages, skipped, window):
        ctx.gap(Step.EXTRACT_PAGE_DATES, GapKind.PAGE_DATE_INHERITED, f"page:{number}",
                f"PDF page {number} prints no date; took {date} from pages {before} and {after}, which agree")


def build_page_rows(ctx: StageContext, pages: list[Page], skipped: dict[int, str]) -> list[dict]:
    rows = []
    for page in pages:
        has_text = bool(page.raw_text.strip())
        rows.append(PageRow(
            page_id=make_id(ctx.document["document_id"], "page", page.pdf_page), **document_columns(ctx),
            pdf_page=page.pdf_page, printed_page=page.printed_page, revision_date=page.revision_date,
            raw_text=page.raw_text.replace("\x00", ""),
            extraction_method=ExtractionMethod.PYMUPDF_TEXT_LAYER if has_text else ExtractionMethod.NONE,
        ).model_dump())
        if page.pdf_page not in skipped:
            record_page_gaps(ctx, page)
    return rows


def record_page_gaps(ctx: StageContext, page: Page) -> None:
    has_text = bool(page.raw_text.strip())
    if has_text and not page.revision_date:
        ctx.gap(Step.EXTRACT_PAGE_DATES, GapKind.PAGE_WITHOUT_DATE, f"page:{page.pdf_page}",
                f"PDF page {page.pdf_page} has text and no revision date")
    if not has_text:
        ctx.gap(Step.EXTRACT_PAGES_READING_ORDER, GapKind.PAGE_WITHOUT_TEXT, f"page:{page.pdf_page}",
                "no text layer; the page may be an image")


# --- Nodes ---


@traceable
def plan_nodes(ctx: StageContext, pages: list[Page]) -> tuple[list[Entry], list[Plan], dict[int, str], dict[int, TableNote]]:
    """Ask the model, page by page, where each concept starts and ends. It answers with line numbers only."""
    ctx.gaps.extend(possible_text_tables(pages, ctx.config.ingestion["planner"]["text_tables"]))
    entries = planning_entries(pages, ctx.config.ingestion["planner"])
    payloads, offsets = page_payloads(entries, ctx.config.ingestion["planner"])
    results = ask_plans(ctx, payloads)
    failed = [r for r in results if r.output is None]
    if failed:   # no fallback: a page cut by guesswork would give wrong nodes. The run can be resumed.
        raise RuntimeError(f"the model gave no valid concept plan for {len(failed)} of {len(results)} page(s); "
                           f"first: {failed[0].input['page_id']}: {failed[0].error}")
    plans, tables = spans_from_answers(results, offsets)
    if not plans:
        raise RuntimeError("the model found no concept in the document")
    planner = ctx.config.ingestion["planner"]
    notes = table_notes(results, offsets, captions=planner["captions"], footnotes=planner["footnotes"])
    return entries, plans, tables, notes


def question_hash(ctx: StageContext, payload: dict) -> str:
    """Changes with the question, the instructions or the model, so an answer is only reused for the same question."""
    models = ctx.config.models
    model = models["tiers"][models["steps"][plan_concepts.STEP.name]]["model"]
    return sha256_bytes(json.dumps([plan_concepts.STEP.system, model, payload], sort_keys=True).encode())


def ask_plans(ctx: StageContext, payloads: list[dict]) -> list[StepResult]:
    """The plan for each page. A page planned in an earlier attempt is not asked again, and every answer
    that comes back valid is kept at once, in its own transaction, so a failed stage loses none of them."""
    document_id = ctx.document["document_id"]
    with ctx.services.db.session() as session:
        saved = select_plans(session, ctx.tenant, document_id)
    hashes = {p["page_id"]: question_hash(ctx, p) for p in payloads}
    reused = {p["page_id"]: StepResult(p, PageConceptsOutput.model_validate(saved[p["page_id"]]["answer"]))
              for p in payloads
              if p["page_id"] in saved and saved[p["page_id"]]["question_hash"] == hashes[p["page_id"]]}
    asked = ctx.ask_ai(plan_concepts.STEP, [p for p in payloads if p["page_id"] not in reused], "page_id",
                       record_gaps=False)
    new = [r for r in asked if r.output is not None]
    if new:
        with ctx.services.db.session() as session:
            save_plans(session, ctx.tenant, [
                {**ownership(ctx.document), "plan_id": make_id(document_id, "plan", r.input["page_id"]),
                 "document_id": document_id, "page_id": r.input["page_id"],
                 "question_hash": hashes[r.input["page_id"]], "answer": r.output.model_dump()} for r in new])
    ctx.add_time("plan concepts: pages reused", 0.0, len(reused))
    answers = {**reused, **{r.input["page_id"]: r for r in asked}}
    return [answers[p["page_id"]] for p in payloads]


def build_node_rows(ctx: StageContext, plan: tuple) -> tuple[list[dict], list[dict]]:
    """Cut the entries into nodes at the planned lines. Returns the nodes and the log of text repairs."""
    drafts, structure_gaps = build_nodes(*plan, merge_headings=ctx.config.ingestion["planner"]["merge_heading_only"])
    ctx.gaps.extend(structure_gaps)
    if not drafts:
        raise RuntimeError("no text nodes were found in the document")

    node_ids = {draft.ordinal: make_id(ctx.document["document_id"], "node", draft.ordinal) for draft in drafts}
    nodes, repairs = [], []
    for draft in drafts:
        cleaned_chars, repair_log = repair_text(draft.chars, ctx.config.ingestion["repairs"])
        clean_text = text_of(cleaned_chars)
        if not clean_text:
            continue
        nodes.append(build_node_row(ctx, draft, cleaned_chars, node_ids))
        repairs += build_repair_rows(ctx, node_ids[draft.ordinal], repair_log)
    return nodes, repairs


def build_node_row(ctx: StageContext, draft: NodeDraft, cleaned_chars: list, node_ids: dict[int, str]) -> dict:
    clean_text = text_of(cleaned_chars)
    return SourceNodeRow(
        node_id=node_ids[draft.ordinal], **document_columns(ctx), doc_hash=ctx.document["sha256"],
        ordinal=draft.ordinal, kind=draft.kind, pdf_page=draft.pdf_page, page_end=draft.pdf_page_end or draft.pdf_page,
        printed_page=draft.printed_page,
        bbox=[round(v, 2) for v in draft.bbox], section_number=draft.section_number,
        section_path=draft.section_path, table_label=draft.table_label, header_context=draft.header_context,
        footnote_ids=[node_ids[ordinal] for ordinal in draft.footnote_ordinals],
        cells=cell_spans(cleaned_chars, draft.cell_headers),
        table_json=table_json(cleaned_chars, draft.table) if draft.table else None,
        heading_end=heading_end(ctx, draft, len(clean_text)),
        raw_text=text_of(draft.chars).replace("\x00", " "), clean_text=clean_text,
        formatting=style_spans(cleaned_chars), revision_date=draft.revision_date,
        modal_words=modal_words(clean_text, ctx.config.ingestion["modal_words"]),
        explicit_references=explicit_references(clean_text),
    ).model_dump()


def heading_end(ctx: StageContext, draft: NodeDraft, length: int) -> int:
    """Where the concept's own heading ends in its cleaned text: the heading cleaned on its own."""
    if not draft.heading_chars:
        return 0
    cleaned, _ = repair_text(draft.chars[: draft.heading_chars], ctx.config.ingestion["repairs"])
    return min(len(text_of(cleaned)), length)


def build_repair_rows(ctx: StageContext, node_id: str, repair_log: list[dict]) -> list[dict]:
    return [
        RepairRow(repair_id=make_id(node_id, "repair", repair["seq"]), node_id=node_id, **document_columns(ctx),
                  # Postgres rejects NUL. A space, as in the node's raw_text, so the log still replays.
                  **{**repair, "before_text": repair["before_text"].replace("\x00", " ")}).model_dump()
        for repair in repair_log
    ]


def add_section_details(ctx: StageContext, nodes: list[dict]) -> None:
    """Fill the columns that can only be known once every node exists."""
    section_texts: dict[str, list[str]] = {}
    for node in nodes:
        section_texts.setdefault(section_key(node), []).append(node["raw_text"])

    for node in nodes:
        section_text = "\n".join(section_texts[section_key(node)])
        node["section_text_hash"] = sha256_bytes(section_text.encode())
        node["analysis_level"] = analysis_level(node["section_number"], ctx.run.full_sections)
        node["row_key"] = table_row_key(node)


def section_key(node: dict) -> str:
    return node["section_number"] or node["node_id"]


def table_row_key(node: dict) -> str | None:
    """The first cell of a table row."""
    if node["kind"] != NodeKind.TABLE_ROW or not node["cells"]:
        return None
    first = node["cells"][0]
    return node["clean_text"][first["start"] : first["end"]]


# --- AI: node roles and the authority model ---


def add_roles(ctx: StageContext, nodes: list[dict]) -> None:
    # Headings carry no statement, so they are not sent for role classification.
    payloads = [classification.role_payload(n) for n in nodes if n["kind"] != NodeKind.HEADING]
    batch_size = ctx.config.models["role_batch_size"]
    roles = ask_roles(ctx, payloads, batch_size)
    unanswered = [p for p in payloads if p["node_id"] not in roles]
    if unanswered and batch_size > 1:
        # A batch the model answered badly loses no roles: its nodes are asked again one at a time.
        roles.update(ask_roles(ctx, unanswered, 1))
    for node in nodes:
        node["role"] = roles.get(node["node_id"])


def ask_roles(ctx: StageContext, payloads: list[dict], batch_size: int) -> dict[str, str]:
    """The role of each node the model answered validly, asking batch_size nodes per call."""
    if batch_size <= 1:
        results = ctx.ask_ai(classify_node_role.STEP, payloads, "node_id")
        return {r.output.node_id: r.output.role for r in results if r.output}
    batches = [{"batch_id": chunk[0]["node_id"], "nodes": chunk} for chunk in chunked(payloads, batch_size)]
    # Gaps are only recorded for the one-at-a-time retry, which is the last attempt.
    results = ctx.ask_ai(classify_node_role.BATCH_STEP, batches, "batch_id", record_gaps=False)
    return {r.node_id: r.role for result in results if result.output for r in result.output.roles}


def discover_authority(ctx: StageContext, nodes: list[dict]) -> dict:
    """Ask the model how this manual marks which statements are binding."""
    payload = classification.authority_payload(ctx.document, nodes, ctx.config.ingestion["authority"])
    result = ctx.ask_ai(discover_authority_model.STEP, [payload], "document_id")[0]
    if result.output:
        authority = result.output.model_dump(include={"methods", "order_of_use", "status", "unresolved_reason"})
    else:
        authority = {"methods": [], "order_of_use": [], "status": AuthorityStatus.UNRESOLVED,
                     "unresolved_reason": "authority model discovery returned no valid output"}
    if authority["status"] == AuthorityStatus.UNRESOLVED:
        ctx.gap(Step.DISCOVER_AUTHORITY_MODEL, GapKind.AUTHORITY_MODEL_UNRESOLVED,
                ctx.document["document_id"], authority["unresolved_reason"])
    return authority


# --- Clauses (code rules, then AI may reject a key-word match) ---


def classify_clauses(ctx: StageContext, nodes: list[dict], authority: dict) -> list[dict]:
    config = ctx.config.ingestion
    clauses = classification.classify_requirement(nodes, authority, config["classification"], config["modal_words"])
    return classification.check_authority_model(clauses, authority)


def check_wording(ctx: StageContext, nodes: list[dict], clauses: list[dict]) -> list[dict]:
    """A key word such as "may" also appears in plain description. Without a valid answer the class stays."""
    payloads = classification.rule_wording_payloads(clauses, nodes)
    results = ask_in_batches(ctx, check_rule_wording.STEP, check_rule_wording.BATCH_STEP, payloads, "item_id",
                             ctx.config.models.get("wording_batch_size", 1))
    not_rules = {r.output.item_id: r.output.reason for r in results if r.output and not r.output.is_rule}
    return classification.drop_non_rules(clauses, not_rules)


def cross_check_clauses(ctx: StageContext, clauses: list[dict]) -> dict:
    cross_check = classification.authority_cross_check(clauses)
    if cross_check["passed"] is False:
        ctx.gap(Step.CHECK_AUTHORITY_MODEL, GapKind.AUTHORITY_CROSS_CHECK_FAILED, ctx.document["document_id"],
                f"{len(cross_check['mismatches'])} matched clause(s) contradict the manual's formatting rule")
    return cross_check


def build_clause_rows(ctx: StageContext, clauses: list[dict]) -> list[dict]:
    return [
        ClauseRow(clause_id=make_id(c["node_id"], "clause", c["ordinal"]), **document_columns(ctx), **c).model_dump()
        for c in clauses
    ]


def build_authority_row(ctx: StageContext, authority: dict, cross_check: dict) -> dict:
    return AuthorityModelRow(
        authority_model_id=make_id(ctx.document["document_id"], "authority"), **document_columns(ctx), **authority,
        evidence_types=classification.evidence_types(authority["methods"]), cross_check=cross_check,
    ).model_dump()
