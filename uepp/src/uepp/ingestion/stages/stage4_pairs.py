"""Stage 4: candidate pairs from cheap signals (steps 29 to 31). No AI."""
from dataclasses import dataclass

from sqlalchemy.orm import Session

from uepp.repositories.clauses import select_classes_by_node, select_document_clauses
from uepp.repositories.concepts import select_concept_links
from uepp.repositories.gaps import delete_gaps
from uepp.repositories.documents import select_visible_documents
from uepp.repositories.nodes import select_neighbours, select_visible_nodes
from uepp.repositories.pairs import save_pairs
from uepp.core.ids import make_id
from uepp.core.tenant import ownership
from uepp.ingestion.context import StageContext
from uepp.services import relationship_service as relations


@dataclass
class PairData:
    nodes: list[dict]
    documents: list[dict]
    concept_links: list[dict]
    classes: dict
    clauses: list[dict]
    neighbours: list[dict]


def process_pairs(ctx: StageContext) -> list[dict]:
    with ctx.timed("load data"):
        data = load(ctx)
    pairs = find_pairs(ctx, data)
    return [build_pair_row(ctx, pair) for pair in pairs]


def store_pairs(session: Session, ctx: StageContext, rows: list[dict]) -> None:
    # A later pass over promoted sections adds pairs and leaves earlier ones as they are.
    save_pairs(session, ctx.tenant, rows, update=False)
    # A reference that an earlier run could not resolve may have a target now (a manual ingested since).
    delete_gaps(session, ctx.tenant, "unresolved_reference", ctx.resolved_references)


def load(ctx: StageContext) -> PairData:
    budget, doc_id = ctx.config.budgets["pairs"], ctx.document["document_id"]
    with ctx.services.db.session() as session:
        data = dict(
            nodes=select_visible_nodes(session, ctx.scope),
            documents=select_visible_documents(session, ctx.scope),
            concept_links=select_concept_links(session, ctx.scope),
            classes=select_classes_by_node(session, ctx.scope),
            clauses=select_document_clauses(session, ctx.tenant, doc_id),
        )
        with ctx.timed("nearest neighbours (embeddings)"):
            data["neighbours"] = select_neighbours(
                session, ctx.scope, doc_id, budget["similarity_top_k"], budget["similarity_min"])
        return PairData(**data)


def find_pairs(ctx: StageContext, data: PairData) -> list[dict]:
    """Find possible pairs, score them, and mark the ones over budget as dropped."""
    budget, doc_id = ctx.config.budgets["pairs"], ctx.document["document_id"]
    reference_links = resolve_references(ctx, data)
    class_rules = [(c["node_id"], c["matched_method"]["source_location"], c["requirement_class"])
                   for c in data.clauses if c["matched_method"]]
    pairs = relations.generate_candidate_pairs(
        data.nodes, doc_id, reference_links, data.concept_links, data.neighbours, data.classes, budget, class_rules)
    scored = relations.score_pairs(pairs, budget["weights"])
    return relations.apply_pair_budget(scored, budget)


def resolve_references(ctx: StageContext, data: PairData) -> list:
    """Match written references to their targets; the ones with no target become gaps."""
    links, unresolved = relations.resolve_references(data.nodes, data.documents, ctx.document["document_id"])
    ctx.resolved_references = [f"{link['from']}:{link['label']}" for link in links]
    for ref in unresolved:
        ctx.gap("generate_candidate_pairs", "unresolved_reference", f"{ref['node_id']}:{ref['label']}",
                f"{ref['text']!r}: {ref['reason']}")
    return links


def build_pair_row(ctx: StageContext, pair: dict) -> dict:
    doc_id = ctx.document["document_id"]
    source, target = pair["nodes"]
    references = pair["signals"].get("explicit_reference")
    if references:
        source, target = references[0]["from"], references[0]["to"]
    return {
        "pair_id": make_id(doc_id, "pair", *pair["nodes"]), **ownership(ctx.document),
        "document_id": doc_id, "source_node_id": source, "target_node_id": target,
        "signals": pair["signals"], "score": pair["score"],
        "status": "dropped" if pair["drop_reason"] else "candidate", "drop_reason": pair["drop_reason"],
        # No concept has a review step before pairing, so any shared-concept signal is unreviewed.
        "based_on_unreviewed_concepts": "shared_concept" in pair["signals"],
    }
