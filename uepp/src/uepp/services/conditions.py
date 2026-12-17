"""Condition trees (ALL, ANY, UNLESS). Meaning only: no condition state is ever stored."""
import re

FACT_FIELDS = ("fact", "compare", "value", "unit", "source_node", "quote", "judgment_required")
EFFECT_FIELDS = ("description", "value", "unit", "applies_to", "source_node", "quote")


class ConditionError(ValueError):
    pass


def _blank_to_none(record: dict) -> dict:
    return {k: (None if v == "" else v) for k, v in record.items()}


def from_model(items: list[dict]) -> list[dict]:
    """Model output uses "" and op FACT for "not set"; trees use null."""
    result = []
    for item in items:
        item = _blank_to_none(item)
        item["op"] = None if item["op"] == "FACT" else item["op"]
        item["effect"] = _blank_to_none(item["effect"]) if item.get("effect") else None
        result.append(item)
    return result


def mark_judgment(items: list[dict], pattern: str) -> list[dict]:
    """Code backstop: judgment wording in a quote flags the item even if the model did not."""
    return [{**i, "judgment_required": bool(i.get("judgment_required")
             or (i["op"] is None and re.search(pattern, i.get("quote") or "")))} for i in items]


_UNITS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen".split())}
_TENS = {w: 10 * i for i, w in enumerate("_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()) if w != "_"}
_SPELLED = re.compile(
    rf"(?i)\b(?:(?P<tens>{'|'.join(_TENS)})(?:[- ](?P<unit>one|two|three|four|five|six|seven|eight|nine))?"
    rf"|(?P<word>{'|'.join(_UNITS)}))\b")


def numbers_in(text: str) -> set[str]:
    """Numbers written as digits ("1,600") or as words ("three", "twenty-five")."""
    found = set(re.findall(r"\d+(?:\.\d+)?", text.replace(",", "")))
    for match in _SPELLED.finditer(text):
        if match["tens"]:
            found.add(str(_TENS[match["tens"].lower()] + (_UNITS[match["unit"].lower()] if match["unit"] else 0)))
        else:
            found.add(str(_UNITS[match["word"].lower()]))
    return found


def numbers_are_quoted(value: str | None, quote: str) -> bool:
    """Every number in a value must be written in the quote (as digits or words), so none is invented."""
    return numbers_in(value or "") <= numbers_in(quote)


def effect_of(effect: dict | None) -> dict | None:
    return _blank_to_none({k: effect.get(k) for k in EFFECT_FIELDS}) if effect else None


def build_tree(items: list[dict]) -> dict | None:
    if not items:
        return None
    by_id = {i["item_id"]: i for i in items}
    if len(by_id) != len(items):
        raise ConditionError("duplicate item id")
    roots = [i for i in items if i["parent_id"] is None]
    if len(roots) != 1 or roots[0].get("role", "item") != "item":
        raise ConditionError("tree needs exactly one root")
    children: dict[str, list[dict]] = {}
    for item in items:
        parent = item["parent_id"]
        if parent is not None:
            if parent not in by_id or by_id[parent]["op"] is None:
                raise ConditionError("parent must be an existing group")
            children.setdefault(parent, []).append(item)
    seen: set[str] = set()

    def build(item: dict) -> dict:
        seen.add(item["item_id"])
        op = item["op"]
        if op != "UNLESS" and item.get("effect"):
            raise ConditionError("only UNLESS carries an effect")
        if op is None:
            return {k: item.get(k) for k in FACT_FIELDS}
        roles: dict[str, list[dict]] = {"item": [], "condition": [], "effect_when": []}
        for child in children.get(item["item_id"], []):
            roles[child.get("role", "item")].append(child)
        node: dict = {"op": op}
        if item.get("branch"):
            node["branch"] = item["branch"]
        if op == "UNLESS":
            if len(roles["condition"]) != 1 or roles["item"] or len(roles["effect_when"]) > 1:
                raise ConditionError("UNLESS needs one condition, and at most one effect_when")
            if not item.get("effect"):
                raise ConditionError("UNLESS needs an effect")
            node["condition"] = build(roles["condition"][0])
            node["effect"] = effect_of(item["effect"])
            if roles["effect_when"]:
                if roles["effect_when"][0]["op"] is not None:
                    raise ConditionError("effect_when must be a fact")
                node["effect_when"] = build(roles["effect_when"][0])
        else:
            if not roles["item"] or roles["condition"] or roles["effect_when"]:
                raise ConditionError(f"{op} needs item children only")
            node["items"] = [build(child) for child in roles["item"]]
        return node

    tree = build(roots[0])
    if len(seen) != len(items):
        raise ConditionError("unreachable items (cycle)")
    return tree
