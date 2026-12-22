"""Node roles, authority model, requirement class and cross-check (steps 13 to 16)."""
import re

from uepp.core.tracing import traceable
from uepp.services.quotes import normalize_label
from uepp.services.text_service import split_clauses, table_parts

_SENTENCE_END = re.compile(r"[.!?;]\W*$")
NOT_A_RULE = "not a rule"
_CLASSIFIABLE = {"concept", "paragraph", "list_item", "table_row", "footnote", "table"}
_WORD = re.compile(r"[A-Za-z]{2,}")


def _is_not_a_sentence(clause: str) -> bool:
    """Numbers only ("160 180 200"), or a list of capitalised words (a glossary run): never a rule."""
    words = _WORD.findall(clause)
    return len(words) < 2 or (len(words) >= 4 and not any(c.islower() for c in clause))


def role_payload(node: dict) -> dict:
    return {"node_id": node["node_id"], "kind": node["kind"], "text": node["clean_text"],
            "section_path": node["section_path"], "table": node["table_label"],
            "table_header": node["header_context"]}


@traceable
def authority_payload(document: dict, nodes: list[dict], config: dict) -> dict:
    """Passages that state or carry the manual's authority rules."""
    cue = re.compile(config["cue_pattern"])
    chosen = [n for n in nodes if n["pdf_page"] <= config["front_pages"] or cue.search(n["clean_text"])]
    referenced = {normalize_label(r["label"]) for n in chosen for r in n["explicit_references"] if r["kind"] == "table"}
    seen: dict[str, int] = {}
    for node in nodes:
        label = node["table_label"]
        if label and (label in referenced or node["kind"] == "table_caption"):
            if seen.get(label, 0) <= config["rows_per_table"]:
                seen[label] = seen.get(label, 0) + 1
                chosen.append(node)
    passages, size, taken = [], 0, set()
    # Passages that mention the rules come first, so the size limit drops the least useful ones.
    for node in sorted(chosen, key=lambda n: (not cue.search(n["clean_text"]), n["ordinal"])):
        if node["node_id"] in taken or size + len(node["clean_text"]) > config["max_chars"]:
            continue
        taken.add(node["node_id"])
        size += len(node["clean_text"])
        passages.append({"node_id": node["node_id"], "text": node["clean_text"], "table": node["table_label"],
                         "table_header": node["header_context"], "page": node["pdf_page"]})
    return {"document_id": document["document_id"], "edition": document["edition"], "passages": passages,
            "table_labels": sorted({n["table_label"] for n in nodes if n["table_label"]})}


def _tokens(text: str, stopwords: set[str]) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in words} - stopwords


def _ancestors(index: str) -> list[str]:
    """'203.1(2)(a)' -> itself, '203.1(2)', '203.1'."""
    chain = [index]
    while index.endswith(")"):
        index = index[: index.rfind("(")]
        chain.append(index)
    return chain


_INDEX_CELL = re.compile(r"^\s*(?:Index\s+)?(\d{1,4}(?:[.\-]\d{1,4})+(?:\([A-Za-z0-9]+\))*)\s*(.*)$", re.S)


def _table_rows(nodes: list[dict], label: str | None = None):
    """(node, cells, row text) of each row of the table with this label: the rows of a table node, or row nodes."""
    for node in nodes:
        if label is not None and node["table_label"] != label:
            continue
        if node["kind"] == "table":
            for row in (node.get("table_json") or {}).get("rows", []):
                cells = [c for c in row["cells"] if c]
                if cells:
                    yield node, cells, node["clean_text"][row["start"] : row["end"]]
        elif node["kind"] == "table_row":
            cells = [node["clean_text"][c["start"] : c["end"]] for c in node["cells"]]
            yield node, cells or [node["clean_text"]], node["clean_text"]


def row_text(node: dict, index: str) -> str:
    """The text of the row of a listing table that names this index; the whole node when none does."""
    for _, cells, text in _table_rows([node]):
        if (match := _INDEX_CELL.match(cells[0])) and normalize_label(match.group(1)) == index:
            return text
    return node["clean_text"]


