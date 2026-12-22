"""Pages that carry no statements: the cover, the table of contents, a back-of-book index and blank pages.

Their text stays in the page rows. They only produce no nodes, so contents entries are never
mistaken for headings, rules or concepts.
"""
from uepp.schemas.ingestion import Page

LEADER = "....."   # five dots in a row: the leader of a contents line


def _texts(page: Page) -> list[str]:
    return ["".join(c.c for c in line.chars).strip() for line in page.lines]


def is_contents(page: Page, config: dict) -> bool:
    texts = [t for t in _texts(page) if t]
    titles = set(config["contents_titles"])
    start = [t.lower() for t in [*page.margin_lines, *texts[:3]]]
    if any(t in titles for t in start):
        return True
    # A page of dotted leaders ("Section 2-1 ........ 2-1") is a contents page even without a title.
    return len(texts) >= config["leader_min_lines"] and sum(LEADER in t for t in texts) / len(texts) >= config["leader_share"]


def is_blank(page: Page, config: dict) -> bool:
    text = " ".join(_texts(page)).lower()
    return any(p in text for p in config["blank_phrases"]) and len(text) <= config["blank_max_chars"]


def is_index(page: Page, config: dict) -> bool:
    """A back-of-book index page: its running header, or one of its first lines, is the word "Index" alone."""
    titles = set(config["index_titles"])
    start = [t.lower() for t in [*page.margin_lines, *[t for t in _texts(page) if t][:3]]]
    return any(t in titles for t in start)


def pages_to_skip(pages: list[Page], config: dict) -> dict[int, str]:
    """pdf_page -> why it makes no nodes. Cover pages count only when a contents page follows them.

    The contents must start within the first `front_pages` pages, but may run on for as many pages as it needs:
    every following page that is still contents (or blank) is skipped too. An index is only looked for in the
    second half of the document, so a front page titled "Index" is never mistaken for one.
    """
    skipped: dict[int, str] = {}
    front = [p for p in pages if p.pdf_page <= config["front_pages"]]
    contents = [p.pdf_page for p in front if is_contents(p, config)]
    if contents:
        for page in front:
            if page.pdf_page < contents[0]:
                skipped[page.pdf_page] = "cover"
        for page in pages:
            if page.pdf_page < contents[0]:
                continue
            if is_contents(page, config):
                skipped[page.pdf_page] = "contents"
            elif not is_blank(page, config):
                break   # the first page of real text ends the contents
    half = len(pages) / 2
    for page in pages:
        if page.pdf_page > half and page.pdf_page not in skipped and is_index(page, config):
            skipped[page.pdf_page] = "index"
    for page in pages:
        if page.pdf_page not in skipped and is_blank(page, config):
            skipped[page.pdf_page] = "blank"
    return skipped


def describe(skipped: dict[int, str]) -> str:
    """"contents 2-7; cover 1; blank 45, 90" """
    groups: dict[str, list[int]] = {}
    for number, why in sorted(skipped.items()):
        groups.setdefault(why, []).append(number)
    parts = []
    for why, numbers in groups.items():
        runs, start = [], numbers[0]
        for before, now in zip(numbers, numbers[1:] + [None]):
            if now != before + 1:
                runs.append(str(start) if start == before else f"{start}-{before}")
                start = now
        parts.append(f"{why} {', '.join(runs)}")
    return "; ".join(parts)
