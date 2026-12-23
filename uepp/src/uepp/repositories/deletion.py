"""Removing one document and everything built from it.

The tables point at each other with foreign keys and nothing cascades, so the rows go in the one order
that allows it: what hangs off a node first, the nodes next, the document last. All of it is one transaction.
"""
from sqlalchemy import text
from sqlalchemy.orm import Session

_NODES = "SELECT node_id FROM source_nodes WHERE document_id = :document_id"
# Links into or out of this document, whichever tenant wrote them (a client's document can point at a public one).
_LINKED = f"""(document_id = :document_id OR source_document_id = :document_id OR target_document_id = :document_id
    OR evidence_node_id IN ({_NODES})
    OR (source_kind = 'node' AND source_id IN ({_NODES}))
    OR (target_kind = 'node' AND target_id IN ({_NODES})))"""
# A concept nothing refers to any more.
_UNUSED_CONCEPT = """concept_id = ANY(CAST(:concept_ids AS uuid[]))
    AND NOT EXISTS (SELECT 1 FROM concept_evidence x WHERE x.concept_id = concepts.concept_id)
    AND NOT EXISTS (SELECT 1 FROM node_concepts x WHERE x.concept_id = concepts.concept_id)
    AND NOT EXISTS (SELECT 1 FROM concept_aliases x WHERE x.concept_id = concepts.concept_id)
    AND NOT EXISTS (SELECT 1 FROM relationships x
                    WHERE x.source_id = concepts.concept_id OR x.target_id = concepts.concept_id)"""


def delete_document_rows(session: Session, tenant: str, document_id: str) -> dict[str, int]:
    """Delete the document and all it produced. Returns the rows removed per table."""
    params = {"document_id": document_id}
    removed: dict[str, int] = {}

    def run(table: str, sql: str, **extra) -> None:
        removed[table] = removed.get(table, 0) + session.execute(text(sql), {**params, **extra}).rowcount

    relationship_ids = [str(r[0]) for r in session.execute(
        text(f"SELECT relationship_id FROM relationships WHERE {_LINKED}"), params)]
    concept_ids = [str(r[0]) for r in session.execute(text(
        "SELECT concept_id FROM concept_evidence WHERE document_id = :document_id "
        "UNION SELECT concept_id FROM node_concepts WHERE document_id = :document_id "
        "UNION SELECT concept_id FROM concept_aliases WHERE document_id = :document_id"), params)]

    # Rules and chains built on a link that goes away, in this document or another one.
    run("applicability_rules", f"""DELETE FROM applicability_rules WHERE document_id = :document_id
        OR node_id IN ({_NODES}) OR jsonb_exists_any(relationship_ids, CAST(:ids AS text[]))""", ids=relationship_ids)
    run("dependency_chains", f"""DELETE FROM dependency_chains c WHERE c.document_id = :document_id
        OR c.start_node_id IN ({_NODES})
        OR EXISTS (SELECT 1 FROM jsonb_array_elements(c.steps) s WHERE s ->> 'relationship_id' = ANY(CAST(:ids AS text[])))
        """, ids=relationship_ids)
    run("relationships", "DELETE FROM relationships WHERE relationship_id = ANY(CAST(:ids AS uuid[]))",
        ids=relationship_ids)
    run("candidate_pairs", f"""DELETE FROM candidate_pairs WHERE document_id = :document_id
        OR source_node_id IN ({_NODES}) OR target_node_id IN ({_NODES})""")
    run("requirement_clauses", f"""UPDATE requirement_clauses SET matched_row_node_id = NULL
        WHERE document_id <> :document_id AND matched_row_node_id IN ({_NODES})""")
    removed.pop("requirement_clauses")        # that was only a detach, not a delete
    for table in ("requirement_clauses", "concept_evidence", "concept_aliases", "node_concepts", "review_events",
                  "processing_gaps", "concept_plans", "ai_answer_cache", "repair_log", "authority_models", "document_pages", "source_nodes",
                  "ingestion_runs"):
        run(table, f"DELETE FROM {table} WHERE document_id = :document_id")

    # Concepts only this document used. A concept another document still cites stays.
    run("concepts", "UPDATE concepts SET public_concept_id = NULL WHERE public_concept_id IN "
        f"(SELECT concept_id FROM concepts WHERE {_UNUSED_CONCEPT})", concept_ids=concept_ids)
    removed.pop("concepts")
    run("concepts", f"DELETE FROM concepts WHERE {_UNUSED_CONCEPT}", concept_ids=concept_ids)

    run("documents", "UPDATE documents SET supersedes_document_id = NULL WHERE supersedes_document_id = :document_id")
    removed.pop("documents")
    run("documents", "DELETE FROM documents WHERE document_id = :document_id AND tenant_id = :tenant", tenant=tenant)
    return removed