def _authority_rows(nodes: list[dict], methods: list[dict]) -> list[dict]:
    index_pattern = _INDEX_CELL
    rows = []
    for method in methods:
        if method["type"] != "table":
            continue
        label = normalize_label(method["table_label"])
        for node, cells, _ in _table_rows(nodes, label):
            match = index_pattern.match(cells[0])
            if not match:
                continue
            # Footnote markers such as "(1)" are not part of the subject.
            subject = re.sub(r"\(\d{1,2}\)|\*+", " ", " ".join([match.group(2), *cells[1:]])).strip()
            rows.append({"index": normalize_label(match.group(1)), "subject": subject, "table": label,
                         "node_id": node["node_id"], "method": method})
    return rows


def _fraction(spans: list[dict], flag: str, start: int, end: int, text: str) -> float:
    visible = {i for i in range(start, end) if not text[i].isspace()}
    marked = {i for s in spans if s[flag] for i in range(s["start"], s["end"])}
    return len(visible & marked) / len(visible) if visible else 0.0


def _formatting_marks(methods: list[dict]) -> dict[str, str]:
    """class -> the formatting the manual ties to it."""
    return {m["requirement_class"]: m["formatting"] for m in methods if m.get("formatting", "none") != "none"}


def _word_matches(text: str, methods: list[dict]) -> list[tuple[str, dict]]:
    """Longest phrase wins, so 'shall not' is not also counted as 'shall'."""
    phrases = sorted(((w, m) for m in methods for w in m["words"]), key=lambda p: -len(p[0]))
    taken: list[tuple[int, int]] = []
    found = []
    for word, method in phrases:
        pattern = r"\b" + r"\s+".join(map(re.escape, word.split())) + r"\b"
        for match in re.finditer(pattern, text, re.IGNORECASE):
            span = match.span()
            overlapping = [t for t in taken if span[0] < t[1] and t[0] < span[1]]
            if not overlapping or span in overlapping:
                taken.append(span)
                found.append((word, method))
    return found


def _row_fields(row: dict | None) -> dict:
    return {
        "matched_row_node_id": row["node_id"] if row else None,
        "matched_table": row["table"] if row else None,
        "matched_index": row["index"] if row else None,
        "matched_subject": row["subject"] if row else None,
    }


def _classified(method: dict, source: str, *, row: dict | None = None, word: str | None = None,
                basis: str | None = None) -> dict:
    return {
        "requirement_class": method["requirement_class"], "class_status": "SOURCE_DEFINED", "unresolved_reason": None,
        "class_basis": basis or ("table_listing" if row else "defining_word"), "class_source": source,
        **_row_fields(row),
        "matched_method": {"type": method["type"], "table_label": method.get("table_label"), "word": word,
                           "source_location": method["source_location"],
                           "formatting": method.get("formatting", "none")},
    }


def _unresolved(reason: str, row: dict | None = None) -> dict:
    return {"requirement_class": None, "class_status": "UNRESOLVED", "unresolved_reason": reason,
            "class_basis": None, "class_source": None, **_row_fields(row), "matched_method": None}


