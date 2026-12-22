"""Candidate pairs, scoring, validation checks, evidence status and chains (steps 29 to 41)."""
import re
from collections import defaultdict
from itertools import combinations

from uepp.core.ids import make_id
from uepp.core.tracing import traceable
from uepp.patterns import LABEL
from uepp.services.classification_service import row_text
from uepp.services.quotes import normalize_label, quote_in
from uepp.services.text_service import split_clauses, table_parts

TOPICAL = "RELATED_TOPIC"
GOVERNING = ("SOURCE_DEFINED", "EVIDENCE_SUPPORTED_INFERENCE")
_STRENGTH = {"SOURCE_DEFINED": 3, "EVIDENCE_SUPPORTED_INFERENCE": 2, "DISCOVERY_CANDIDATE": 1, "UNRESOLVED": 0}


# ---------------------------------------------------------------- stage 4
# A heading that names itself: "Topic 604 - Roles", "Figure 62.2 Types of Structures", "CHAPTER 610".
_SELF_NAMED = re.compile(r"^\s*(Topic|Figure|Chapter)\s+(\d+(?:[.\-]\d+)*[A-Za-z]?(?:\([A-Za-z0-9]+\))*)(?![\w.])", re.IGNORECASE)


def _is_contents_line(text: str) -> bool:
    return bool(re.search(r"\.{5}", text))  # dotted leaders: "Figure 62.2 Types of Structures ..... 60-3"


def _headings_of(node: dict) -> str:
    """The text that heads a node: a heading or caption node, or the heading part at the start of a concept."""
    if node["kind"] in ("heading", "table_caption"):
        return node["clean_text"]
    if node["kind"] == "concept" and node.get("heading_end"):
        return node["clean_text"][: node["heading_end"]]
    return ""


def _self_named(node: dict) -> list[tuple[str, str]]:
    """(kind, label) for every topic, figure or chapter a node's heading names itself as.

    A concept can start with several headings ("CHAPTER 10 – … Topic 11 – … 11.1 …"); each one counts.
    """
    text = _headings_of(node)
    if not text or _is_contents_line(text):
        return []   # contents lines point at the real heading
    found = []
    for start in [0] + [m.start() for m in re.finditer(r"\s(?=(?:Topic|Figure|Chapter)\s)", text, re.IGNORECASE)]:
        if match := _SELF_NAMED.match(text[start:]):
            found.append((match[1].lower(), normalize_label(match[2])))
    return found


_CAPTION_LINE = re.compile(rf"^\s*(Figure|Table)\s+({LABEL})(?![\w.])", re.IGNORECASE)


def _captions_in(node: dict) -> list[tuple[str, str]]:
    """(kind, label) of every figure or table caption printed on its own line inside a concept."""
    if node["kind"] != "concept":
        return []
    found = []
    for line in (node.get("raw_text") or "").split("\n"):
        if (match := _CAPTION_LINE.match(line)) and not _is_contents_line(line):
            found.append((match[1].lower(), normalize_label(match[2])))
    return found


def _targets(nodes: list[dict]) -> dict[tuple[str, str, str], str]:
    """(document, kind, label) -> node a pointer resolves to."""
    found: dict[tuple[str, str, str], tuple[int, str]] = {}
    for node in nodes:
        keys = []
        if node["section_number"] and node["kind"] not in ("table_row", "table"):
            # Prefer the first substantive node of a section over its heading.
            rank = 1 if node["kind"] == "heading" else 0
            keys.append((("section", normalize_label(node["section_number"])), rank))
            # A section whose heading was joined to its first sub-section has no node of its own:
            # its pointer goes to the first node under it.
            for step in (node.get("section_path") or [])[:-1]:
                if step.get("number"):
                    keys.append((("section", normalize_label(step["number"])), 2))
        if node["table_label"] and node["kind"] in ("table_caption", "table_row", "table"):
            keys.append((("table", node["table_label"]), 1 if node["kind"] == "table_row" else 0))
        for named in _self_named(node):
            keys.append((named, 0))
        # A figure is a picture with a caption line inside a concept: the concept is where the pointer leads.
        # A table caption line counts too, after the table's own rows.
        for kind, label in _captions_in(node):
            keys.append(((kind, label), 0 if kind == "figure" else 2))
        for (kind, label), rank in keys:
            key = (node["document_id"], kind, label)
            if key not in found or rank < found[key][0]:
                found[key] = (rank, node["node_id"])
    return {k: v for k, (_, v) in found.items()}


