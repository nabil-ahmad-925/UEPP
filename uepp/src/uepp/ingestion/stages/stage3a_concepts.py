"""Stage 3a: discover concepts (steps 19 to 24).

A "group" is a set of mentions that mean the same term. Each usable group becomes a concept.
"""
from dataclasses import dataclass

from sqlalchemy.orm import Session

from uepp.repositories.concepts import save_aliases, save_concepts, save_evidence, select_concept_registry
from uepp.repositories.nodes import select_document_nodes, select_visible_nodes
from uepp.repositories.relationships import save_relationships
from uepp.core.ids import make_id
from uepp.core.tenant import ownership
from uepp.ingestion.batching import ask_in_batches
from uepp.ingestion.chains import (
    classify_group_relation, extract_terms_from_node, propose_canonical_names, verify_relationship_reasoning,
)
from uepp.ingestion.context import StageContext
from uepp.schemas.enums import NodeKind
from uepp.services import concept_service as concepts
from uepp.services import relationship_service as relations


@dataclass
class ConceptData:
    """What the stage reads before it starts."""

    nodes: list[dict]                  # nodes of this document
    registry: list[dict]               # concepts that already exist
    visible_nodes: dict[str, dict]     # every node this tenant may see, by node_id
    texts: dict[str, str]              # node_id -> clean text
    introductions: dict[str, str]      # list item node_id -> the node that introduces its list


@dataclass
class ConceptResult:
    concepts: dict[str, dict]
    aliases: dict[str, dict]
    evidence: dict[str, dict]
    relationships: dict[str, dict]


def process_concepts(ctx: StageContext) -> ConceptResult:
    with ctx.timed("load data"):
        data = load(ctx)

    groups = find_term_groups(ctx, data)
    name_new_groups(ctx, data, groups)
    use_existing_names(groups)
    usable = [g for g in groups if "name" in g]

    compared = compare_groups(ctx, data, usable)
    merged = find_merged_groups(compared)

    concept_rows, alias_rows, evidence_rows, concept_ids = build_concept_rows(ctx, data, usable, merged)
    mark_thin_concepts(ctx, concept_rows, evidence_rows)

    drafts = draft_concept_links(ctx, data, compared, concept_ids)
    relationship_rows = verify_concept_links(ctx, data, drafts)

    return ConceptResult(concept_rows, alias_rows, evidence_rows, relationship_rows)


def store_concepts(session: Session, ctx: StageContext, result: ConceptResult) -> None:
    tenant = ctx.tenant
    # Existing concepts are never overwritten by a later edition.
    save_concepts(session, tenant, result.concepts.values(), update=False)
    save_aliases(session, tenant, result.aliases.values(), update=False)
    save_evidence(session, tenant, result.evidence.values())
    save_relationships(session, tenant, result.relationships.values())


def load(ctx: StageContext) -> ConceptData:
    with ctx.services.db.session() as session:
        nodes = select_document_nodes(session, ctx.tenant, ctx.document["document_id"])
        registry = select_concept_registry(session, ctx.scope)
        visible_nodes = {n["node_id"]: n for n in select_visible_nodes(session, ctx.scope)}
    texts = {node_id: n["clean_text"] for node_id, n in visible_nodes.items()}
    introductions = concepts.list_introductions(list(visible_nodes.values()))
    return ConceptData(nodes, registry, visible_nodes, texts, introductions)


# --- Terms and their names ---


def find_term_groups(ctx: StageContext, data: ConceptData) -> list[dict]:
    """AI finds terms in each node; code groups the ones that are the same."""
    payloads = [{"node_id": n["node_id"], "text": n["clean_text"]}
                for n in data.nodes if n["kind"] != NodeKind.TABLE_CAPTION]
    results = ctx.ask_ai(extract_terms_from_node.STEP, payloads, "node_id")
    mentions = []
    for result in results:
        if not result.output:
            continue
        node_id = result.output.node_id
        terms, dropped = extract_terms_from_node.split_terms(result.input["text"], result.output)
        if dropped:
            ctx.gap(extract_terms_from_node.STEP.name, "invalid_ai_output", node_id, "; ".join(dropped))
        mentions += [{"text": term.text.strip(' "\u201c\u201d'), "quote": term.quote, "node_id": node_id}
                     for term in terms if not skip_term(term.text.strip(' "\u201c\u201d'))]

    groups = concepts.group_terms(mentions, ctx.config.budgets["concepts"]["fuzzy_group_ratio"])
    for group in groups:
        group["existing"] = concepts.match_registry(group, data.registry)
    return groups


def skip_term(text: str) -> bool:
    """Pointers ("Section 2-1") and scraps ("24", "A") name no concept."""
    return concepts.is_reference(text) or concepts.is_fragment(text)


