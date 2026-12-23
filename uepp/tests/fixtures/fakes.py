"""Scripted stand-ins for the models and for ParadeDB."""
import json
import re

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

TERMS = ["stopping sight distance", "passing sight distance", "design speed", "superelevation"]


def _numbered(block: str) -> list[tuple[int, str]]:
    rows = []
    for line in block.split("\n") if block else []:
        number, _, text = line[1:].partition("] ")
        rows.append((int(number), text))
    return rows


def plan_page(p: dict) -> dict:
    """A scripted planner: a short line that starts with a section number or "(1)" starts a concept."""
    rows, after = _numbered(p["lines"]), _numbered(p["after"])
    starts, tables, previous = [], [], ""
    for number, text in rows:
        first = text.split(" ", 1)[0]
        numbered = first[:1].isdigit() and any(c in first for c in ".-")
        item = first.startswith("(") and first.endswith(")") and first[1:-1].isalnum()
        if text.startswith("[TABLE]"):
            tables.append({"line": number, "label": previous.split()[1] if previous.startswith("Table ") else "",
                           "caption_line": -1, "footnotes": []})
        elif (numbered or item) and len(text) <= 30:
            starts.append((number, first, 2 if numbered else 3))
        previous = text
    if not starts and not p["before"] and rows and not rows[0][1].startswith("[TABLE]"):
        starts.append((rows[0][0], "", 2))   # the start of a document with no headings is a concept
    later = [number for number, text in after if text.split(" ", 1)[0][:1].isdigit() and len(text) <= 30]
    concepts = []
    for i, (number, section, level) in enumerate(starts):
        following = starts[i + 1][0] if i + 1 < len(starts) else (later[0] if later else None)
        concepts.append({"start": number, "end": -1 if following is None else following - 1, "section": section,
                         "level": level, "heading_lines": 1 if section else 0})
    return {"page_id": p["page_id"], "concepts": concepts, "tables": tables}


def default_answer(step: str, p: dict) -> dict:
    if step == "plan_concepts":
        return plan_page(p)
    if step == "classify_node_role":
        return {"node_id": p["node_id"], "role": "requirement"}
    if step == "check_rule_wording":
        return {"item_id": p["item_id"], "is_rule": True, "reason": "-"}
    if step == "classify_node_roles":
        return {"roles": [{"node_id": n["node_id"], "role": "requirement"} for n in p["nodes"]]}
    if step == "extract_terms_from_node":
        found = []
        for term in TERMS:
            if match := re.search(term, p["text"], re.IGNORECASE):
                found.append({"text": match.group(), "kind": "quantity", "quote": p["text"]})
        return {"node_id": p["node_id"], "terms": found}
    if step == "propose_canonical_names":
        source = p["sources"][0]
        return {"group_id": p["group_id"], "canonical_name": p["terms"][0].lower(), "aliases": [],
                "description": "", "properties": [],
                "quotes": [{"node_id": source["node_id"], "quote": source["text"]}]}
    if step == "classify_group_relation":
        names = {p[s]["terms"][0].lower() for s in ("first", "second")}
        if all("sight distance" in n for n in names):
            quotes = [{"node_id": p[s]["sources"][0]["node_id"], "quote": p[s]["sources"][0]["text"]}
                      for s in ("first", "second")]
            return {"group_id": p["group_id"], "relation": "DISTINCT_FROM", "parent": "not_applicable",
                    "reason": "different quantities", "quotes": quotes}
        return {"group_id": p["group_id"], "relation": "NONE", "parent": "not_applicable", "reason": "-", "quotes": []}
    if step == "tag_node_with_concepts":
        ids = [c["concept_id"] for c in p["registry"] if c["name"].lower() in p["text"].lower()]
        return {"node_id": p["node_id"], "concept_ids": ids}
    if step == "discover_authority_model":
        def method(table, name, formatting, words):
            node = next(x for x in p["passages"] if words in x["text"])
            return {"type": "table", "requirement_class": name, "table_label": table, "words": [],
                    "formatting": formatting, "source_quote": words, "source_location": node["node_id"]}

        return {"document_id": p["document_id"], "edition": p["edition"], "order_of_use": [], "status": "RESOLVED",
                "unresolved_reason": None, "methods": [
                    method("9.1A", "Mandatory", "bold", "Boldface text marks Mandatory standards"),
                    method("9.1B", "Advisory", "underline", "Underlined text marks Advisory standards")]}
    if step == "classify_pair":
        first, second = p["first"], p["second"]
        if "Index 203.1" in first["text"]:
            kind, direction, node = "EXPLICIT_REFERENCE", "first_to_second", first
        elif "Index 203.1" in second["text"]:
            kind, direction, node = "EXPLICIT_REFERENCE", "second_to_first", second
        else:
            kind, direction, node = "RELATED_TOPIC", "first_to_second", first
        return {"pair_id": p["pair_id"], "type": kind, "direction": direction, "evidence_node_id": node["node_id"],
                "evidence_quote": node["text"], "justification": "same subject", "conditions": [],
                "uncertainty": "", "confidence": 0.8}
    if step == "verify_relationship_reasoning":
        return {"relationship_id": p["relationship_id"], "type_ok": "yes", "direction_ok": "yes",
                "scope_ok": "yes", "conditions_ok": "yes", "reason": "supported",
                "evidence_sufficiency": "sufficient", "conflicting_node_id": None}
    if step == "detect_potential_conflicts":
        side = lambda s: {"node_id": p[s]["node_id"], "quote": p[s]["text"], "date": p[s]["date"]}
        return {"pair_id": p["pair_id"], "conflict": False, "first": side("first"), "second": side("second"),
                "reason": "-"}
    if step == "extract_conditions":
        return conditions(p["node_id"])
    raise AssertionError(step)


