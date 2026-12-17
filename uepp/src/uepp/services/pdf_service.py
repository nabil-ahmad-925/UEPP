"""PDF extraction (steps 5 to 7): styled lines, ruled tables, underlines, page numbers and dates."""
import re

import pymupdf

from uepp.core.tracing import traceable
from uepp.patterns import DATE
from uepp.schemas.ingestion import Char, Grid, Line, Page

_PRINTED = [re.compile(r"(?i)\bpage\s+(\d{1,4}(?:-\d{1,4})?)\b"),
            re.compile(r"(?<![\d/.\-])(\d{1,4}-\d{1,4})(?![\d/\-])"),
            re.compile(r"^\s*(\d{1,4})\s*$")]


def _segments(page: pymupdf.Page, thickness: float) -> tuple[list, list]:
    """Horizontal (y, x0, x1) and vertical (x, y0, y1) rules from vector drawings."""
    horizontal, vertical = [], []

    def add(x0, y0, x1, y1):
        if abs(y1 - y0) <= thickness and abs(x1 - x0) > thickness:
            horizontal.append(((y0 + y1) / 2, min(x0, x1), max(x0, x1)))
        elif abs(x1 - x0) <= thickness and abs(y1 - y0) > thickness:
            vertical.append(((x0 + x1) / 2, min(y0, y1), max(y0, y1)))

    for drawing in page.get_drawings():
        for item in drawing["items"]:
            if item[0] == "l":
                add(item[1].x, item[1].y, item[2].x, item[2].y)
            elif item[0] == "re":
                r = item[1]
                if r.height <= thickness or r.width <= thickness:
                    add(r.x0, r.y0, r.x1, r.y1)
                else:
                    for edge in ((r.x0, r.y0, r.x1, r.y0), (r.x0, r.y1, r.x1, r.y1),
                                 (r.x0, r.y0, r.x0, r.y1), (r.x1, r.y0, r.x1, r.y1)):
                        add(*edge)
    return horizontal, vertical


def _raw_lines(page: pymupdf.Page, run_gap: float) -> list[tuple[list, float, float]]:
    """Text runs as ([(char, bbox, bold)], baseline, size). Wide gaps split a line into runs."""
    runs = []
    for block in page.get_text("rawdict")["blocks"]:
        for line in block.get("lines", []):
            current, previous_x, baseline, size = [], None, 0.0, 0.0
            for span in line["spans"]:
                bold = bool(span["flags"] & 16) or "bold" in span["font"].lower()
                for ch in span["chars"]:
                    x0, _, x1, _ = ch["bbox"]
                    if previous_x is not None and x0 - previous_x > run_gap * span["size"] and current:
                        runs.append((current, baseline, size))
                        current, size = [], 0.0
                    current.append((ch["c"], ch["bbox"], bold))
                    previous_x, baseline, size = x1, ch["origin"][1], max(size, span["size"])
            if current:
                runs.append((current, baseline, size))
    return [r for r in runs if "".join(c for c, _, _ in r[0]).strip()]


def _underlines(runs, horizontal, vertical, cfg) -> tuple[list[set[int]], list]:
    """Mark underlined characters; return the remaining horizontal rules.

    A rule is an underline when it sits just under a text run, is no wider than that run,
    and does not meet a vertical rule (which would make it a table border).
    """
    tolerance = cfg["x_tolerance"]
    marked: list[set[int]] = [set() for _ in runs]
    rules = []
    for y, x0, x1 in horizontal:
        touches_grid = any(
            (abs(x - x0) <= 2 or abs(x - x1) <= 2) and top - 2 <= y <= bottom + 2 for x, top, bottom in vertical
        )
        used = False
        if not touches_grid:
            for index, (chars, baseline, _) in enumerate(runs):
                left, right = chars[0][1][0], chars[-1][1][2]
                bottom = max(c[1][3] for c in chars)
                if not (baseline - cfg["max_above_baseline"] <= y <= bottom + cfg["max_below_bbox"]):
                    continue
                if x0 < left - tolerance or x1 > right + tolerance:
                    continue
                hit = {i for i, (_, box, _) in enumerate(chars) if x0 - 0.5 <= (box[0] + box[2]) / 2 <= x1 + 0.5}
                if hit:
                    marked[index] |= hit
                    used = True
        if not used:
            rules.append((y, x0, x1))
    return marked, rules


