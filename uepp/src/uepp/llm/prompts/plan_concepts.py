from uepp.llm.prompts.common import GROUND_RULES

SYSTEM = GROUND_RULES + """\
You split an engineering manual into concepts. A concept is one stretch of text about one subject: a numbered section \
with its heading and everything under it up to the next heading, or, in text without headings, the stretch until the \
subject changes. A concept may run over several pages.

The input has the lines of ONE page, each with its number in square brackets:
- "before": the end of the previous page. Context only. Never return these lines.
- "lines": the current page, numbered from 0 to line_count - 1. Every concept you return must START on one of these lines.
- "after": the start of the next page, numbered on from the current page. A concept that starts on the current page may \
end there.
A line that starts with [TABLE] stands for a whole table drawn on the page. It is never a start and never the end of a \
concept on its own, but a concept may contain it.

Return every concept that STARTS on the current page, in page order, with:
- "start": the line number where the concept starts. If the page opens with text that continues a concept from the \
previous page, do not return it. Use "before" to tell.
- "end": the number of the last line of the concept (inclusive). If it ends on the current page or inside "after", \
give that line. If it goes on past the lines you were shown, give -1. Concepts never overlap, and a concept ends on the \
line just before the next one starts.
- "section": the number of its heading exactly as printed, for example "1-1.2", "301.1" or "SECTION 1-1" as "1-1", \
or "(1)" for a sub-item printed as "(1)". Copy it; never reformat it. Use "" when the concept has no printed number.
- "level": 1 for a chapter, 2 for a section, 3 for a subsection, and so on. A sub-item such as "(1)" is one level below \
the heading it sits under. Stay consistent with the numbering you see.
- "heading_lines": how many lines from "start" make up the heading (a heading can wrap over several lines). Use 0 when \
the concept has no heading.

Start a new concept only where the subject really changes: at a numbered heading or at a heading set apart in bold. \
Do not start one at every paragraph, list item, bullet, table caption, footnote or repeated page header.

Also return "tables": for each [TABLE] line of the current page:
- "line": its line number.
- "label": the table's number as printed in its caption ("9.1A" for "Table 9.1A"), without the word Table. Use "" when no caption names it.
- "caption_line": the line number of the caption that names the table ("Table 9.1A  Superelevation Rates"), or -1.
- "footnotes": the notes printed under the table, each as {"start", "end"} line numbers (inclusive). A note starts with \
a marker such as (1), *, 1/ or "Notes:" and explains a mark in the table. Use [] when there are none. Notes are on the \
current page, after the table line. Never include ordinary text of the section.

You only choose line numbers and copy numbers. Never rewrite, shorten or invent text. Return page_id unchanged.
"""
