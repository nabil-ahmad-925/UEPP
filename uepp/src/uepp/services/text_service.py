"""Text repair, modal words, explicit references, clause splitting (steps 8, 11, 12)."""
import re

from uepp.patterns import LABEL
from uepp.schemas.ingestion import Char

_LIGATURES = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl"}
_REPAIRS: dict[str, tuple[str, str]] = {
    # name: (pattern, replacement); ligatures are expanded through the table above
    "ligature": ("[ﬀ-ﬄ]", ""),
    "soft_hyphen": ("­\n?", ""),
    "control_char": (r"[\x00-\x08\x0b-\x1f\x7f​﻿]", ""),
    # "face-to-/face" and "Section 2-/1.2" keep their hyphen; only the line break goes.
    "compound_break": (r"(?:(?<=-[a-z]-)|(?<=-[a-z]{2}-)|(?<=-[a-z]{3}-)|(?<=\d-)) ?\n(?=[a-z0-9])", ""),
    "line_break_hyphen": (r"(?<=[a-z])-\n(?=[a-z])", ""),
    "line_join": (r"\n", " "),
    "nbsp": (" ", " "),
    "collapse_space": (r"[ \t]{2,}", " "),
    "trim": (r"^\s+|\s+$", ""),
}


def text_of(chars: list[Char]) -> str:
    return "".join(c.c for c in chars)


def repair_text(chars: list[Char], enabled: list[str]) -> tuple[list[Char], list[dict]]:
    """Cleaned characters plus a log that replays raw text into cleaned text, in order."""
    chars, log = list(chars), []
    for name in enabled:
        pattern, replacement = _REPAIRS[name]
        offset = 0
        for match in list(re.finditer(pattern, text_of(chars))):
            start, end = match.start() + offset, match.end() + offset
            if any(ch.hard for ch in chars[start:end]):
                continue   # the line break between two rows of a table stays: each row keeps its own line
            before = match.group()
            after = _LIGATURES[before] if name == "ligature" else replacement
            style = chars[start]
            chars[start:end] = [Char(c, style.bold, style.underline, style.cell, style.part) for c in after]
            offset += len(after) - len(before)
            log.append({"seq": len(log), "repair_type": name, "start_pos": start, "end_pos": end,
                        "before_text": before, "after_text": after})
    return chars, log


def replay(raw: str, log: list[dict]) -> str:
    for entry in sorted(log, key=lambda e: e["seq"]):
        start, end = entry["start_pos"], entry["end_pos"]
        if raw[start:end] != entry["before_text"]:
            raise ValueError(f"repair {entry['seq']} does not match the text")
        raw = raw[:start] + entry["after_text"] + raw[end:]
    return raw


def style_spans(chars: list[Char]) -> list[dict]:
    spans: list[dict] = []
    for i, ch in enumerate(chars):
        if not (ch.bold or ch.underline):
            continue
        last = spans[-1] if spans else None
        if last and last["end"] == i and (last["bold"], last["underline"]) == (ch.bold, ch.underline):
            last["end"] = i + 1
        else:
            spans.append({"start": i, "end": i + 1, "bold": ch.bold, "underline": ch.underline})
    return spans


def cell_spans(chars: list[Char], headers: dict[int, str]) -> list[dict]:
    spans: dict[int, dict] = {}
    for i, ch in enumerate(chars):
        if ch.cell >= 0:
            span = spans.setdefault(ch.cell, {"column": ch.cell, "header": headers.get(ch.cell, ""), "start": i})
            span["end"] = i + 1
    return [spans[k] for k in sorted(spans)]


