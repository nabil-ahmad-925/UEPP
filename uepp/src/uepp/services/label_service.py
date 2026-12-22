"""Section and table numbers as words of their own in a line of text. Plain string code, no regular expressions."""


def label_at(text: str, label: str) -> int | None:
    """Where `label` stands in `text` as a word of its own ("1" is not found inside "1-1.2"), or None."""
    if not label:
        return None
    at = text.find(label)
    while at != -1:
        end = at + len(label)
        before = text[at - 1] if at else " "
        after = text[end] if end < len(text) else " "
        # A closing "." or ")" after the label is punctuation. A digit, letter or "-" would make it a longer label.
        # A label in brackets closes itself: "(21)Flexible" and "203.1(21)" hold "(21)".
        glued_before = not label.startswith("(") and (before.isalnum() or before in "-.")
        glued_after = not label.endswith(")") and (
            after.isalnum() or after == "-" or (after == "." and text[end + 1 : end + 2].isdigit()))
        if not glued_before and not glued_after:
            return at
        at = text.find(label, at + 1)
    return None


def heading_title(heading: str, section: str) -> str:
    """The heading without its number: "1-1.2 Application of Standards" -> "Application of Standards"."""
    at = label_at(heading, section)
    rest = heading[at + len(section) :] if at is not None else heading
    return " ".join(rest.split()).strip(" .:-–—") or " ".join(heading.split())


def clean_label(label: str) -> str:
    """A table number as stored: no spaces, no closing punctuation, upper case, no leading word "Table"."""
    label = label.strip()
    if label.lower().startswith("table"):
        label = label[5:]
    return "".join(label.split()).rstrip(".,;:").upper()
