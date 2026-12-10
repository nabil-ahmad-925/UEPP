"""Stage 6: check the indexes, collect processing gaps and complete the run (steps 43 and 44)."""
from uepp.repositories.clauses import select_document_clauses
from uepp.repositories.nodes import select_index_counts, select_undated_pages
from uepp.ingestion.context import StageContext
from uepp.services.classification_service import NOT_A_RULE


def process_finalize(ctx: StageContext) -> None:
    check_indexes(ctx)
    record_unresolved_clauses(ctx)
    record_undated_pages(ctx)


def check_indexes(ctx: StageContext) -> None:
    """Every node must have an embedding and be in the search index."""
    doc_id = ctx.document["document_id"]
    with ctx.services.db.session() as session:
        counts = select_index_counts(session, ctx.tenant, doc_id)
    search_copy = ctx.services.bm25.count(ctx.tenant, doc_id)
    if not counts["nodes"] == counts["embedded"] == counts["bm25"] == search_copy:
        raise RuntimeError(f"indexes incomplete: {counts}, search copy {search_copy}. Run scripts/sync_paradedb.py")


def record_unresolved_clauses(ctx: StageContext) -> None:
    with ctx.services.db.session() as session:
        clauses = select_document_clauses(session, ctx.tenant, ctx.document["document_id"])
    for clause in clauses:
        reason = clause["unresolved_reason"] or ""
        if clause["class_status"] == "UNRESOLVED" and not reason.startswith(NOT_A_RULE):
            ctx.gap("classify_requirement", "ambiguous_class", clause["clause_id"], clause["unresolved_reason"])


def record_undated_pages(ctx: StageContext) -> None:
    with ctx.services.db.session() as session:
        pages = select_undated_pages(session, ctx.tenant, ctx.document["document_id"])
    for page in pages:
        # Same subject id as stage 2, so the gap is recorded once.
        ctx.gap("extract_page_dates", "page_without_date", f"page:{page['pdf_page']}",
                f"PDF page {page['pdf_page']} has text and no revision date")
