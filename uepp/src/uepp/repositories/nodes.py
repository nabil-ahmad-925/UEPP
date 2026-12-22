"""Pages, repair log and source nodes."""
from typing import Iterable

import numpy as np
from pgvector.psycopg.vector import register_vector_info
from psycopg.types import TypeInfo

from sqlalchemy import bindparam, func, select, update
from sqlalchemy.orm import Session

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
    SourceNode.modal_words, SourceNode.explicit_references, SourceNode.role, SourceNode.page_end,
    SourceNode.heading_end, SourceNode.table_json,
)


# --- table: document_pages ---

def save_pages(session: Session, tenant: str, rows: Iterable[dict], *, update: bool = True) -> None:
    upsert_rows(session, DocumentPage, tenant, rows, update=update)


def select_undated_pages(session: Session, tenant: str, document_id: str) -> list[dict]:
    """Pages that have nodes but no revision date (a skipped cover or contents page has no nodes)."""
    has_nodes = select(SourceNode.node_id).where(
        SourceNode.tenant_id == tenant, SourceNode.document_id == document_id,
        SourceNode.pdf_page <= DocumentPage.pdf_page,
        func.coalesce(SourceNode.page_end, SourceNode.pdf_page) >= DocumentPage.pdf_page).exists()
    return fetch_all(session, (
        select(DocumentPage.__table__)
        .where(DocumentPage.tenant_id == tenant, DocumentPage.document_id == document_id,
               DocumentPage.revision_date.is_(None), func.btrim(DocumentPage.raw_text) != "", has_nodes)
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


def select_node_page(session: Session, scope: Scope, document_id: str, *, offset: int, limit: int,
                     kind: str | None = None, text: str | None = None) -> tuple[int, list[dict]]:
    """One page of a document's nodes in reading order, and how many nodes match in all."""
    conditions = [SourceNode.tenant_id.in_(scope.tenants), SourceNode.document_id == document_id]
    if kind:
        conditions.append(SourceNode.kind == kind)
    if text:
        conditions.append(SourceNode.clean_text.icontains(text, autoescape=True))
    total = session.scalar(select(func.count()).select_from(SourceNode).where(*conditions)) or 0
    rows = fetch_all(session, (
        select(SourceNode.node_id, SourceNode.ordinal, SourceNode.kind, SourceNode.pdf_page, SourceNode.page_end,
               SourceNode.printed_page, SourceNode.section_number, SourceNode.role,
               SourceNode.analysis_level, SourceNode.clean_text, SourceNode.table_json)
        .where(*conditions).order_by(SourceNode.ordinal).offset(offset).limit(limit)
    ))
    return total, rows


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
    """Nearest visible non-heading nodes for every node of one document.

    Compared here and not in SQL: without a vector index the database compares every node with every other,
    which for thousands of nodes runs past its statement timeout. One matrix product takes seconds.
    """
    rows = _embedding_rows(session, scope.tenants)
    found = []
    for model in {row["embedding_model"] for row in rows}:
        group = [row for row in rows if row["embedding_model"] == model]
        found += _nearest(group, document_id, scope.tenant_id, top_k, minimum)
    return found


def _embedding_rows(session: Session, tenants: list[str]) -> list[dict]:
    """Every non-heading node with an embedding. Fetched in binary: as text, 3,000 nodes take over a minute."""
    connection = session.connection().connection.driver_connection
    with connection.cursor(binary=True) as cursor:
        register_vector_info(cursor, TypeInfo.fetch(connection, "vector"))   # this cursor only
        cursor.execute(
            "SELECT node_id, document_id, tenant_id, embedding_model, embedding FROM source_nodes "
            "WHERE tenant_id = ANY(%s) AND kind <> %s AND embedding IS NOT NULL ORDER BY node_id",
            (tenants, NodeKind.HEADING.value))
        return [{"node_id": str(node_id), "document_id": str(document_id), "tenant_id": tenant_id,
                 "embedding_model": model, "embedding": vector.to_numpy()}
                for node_id, document_id, tenant_id, model, vector in cursor.fetchall()]


def _nearest(group: list[dict], document_id: str, tenant_id: str, top_k: int, minimum: float) -> list[dict]:
    ids = [row["node_id"] for row in group]
    vectors = np.asarray([row["embedding"] for row in group], dtype=np.float32)
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    vectors /= np.where(norms == 0, 1, norms)
    mine = [i for i, row in enumerate(group) if row["document_id"] == document_id and row["tenant_id"] == tenant_id]
    found = []
    for start in range(0, len(mine), 500):
        chunk = mine[start:start + 500]
        scores = vectors[chunk] @ vectors.T                      # cosine similarity, chunk x all nodes
        scores[np.arange(len(chunk)), chunk] = -np.inf           # a node is not its own neighbour
        for row, i in enumerate(chunk):
            best = np.argpartition(scores[row], -top_k)[-top_k:] if len(ids) > top_k else np.arange(len(ids))
            # highest score first; equal scores by node id, like ORDER BY distance, node_id
            for j in sorted(best, key=lambda j: (-scores[row, j], ids[j])):
                if scores[row, j] >= minimum:
                    found.append({"source_id": ids[i], "target_id": ids[j], "score": float(scores[row, j])})
    return found
