import re
import unicodedata

_TRANSLATE = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'})


def squash(text: str) -> str:
    """Whitespace, quote-mark and compatibility-form normalisation; case is preserved."""
    return " ".join(unicodedata.normalize("NFKC", text).translate(_TRANSLATE).split())


def quote_in(quote: str, text: str) -> bool:
    needle = squash(quote or "")
    return bool(needle) and needle in squash(text or "")


def normalize_label(label: str) -> str:
    label = re.sub(r"(?i)^\s*(tables?|figures?|index|section|topic|chapter)\s+", "", label.strip())
    return re.sub(r"\s+", "", label).rstrip(".,;:").upper()
