"""Revision dates and printed page numbers in header and footer text. Plain string code, no regular expressions."""

MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")
_EDGE = "()[].,;:"


def _words(text: str) -> list[tuple[str, int, int]]:
    """(word without surrounding punctuation, start, end) for every run of non-space characters."""
    found, i, n = [], 0, len(text)
    while i < n:
        while i < n and text[i].isspace():
            i += 1
        j = i
        while j < n and not text[j].isspace():
            j += 1
        if j > i:
            core = text[i:j]
            start = i + len(core) - len(core.lstrip(_EDGE))
            end = j - (len(core) - len(core.rstrip(_EDGE)))
            if end > start:
                found.append((text[start:end], start, end))
        i = j
    return found


def _number(word: str, low: int, high: int) -> bool:
    return word.isascii() and word.isdigit() and low <= len(word) <= high


def _numeric_date(word: str) -> bool:
    slashed, dashed = word.split("/"), word.split("-")
    if len(slashed) == 3:
        return _number(slashed[0], 1, 2) and _number(slashed[1], 1, 2) and _number(slashed[2], 2, 4)
    return len(dashed) == 3 and _number(dashed[0], 4, 4) and _number(dashed[1], 2, 2) and _number(dashed[2], 2, 2)


def find_date(text: str) -> tuple[int, int] | None:
    """Where a date such as "January 2008", "March 5, 2021", "3/5/21" or "2021-03-05" stands in the text."""
    words = _words(text)
    for k, (word, start, end) in enumerate(words):
        if word in MONTHS and k + 1 < len(words):
            second, _, second_end = words[k + 1][0], words[k + 1][1], words[k + 1][2]
            if _number(second, 4, 4):
                return start, second_end
            day_has_comma = text[second_end : second_end + 1] == ","
            if _number(second, 1, 2) and day_has_comma and k + 2 < len(words) and _number(words[k + 2][0], 4, 4):
                return start, words[k + 2][2]
        if _numeric_date(word):
            return start, end
    return None


def page_date(margins: list[str]) -> str | None:
    for text in margins:
        if span := find_date(text):
            return text[span[0] : span[1]]
    return None


def _without_date(text: str) -> str:
    span = find_date(text)
    return text if span is None else text[: span[0]] + " " + text[span[1] :]


def _page_number(word: str) -> bool:
    parts = word.split("-")
    return len(parts) in (1, 2) and all(_number(part, 1, 4) for part in parts)


def printed_page(margins: list[str]) -> str | None:
    """"Page 5", "100-1" or a bare number in the margin text. A date in the same line is not a page number."""
    cleaned = [_without_date(text) for text in margins]
    for text in cleaned:                                # "Page 12" or "Page 2-3"
        words = _words(text)
        for k, (word, _, _) in enumerate(words[:-1]):
            if word.lower() == "page" and _page_number(words[k + 1][0]):
                return words[k + 1][0]
    for text in cleaned:                                # "100-1": two numbers joined by a hyphen
        for word, _, _ in _words(text):
            parts = word.split("-")
            if len(parts) == 2 and all(_number(p, 1, 4) for p in parts):
                return word
    for text in cleaned:                                # the number alone
        if _number(text.strip(), 1, 4):
            return text.strip()
    return None
