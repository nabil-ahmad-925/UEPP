from types import SimpleNamespace

from uepp.config.settings import AppConfig
from uepp.ingestion.context import StageContext
from uepp.ingestion.runner import stage_breakdown
from uepp.schemas.ingestion import Char, Line, Page
from uepp.services.concept_service import is_fragment, is_reference
from uepp.services.pdf_service import _repeated_margins
from uepp.services.skip_service import describe, pages_to_skip

CONFIG = AppConfig().ingestion


def page(number, lines, margin=()):
    body = [Line([Char(c) for c in text], (0, 100 + 20 * i, 100, 110 + 20 * i), 0, 10) for i, text in enumerate(lines)]
    return Page(pdf_page=number, width=600, height=800, lines=body, margin_lines=list(margin))


def test_a_header_that_changes_with_each_chapter_is_still_a_header():
    # 12 pages; chapter 1 header on pages 1-6, chapter 2 header on pages 7-12; the body line differs every page.
    texts = [[("Chapter 1 - Plans" if n < 6 else "Chapter 2 - Maps", 60.0), (f"Body text number {n}", 300.0)]
             for n in range(12)]
    found = _repeated_margins(texts, 800.0, CONFIG["layout"])
    assert all(found[n] == {0} for n in range(12))


def test_a_heading_repeated_far_apart_is_not_a_header():
    texts = [[("General", 90.0)] if n in (0, 40, 80) else [(f"Heading {chr(97 + n % 26)}{chr(97 + n // 26)}", 90.0)] for n in range(90)]
    found = _repeated_margins(texts, 800.0, CONFIG["layout"])
    assert not any(found)


def test_cover_contents_and_blank_pages_make_no_nodes():
    pages = [
        page(1, ["Plans Preparation Manual", "Cover title"]),
        page(2, ["Table of Contents", "Chapter 1 ........ 1-1"]),
        page(3, ["Section 1-1 ........ 1-1"] * 8),
        page(4, ["1-1.1 Purpose", "This manual sets standards."]),
        page(5, ["THIS PAGE INTENTIONALLY LEFT BLANK"]),
        page(6, ["1-1.2 Scope", "It applies to all projects."]),
    ]
    skipped = pages_to_skip(pages, CONFIG["skip_pages"])
    assert skipped == {1: "cover", 2: "contents", 3: "contents", 5: "blank"}
    assert describe(skipped) == "cover 1; contents 2-3; blank 5"


def test_a_cover_is_kept_when_there_is_no_contents_page():
    pages = [page(1, ["Short report"]), page(2, ["1 Purpose", "Text of the report."])]
    assert pages_to_skip(pages, CONFIG["skip_pages"]) == {}


def test_references_with_a_title_and_scraps_are_not_concepts():
    assert is_reference("Section 2-1.3 “Scales”") and is_reference("Table 9.1A (see above)")
    assert not is_reference("Section 4 lines") and not is_reference("cross section")
    assert all(map(is_fragment, ("24", "1'", "A", "-")))
    assert not any(map(is_fragment, ("A10D", "I-5", "ft", "10 ft", "Scales")))


def test_stage_timer_breaks_a_stage_into_ai_work_and_database_time():
    db = SimpleNamespace(seconds=7.5, sessions=9)
    ctx = StageContext(SimpleNamespace(db=db), {}, None, "2")
    ctx.add_time("ai:classify_pair", 12.0, 78)
    ctx.add_time("save nodes", 3.25)
    lines = stage_breakdown(ctx, 30.0, (2.0, 4))
    assert "database: 5.5 s in 5 sessions" in lines[0] and "AI questions: 12.0 s" in lines[0]
    assert lines[1].split()[:2] == ["ai", "classify_pair"] and "78 calls" in lines[1]
    assert lines[2].startswith("    work save nodes") and "3.2 s" in lines[2] or "3.3 s" in lines[2]
