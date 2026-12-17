from typing import Iterable

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from uepp.core.tenant import Scope
from uepp.repositories.base import fetch_all, fetch_one, upsert_rows
from uepp.repositories.models import Document, DocumentPage, SourceNode


def save_documents(session: Session, tenant: str, rows: Iterable[dict], *, update: bool = True) -> None:
    upsert_rows(session, Document, tenant, rows, update=update)


def select_document(session: Session, scope: Scope, document_id: str) -> dict | None:
    return fetch_one(session, select(Document.__table__).where(
        Document.tenant_id.in_(scope.tenants),
        Document.document_id == document_id,
    ))


def select_document_by_hash(session: Session, tenant: str, sha256: str) -> dict | None:
    return fetch_one(session, select(Document.__table__).where(
        Document.tenant_id == tenant,
        Document.sha256 == sha256,
    ))


def select_visible_documents(session: Session, scope: Scope) -> list[dict]:
    return fetch_all(session, (
        select(Document.__table__)
        .where(Document.tenant_id.in_(scope.tenants))
        .order_by(Document.created_at)
    ))


def select_document_counts(session: Session, scope: Scope) -> dict[str, dict[str, int]]:
    """document_id -> how many pages and nodes it has."""
    counts: dict[str, dict[str, int]] = {}
    for key, model in (("pages", DocumentPage), ("nodes", SourceNode)):
        rows = fetch_all(session, (
            select(model.document_id, func.count().label("n"))
            .where(model.tenant_id.in_(scope.tenants)).group_by(model.document_id)
        ))
        for row in rows:
            counts.setdefault(str(row["document_id"]), {})[key] = row["n"]
    return counts


def update_document_short_name(session: Session, tenant: str, document_id: str, short_name: str | None) -> bool:
    """Own tenant's documents only. False when there is no such document."""
    result = session.execute(update(Document).where(
        Document.tenant_id == tenant, Document.document_id == document_id).values(short_name=short_name))
    return result.rowcount > 0
