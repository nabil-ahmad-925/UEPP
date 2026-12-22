from pydantic import BaseModel


class ConceptSpan(BaseModel):
    """Where one concept starts and ends, as line numbers of the page the model was shown."""

    start: int
    end: int            # last line of the concept; -1 when it goes on past the lines shown
    section: str        # the number exactly as printed in its heading, or "" when it has none
    level: int          # 1 = chapter, 2 = section, 3 = subsection ...
    heading_lines: int  # how many lines from `start` are its heading; 0 when it has no heading


class LineRange(BaseModel):
    start: int
    end: int            # inclusive


class TableLabel(BaseModel):
    line: int           # the line of the [TABLE] marker
    label: str          # the table's number as printed in its caption, without the word "Table"; "" if none
    caption_line: int   # the line that holds the table's caption, or -1
    footnotes: list[LineRange]   # the notes printed under the table, as line ranges; [] when there are none


class PageConceptsOutput(BaseModel):
    page_id: str
    concepts: list[ConceptSpan]
    tables: list[TableLabel]
