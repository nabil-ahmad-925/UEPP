"""Stage 5: classify, check and store relationships; conditions and chains (steps 32 to 42).

Every row of a run belongs to the run's tenant: a link touching a client node is the client's.
"""
import re
from dataclasses import dataclass

from langchain_core.runnables.config import ContextThreadPoolExecutor
from sqlalchemy.orm import Session

from uepp.repositories.clauses import select_classes_by_node, select_document_clauses
from uepp.repositories.documents import select_visible_documents
from uepp.repositories.nodes import select_visible_nodes
from uepp.repositories.pairs import select_pending_pairs, select_referencing_pairs, update_pair_status
from uepp.repositories.relationships import (
    save_chains, save_relationships, save_rules, select_relationship_ids, select_ruled_node_ids,
    select_visible_relationships,
)
from uepp.core.ids import make_id
from uepp.core.tenant import ownership
from uepp.ingestion.chains import (
    classify_pair, detect_potential_conflicts, extract_conditions, verify_relationship_reasoning,
)
from uepp.ingestion.context import StageContext
from uepp.schemas.enums import NodeKind
from uepp.services import relationship_service as relations
from uepp.services.conditions import build_tree, effect_of, from_model, mark_judgment


@dataclass
class RelationshipData:
    """What the stage reads before it starts."""

    pairs: list[dict]            # pairs still waiting to be classified
    referencing: list[dict]      # pairs that contain a written reference
    clauses: list[dict]
    stored_ids: set              # relationships already saved for this document
    ruled_node_ids: set          # nodes that already have a condition rule
    nodes: dict[str, dict]       # every visible node, by node_id
    titles: dict[str, str]       # document_id -> title
    classes: dict                # node_id -> requirement classes
    existing: list[dict]         # visible relationships usable for governing


@dataclass
class RelationshipResult:
    relationships: dict[str, dict]
    rules: list[dict]
    chains: list[dict]
    pair_statuses: list[tuple]


def process_relationships(ctx: StageContext) -> RelationshipResult:
    with ctx.timed("load data"):
        data = load(ctx)
    full_ids = full_analysis_ids(ctx, data)

    # 1. Relationships: first the ones code can prove, then the ones the model proposes.
    answers = ask_about_pairs(ctx, data)
    code_drafts = draft_code_links(ctx, data, full_ids)
    model_drafts, pair_statuses = draft_model_links(ctx, data, answers, code_drafts)
    drafts = code_drafts + model_drafts
    rows = verify_drafts(ctx, data, drafts)

    # 2. Conditions, conflicts and chains, built on those relationships.
    # The two sets of questions do not depend on each other, so they are asked at the same time.
    # Conflict rows are added afterwards: the rules are built from the rows as they were before.
    with ContextThreadPoolExecutor(max_workers=2) as pool:
        rules_job = pool.submit(build_rules, ctx, data, rows, full_ids)
        conflicts_job = pool.submit(ask_about_conflicts, ctx, data, drafts)
        rules, conflicts = rules_job.result(), conflicts_job.result()
    add_conflicts(ctx, data, conflicts, rows)
    chains = build_chains(ctx, data, rows)

    return RelationshipResult(rows, rules, chains, pair_statuses)


def store_relationships(session: Session, ctx: StageContext, result: RelationshipResult) -> None:
    tenant = ctx.tenant
    save_relationships(session, tenant, result.relationships.values())
    save_rules(session, tenant, result.rules)
    save_chains(session, tenant, result.chains)
    update_pair_status(session, tenant, result.pair_statuses)


def load(ctx: StageContext) -> RelationshipData:
    tenant, scope, doc_id = ctx.tenant, ctx.scope, ctx.document["document_id"]
    with ctx.services.db.session() as session:
        return RelationshipData(
            pairs=select_pending_pairs(session, tenant, doc_id),
            referencing=select_referencing_pairs(session, tenant, doc_id),
            clauses=select_document_clauses(session, tenant, doc_id),
            stored_ids=select_relationship_ids(session, tenant, doc_id),
            ruled_node_ids=select_ruled_node_ids(session, tenant, ctx.document["ingestion_run_id"]),
            nodes={n["node_id"]: n for n in select_visible_nodes(session, scope)},
            titles={d["document_id"]: d["title"] for d in select_visible_documents(session, scope)},
            classes=select_classes_by_node(session, scope),
            existing=select_visible_relationships(session, scope, governing_only=True),
        )


