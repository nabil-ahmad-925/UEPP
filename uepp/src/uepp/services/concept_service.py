"""Concepts, aliases, grouping and tagging (steps 19 to 28)."""
import heapq
import re
from difflib import SequenceMatcher
from functools import lru_cache
from itertools import combinations

from uepp.core.ids import make_id
from uepp.core.tenant import PUBLIC_TENANT, ownership
from uepp.core.tracing import traceable
from uepp.patterns import LABEL


# Sharing only one of these says nothing about whether two names are related.
STOP_WORDS = frozenset("a an and are as at be by for from in is it its of on or per that the their to with".split())


def _singular(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


@lru_cache(maxsize=100_000)
def normalize_term(term: str) -> str:
    return " ".join(_singular(w) for w in re.findall(r"[a-z0-9]+", term.lower()))


_REFERENCE = re.compile(
    rf"(?:sections?|chapters?|tables?|figures?|index(?:es)?|topics?|articles?|pages?)\s+{LABEL}"
    r"(?:\s*[\u201c\"(:\u2013\u2014-].*)?",   # a pointer may be followed by the title it names: Section 2-1.3 "Scales"
    re.IGNORECASE)


def is_reference(term: str) -> bool:
    """A pointer to another place in a manual, such as "Section 2-1.2", names no concept."""
    return bool(_REFERENCE.fullmatch(term.strip()))


def is_fragment(term: str) -> bool:
    """A bare number or a single letter ("24", "1'", "A") is a scrap of a measurement, not a concept.

    A code that mixes letters and digits ("A10D", "I-5") is kept.
    """
    if len(re.findall(r"[^\W\d_]", term)) >= 2:
        return False
    return not re.search(r"[^\W\d_]\W*\d|\d\W*[^\W\d_]", term)


def _codes(key: str) -> tuple[str, ...]:
    """The numbers and codes in a name, such as a10c or 2 1 2."""
    return tuple(w for w in key.split() if any(c.isdigit() for c in w))


def different_codes(first: list[str], second: list[str]) -> bool:
    """Both names carry numbers or codes and none match, so they are different things."""
    a, b = ({c for k in keys if (c := _codes(k))} for keys in (first, second))
    return bool(a and b) and not a & b


class _Union:
    def __init__(self):
        self.parent: dict[str, str] = {}

    def find(self, x: str) -> str:
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def join(self, a: str, b: str) -> None:
        a, b = sorted((self.find(a), self.find(b)))
        self.parent[b] = a


@traceable
def group_terms(mentions: list[dict], fuzzy_ratio: float) -> list[dict]:
    """Cluster mentions ({text, quote, node_id}) without AI."""
    union = _Union()
    keys = sorted({k for m in mentions if (k := normalize_term(m["text"]))})
    same_words: dict[tuple, str] = {}
    buckets: dict[tuple, list[str]] = {}
    for key in keys:
        words = key.split()
        # Word order may differ, but not the order of numbers: section 1-2 is not section 2-1.
        union.join(same_words.setdefault((tuple(sorted(words)), _codes(key)), key), key)
        # Near spellings are only compared within one word count, opening and set of codes: one
        # changed letter in "a10c" names another drawing. This also keeps the comparison fast.
        buckets.setdefault((len(words), key[:3], _codes(key)), []).append(key)
    for bucket in buckets.values():
        for a, b in combinations(bucket, 2):
            if SequenceMatcher(None, a, b).ratio() >= fuzzy_ratio:
                union.join(a, b)
    # "Long Name (LN)" written in a source links the short form to the long one.
    short_forms = {m["text"].strip() for m in mentions if m["text"].strip().isupper()}
    for mention in mentions:
        long_key = normalize_term(mention["text"])
        initials = "".join(w[0] for w in long_key.split()).upper()
        if initials in short_forms and f"({initials})" in mention["quote"]:
            union.join(long_key, normalize_term(initials))
    groups: dict[str, list[dict]] = {}
    for mention in mentions:
        if key := normalize_term(mention["text"]):
            groups.setdefault(union.find(key), []).append(mention)
    return [{"key": key, "mentions": found, "keys": sorted({normalize_term(m["text"]) for m in found})}
            for key, found in sorted(groups.items())]


def match_registry(group: dict, registry: list[dict]) -> dict | None:
    """Existing concept whose name or alias equals one of the group's terms (the client's rows first)."""
    keys = set(group["keys"])
    for concept in sorted(registry, key=lambda c: (c["tenant_id"] == PUBLIC_TENANT, c["concept_id"])):
        names = {concept["normalized_name"], *(normalize_term(a) for a in concept["aliases"])}
        if keys & names:
            return concept
    return None


def group_sources(group: dict, node_texts: dict[str, str], limit: int) -> list[dict]:
    ids = list(dict.fromkeys(m["node_id"] for m in group["mentions"]))[:limit]
    return [{"node_id": i, "text": node_texts[i]} for i in ids]


def list_introductions(nodes: list[dict]) -> dict[str, str]:
    """list item node_id -> the node that introduces its list (the text ending in ':' above it)."""
    found: dict[str, str] = {}
    intro = document = None
    for node in sorted(nodes, key=lambda n: (n["document_id"], n["ordinal"])):
        if node["document_id"] != document:
            document, intro = node["document_id"], None
        if node["kind"] == "list_item":
            if intro:
                found[node["node_id"]] = intro
        else:
            intro = node["node_id"] if node["clean_text"].rstrip().endswith(":") else None
    return found


def with_introductions(sources: list[dict], introductions: dict[str, str], node_texts: dict[str, str]) -> list[dict]:
    """The same passages, with each list item marked and the passage that introduces it added."""
    out = {s["node_id"]: dict(s) for s in sources}
    for source in sources:
        if intro := introductions.get(source["node_id"]):
            out[source["node_id"]]["introduced_by"] = intro
            out.setdefault(intro, {"node_id": intro, "text": node_texts[intro]})
    return list(out.values())


@traceable
def relation_candidates(new_groups: list[dict], existing: list[dict], limit: int) -> list[tuple[dict, dict]]:
    """Group pairs worth asking about: names that share a word other than a stop word."""
    def words(group):
        return {w for k in group["keys"] for w in k.split()} - STOP_WORDS

    everyone = [*new_groups, *existing]
    vocabulary = [words(g) for g in everyone]
    by_word: dict[str, list[int]] = {}
    for index, found in enumerate(vocabulary):
        for word in found:
            by_word.setdefault(word, []).append(index)
    pairs = {(i, j) for i in range(len(new_groups)) for word in vocabulary[i] for j in by_word[word] if j > i}

    def rank(pair):
        a, b = vocabulary[pair[0]], vocabulary[pair[1]]
        return (-len(a & b) / len(a | b), everyone[pair[0]]["key"], everyone[pair[1]]["key"])

    return [(everyone[i], everyone[j]) for i, j in heapq.nsmallest(limit, pairs, key=rank)]


def concept_row(document: dict, name: str, public_registry: dict[str, str]) -> dict:
    """A concept in the document's tenant. A client's concept links to its public namesake."""
    normalized = normalize_term(name)
    shared = document["tenant_id"] == PUBLIC_TENANT
    return {
        "concept_id": make_id(document["tenant_id"], "concept", normalized), **ownership(document),
        "canonical_name": name, "normalized_name": normalized,
        "public_concept_id": None if shared else public_registry.get(normalized),
    }


def public_names(registry: list[dict]) -> dict[str, str]:
    return {c["normalized_name"]: c["concept_id"] for c in registry if c["tenant_id"] == PUBLIC_TENANT}


@traceable
def load_concept_registry(registry: list[dict]) -> list[dict]:
    """One entry per name; the client's own row stands in for its public namesake."""
    chosen: dict[str, dict] = {}
    for concept in registry:
        current = chosen.get(concept["normalized_name"])
        if current is None or concept["tenant_id"] != PUBLIC_TENANT:
            merged = set(concept["aliases"]) | set(current["aliases"] if current else [])
            chosen[concept["normalized_name"]] = {**concept, "aliases": sorted(merged)}
    return list(chosen.values())


def registry_subset(text: str, registry: list[dict], limit: int) -> list[dict]:
    if len(registry) > limit:
        words = set(normalize_term(text).split())

        def score(c):
            names = [c["normalized_name"], *(normalize_term(a) for a in c["aliases"])]
            return max(len(words & set(n.split())) / max(len(n.split()), 1) for n in names)

        registry = sorted(registry, key=lambda c: (-score(c), c["normalized_name"]))[:limit]
    return [{"concept_id": c["concept_id"], "name": c["canonical_name"], "aliases": c["aliases"]} for c in registry]


def evidence_reason(quote: str, name: str, terms: list[str]) -> str:
    """Why a passage supports a concept."""
    for term in [name, *terms]:
        if term.lower() in quote.lower():
            return f"the passage uses the term {term!r}"
    return "quoted in support of the concept name"


def tag_origin(text: str, concept: dict) -> str:
    """'source' when the passage itself names the concept, otherwise the tag is the model's reading."""
    words = f" {normalize_term(text)} "
    names = [concept["normalized_name"], *(normalize_term(a) for a in concept["aliases"])]
    return "source" if any(n and f" {n} " in words for n in names) else "AI"
