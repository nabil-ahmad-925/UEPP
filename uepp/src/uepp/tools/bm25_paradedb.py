"""ParadeDB client. It holds a search copy only; tenant and document filters sit inside the query."""
from typing import Protocol

from psycopg_pool import ConnectionPool


class BM25Index(Protocol):
    """The real code is in ParadeDBIndex, below."""

    def upsert(self, tenant: str, rows: list[dict]) -> None: ...
    def search(self, tenants: list[str], query: str, document_ids: list[str], limit: int) -> list[dict]: ...
    def count(self, tenant: str, document_id: str) -> int: ...
    def prune(self, tenant: str, document_id: str, keep: list[str]) -> None: ...


class ParadeDBIndex:
    def __init__(self, url: str, pool_size: int = 2):
        self.pool = ConnectionPool(url, min_size=0, max_size=pool_size, open=True)

    def upsert(self, tenant: str, rows: list[dict]) -> None:
        """rows: node_id, document_id, edition, text."""
        if not rows:
            return
        with self.pool.connection() as conn, conn.cursor() as cur:
            cur.executemany(
                """INSERT INTO search_nodes (node_id, tenant, document_id, edition, text)
                   VALUES (%(node_id)s, %(tenant)s, %(document_id)s, %(edition)s, %(text)s)
                   ON CONFLICT (node_id) DO UPDATE SET edition = excluded.edition, text = excluded.text
                   WHERE search_nodes.tenant = excluded.tenant""",
                [{**row, "tenant": tenant} for row in rows],
            )

    def search(self, tenants: list[str], query: str, document_ids: list[str], limit: int = 20) -> list[dict]:
        if not document_ids or not query.strip():
            return []
        with self.pool.connection() as conn:
            rows = conn.execute(
                """SELECT node_id, pdb.score(node_id) AS score FROM search_nodes
                   WHERE text ||| %(q)s AND tenant = ANY(%(tenants)s) AND document_id = ANY(%(docs)s)
                   ORDER BY score DESC, node_id LIMIT %(limit)s""",
                {"q": query, "tenants": tenants, "docs": document_ids, "limit": limit},
            ).fetchall()
        return [{"node_id": r[0], "score": float(r[1])} for r in rows]

    def count(self, tenant: str, document_id: str) -> int:
        with self.pool.connection() as conn:
            return conn.execute(
                "SELECT count(*) FROM search_nodes WHERE tenant = %s AND document_id = %s", (tenant, document_id)
            ).fetchone()[0]

    def prune(self, tenant: str, document_id: str, keep: list[str]) -> None:
        """Remove the document's rows whose node is no longer in keep (nodes dropped by a re-run)."""
        with self.pool.connection() as conn:
            conn.execute(
                "DELETE FROM search_nodes WHERE tenant = %s AND document_id = %s AND NOT (node_id = ANY(%s))",
                (tenant, document_id, [str(k) for k in keep]),
            )

    def close(self) -> None:
        self.pool.close()