def full_analysis_ids(ctx: StageContext, data: RelationshipData) -> set[str]:
    """Nodes to analyse in full: all of other documents, and the chosen sections of this one."""
    doc_id = ctx.document["document_id"]
    return {node_id for node_id, n in data.nodes.items()
            if n["document_id"] != doc_id or n["analysis_level"] == "full"}


def passage(data: RelationshipData, node_id: str) -> dict:
    """How one node is shown to the model."""
    node = data.nodes[node_id]
    return {
        "node_id": node_id, "text": node["clean_text"], "document": data.titles[node["document_id"]],
        "edition": node["edition"], "date": node["revision_date"] or "", "section": node["section_path"],
        "section_number": node["section_number"], "table": node["table_label"],
        "table_header": node["header_context"],
        "footnotes": [data.nodes[f]["clean_text"] for f in node["footnote_ids"] if f in data.nodes],
    }


def pair_payload(data: RelationshipData, pair: dict) -> dict:
    return {"pair_id": pair["pair_id"], "first": passage(data, pair["source_node_id"]),
            "second": passage(data, pair["target_node_id"])}


def ends_of(pair: dict) -> frozenset:
    return frozenset((pair["source_node_id"], pair["target_node_id"]))


# --- Relationships ---

def ask_about_pairs(ctx: StageContext, data: RelationshipData) -> list:
    payloads = [pair_payload(data, pair) for pair in data.pairs]
    return ctx.ask_ai(classify_pair.STEP, payloads, "pair_id")


def draft_code_links(ctx: StageContext, data: RelationshipData, full_ids: set[str]) -> list[dict]:
    """Links proven by code: written references and classifications."""
    document = ctx.document
    owner = ownership(document)
    drafts = []
    # Every written pointer is recorded, whatever the model says about the pair.
    for pair in data.referencing:
        for ref in pair["signals"]["explicit_reference"]:
            source, target = data.nodes[ref["from"]], data.nodes[ref["to"]]
            quote = relations.reference_quote(source, ref["text"])
            drafts.append(relations.build_relationship(
                document, "EXPLICIT_REFERENCE", source, target, source, quote, "explicit_wording",
                justification=f"The passage cites the target as {ref['text']!r}. A citation alone shows no dependency.",
                **owner,
            ))
    full_clauses = [c for c in data.clauses if c["node_id"] in full_ids]
    drafts += relations.classification_links(document, full_clauses, data.nodes, **owner)
    return [d for d in drafts if d["relationship_id"] not in data.stored_ids]  # earlier passes are not redone


def draft_model_links(ctx: StageContext, data: RelationshipData, answers: list,
                      code_drafts: list[dict]) -> tuple[list[dict], list[tuple]]:
    """Turn the model's answers into drafts, and decide the status of every pair."""
    # Links made by code are not replaced by the model's.
    taken = {d["relationship_id"] for d in code_drafts} | data.stored_ids
    drafts, statuses = [], []
    for pair, result in zip(data.pairs, answers):
        out = result.output
        if not out:
            statuses.append((pair["pair_id"], "dropped", "classification returned no valid output"))
        elif out.type == "EXPLICIT_REFERENCE":
            # Written references are already recorded by code; an unwritten one is invented.
            statuses.append(reference_status(pair, out))
        else:
            draft = draft_from_answer(ctx, data, pair, out)
            if draft["relationship_id"] not in taken:
                drafts.append(draft)
            statuses.append((pair["pair_id"], "classified", None))
    return drafts, statuses


def ordered_ends(pair: dict, out) -> tuple[str, str]:
    first, second = pair["source_node_id"], pair["target_node_id"]
    return (first, second) if out.direction == "first_to_second" else (second, first)


