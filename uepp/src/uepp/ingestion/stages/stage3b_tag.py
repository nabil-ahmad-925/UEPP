"""Stage 3b: tag nodes with registry concepts (steps 25 to 27)."""
from dataclasses import dataclass

from sqlalchemy.orm import Session

from uepp.repositories.concepts import save_concepts, save_node_concepts, select_concept_registry
from uepp.repositories.nodes import select_document_nodes
from uepp.core.ids import make_id
from uepp.core.tenant import PUBLIC_TENANT, ownership
from uepp.ingestion.chains import tag_node_with_concepts
from uepp.ingestion.context import StageContext
from uepp.schemas.enums import NodeKind
from uepp.services import concept_service as concepts


@dataclass
class TagResult:
    concepts: dict[str, dict]   # client copies of public concepts
    links: list[dict]           # node <-> concept


def process_tags(ctx: StageContext) -> TagResult:
    with ctx.services.db.session() as session:
        nodes = select_document_nodes(session, ctx.tenant, ctx.document["document_id"])
        raw_registry = select_concept_registry(session, ctx.scope)
    registry = concepts.load_concept_registry(raw_registry)

    results = ask_for_tags(ctx, nodes, registry)
    return build_links(ctx, results, registry, concepts.public_names(raw_registry))


def store_tags(session: Session, ctx: StageContext, result: TagResult) -> None:
    save_concepts(session, ctx.tenant, result.concepts.values(), update=False)
    save_node_concepts(session, ctx.tenant, result.links)


def ask_for_tags(ctx: StageContext, nodes: list[dict], registry: list[dict]) -> list:
    if not registry:
        return []
    limit = ctx.config.budgets["concepts"]["max_registry_per_node"]
    payloads = [{
        "node_id": n["node_id"], "text": n["clean_text"], "section_path": n["section_path"],
        "registry": concepts.registry_subset(n["clean_text"], registry, limit),
    } for n in nodes if n["kind"] != NodeKind.TABLE_CAPTION]
    return ctx.ask_ai(tag_node_with_concepts.STEP, payloads, "node_id")


def build_links(ctx: StageContext, results: list, registry: list[dict], public_names: set) -> TagResult:
    document = ctx.document
    concepts_by_id = {c["concept_id"]: c for c in registry}
    own_concepts, links = {}, []
    for result in results:
        if not result.output:
            continue
        node_id = result.output.node_id
        for concept_id in dict.fromkeys(result.output.concept_ids):   # drops repeats, keeps order
            concept = concepts_by_id[concept_id]
            origin = concepts.tag_origin(result.input["text"], concept)

            if document["tenant_id"] != PUBLIC_TENANT and concept["tenant_id"] == PUBLIC_TENANT:
                # A client's source links to a public concept through the client's own row.
                own = concepts.concept_row(document, concept["canonical_name"], public_names)
                own_concepts[own["concept_id"]] = own
                concept_id = own["concept_id"]

            links.append({
                "node_concept_id": make_id(node_id, concept_id), **ownership(document), "node_id": node_id,
                "concept_id": concept_id, "document_id": document["document_id"], "edition": document["edition"],
                "origin": origin,
            })
    return TagResult(own_concepts, links)