_MANUAL_NAME = re.compile(r"\b((?:[A-Z][A-Za-z&.\-]*\s+){1,4}(?:Manual|Specifications|Plans|Code|Act))\b")


def _why_unresolved(node: dict, named: list[str], documents: list[dict]) -> str:
    """Say where the target should have been, so that "not ingested yet" can be told from "not found"."""
    if named:
        names = [d.get("short_name") or d["title"] for d in documents if d["document_id"] in named]
        return "no matching node in " + ", ".join(names)
    if manual := _MANUAL_NAME.search(node["clean_text"]):
        return f"no matching node; the text names '{manual[1]}', which is not an ingested document"
    return "no matching node"


def _named_documents(text: str, documents: list[dict], own: str) -> list[str]:
    named = []
    for doc in documents:
        if doc["document_id"] == own:
            continue
        for name in filter(None, (doc.get("short_name"), doc["title"])):
            if re.search(rf"(?<![A-Za-z0-9]){re.escape(name)}(?![A-Za-z0-9])", text, re.IGNORECASE):
                named.append(doc["document_id"])
                break
    return named


@traceable
def resolve_references(nodes: list[dict], documents: list[dict], run_document: str):
    """Resolve written pointers. Returns (links touching this document, unresolved ones from it)."""
    targets = _targets(nodes)
    links, unresolved = [], []
    for node in nodes:
        own = node["document_id"]
        if node["kind"] == "table_caption":
            continue  # a caption names itself
        if _is_contents_line(node["clean_text"]):
            continue  # a contents entry lists a page, it does not cite anything
        named = _named_documents(node["clean_text"], documents, own)
        if own != run_document and run_document not in named:
            continue
        for ref in node["explicit_references"]:
            if ref.get("start") is not None and ref["start"] < (node.get("heading_end") or 0):
                continue  # "Topic 11 – Organization" at the head of a concept is its title, not a pointer
            # A chapter is a chapter heading when there is one, otherwise the section with that number.
            label = normalize_label(ref["label"])
            hits = set()
            for d in named or [own]:
                # A chapter or topic without a heading of that name is the section with that number.
                for kind in (ref["kind"], "section") if ref["kind"] in ("chapter", "topic") else (ref["kind"],):
                    # "613.3(5)" is a numbered item inside the 613.3 concept when it has no node of its own.
                    key = next((k for k in (_with_parents(label) if kind == "section" else [label])
                                if (d, kind, k) in targets), None)
                    if key is not None:
                        hits.add(targets[d, kind, key])
                        break
            inside = node["node_id"] in hits
            hits.discard(node["node_id"])
            if inside and not hits:
                continue  # it points at a figure or item inside its own concept: found, and no link is needed
            if len(hits) == 1:
                links.append({"from": node["node_id"], "to": hits.pop(), "text": ref["text"], "label": ref["label"]})
            elif own == run_document and normalize_label(ref["label"]) != normalize_label(node["section_number"] or ""):
                why = "ambiguous" if hits else _why_unresolved(node, named, documents)
                unresolved.append({"node_id": node["node_id"], "text": ref["text"], "label": ref["label"], "reason": why})
    return links, unresolved


def _with_parents(label: str) -> list[str]:
    """'701.2(3)(E)' -> itself, '701.2(3)', '701.2'. Only bracketed items are stripped."""
    chain = [label]
    while chain[-1].endswith(")") and "(" in chain[-1]:
        chain.append(chain[-1][: chain[-1].rfind("(")])
    return chain