def reference_status(pair: dict, out) -> tuple:
    source, target = ordered_ends(pair, out)
    references = pair["signals"].get("explicit_reference", [])
    if any(r["from"] == source and r["to"] == target for r in references):
        return pair["pair_id"], "classified", None
    return pair["pair_id"], "dropped", "no written reference from source to target"


def draft_from_answer(ctx: StageContext, data: RelationshipData, pair: dict, out) -> dict:
    source, target = ordered_ends(pair, out)
    in_pair = out.evidence_node_id in (pair["source_node_id"], pair["target_node_id"])
    evidence = data.nodes[out.evidence_node_id] if in_pair else None
    valid = relations.validate_quote_in_source(evidence, out.evidence_quote)
    basis = relations.check_type_basis(
        out.type, out.evidence_quote, valid, ctx.config.ingestion["relationship_cues"])
    details = {}
    if out.type == "POTENTIAL_CONFLICT":
        details = {
            name: {key: passage(data, node_id)[key] for key in ("node_id", "document", "edition", "date")}
            for name, node_id in (("first", source), ("second", target))
        }
    return relations.build_relationship(
        ctx.document, out.type, data.nodes[source], data.nodes[target], evidence, out.evidence_quote, basis,
        justification=out.justification.strip() or None, conditions=out.conditions, uncertainty=out.uncertainty,
        confidence=out.confidence, details=details, **ownership(ctx.document),
    )


def verify_drafts(ctx: StageContext, data: RelationshipData, drafts: list[dict]) -> dict[str, dict]:
    """The model double-checks the drafts that need it. Returns the final rows by relationship_id."""
    paired = paired_nodes(data)
    checkable = [d for d in drafts if d["type_basis"] != "unsupported"
                 and d["type"] not in ("RELATED_TOPIC", "POTENTIAL_CONFLICT")]
    payloads = [
        relations.verification_payload(
            d, passage(data, d["source_id"]), passage(data, d["target_id"]), nearby_passages(ctx, data, paired, d))
        for d in checkable
    ]
    checks = ctx.ask_ai(verify_relationship_reasoning.STEP, payloads, "relationship_id")
    verified = {c.output.relationship_id: c.output.model_dump() for c in checks if c.output}
    return {d["relationship_id"]: relations.finish(d, verified.get(d["relationship_id"])) for d in drafts}


def paired_nodes(data: RelationshipData) -> dict[str, list[str]]:
    """node_id -> the nodes it is paired with."""
    paired: dict[str, list[str]] = {}
    for pair in data.pairs:
        paired.setdefault(pair["source_node_id"], []).append(pair["target_node_id"])
        paired.setdefault(pair["target_node_id"], []).append(pair["source_node_id"])
    return paired


def nearby_passages(ctx: StageContext, data: RelationshipData, paired: dict, draft: dict) -> list[dict]:
    """Other passages paired with either end, shown so the model can spot contrary evidence."""
    ends = {draft["source_id"], draft["target_id"]}
    found = dict.fromkeys(
        node_id for end in (draft["source_id"], draft["target_id"]) for node_id in paired.get(end, [])
        if node_id not in ends
    )
    limit = ctx.config.budgets["verification"]["other_passages"]
    return [passage(data, node_id) for node_id in list(found)[:limit]]


# --- Conditions: one condition tree for every requirement or exception (V5 F02) ---

def build_rules(ctx: StageContext, data: RelationshipData, rows: dict, full_ids: set[str]) -> list[dict]:
    wanted = select_rule_nodes(ctx, data, rows, full_ids)
    payloads = [{
        "node_id": node_id,
        "sources": condition_sources(data, node_id, linked),
        "stated_conditions": [c for r in linked for c in r["conditions"]],
    } for node_id, linked in wanted.items()]
    results = ctx.ask_ai(extract_conditions.STEP, payloads, "node_id")
    return [build_rule_row(ctx, data, r.output, wanted[r.output.node_id]) for r in results if r.output]