def _clusters(horizontal, vertical, tol) -> list[tuple[list, list]]:
    """Groups of rules that intersect one another."""
    items = [("h", s) for s in horizontal] + [("v", s) for s in vertical]
    parent = list(range(len(items)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(horizontal)):
        y, x0, x1 = horizontal[i]
        for j, (x, y0, y1) in enumerate(vertical, start=len(horizontal)):
            if x0 - tol <= x <= x1 + tol and y0 - tol <= y <= y1 + tol:
                parent[find(i)] = find(j)
    groups: dict[int, tuple[list, list]] = {}
    for i, (kind, segment) in enumerate(items):
        groups.setdefault(find(i), ([], []))[0 if kind == "h" else 1].append(segment)
    return list(groups.values())


def _unique(values, tol) -> list[float]:
    out: list[float] = []
    for v in sorted(values):
        if not out or v - out[-1] > tol:
            out.append(v)
    return out


def _covers(segments, position, at, tol) -> bool:
    return any(abs(p - position) <= tol and a - tol <= at <= b + tol for p, a, b in segments)


def _grid(horizontal, vertical, lines: list[Line], tol: float) -> tuple[Grid, set[int]] | None:
    ys = _unique([s[0] for s in horizontal], tol)
    xs = _unique([s[0] for s in vertical], tol)
    if len(ys) < 2 or len(xs) < 2 or (len(ys) - 1) * (len(xs) - 1) < 2:
        return None
    n_rows, n_cols = len(ys) - 1, len(xs) - 1
    rows = [[[] for _ in range(n_cols)] for _ in range(n_rows)]
    used: set[int] = set()
    for index, line in enumerate(lines):
        cx, cy = (line.bbox[0] + line.bbox[2]) / 2, (line.bbox[1] + line.bbox[3]) / 2
        if not (xs[0] <= cx <= xs[-1] and ys[0] <= cy <= ys[-1]):
            continue
        r = next(i for i in range(n_rows) if cy <= ys[i + 1])
        c = next(i for i in range(n_cols) if cx <= xs[i + 1])
        while c > 0 and not _covers(vertical, xs[c], (ys[r] + ys[r + 1]) / 2, tol):
            c -= 1  # merged across columns
        rows[r][c].append(line)
        used.add(index)
    spanned: list[set[int]] = [set() for _ in range(n_rows)]
    for r in range(1, n_rows):
        for c in range(n_cols):
            if not _covers(horizontal, ys[r], (xs[c] + xs[c + 1]) / 2, tol):
                spanned[r].add(c)  # merged across rows
    # Text inside a row-merged cell belongs to its first row.
    for r in range(n_rows - 1, 0, -1):
        for c in spanned[r]:
            rows[r - 1][c].extend(rows[r][c])
            rows[r][c] = []
    for row in rows:
        for cell in row:
            cell.sort(key=lambda l: (l.baseline, l.bbox[0]))
    return Grid((xs[0], ys[0], xs[-1], ys[-1]), rows, spanned), used


def _repeated_margins(texts: list[list[tuple[str, float]]], height: float, layout: dict) -> list[set[int]]:
    """Per page, the indexes of lines that are a running header or footer.

    A running header repeats at the same height on several pages, apart from digits (page numbers,
    chapter numbers). Such lines belong to the margin even when they sit below the fixed zone.
    Big manuals change the header with every chapter, so the line only has to repeat on a few pages
    close together (`repeat_min_pages` pages within `repeat_window` pages), not on half of the manual.
    """
    band = layout["repeat_zone"] * height
    needed = layout["repeat_min_pages"]
    window = layout["repeat_window"]
    found: list[set[int]] = [set() for _ in texts]
    if len(texts) < needed:
        return found
    key = lambda text: " ".join(re.sub(r"\d+", "", text).lower().split())
    keyed = [[(key(t), y) for t, y in page] for page in texts]
    where: dict[str, list[tuple[int, float]]] = {}      # line text -> (page, height) for every page it is on
    for number, page in enumerate(keyed):
        for text, y in page:
            if text:
                where.setdefault(text, []).append((number, y))
    for number, page in enumerate(keyed):
        for index, (text, y) in enumerate(page):
            if not text or not (y < band or y > height - band):
                continue
            pages = sorted({n for n, other in where[text] if abs(y - other) <= layout["repeat_tolerance"]})
            if _in_run(pages, number, needed, window):
                found[number].add(index)
    return found


def _in_run(pages: list[int], number: int, needed: int, window: int) -> bool:
    """True when `number` is one of `needed` pages (from `pages`) that fit inside `window` pages."""
    if number not in pages:
        return False
    at = pages.index(number)
    for first in range(max(0, at - needed + 1), at + 1):
        if first + needed <= len(pages) and pages[first + needed - 1] - pages[first] < window:
            return True
    return False


@traceable
def extract_pages(pdf: bytes, config: dict) -> list[Page]:
    layout, grid_cfg, ul = config["layout"], config["grid"], config["underline"]
    pages = []
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        raw = []
        for page in doc:
            horizontal, vertical = _segments(page, grid_cfg["max_rule_thickness"])
            runs = _raw_lines(page, ul["run_gap_ratio"])
            marked, rules = _underlines(runs, horizontal, vertical, ul)
            styled_runs = []
            for (chars, baseline, size), underlined in zip(runs, marked):
                styled = [Char(c, bold, i in underlined) for i, (c, _, bold) in enumerate(chars)]
                bbox = (min(c[1][0] for c in chars), min(c[1][1] for c in chars),
                        max(c[1][2] for c in chars), max(c[1][3] for c in chars))
                styled_runs.append((styled, bbox, baseline, size))
            raw.append((page, vertical, rules, styled_runs))
        height = raw[0][0].rect.height if raw else 0.0
        repeated = _repeated_margins(
            [[("".join(c.c for c in styled).strip(), (bbox[1] + bbox[3]) / 2) for styled, bbox, _, _ in runs]
             for _, _, _, runs in raw], height, layout)
        for number, (page, vertical, rules, styled_runs) in enumerate(raw, start=1):
            height = page.rect.height
            body, margins = [], []
            for index, (styled, bbox, baseline, size) in enumerate(styled_runs):
                middle = (bbox[1] + bbox[3]) / 2
                if (middle < height * layout["header_zone"] or middle > height * (1 - layout["footer_zone"])
                        or index in repeated[number - 1]):
                    margins.append("".join(c.c for c in styled).strip())
                else:
                    body.append(Line(styled, bbox, baseline, size))
            tables, in_table = [], set()
            for cluster_h, cluster_v in _clusters(rules, vertical, grid_cfg["tolerance"]):
                result = _grid(cluster_h, cluster_v, body, grid_cfg["tolerance"])
                if result and result[1]:
                    tables.append(result[0])
                    in_table |= result[1]
            pages.append(Page(
                pdf_page=number, width=page.rect.width, height=height,
                lines=[l for i, l in enumerate(body) if i not in in_table],
                margin_lines=margins, tables=tables, raw_text=page.get_text("text"),
                printed_page=_printed_page(margins), revision_date=_page_date(margins),
            ))
    return pages


def _page_date(margins: list[str]) -> str | None:
    for text in margins:
        if match := DATE.search(text):
            return match.group()
    return None


def _printed_page(margins: list[str]) -> str | None:
    for pattern in _PRINTED:
        for text in margins:
            if match := pattern.search(DATE.sub(" ", text)):
                return match.group(1)
    return None