def _parent_section(number: str) -> str:
    if number.endswith(")"):
        return number[: number.rfind("(")]
    return number.rsplit(".", 1)[0] if "." in number else ""


_NOT_A_CONCEPT = ("heading", "table_row", "table_caption", "footnote", "table")


def add_neighbour_signals(nodes: list[dict], config: dict, pair) -> None:
    """A section is mostly one node, so "same section" has little to pair. These two signals pair what sits next to it:
    a concept with the next one under the same parent section, and a table with the concept that holds it.
    They use the "structure" signal, so they count as much as the others and need no new weight."""
    siblings: dict[tuple[str, str], str] = {}     # (document, parent section) -> the concept before this one
    holder: dict[tuple[str, str], str] = {}       # (document, section) -> the latest concept of that section
    taken: dict[tuple[str, str | None], int] = defaultdict(int)
    for node in sorted(nodes, key=lambda n: (n["document_id"], n["ordinal"])):
        number, document = node["section_number"], node["document_id"]
        if not number:
            continue
        if node["kind"] == "table":
            concept = holder.get((document, number))
            if concept and config.get("tables_in_section", True):
                if (found := pair(node["node_id"], concept)) is not None:
                    found.setdefault("structure", "table_in_section")
        elif node["kind"] == "table_row":
            concept = holder.get((document, number))
            key = (concept or "", node["table_label"])
            if concept and taken[key] < config.get("table_rows_per_section", 0):
                taken[key] += 1
                if (found := pair(node["node_id"], concept)) is not None:
                    found.setdefault("structure", "table_in_section")
        elif node["kind"] not in _NOT_A_CONCEPT:
            holder[(document, number)] = node["node_id"]
            parent = _parent_section(number)
            if parent and config.get("sibling_sections", True):
                if before := siblings.get((document, parent)):
                    if (found := pair(before, node["node_id"])) is not None:
                        found.setdefault("structure", "sibling_section")
                siblings[(document, parent)] = node["node_id"]


@traceable
def generate_candidate_pairs(nodes: list[dict], run_document: str, links: list[dict], concept_links: list[dict],
                             neighbours: list[dict], classes: dict, config: dict,
                             class_rules: list[tuple[str, str, str]] = ()) -> list[dict]:
    """class_rules: (classified node, passage stating the class rule, class)."""
    by_id = {n["node_id"]: n for n in nodes}
    # Indexed nodes of this document wait until their section is promoted.
    mine = {n["node_id"] for n in nodes
            if n["document_id"] == run_document and n.get("analysis_level", "full") == "full"}
    signals: dict[tuple[str, str], dict] = defaultdict(dict)

    def pair(a: str, b: str) -> dict | None:
        if a == b or a not in by_id or b not in by_id or not (a in mine or b in mine):
            return None
        return signals[tuple(sorted((a, b)))]

    for link in links:
        if (found := pair(link["from"], link["to"])) is not None:
            found.setdefault("explicit_reference", []).append(link)
    members: dict[str, set[str]] = defaultdict(set)
    names: dict[str, str] = {}
    for link in concept_links:
        node = by_id.get(link["node_id"])
        if node and node["kind"] != "heading":
            members[link["concept_key"]].add(link["node_id"])
            names[link["concept_key"]] = link["canonical_name"]
    for key, ids in members.items():
        if len(ids) > config["max_nodes_per_concept"]:
            continue
        for a, b in combinations(sorted(ids), 2):
            if (found := pair(a, b)) is not None:
                found.setdefault("shared_concept", []).append(names[key])
    ordered = sorted((n for n in nodes if n["document_id"] == run_document), key=lambda n: n["ordinal"])
    for node in ordered:
        for footnote in node["footnote_ids"]:
            if (found := pair(node["node_id"], footnote)) is not None:
                found["structure"] = "table_footnote"
    sections: dict[tuple[str, str], list[str]] = defaultdict(list)
    for node in sorted(nodes, key=lambda n: (n["document_id"], n["ordinal"])):
        if node["section_number"] and node["kind"] not in ("heading", "table_row", "table_caption", "table"):
            sections[node["document_id"], node["section_number"]].append(node["node_id"])
    add_neighbour_signals(nodes, config, pair)
    limit = config["max_nodes_per_section"]
    for (document, number), members_of in sections.items():
        same = list(combinations(members_of[:limit], 2))
        parent = sections.get((document, _parent_section(number)), [])
        nested = [(child, above) for child in members_of[:limit] for above in parent[:limit]]
        for signal, found_pairs in (("same_section", same), ("parent_child", nested)):
            for a, b in found_pairs:
                if (found := pair(a, b)) is not None:
                    found.setdefault("structure", signal)
    for node_id, rule_node, requirement_class in class_rules:
        if (found := pair(node_id, rule_node)) is not None:
            found["requirement_class"] = sorted({*found.get("requirement_class", []), requirement_class})
    for row in neighbours:
        if (found := pair(row["source_id"], row["target_id"])) is not None:
            found["similarity"] = round(float(row["score"]), 4)
    for (a, b), found in signals.items():
        if classes.get(a) and classes.get(b):
            found["requirement_class"] = sorted({*found.get("requirement_class", []), *classes[a], *classes[b]})
    return [{"nodes": key, "signals": found} for key, found in signals.items()]