def name_new_groups(ctx: StageContext, data: ConceptData, groups: list[dict]) -> None:
    """AI proposes a name, with quotes, for each group that is not a known concept."""
    new_groups = [g for g in groups if not g["existing"]]
    payloads = [{
        "group_id": g["key"],
        "terms": sorted({m["text"] for m in g["mentions"]}),
        "sources": sources_of(ctx, data, g),
    } for g in new_groups]
    results = ask_in_batches(ctx, propose_canonical_names.STEP, propose_canonical_names.BATCH_STEP, payloads,
                             "group_id", ctx.config.models["name_batch_size"])
    for group, result in zip(new_groups, results):
        if result.output:
            group["name"] = result.output.canonical_name.strip()
            group["quotes"] = result.output.quotes
            group["description"] = result.output.description.strip() or None
            group["properties"] = result.output.properties


def use_existing_names(groups: list[dict]) -> None:
    for group in groups:
        if group["existing"]:
            group["name"] = group["existing"]["canonical_name"]
            group["quotes"] = []


def sources_of(ctx: StageContext, data: ConceptData, group: dict,
               budget: str = "max_quotes_per_group") -> list[dict]:
    limit = ctx.config.budgets["concepts"][budget]
    return concepts.group_sources(group, data.texts, limit)


def describe_group(ctx: StageContext, data: ConceptData, group: dict) -> dict:
    """How one group is shown to the model."""
    return {
        "terms": sorted({m["text"] for m in group["mentions"]} | {group["name"]}),
        "sources": concepts.with_introductions(
            sources_of(ctx, data, group, "max_passages_for_links"), data.introductions, data.texts),
    }


# --- How groups relate to each other ---


def compare_groups(ctx: StageContext, data: ConceptData, usable: list[dict]) -> list[tuple]:
    """AI classifies likely pairs of groups. Returns (first, second, result) for each pair."""
    matched = {g["existing"]["concept_id"] for g in usable if g["existing"]}
    registry_groups = [
        group_from_concept(data, concept)
        for concept in concepts.load_concept_registry(data.registry)
        if concept["concept_id"] not in matched
    ]
    new_groups = [g for g in usable if not g["existing"]]
    known_groups = [g for g in usable if g["existing"]]
    asked = concepts.relation_candidates(
        new_groups, registry_groups + known_groups, ctx.config.budgets["concepts"]["max_relation_pairs"])

    payloads = [{
        "group_id": f"{first['key']}||{second['key']}",
        "first": describe_group(ctx, data, first),
        "second": describe_group(ctx, data, second),
    } for first, second in asked]
    results = ask_in_batches(ctx, classify_group_relation.STEP, classify_group_relation.BATCH_STEP, payloads,
                             "group_id", ctx.config.models["relation_batch_size"])
    return [(first, second, result) for (first, second), result in zip(asked, results)]


def group_from_concept(data: ConceptData, concept: dict) -> dict:
    """An existing concept, shaped like a group so that it can be compared."""
    return {
        "key": f"registry:{concept['concept_id']}",
        "existing": concept,
        "name": concept["canonical_name"],
        "keys": [concept["normalized_name"], *(concepts.normalize_term(a) for a in concept["aliases"])],
        "mentions": [{"text": concept["canonical_name"], "quote": e["text"], "node_id": e["node_id"]}
                     for e in concept["evidence"] if e["node_id"] in data.texts],
    }


def find_merged_groups(compared: list[tuple]) -> dict[str, dict]:
    """group key -> the group it is an alias of."""
    merged: dict[str, dict] = {}
    for first, second, result in compared:
        if (result.output and result.output.relation == "ALIAS"
                and not concepts.different_codes(first["keys"], second["keys"])):
            source, target = (first, second) if not first["existing"] else (second, first)
            if not source["existing"]:
                merged[source["key"]] = target
    return merged


def final_group(group: dict, merged: dict[str, dict]) -> dict:
    """Follow alias links to the group that keeps the name."""
    seen = set()
    while group["key"] in merged and group["key"] not in seen:
        seen.add(group["key"])
        group = merged[group["key"]]
    return group


# --- Concept, alias and evidence rows ---


def build_concept_rows(ctx: StageContext, data: ConceptData, usable: list[dict], merged: dict) -> tuple:
    public = concepts.public_names(data.registry)
    concept_rows, alias_rows, evidence_rows, concept_ids = {}, {}, {}, {}
    for group in usable:
        target = final_group(group, merged)
        row = concepts.concept_row(ctx.document, target["name"], public)
        concept_ids[group["key"]] = row["concept_id"]

        # A merged group must not replace the description taken from the concept's own sources.
        previous = concept_rows.get(row["concept_id"], {})
        row["description"] = previous.get("description") or target.get("description")
        row["properties"] = previous.get("properties") or target.get("properties", [])
        row["uncertainty"] = None
        concept_rows[row["concept_id"]] = row

        add_aliases(ctx, data, group, row, alias_rows)
        add_evidence(ctx, data, group, row, alias_rows, evidence_rows)
    return concept_rows, alias_rows, evidence_rows, concept_ids