class _Classifier:
    """Applies one manual's authority model. Table rows are the main evidence (V5 A3)."""

    def __init__(self, nodes: list[dict], model: dict, config: dict):
        self.model, self.config = model, config
        self.stopwords = set(config["stopwords"])
        methods = model["methods"] if model["status"] == "RESOLVED" else []
        self.rows = _authority_rows(nodes, methods)
        table_classes = {m["requirement_class"] for m in methods if m["type"] == "table"}
        marks = _formatting_marks(methods)
        self.formatting_of = marks
        # A class listed in a table is never assigned by words. In a manual that uses tables,
        # the same holds for a class tied to formatting. A word-list manual decides by its words.
        self.word_methods = [
            m for m in methods if m["type"] == "words" and m["requirement_class"] not in table_classes
            and not (table_classes and m["requirement_class"] in marks)
        ]
        self.all_words = [m for m in methods if m["type"] == "words"]
        # In a manual without tables, the formatting itself can name the class. The rule that
        # states only the formatting is preferred as the source.
        self.mark_methods = [] if table_classes else sorted(
            (m for m in methods if m.get("formatting", "none") != "none"), key=lambda m: m["type"] != "formatting")
        self.sections = {n["node_id"]: n["section_number"] for n in nodes}

    def source_of(self, method: dict) -> str:
        """Where the manual states the rule: the listing table, or the passage with the words."""
        if method["type"] == "table":
            return f"Table {normalize_label(method['table_label'])}"
        section = self.sections.get(method["source_location"])
        return f"section {section}" if section else f"node {method['source_location']}"

    def by_formatting(self, clause: str, emphasis: set[str]) -> dict | None:
        """The method whose formatting the clause carries, when that points to exactly one class.

        Only sentences count: a bold or underlined line without end punctuation is usually a heading.
        """
        if len(emphasis) != 1 or not _SENTENCE_END.search(clause):
            return None
        found = [m for m in self.mark_methods if m["formatting"] in emphasis]
        return found[0] if len({m["requirement_class"] for m in found}) == 1 else None

    def expected_formatting(self, method: dict) -> str:
        own = method.get("formatting", "none")
        return own if own != "none" else self.formatting_of.get(method["requirement_class"], "none")

    def rows_for(self, section_number: str | None) -> list[dict]:
        """Rows of the clause's index, or of its nearest listed parent."""
        index = normalize_label(section_number or "")
        for key in _ancestors(index) if index else []:
            if found := [r for r in self.rows if r["index"] == key]:
                return found
        return []

    def _coverage(self, wanted: set[str], text: str) -> float:
        return len(wanted & _tokens(text, self.stopwords)) / len(wanted) if wanted else 0.0

    def match_rows(self, rows: list[dict], contexts: list[str]) -> list[dict]:
        """Rows whose subject fits the clause. contexts run from the clause outwards.

        The subject must be covered by the contexts together. Rows are then told apart by the
        words that differ between them, taken from the nearest context that settles it.
        Several rows returned means they cannot be told apart.
        """
        minimum = self.config["subject_match_min"]
        subjects = [_tokens(r["subject"], self.stopwords) for r in rows]
        everything = " ".join(contexts)
        fitting = [(t, r) for t, r in zip(subjects, rows) if self._coverage(t, everything) >= minimum]
        if len(fitting) < 2:
            return [r for _, r in fitting]
        common = set.intersection(*(t for t, _ in fitting))
        for context in contexts:
            scores = [self._coverage(t - common, context) for t, _ in fitting]
            best = max(scores)
            if best >= self.config["distinct_match_min"]:
                return [r for score, (_, r) in zip(scores, fitting) if score == best]
        return [r for _, r in fitting]

    def classify(self, node: dict, clause: str, bold: bool, underline: bool, preceding: list[str]) -> dict:
        emphasis = {"bold"} if bold else set()
        emphasis |= {"underline"} if underline else set()
        rows = self.rows_for(node["section_number"])
        rejected = None
        if rows:
            # Rows whose class formatting agrees with the clause separate same-subject rows.
            agreeing = [r for r in rows if self.expected_formatting(r["method"]) in (emphasis or {"none"})]
            headings = " ".join(h["title"] for h in node["section_path"])
            window = preceding[-self.config["context_window"]:] if self.config["context_window"] else []
            contexts = [clause, *reversed(window), headings]
            winners = self.match_rows(agreeing, contexts) if agreeing else []
            if winners and not emphasis:
                # Without formatting as support, the clause itself has to carry the subject.
                winners = [r for r in winners if self._coverage(
                    _tokens(r["subject"], self.stopwords), clause) >= self.config["subject_match_min"]]
            if not winners:
                winners = self.match_rows(rows, contexts)
            classes = {r["method"]["requirement_class"] for r in winners}
            if len(classes) > 1 and (emphasis or all(
                    self.expected_formatting(r["method"]) == "none" for r in winners)):
                return _unresolved("conflicting authority rows: " + "; ".join(
                    sorted(f"{r['method']['table_label']} {r['index']} -> {r['method']['requirement_class']}"
                           for r in winners)), winners[0])
            if winners:
                row = winners[0]
                expected = self.expected_formatting(row["method"])
                if emphasis:
                    return _classified(row["method"], self.source_of(row["method"]), row=row)  # cross-checked in step 16
                if expected == "none" and self._coverage(
                        _tokens(row["subject"], self.stopwords), clause) >= self.config["subject_match_min"]:
                    return _classified(row["method"], self.source_of(row["method"]), row=row)
                if expected != "none":
                    rejected = _unresolved("authority row matches but the clause lacks the class formatting", row)
            elif emphasis:
                return _unresolved("formatted clause: index is listed but no row subject matches")
        matches = _word_matches(clause, self.word_methods)
        classes = {m["requirement_class"] for _, m in matches}
        if len(classes) > 1:
            # A manual can give one word to two classes and tell them apart by formatting: "should" in underlined
            # type is an Underlined Standard, a plain "should" is Permissive. The clause's own formatting settles it.
            fitting = [(w, m) for w, m in matches if self.expected_formatting(m) in (emphasis or {"none"})]
            if len({m["requirement_class"] for _, m in fitting}) == 1:
                matches, classes = fitting, {fitting[0][1]["requirement_class"]}
        if len(classes) == 1:
            word, method = matches[0]
            return _classified(method, self.source_of(method), word=word)
        if len(classes) > 1:
            return _unresolved("conflicting word rules: " + ", ".join(sorted(classes)))
        if rejected:
            return rejected
        if method := self.by_formatting(clause, emphasis):
            return _classified(method, self.source_of(method), basis="formatting")
        if self.model["status"] != "RESOLVED":
            return _unresolved("authority model unresolved: " + (self.model.get("unresolved_reason") or "no rules"))
        if emphasis:
            return _unresolved("formatted clause with no matching authority row")
        return _unresolved("no rule in the authority model assigns a class to this clause")