@traceable
def score_pairs(pairs: list[dict], weights: dict) -> list[dict]:
    for pair in pairs:
        found = pair["signals"]
        score = sum(weights[name] for name in found if name not in ("similarity", "shared_concept"))
        score += weights["similarity"] * found.get("similarity", 0.0)
        score += weights["shared_concept"] * min(len(set(found.get("shared_concept", []))), 3)
        pair["score"] = round(score, 4)
    return pairs


@traceable
def apply_pair_budget(pairs: list[dict], config: dict) -> list[dict]:
    """Returns every pair; those outside the budget carry a drop_reason."""
    kept, per_node = 0, defaultdict(int)
    result = []
    for pair in sorted(pairs, key=lambda p: (-p["score"], p["nodes"])):
        a, b = pair["nodes"]
        explicit = "explicit_reference" in pair["signals"]
        reason = None
        if pair["score"] < config["min_score"]:
            reason = "score below the minimum"
        # Written references are never crowded out by the per-node limit.
        elif not explicit and max(per_node[a], per_node[b]) >= config["max_pairs_per_node"]:
            reason = "per-node pair limit"
        elif kept >= config["max_pairs_per_document"]:
            reason = "document pair budget"
        else:
            per_node[a] += 1
            per_node[b] += 1
            kept += 1
        result.append({**pair, "drop_reason": reason})
    return result


# ---------------------------------------------------------------- stage 5
@traceable
def validate_quote_in_source(node: dict | None, quote: str) -> bool:
    return node is not None and quote_in(quote, node["clean_text"])


@traceable
def check_type_basis(relation_type: str, quote: str, quote_valid: bool, cues: dict) -> str:
    """Whether the quoted wording itself states the relationship type."""
    if not quote_valid:
        return "unsupported"
    if relation_type == "EXPLICIT_REFERENCE":
        return "explicit_wording"  # recorded only from a pointer that code found
    pattern = cues.get(relation_type)
    return "explicit_wording" if pattern and re.search(pattern, quote) else "inferred"


_CHECKS = ("type_ok", "direction_ok", "scope_ok", "conditions_ok")


def _all_checks_pass(verification: dict | None) -> bool:
    return (verification is not None and all(verification[k] == "yes" for k in _CHECKS)
            and verification["evidence_sufficiency"] == "sufficient")


