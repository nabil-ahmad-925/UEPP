from uepp.ingestion.chains.base import AIStep, require
from uepp.llm.prompts.plan_concepts import SYSTEM
from uepp.schemas.llm.plan_concepts import PageConceptsOutput
from uepp.services.concept_plan_service import line_numbers
from uepp.services.label_service import label_at


def validate(payload: dict, out: PageConceptsOutput) -> None:
    require(out.page_id == payload["page_id"], "page_id mismatch")
    lines, shown = payload["line_count"], payload["line_count"] + payload["after_count"]
    texts = line_numbers(payload)
    last_start = -1
    last_end = -1
    for concept in out.concepts:
        require(last_end != -1 or last_start == -1,
                "a concept that goes on past the lines shown cannot be followed by another concept")
        require(0 <= concept.start < lines, f"start {concept.start} is not a line of the current page (0 to {lines - 1})")
        require(concept.start > last_start and concept.start > last_end,
                f"concept starting at {concept.start} overlaps or is out of order")
        require(concept.end == -1 or concept.start <= concept.end < shown,
                f"end {concept.end} must be -1 or between start {concept.start} and the last line shown ({shown - 1})")
        require(not texts[concept.start].startswith("[TABLE]"), f"a concept cannot start on the table line {concept.start}")
        require(1 <= concept.level <= 8, f"level {concept.level} is out of range")
        require(0 <= concept.heading_lines <= 6 and concept.start + concept.heading_lines <= shown,
                f"heading_lines {concept.heading_lines} is out of range")
        if concept.end != -1:
            require(concept.start + concept.heading_lines - 1 <= concept.end, "the heading runs past the end of the concept")
        if concept.section.strip():
            heading = " ".join(texts[i] for i in range(concept.start, concept.start + concept.heading_lines) if i in texts)
            require(label_at(heading, concept.section.strip()) is not None,
                    f"section {concept.section!r} is not in its heading lines {heading!r}")
        last_start, last_end = concept.start, concept.end
    marked = [i for i in range(lines) if texts[i].startswith("[TABLE]")]
    for table in out.tables:
        require(table.caption_line == -1 or (0 <= table.caption_line < lines and table.caption_line not in marked),
                f"caption_line {table.caption_line} must be -1 or a text line of the current page")
        floor = table.line
        for note in table.footnotes:
            require(floor < note.start <= note.end < lines,
                    f"footnote lines {note.start}-{note.end} must follow the table (line {table.line}), in order, "
                    f"on the current page")
            require(not any(m in marked for m in range(note.start, note.end + 1)), "a footnote cannot hold a table")
            floor = note.end
    require(sorted(t.line for t in out.tables) == marked,
            f"tables must list exactly the [TABLE] lines of the page: {marked}")


STEP = AIStep("plan_concepts", PageConceptsOutput, SYSTEM, validate)
