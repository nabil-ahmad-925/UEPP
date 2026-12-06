"""pgvector similarity search over source_nodes."""
from uepp.repositories.nodes import select_vector_matches
from uepp.core.db import Database
from uepp.core.tenant import Scope
from uepp.llm.embeddings import Embedder


def vector_search(db: Database, embedder: Embedder, scope: Scope, query: str,
                  document_ids: list[str], limit: int = 20) -> list[dict]:
    if not document_ids or not query.strip():
        return []
    vector = embedder.embed([query])[0]
    with db.session() as session:
        return select_vector_matches(session, scope, vector, embedder.name, document_ids, limit)