@traceable
def assign_evidence_status(relation_type: str, basis: str, verification: dict | None,
                           justification: str | None) -> tuple[str, str | None]:
    """V5 F01. Status follows the evidence, not how the relationship was found."""
    if relation_type == "POTENTIAL_CONFLICT":
        return "UNRESOLVED", "potential conflict: a person must resolve it"
    if basis == "unsupported":
        return "DISCOVERY_CANDIDATE", "quote check failed: evidence quote not found in the cited source"
    if relation_type == "EXPLICIT_REFERENCE":
        return "SOURCE_DEFINED", None  # the pointer is written; governing use is decided separately
    if relation_type == TOPICAL:
        return "DISCOVERY_CANDIDATE", "shared topic only"
    if verification is None:
        return "UNRESOLVED", "reasoning was not verified"
    note = verification["reason"]
    if verification["evidence_sufficiency"] == "conflicting":
        return "UNRESOLVED", f"conflicting evidence: {note}"
    for answer, label in (("no", "rejected"), ("unclear", "unclear on")):
        if found := [k.removesuffix("_ok") for k in _CHECKS if verification[k] == answer]:
            return "DISCOVERY_CANDIDATE", f"reasoning check {label} {', '.join(found)}: {note}"
    if verification["evidence_sufficiency"] != "sufficient":
        return "DISCOVERY_CANDIDATE", f"evidence is not sufficient: {note}"
    if not (justification or "").strip():
        return "DISCOVERY_CANDIDATE", "no justification of why the link matters"
    return ("SOURCE_DEFINED" if basis == "explicit_wording" else "EVIDENCE_SUPPORTED_INFERENCE"), None


def verification_fields(relation_type: str, basis: str, verification: dict | None) -> dict:
    """The V5 F01 columns. reasoning_verified covers the type and the conditions."""
    found = verification or {}
    answers = [found.get("type_ok"), found.get("conditions_ok")]
    reasoning = next((a for a in ("no", "unclear", "yes") if a in answers), None)
    sufficiency = found.get("evidence_sufficiency")
    if relation_type == "POTENTIAL_CONFLICT":
        sufficiency = "conflicting"
    elif basis == "unsupported" or verification is None:
        sufficiency = "unresolved"
    return {
        "quote_verified": "no" if basis == "unsupported" else "yes",
        "reasoning_verified": reasoning, "reasoning_note": found.get("reason"),
        "direction_verified": found.get("direction_ok"), "scope_verified": found.get("scope_ok"),
        "evidence_sufficiency": sufficiency,
    }


def finish(relationship: dict, verification: dict | None) -> dict:
    """A governing use needs a governing status, every check passed and sufficient evidence."""
    relation_type, basis = relationship["type"], relationship["type_basis"]
    status, reason = assign_evidence_status(relation_type, basis, verification, relationship.get("justification"))
    details = dict(relationship.get("details") or {})
    if verification and verification.get("conflicting_node_id"):
        details["conflicting_node_id"] = verification["conflicting_node_id"]
    return {
        **relationship, **verification_fields(relation_type, basis, verification), "details": details,
        "verification": verification, "evidence_status": status,
        "status_reason": reason or relationship.get("status_reason"),
        "usable_for_governing": (status in GOVERNING and relation_type != TOPICAL and basis != "unsupported"
                                 and _all_checks_pass(verification)),
    }


def reference_quote(node: dict, reference_text: str) -> str:
    """The sentence (or table row) of the source that contains the written pointer."""
    text = node["clean_text"]
    if node["kind"] == "table":
        position = text.find(reference_text)
        for start, end in table_parts(node):
            if start <= position < end:
                return text[start:end]
        return text
    if node["kind"] != "table_row":
        position = text.find(reference_text)
        for start, end in split_clauses(text):
            if start <= position < end:
                return text[start:end]
    return text