def conditions(node_id, items=(), **changes):
    return {"node_id": node_id, "kind": "requirement", "logic_clear": True, "logic_note": "", "limit": None,
            "items": list(items), **changes}


def condition(item_id, parent=None, *, op=None, role="item", fact=None, source=None, quote=None, value=None,
              compare=None, unit=None, branch=None, effect=None, judgment=False):
    """One item in the shape the model returns."""
    text = {"parent_id": parent, "branch": branch, "fact": fact, "compare": compare, "value": value, "unit": unit,
            "source_node": source, "quote": quote}
    return {"item_id": item_id, "role": role, "op": op or "FACT", "judgment_required": judgment, "effect": effect,
            **{k: v or "" for k, v in text.items()}}


BATCHES = {"classify_group_relations": "classify_group_relation", "check_rule_wordings": "check_rule_wording",
           "propose_canonical_names_batch": "propose_canonical_names",
           "verify_relationships_reasoning": "verify_relationship_reasoning"}


def restore_passages(item, passages):
    """The single-item payload behind one item of a batch."""
    if not isinstance(item, dict):
        return item
    return {k: [{"node_id": i, "text": passages[i]} for i in v] if k == "sources" else restore_passages(v, passages)
            for k, v in item.items()}


class FakeLLM:
    """Stands in for ConfigLLMFactory. `override(step, payload)` may return a dict, raise, or return None."""

    def __init__(self, override=None):
        self.override, self.calls = override, []

    def structured(self, step, schema):
        def answer(messages):
            payload = json.loads(messages[-1].content)
            self.calls.append((step, payload))
            data = self.override(step, payload) if self.override else None
            if data is None and step in BATCHES:
                data = {"results": [self.one(BATCHES[step], restore_passages(item, payload["passages"]))
                                    for item in payload["items"]]}
            if data is None:
                data = default_answer(step, payload)
            # Like the real answer: the raw message carries the model name and the tokens used.
            raw = AIMessage(content="", response_metadata={"model_name": f"fake-{step}"},
                            usage_metadata={"input_tokens": 100, "output_tokens": 10, "total_tokens": 110})
            if data == "unparsable":
                return {"parsed": None, "parsing_error": "bad json", "raw": raw}
            return {"parsed": schema.model_validate(data), "parsing_error": None, "raw": raw}

        return RunnableLambda(answer)

    def one(self, step, payload):
        data = self.override(step, payload) if self.override else None
        return default_answer(step, payload) if data is None else data


class MemoryBM25:
    def __init__(self):
        self.rows, self.fail = {}, False

    def upsert(self, tenant, rows):
        if self.fail:
            raise ConnectionError("search database unreachable")
        for row in rows:
            self.rows[row["node_id"]] = {**row, "tenant": tenant}

    def search(self, tenants, query, document_ids, limit=20):
        words = set(query.lower().split())
        hits = [{"node_id": r["node_id"], "score": float(len(words & set(r["text"].lower().split())))}
                for r in self.rows.values() if r["tenant"] in tenants and r["document_id"] in document_ids]
        return sorted((h for h in hits if h["score"]), key=lambda h: -h["score"])[:limit]

    def prune(self, tenant, document_id, keep):
        keep = {str(k) for k in keep}
        self.rows = {k: r for k, r in self.rows.items()
                     if not (r["tenant"] == tenant and r["document_id"] == document_id and str(k) not in keep)}

    def count(self, tenant, document_id):
        return sum(r["tenant"] == tenant and r["document_id"] == document_id for r in self.rows.values())


def planned(pages, config, planner=plan_page):
    """What stage 2 hands to build_nodes, with the scripted planner standing in for the model."""
    from types import SimpleNamespace

    from uepp.schemas.llm.plan_concepts import PageConceptsOutput
    from uepp.services.concept_plan_service import page_payloads, planning_entries, spans_from_answers

    from uepp.services.concept_plan_service import table_notes

    entries = planning_entries(pages, config["planner"])
    payloads, offsets = page_payloads(entries, config["planner"])
    results = [SimpleNamespace(input=p, output=PageConceptsOutput.model_validate(planner(p))) for p in payloads]
    plans, tables = spans_from_answers(results, offsets)
    return entries, plans, tables, table_notes(results, offsets)


def plan_page_with_notes(p: dict) -> dict:
    """plan_page, and also the caption line and the note lines under each table."""
    answer = plan_page(p)
    rows = _numbered(p["lines"])
    for table in answer["tables"]:
        at = table["line"]
        if at and rows[at - 1][1].startswith("Table "):
            table["caption_line"] = at - 1
        notes = [n for n, text in rows if n > at and text.startswith("(") and text[1:2].isdigit()]
        if notes:
            table["footnotes"] = [{"start": notes[0], "end": notes[-1]}]
    return answer
