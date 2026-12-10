"""Scripted stand-ins for the models and for ParadeDB."""
import json
import re

from langchain_core.runnables import RunnableLambda

TERMS = ["stopping sight distance", "passing sight distance", "design speed", "superelevation"]


def default_answer(step: str, p: dict) -> dict:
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


BATCHES = {"classify_group_relations": "classify_group_relation",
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
            if data == "unparsable":
                return {"parsed": None, "parsing_error": "bad json"}
            return {"parsed": schema.model_validate(data), "parsing_error": None}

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