def table_json(chars: list[Char], table: dict) -> dict:
    """The whole table as JSON, read from its cleaned characters. start and end of every row and footnote are positions
    in the node's clean_text, so a quote or a clause can be found in its row."""
    text = text_of(chars)
    spans: dict[int, list[int]] = {}
    cells: dict[int, dict[int, list[int]]] = {}
    for i, ch in enumerate(chars):
        if ch.part < 0:
            continue
        span = spans.setdefault(ch.part, [i, i + 1])
        span[1] = i + 1
        if ch.cell >= 0:
            cell = cells.setdefault(ch.part, {}).setdefault(ch.cell, [i, i + 1])
            cell[1] = i + 1
    columns = table["columns"]

    def row_cells(part: int) -> list[str]:
        found = cells.get(part, {})
        return [text[found[c][0] : found[c][1]].strip() if c in found else "" for c in range(columns)]

    header, rows, footnotes = list(table["header"]), [], []
    for index, part in enumerate(table["parts"]):
        if index not in spans:
            continue
        start, end = spans[index]
        if part["type"] == "header":
            header = row_cells(index)
        elif part["type"] == "row":
            rows.append({"cells": row_cells(index), "start": start, "end": end, "page": part["page"]})
        else:
            note = text[start:end].strip()
            footnotes.append({"mark": note.split(" ", 1)[0] if note else "", "text": note,
                              "start": start, "end": end, "page": part["page"]})
    for note in footnotes:
        # A note headed "Note"/"Notes" is about the whole table (no rows); a numbered one about the rows with its mark.
        mark = note["mark"]
        note["rows"] = [] if not mark or mark.lower().startswith("note") else [
            i for i, row in enumerate(rows) if mark in text[row["start"] : row["end"]]]
    return {"label": table["label"], "caption": table["caption"], "pages": table["pages"], "columns": columns,
            "header": header, "rows": rows, "footnotes": footnotes}


def table_parts(node: dict) -> list[tuple[int, int]]:
    """Where each row and footnote of a table node sits in its clean_text."""
    table = node.get("table_json") or {}
    return [(p["start"], p["end"]) for p in [*table.get("rows", []), *table.get("footnotes", [])]]


def modal_words(text: str, words: list[str]) -> list[dict]:
    if not words:
        return []
    ordered = sorted(words, key=len, reverse=True)
    pattern = r"(?i)\b(?:" + "|".join(r"\s+".join(map(re.escape, w.split())) for w in ordered) + r")\b"
    return [{"word": " ".join(m.group().lower().split()), "start": m.start(), "end": m.end()}
            for m in re.finditer(pattern, text)]


_NAMED = re.compile(
    rf"\b(?P<kind>Index(?:es)?|Indices|Topics?|Sections?|Chapters?|Tables?|Figures?|Articles?)\s+"
    rf"(?P<labels>{LABEL}(?:(?:\s*,\s*(?:and\s+|or\s+)?|\s+and\s+|\s+or\s+){LABEL})*)",
    re.IGNORECASE,
)
_BARE = re.compile(
    r"\b(?:see|refer to|per)\s+(?P<label>\d+(?:[.\-]\d+)+(?:\([A-Za-z0-9]+\))*)", re.IGNORECASE
)


def explicit_references(text: str) -> list[dict]:
    """Pointers written in the text. Nothing is inferred."""
    found = []
    for match in _NAMED.finditer(text):
        word = match["kind"].lower()
        kind = "section" if word.startswith("ind") else word.rstrip("s")
        base = match.start("labels")
        for label in re.finditer(LABEL, match["labels"]):
            found.append({"kind": kind, "label": label.group(), "start": base + label.start(),
                          "end": base + label.end(), "text": match.group()})
    for match in _BARE.finditer(text):
        found.append({"kind": "section", "label": match["label"], "start": match.start("label"),
                      "end": match.end("label"), "text": match.group()})
    return sorted(found, key=lambda r: r["start"])


_BOUNDARY = re.compile(r"(?<=[.;!?])\s+(?=[A-Z(\"“])")
_BULLET = re.compile(r"\s+(?=[●•▪■◦]\s)")  # each point of a list is a clause of its own
_ABBREVIATION = re.compile(r"(?:\b(?:e\.g|i\.e|etc|No|Fig|vs|approx|St|Ave|Dr)\.|\b[A-Z]\.|^\(?[0-9a-zA-Z]\)?\.)$")


def split_clauses(text: str) -> list[tuple[int, int]]:
    spans, start = [], 0
    bullets = {m.span() for m in _BULLET.finditer(text)}
    for first, end in sorted(bullets | {m.span() for m in _BOUNDARY.finditer(text)}):
        if (first, end) not in bullets and _ABBREVIATION.search(text[start:first]):
            continue
        spans.append((start, first))
        start = end
    if start < len(text):
        spans.append((start, len(text)))
    return spans
