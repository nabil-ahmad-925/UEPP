"""Regular expressions used by the services."""
import re

_MONTH = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
DATE = re.compile(rf"\b(?:{_MONTH}\s+(?:\d{{1,2}},\s*)?\d{{4}}|\d{{1,2}}/\d{{1,2}}/\d{{2,4}}|\d{{4}}-\d{{2}}-\d{{2}})\b")

# A section, table or index number such as 4, 3.2A or 100-1(a). A string, to build larger patterns.
LABEL = r"\d+[A-Za-z]?(?:[.\-]\d+[A-Za-z]?)*(?:\([A-Za-z0-9]+\))*"

# Edition wording, tried in order; group 1 is the edition.
EDITION = [
    re.compile(r"(?i)\b((?:\d{1,2}(?:st|nd|rd|th)|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)[ \t]+edition)\b"),
    re.compile(r"(?i)\bedition[ \t]*[:\-]?[ \t]*(\d[\w.\-]*)"),
    re.compile(r"(?i)\b((?:version|revision)[ \t]+\d[\w.\-]*)"),
    re.compile(r"(?i)\b(\d{4}[ \t]+edition)\b"),
]