def select_rule_nodes(ctx: StageContext, data: RelationshipData, rows: dict,
                      full_ids: set[str]) -> dict[str, list[dict]]:
    """node_id -> the relationships that carry conditions for it, for every node that needs a tree."""
    doc_id = ctx.document["document_id"]
    requirements = {c["node_id"] for c in data.clauses if c["class_status"] != "UNRESOLVED"}
    requirements |= {
        node_id for node_id, n in data.nodes.items()
        if n["document_id"] == doc_id and n["kind"] != NodeKind.HEADING and n["role"] in ("requirement", "exception")
    }
    requirements &= full_ids

    conditional = conditional_links(ctx, data, rows)
    new_links = [r for r in conditional if r["relationship_id"] in rows]
    changed = {r["source_id"] for r in new_links}
    changed |= {i for r in new_links for i in (r["source_id"], r["target_id"]) if i in requirements}
    requirements = (requirements - data.ruled_node_ids) | changed  # a tree is redone only when it gains a link

    in_order = sorted(requirements, key=lambda i: (data.nodes[i]["document_id"], data.nodes[i]["ordinal"]))
    return {i: [r for r in conditional if i in (r["source_id"], r["target_id"])] for i in in_order}


def conditional_links(ctx: StageContext, data: RelationshipData, rows: dict) -> list[dict]:
    """Usable node-to-node relationships that carry a condition."""
    condition_types = ctx.config.ingestion["condition_types"]
    latest = {r["relationship_id"]: r for r in [*data.existing, *rows.values()]}
    return [r for r in latest.values()
            if r["usable_for_governing"] and r["source_kind"] == r["target_kind"] == "node"
            and (r["type"] in condition_types or r["conditions"])]


def condition_sources(data: RelationshipData, node_id: str, linked: list[dict]) -> list[dict]:
    """The node, the nodes linked to it, and all their footnotes."""
    ids = [node_id, *(i for r in linked for i in (r["source_id"], r["target_id"]))]
    ids += [f for i in list(ids) for f in data.nodes[i]["footnote_ids"] if f in data.nodes]
    return [passage(data, i) for i in dict.fromkeys(ids)]


def build_rule_row(ctx: StageContext, data: RelationshipData, out, linked: list[dict]) -> dict:
    doc_id, node_id = ctx.document["document_id"], out.node_id
    pattern = ctx.config.ingestion["judgment_pattern"]
    items = mark_judgment(from_model([i.model_dump() for i in out.items]), pattern)
    judgment = record_judgment_gap(ctx, node_id, out, items)
    return {
        "rule_id": make_id(doc_id, "rule", node_id), **ownership(ctx.document), "node_id": node_id,
        "document_id": data.nodes[node_id]["document_id"], "edition": data.nodes[node_id]["edition"],
        "relationship_ids": [r["relationship_id"] for r in linked], "kind": out.kind,
        "tree": build_tree(items) or {"op": "ALL", "items": []},
        "rule_limit": effect_of(out.limit.model_dump() if out.limit else None),
        "logic_note": None if out.logic_clear else out.logic_note, "judgment_required": judgment,
        "evidence_status": rule_status(ctx, node_id, out, linked),
    }


def record_judgment_gap(ctx: StageContext, node_id: str, out, items: list[dict]) -> bool:
    """True when the rule needs an engineer's judgment; records the gap if so."""
    judged = [i["quote"] for i in items if i["judgment_required"] and i["quote"]]
    if out.limit and re.search(ctx.config.ingestion["judgment_pattern"], out.limit.quote):
        judged.append(out.limit.quote)
    judgment = bool(judged) or any(i["judgment_required"] for i in items)
    if judgment:
        ctx.gap("extract_conditions", "judgment_required", node_id,
                "needs engineering review: " + "; ".join(judged))
    return judgment


def rule_status(ctx: StageContext, node_id: str, out, linked: list[dict]) -> str:
    if not out.logic_clear:
        ctx.gap("extract_conditions", "condition_logic_unclear", node_id, out.logic_note)
        return "UNRESOLVED"
    if linked:
        return relations.weakest(r["evidence_status"] for r in linked)
    # Quotes are verified, but no second reasoning check covers a tree.
    return "EVIDENCE_SUPPORTED_INFERENCE"