def add_aliases(ctx: StageContext, data: ConceptData, group: dict, concept: dict, alias_rows: dict) -> None:
    """Every other wording of the concept found in this document."""
    doc_id = ctx.document["document_id"]
    for mention in group["mentions"]:
        normalized = concepts.normalize_term(mention["text"])
        node = data.visible_nodes[mention["node_id"]]
        if normalized == concept["normalized_name"] or node["document_id"] != doc_id:
            continue
        alias_id = make_id(concept["concept_id"], "alias", normalized)
        if alias_id not in alias_rows:
            alias_rows[alias_id] = {
                "alias_id": alias_id, **ownership(ctx.document), "concept_id": concept["concept_id"],
                "alias": mention["text"], "normalized_alias": normalized, "node_id": mention["node_id"],
                "document_id": doc_id, "quote": mention["quote"],
            }


def add_evidence(ctx: StageContext, data: ConceptData, group: dict, concept: dict, alias_rows: dict,
                 evidence_rows: dict) -> None:
    """The passages of this document that support the concept."""
    doc_id, concept_id = ctx.document["document_id"], concept["concept_id"]
    quotes = [(q.node_id, q.quote) for q in group["quotes"]]
    quotes += [(m["node_id"], m["quote"]) for m in group["mentions"]]
    for node_id, quote in quotes:
        node = data.visible_nodes[node_id]
        if node["document_id"] != doc_id:
            continue
        evidence_id = make_id(concept_id, node_id, quote)
        evidence_rows[evidence_id] = {
            "evidence_id": evidence_id, **ownership(ctx.document), "concept_id": concept_id,
            "alias_id": alias_for_quote(alias_rows, concept_id, node_id, quote), "node_id": node_id,
            "document_id": doc_id, "edition": node["edition"], "doc_hash": node["doc_hash"],
            "location": relations.location(node), "quote": quote,
            "reason": concepts.evidence_reason(
                quote, concept["canonical_name"], [m["text"] for m in group["mentions"]]),
        }


def alias_for_quote(alias_rows: dict, concept_id: str, node_id: str, quote: str) -> str | None:
    for alias in alias_rows.values():
        if (alias["concept_id"], alias["node_id"], alias["quote"]) == (concept_id, node_id, quote):
            return alias["alias_id"]
    return None


def mark_thin_concepts(ctx: StageContext, concept_rows: dict, evidence_rows: dict) -> None:
    minimum = ctx.config.budgets["concepts"]["qa_min_evidence"]
    for concept_id, row in concept_rows.items():
        support = len({e["node_id"] for e in evidence_rows.values() if e["concept_id"] == concept_id})
        if support < minimum:
            row["uncertainty"] = f"thin evidence: {support} source passage(s)"


# --- Links between concepts ---


def draft_concept_links(ctx: StageContext, data: ConceptData, compared: list[tuple],
                        concept_ids: dict[str, str]) -> list[tuple]:
    """DISTINCT_FROM and HAS_SUBTYPE connect concepts. Returns (relationship, first group, second group)."""
    drafts = []
    cues = ctx.config.ingestion["relationship_cues"]
    for first, second, result in compared:
        out = result.output
        if not out or out.relation not in ("DISTINCT_FROM", "HAS_SUBTYPE"):
            continue
        if out.relation == "HAS_SUBTYPE" and out.parent == "second":
            first, second = second, first

        ends = [link_end(data, group, concept_ids) for group in (first, second)]
        if None in ends:
            continue
        (source_id, source_node), (target_id, target_node) = ends
        if source_id == target_id:
            continue

        quote = out.quotes[0]
        basis = relations.check_type_basis(out.relation, quote.quote, True, cues)
        relationship = relations.build_relationship(
            ctx.document, out.relation, source_node, target_node, data.visible_nodes[quote.node_id], quote.quote,
            basis, source_kind="concept", target_kind="concept", source_id=source_id, target_id=target_id,
            **ownership(ctx.document), uncertainty=out.reason, justification=out.reason,
        )
        drafts.append((relationship, first, second))
    return drafts


def link_end(data: ConceptData, group: dict, concept_ids: dict[str, str]) -> tuple[str, dict] | None:
    """The concept id and one source node for a group, or None when either is missing."""
    if group["key"].startswith("registry:"):
        concept_id = group["existing"]["concept_id"]
    else:
        concept_id = concept_ids.get(group["key"])
    node_ids = [m["node_id"] for m in group["mentions"] if m["node_id"] in data.visible_nodes]
    if not concept_id or not node_ids:
        return None
    return concept_id, data.visible_nodes[node_ids[0]]


def verify_concept_links(ctx: StageContext, data: ConceptData, drafts: list[tuple]) -> dict[str, dict]:
    """Each link is verified by the model, like any other relationship."""
    payloads = [
        relations.verification_payload(
            relationship, describe_group(ctx, data, first), describe_group(ctx, data, second))
        for relationship, first, second in drafts
    ]
    checks = ask_in_batches(ctx, verify_relationship_reasoning.STEP, verify_relationship_reasoning.BATCH_STEP,
                            payloads, "relationship_id", ctx.config.models["verify_batch_size"])
    return {
        relationship["relationship_id"]: relations.finish(
            relationship, check.output.model_dump() if check.output else None)
        for (relationship, _, _), check in zip(drafts, checks)
    }