def build_relationship(run_document: dict, relation_type: str, source: dict, target: dict, evidence: dict | None,
                       quote: str, basis: str, *, source_kind: str = "node", target_kind: str = "node",
                       source_id: str | None = None, target_id: str | None = None, **extra) -> dict:
    """source and target are the nodes (for concept endpoints, the nodes that evidence them)."""
    source_id, target_id = source_id or source["node_id"], target_id or target["node_id"]
    valid = basis != "unsupported"
    return {
        "relationship_id": make_id(run_document["document_id"], source_id, target_id, relation_type),
        "document_id": run_document["document_id"],
        "source_kind": source_kind, "source_id": source_id, "target_kind": target_kind, "target_id": target_id,
        "source_document_id": source["document_id"], "source_edition": source["edition"],
        "target_document_id": target["document_id"], "target_edition": target["edition"],
        "type": relation_type, "evidence_node_id": evidence["node_id"] if evidence else None,
        "evidence_quote": quote, "doc_hash": evidence["doc_hash"] if valid and evidence else None,
        "location": location(evidence) if valid and evidence else None,
        "conditions": [], "uncertainty": None, "confidence": None, "type_basis": basis,
        "status_reason": None, "justification": None, "details": {}, **extra,
    }


def location(node: dict) -> dict:
    return {"pdf_page": node["pdf_page"], "printed_page": node["printed_page"], "bbox": node["bbox"],
            "section_number": node["section_number"], "table_label": node["table_label"]}


def verification_payload(relationship: dict, source: dict, target: dict, others: list[dict] | None = None) -> dict:
    return {
        "relationship_id": relationship["relationship_id"], "type": relationship["type"],
        "source": source, "target": target, "evidence_quote": relationship["evidence_quote"],
        "conditions": relationship["conditions"], "justification": relationship.get("justification"),
        "other_passages": others or [],
    }


# ---------------------------------------------------------------- table classification links
@traceable
def classification_links(run_document: dict, clauses: list[dict], nodes: dict[str, dict], **extra) -> list[dict]:
    """CLASSIFIED_AS from a clause's node to the table row that code matched to it (V5 F02 chains)."""
    found: dict[tuple[str, str], dict] = {}
    for clause in clauses:
        row = clause["matched_row_node_id"]
        if row and clause["class_basis"] == "table_listing" and clause["node_id"] != row:
            found.setdefault((clause["node_id"], row), clause)
    return [build_relationship(
        run_document, "CLASSIFIED_AS", nodes[source], nodes[target], nodes[target],
        row_text(nodes[target], c["matched_index"]),
        "explicit_wording",
        justification=(f"Table {c['matched_table']} lists index {c['matched_index']} "
                       f"{c['matched_subject']!r}, which gives the clause the class {c['requirement_class']!r}."),
        **extra,
    ) for (source, target), c in found.items()]


# ---------------------------------------------------------------- chains
def weakest(statuses) -> str:
    return min(statuses, key=_STRENGTH.__getitem__)


@traceable
def build_dependency_chains(relationships: list[dict], types: list[str], new_ids: set[str], config: dict) -> list[dict]:
    """Maximal paths over governing relationships; a chain is no stronger than its weakest link."""
    edges: dict[str, list[dict]] = defaultdict(list)
    targets = set()
    for r in sorted(relationships, key=lambda r: r["relationship_id"]):
        if r["usable_for_governing"] and r["type"] in types and r["source_kind"] == r["target_kind"] == "node":
            edges[r["source_id"]].append(r)
            targets.add(r["target_id"])
    starts = sorted(set(edges) - targets) or sorted(edges)
    chains: list[dict] = []

    def walk(node: str, path: list[dict], seen: set[str]) -> None:
        if len(chains) >= config["max_chains"]:
            return
        nexts = [e for e in edges.get(node, []) if e["target_id"] not in seen]
        if not nexts or len(path) >= config["max_length"]:
            if len(path) >= 2 and any(e["relationship_id"] in new_ids for e in path):
                chains.append({
                    "node_ids": [path[0]["source_id"], *[e["target_id"] for e in path]],
                    "relationship_ids": [e["relationship_id"] for e in path],
                    "strength": weakest(e["evidence_status"] for e in path),
                })
            return
        for edge in nexts:
            walk(edge["target_id"], [*path, edge], seen | {edge["target_id"]})

    for start in starts:
        walk(start, [], {start})
    return chains