# --- Potential conflicts: raised, never resolved ---

def ask_about_conflicts(ctx: StageContext, data: RelationshipData, drafts: list[dict]) -> list[tuple]:
    """Ask the model about each likely pair. Returns (pair, result)."""
    pairs = select_conflict_pairs(ctx, data, drafts)
    payloads = [pair_payload(data, pair) for pair in pairs]
    return list(zip(pairs, ctx.ask_ai(detect_potential_conflicts.STEP, payloads, "pair_id")))


def add_conflicts(ctx: StageContext, data: RelationshipData, conflicts: list[tuple], rows: dict) -> None:
    """Add a POTENTIAL_CONFLICT row for each pair the model says is in conflict."""
    for pair, result in conflicts:
        out = result.output
        if not out or not out.conflict:
            continue
        ends = sorted([(pair["source_node_id"], out.first.quote), (pair["target_node_id"], out.second.quote)])
        row = build_conflict_row(ctx, data, ends, out.reason)
        reverse = make_id(ctx.document["document_id"], ends[1][0], ends[0][0], "POTENTIAL_CONFLICT")
        rows.pop(reverse, None)
        rows[row["relationship_id"]] = row


def select_conflict_pairs(ctx: StageContext, data: RelationshipData, drafts: list[dict]) -> list[dict]:
    """Pairs of two classified requirements, and any pair already proposed as a conflict (those first)."""
    proposed = {frozenset((d["source_id"], d["target_id"])) for d in drafts if d["type"] == "POTENTIAL_CONFLICT"}
    chosen = [
        pair for pair in data.pairs
        if ends_of(pair) in proposed
        or (data.classes.get(pair["source_node_id"]) and data.classes.get(pair["target_node_id"]))
    ]
    chosen.sort(key=lambda pair: ends_of(pair) not in proposed)
    return chosen[: ctx.config.budgets["conflicts"]["max_pairs"]]


def build_conflict_row(ctx: StageContext, data: RelationshipData, ends: list[tuple], reason: str) -> dict:
    """`ends` is [(node_id, quote), (node_id, quote)]."""
    sides = {}
    for name, (node_id, quote) in zip(("first", "second"), ends):
        shown = passage(data, node_id)
        sides[name] = {"node_id": node_id, "quote": quote, "date": shown["date"], "edition": shown["edition"],
                       "document": shown["document"]}
    (first_id, first_quote), (second_id, _) = ends
    draft = relations.build_relationship(
        ctx.document, "POTENTIAL_CONFLICT", data.nodes[first_id], data.nodes[second_id], data.nodes[first_id],
        first_quote, "inferred", uncertainty=reason, justification=reason, details=sides,
        **ownership(ctx.document),
    )
    return relations.finish(draft, None)


# --- Dependency chains ---

def build_chains(ctx: StageContext, data: RelationshipData, rows: dict) -> list[dict]:
    graph = {r["relationship_id"]: r for r in [*data.existing, *rows.values()]}
    chains = relations.build_dependency_chains(
        list(graph.values()), ctx.config.ingestion["chain_types"], set(rows), ctx.config.budgets["chains"])
    return [build_chain_row(ctx, data, chain) for chain in chains]


def build_chain_row(ctx: StageContext, data: RelationshipData, chain: dict) -> dict:
    doc_id = ctx.document["document_id"]
    return {
        "chain_id": make_id(doc_id, "chain", *chain["relationship_ids"]), **ownership(ctx.document),
        "document_id": doc_id, "edition": ctx.document["edition"], "strength": chain["strength"],
        "start_node_id": chain["node_ids"][0],
        "steps": [{"node_id": n, "relationship_id": r}
                  for n, r in zip(chain["node_ids"][1:], chain["relationship_ids"])],
        "source_editions": [
            {"node_id": n, "document_id": data.nodes[n]["document_id"], "edition": data.nodes[n]["edition"]}
            for n in chain["node_ids"]],
    }
