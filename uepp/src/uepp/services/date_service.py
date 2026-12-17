"""Revision dates for pages that print none."""
from uepp.schemas.ingestion import Page


def inherit_missing_dates(pages: list[Page], skipped: dict[int, str], window: int) -> list[tuple[int, str, int, int]]:
    """Give a page with text and no printed date the date of its neighbours, when they agree.

    A manual mixes revision dates from page to page, so a date is only taken when the nearest dated page on
    each side, within `window` pages, has the same one. Skipped pages (cover, contents) are left alone.
    Returns (page, date, page before, page after) for each page changed.
    """
    dated = {p.pdf_page: p.revision_date for p in pages if p.revision_date}
    changed = []
    for page in pages:
        if page.revision_date or page.pdf_page in skipped or not page.raw_text.strip():
            continue
        number = page.pdf_page
        before = next((n for n in range(number - 1, number - window - 1, -1) if n in dated), None)
        after = next((n for n in range(number + 1, number + window + 1) if n in dated), None)
        if before is not None and after is not None and dated[before] == dated[after]:
            changed.append((number, dated[before], before, after))
    # Applied after the search, so a date taken from a neighbour is never the base for another page.
    by_number = {p.pdf_page: p for p in pages}
    for number, date, _, _ in changed:
        by_number[number].revision_date = date
    return changed