def _only_descriptive(clause: str, modal: re.Pattern, descriptive: list[str]) -> bool:
    """Every modal word in the clause is one that describes ("will typically") and none states a requirement."""
    found = {" ".join(m.group().lower().split()) for m in modal.finditer(clause)}
    return bool(found) and found <= set(descriptive)


@traceable
def classify_requirement(nodes: list[dict], model: dict, config: dict, modal_words: list[str]) -> list[dict]:
    """One result per candidate clause. nodes must be in document order.

    A clause is a candidate when it has a modal word, emphasis or a word from the manual's own
    rules, or when it matches a table row of a class that carries no formatting.
    """
    classifier = _Classifier(nodes, model, config)
    authority_tables = {normalize_label(m["table_label"]) for m in model["methods"] if m["type"] == "table"}
    modal = re.compile(r"(?i)\b(?:" + "|".join(map(re.escape, modal_words)) + r")\b")
    sources = {m["source_location"] for m in model["methods"]}
    history: dict[str, list[str]] = {}  # earlier clauses of each top-level section
    results = []
    for node in nodes:
        if node["kind"] not in _CLASSIFIABLE or node["table_label"] in authority_tables or node["node_id"] in sources:
            continue
        text = node["clean_text"]
        # The heading of a concept is its title, not a statement: rules are looked for after it.
        skip = node.get("heading_end") or 0
        skip += len(text[skip:]) - len(text[skip:].lstrip())
        # Each row of a table, and each of its footnotes, is one clause.
        spans = ([(0, len(text))] if node["kind"] == "table_row" else table_parts(node) if node["kind"] == "table"
                 else [(a + skip, b + skip) for a, b in split_clauses(text[skip:])])
        section = normalize_label(node["section_number"] or "").split("(")[0]
        preceding = history.setdefault(section, [])
        for ordinal, (start, end) in enumerate(spans):
            bold = _fraction(node["formatting"], "bold", start, end, text) >= config["emphasis_fraction"]
            underline = _fraction(node["formatting"], "underline", start, end, text) >= config["emphasis_fraction"]
            clause = text[start:end]
            if _is_not_a_sentence(clause):
                continue
            modal_found = modal.search(clause)
            listed = bool(bold or underline or modal_found
                          or _word_matches(clause, classifier.all_words))
            if listed or classifier.rows_for(node["section_number"]):
                result = classifier.classify(node, clause, bold, underline, preceding)
                if (result["class_status"] == "UNRESOLVED" and not (bold or underline)
                        and _only_descriptive(clause, modal, config.get("descriptive_words", []))):
                    result = _unresolved(f"{NOT_A_RULE}: descriptive wording, not a requirement")
                if listed or result["class_status"] != "UNRESOLVED":
                    results.append({
                        "node_id": node["node_id"], "ordinal": ordinal, "clause_text": clause,
                        "start_pos": start, "end_pos": end, "is_bold": bold, "is_underlined": underline,
                        "modal_word": " ".join(modal_found.group().lower().split()) if modal_found else None,
                        **result,
                    })
            preceding.append(clause)
    return results


