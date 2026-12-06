from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from uepp.core.tenant import Scope
from uepp.repositories.base import fetch_all, fetch_one, upsert_rows
from uepp.repositories.models import Document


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
