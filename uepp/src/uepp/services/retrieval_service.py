"""Keyword and vector retrieval used to verify M1. The six search methods arrive with brief 2."""
from uepp.repositories.documents import select_visible_documents
from uepp.core.tenant import Scope
from uepp.core.tracing import traceable
from uepp.ingestion.context import Services
from uepp.tools.vector_pgvector import vector_search


def allowed_documents(services: Services, scope: Scope, requested: list[str] | None = None) -> list[str]:
    with services.db.session() as session:
        visible = [d["document_id"] for d in select_visible_documents(session, scope)]
    return visible if requested is None else [d for d in requested if d in visible]


@traceable
def bm25(services: Services, scope: Scope, query: str, document_ids: list[str] | None = None, limit: int = 20):
    return services.bm25.search(scope.tenants, query, allowed_documents(services, scope, document_ids), limit)


@traceable
def vector(services: Services, scope: Scope, query: str, document_ids: list[str] | None = None, limit: int = 20):
    allowed = allowed_documents(services, scope, document_ids)
    return vector_search(services.db, services.embedder, scope, query, allowed, limit)