def _item_id(clause: dict) -> str:
    return f"{clause['node_id']}#{clause['ordinal']}"


@traceable
def rule_wording_payloads(clauses: list[dict], nodes: list[dict]) -> list[dict]:
    """The clauses classed by a key word alone, each with the text that leads up to it."""
    position = {n["node_id"]: i for i, n in enumerate(nodes)}
    payloads = []
    for clause in clauses:
        if clause["class_basis"] != "defining_word" or clause["matched_index"]:
            continue
        at = position[clause["node_id"]]
        node = nodes[at]
        before = [n["clean_text"][-300:] for n in nodes[max(at - 3, 0):at]]
        before.append(node["clean_text"][:clause["start_pos"]][-300:])
        lead_in = next((n["clean_text"][-300:] for n in reversed(nodes[max(at - 20, 0):at])
                        if n["clean_text"].endswith(":")), None)
        payloads.append({
            "item_id": _item_id(clause), "sentence": clause["clause_text"],
            "headings": [h["title"] for h in node["section_path"]],
            "list_introduction": lead_in, "text_before": [t for t in before if t],
        })
    return payloads


@traceable
def drop_non_rules(clauses: list[dict], not_rules: dict[str, str]) -> list[dict]:
    """not_rules: item_id -> why. These lose their class; no clause ever gains or changes one."""
    return [
        {**clause, **_unresolved(f"{NOT_A_RULE}: {not_rules[_item_id(clause)]}")}
        if _item_id(clause) in not_rules else clause
        for clause in clauses
    ]


@traceable
def check_authority_model(clauses: list[dict], model: dict) -> list[dict]:
    """Code cross-check: a class that contradicts the clause's formatting becomes UNRESOLVED.

    A table match requires the class formatting. A word-list match does not, but it fails when
    the clause carries formatting that belongs to a different class.
    """
    marks = _formatting_marks(model["methods"])
    checked = []
    for clause in clauses:
        if clause["class_status"] != "UNRESOLVED":
            present = {name for name, on in (("bold", clause["is_bold"]), ("underline", clause["is_underlined"])) if on}
            expected = marks.get(clause["requirement_class"], "none")
            from_table = clause["matched_method"]["type"] == "table"
            foreign = sorted({c for c, f in marks.items() if f in present and c != clause["requirement_class"]})
            problem = None
            if expected != "none" and expected not in present and (from_table or foreign):
                problem = f"class {clause['requirement_class']!r} requires {expected} text"
            elif expected == "none" and foreign:
                problem = f"the formatting belongs to {', '.join(foreign)}"
            if problem:
                clause = {**clause, "requirement_class": None, "class_status": "UNRESOLVED", "class_basis": None,
                          "unresolved_reason": f"formatting mismatch: {problem}", "matched_method": None}
        checked.append(clause)
    return checked


@traceable
def authority_cross_check(clauses: list[dict]) -> dict:
    """Result of the cross-check over matched table rows. passed is None when nothing was matched."""
    matched = [c for c in clauses if c["matched_index"]]
    mismatches = [
        {"table": c["matched_table"], "index": c["matched_index"], "node_id": c["node_id"],
         "clause": c["clause_text"], "reason": c["unresolved_reason"]}
        for c in matched if (c["unresolved_reason"] or "").startswith("formatting mismatch")
    ]
    return {"indexes_checked": sorted({c["matched_index"] for c in matched}), "mismatches": mismatches,
            "passed": not mismatches if matched else None}


def evidence_types(methods: list[dict]) -> list[str]:
    names = {"table": "table_listing", "formatting": "formatting", "words": "defining_word"}
    found = {names[m["type"]] for m in methods}
    if any(m.get("formatting", "none") != "none" for m in methods):
        found.add("formatting")
    return sorted(found)
