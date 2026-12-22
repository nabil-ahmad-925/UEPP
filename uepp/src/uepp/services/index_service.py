"""Embeddings and the BM25 search copy (steps 17 and 18)."""
from uepp.core.tracing import traceable
from uepp.ingestion.context import Services


@traceable
def build_embeddings(services: Services, nodes: list[dict]) -> list[tuple[str, list[float]]]:
    limit = services.config.ingestion["embedding"]["max_chars"]   # a long concept is embedded from its first part
    vectors = services.embedder.embed([n["clean_text"][:limit] for n in nodes])
    if len(vectors) != len(nodes):
        raise RuntimeError("embedding model returned the wrong number of vectors")
    return [(n["node_id"], v) for n, v in zip(nodes, vectors)]


def search_text(node: dict) -> str:
    """What BM25 searches: headings, table id and headers, then the node's cleaned text.

    Only for finding nodes. Quotes are always taken from clean_text.
    """
    path = node["section_path"][:-1] if node["kind"] == "heading" else node["section_path"]
    lines = [" > ".join(h["title"] for h in path)]
    if node["kind"] in ("table_row", "table"):
        label = f"Table {node['table_label']}" if node["table_label"] else ""
        lines.append(" | ".join(filter(None, [label, *node["header_context"]])))
    return "\n".join(filter(None, [*lines, node["clean_text"]]))


@traceable
def build_bm25_index(services: Services, tenant: str, nodes: list[dict]) -> None:
    services.bm25.upsert(tenant, [
        {"node_id": n["node_id"], "document_id": n["document_id"], "edition": n["edition"], "text": search_text(n)}
        for n in nodes
    ])
    # A re-run can produce fewer nodes; rows of nodes that no longer exist must not stay searchable.
    for document_id in {n["document_id"] for n in nodes}:
        services.bm25.prune(tenant, document_id, [n["node_id"] for n in nodes if n["document_id"] == document_id])
