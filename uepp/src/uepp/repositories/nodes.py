"""Pages, repair log and source nodes."""
from typing import Iterable

from sqlalchemy import bindparam, func, select, true, update
from sqlalchemy.orm import Session, aliased

from uepp.core.tenant import Scope
from uepp.repositories.base import fetch_all, fetch_one, upsert_rows
from uepp.repositories.models import DocumentPage, RepairLog, SourceNode
from uepp.schemas.enums import NodeKind

# Every node column except the embedding and the index bookkeeping.
NODE_COLUMNS = (
    SourceNode.node_id, SourceNode.tenant_id, SourceNode.source_owner, SourceNode.ingestion_run_id,
    SourceNode.document_id, SourceNode.edition, SourceNode.doc_hash, SourceNode.section_text_hash,
    SourceNode.analysis_level, SourceNode.row_key, SourceNode.ordinal, SourceNode.kind, SourceNode.pdf_page,
    SourceNode.printed_page, SourceNode.bbox, SourceNode.section_number, SourceNode.section_path,
    SourceNode.table_label, SourceNode.header_context, SourceNode.footnote_ids, SourceNode.cells,
    SourceNode.raw_text, SourceNode.clean_text, SourceNode.formatting, SourceNode.revision_date,
    SourceNode.modal_words, SourceNode.explicit_references, SourceNode.role,
)


# --- table: document_pages ---

def save_pages(session: Session, tenant: str, rows: Iterable[dict], *, update: bool = True) -> None:
    upsert_rows(session, DocumentPage, tenant, rows, update=update)


def select_undated_pages(session: Session, tenant: str, document_id: str) -> list[dict]:
    """Pages that have text but no revision date."""
    return fetch_all(session, (
        select(DocumentPage.__table__)
        .where(DocumentPage.tenant_id == tenant, DocumentPage.document_id == document_id,
               DocumentPage.revision_date.is_(None), func.btrim(DocumentPage.raw_text) != "")
        .order_by(DocumentPage.pdf_page)
    ))


# --- table: repair_log ---

def save_repairs(session: Session, tenant: str, rows: Iterable[dict], *, update: bool = True) -> None:
    upsert_rows(session, RepairLog, tenant, rows, update=update)


def select_node_repairs(session: Session, tenant: str, node_id: str) -> list[dict]:
    return fetch_all(session, (
        select(RepairLog.__table__)
        .where(RepairLog.tenant_id == tenant, RepairLog.node_id == node_id)
        .order_by(RepairLog.seq)
    ))


# --- table: source_nodes ---

def save_nodes(session: Session, tenant: str, rows: Iterable[dict], *, update: bool = True) -> None:
    upsert_rows(session, SourceNode, tenant, rows, update=update)


def select_document_nodes(session: Session, tenant: str, document_id: str) -> list[dict]:
    return fetch_all(session, (
        select(*NODE_COLUMNS)
        .where(SourceNode.tenant_id == tenant, SourceNode.document_id == document_id)
        .order_by(SourceNode.ordinal)
    ))


def select_visible_nodes(session: Session, scope: Scope) -> list[dict]:
    return fetch_all(session, (
        select(*NODE_COLUMNS)
        .where(SourceNode.tenant_id.in_(scope.tenants))
        .order_by(SourceNode.document_id, SourceNode.ordinal)
    ))


def select_nodes_by_ids(session: Session, scope: Scope, node_ids: list[str]) -> list[dict]:
    return fetch_all(session, select(*NODE_COLUMNS).where(
        SourceNode.tenant_id.in_(scope.tenants),
        SourceNode.node_id.in_(node_ids),
    ))


def update_embeddings(session: Session, tenant: str, model: str, vectors: list[tuple[str, list[float]]]) -> None:
    if not vectors:
        return
    table = SourceNode.__table__
    statement = (
        update(table)
        .where(table.c.tenant_id == tenant, table.c.node_id == bindparam("id"))
        .values(embedding=bindparam("vector"), embedding_model=model)
    )
    session.execute(statement, [{"id": node_id, "vector": vector} for node_id, vector in vectors])


def update_full_analysis(session: Session, tenant: str, node_ids: list[str]) -> None:
    session.execute(
        update(SourceNode)
        .where(SourceNode.tenant_id == tenant, SourceNode.node_id.in_(node_ids))
        .values(analysis_level="full")
    )


def update_bm25_synced(session: Session, tenant: str, node_ids: list[str]) -> None:
    session.execute(
        update(SourceNode)
        .where(SourceNode.tenant_id == tenant, SourceNode.node_id.in_(node_ids))
        .values(bm25_synced_at=func.now())
    )


def select_index_counts(session: Session, tenant: str, document_id: str) -> dict:
    """How many nodes there are, and how many are in each index."""
    return fetch_one(session, select(
        func.count().label("nodes"),
        func.count(SourceNode.embedding).label("embedded"),
        func.count(SourceNode.bm25_synced_at).label("bm25"),
    ).where(SourceNode.tenant_id == tenant, SourceNode.document_id == document_id))


def select_vector_matches(session: Session, scope: Scope, vector: list[float], model: str,
                          document_ids: list[str], limit: int) -> list[dict]:
    """The nodes whose embedding is closest to `vector`."""
    distance = SourceNode.embedding.cosine_distance(vector)
    return fetch_all(session, (
        select(SourceNode.node_id, (1 - distance).label("score"))
        .where(SourceNode.tenant_id.in_(scope.tenants), SourceNode.embedding_model == model,
               SourceNode.document_id.in_(document_ids))
        .order_by(distance, SourceNode.node_id)
        .limit(limit)
    ))


def select_neighbours(session: Session, scope: Scope, document_id: str, top_k: int, minimum: float) -> list[dict]:
    """Nearest visible nodes for every node of one document."""
    node = aliased(SourceNode)    # a node of this document
    other = aliased(SourceNode)   # any visible node
    distance = other.embedding.cosine_distance(node.embedding)

    # For each node, its top_k closest nodes (a LATERAL subquery).
    nearest = (
        select(other.node_id, (1 - distance).label("score"))
        .where(other.tenant_id.in_(scope.tenants), other.node_id != node.node_id,
               other.embedding_model == node.embedding_model, other.kind != NodeKind.HEADING)
        .order_by(distance, other.node_id)
        .limit(top_k)
        .correlate(node)
        .lateral("nearest")
    )
    return fetch_all(session, (
        select(node.node_id.label("source_id"), nearest.c.node_id.label("target_id"), nearest.c.score)
        .join(nearest, true())
        .where(node.tenant_id == scope.tenant_id, node.document_id == document_id, node.embedding.is_not(None),
               node.kind != NodeKind.HEADING, nearest.c.score >= minimum)
    ))
