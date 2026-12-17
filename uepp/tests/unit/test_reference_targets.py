from uepp.services.relationship_service import resolve_references

DOC = "d1"


def node(node_id, kind, text, section=None, refs=()):
    return {"node_id": node_id, "document_id": DOC, "kind": kind, "clean_text": text, "section_number": section,
            "table_label": None, "explicit_references": list(refs)}


def ref(kind, label):
    return {"kind": kind, "label": label, "text": f"{kind} {label}"}


def resolve(*nodes):
    return resolve_references(list(nodes), [{"document_id": DOC, "title": "HDM", "short_name": None}], DOC)


def test_topic_figure_and_chapter_headings_are_targets():
    links, unresolved = resolve(
        node("a", "paragraph", "See Topic 604, Figure 202.5A and Chapter 610.", "1.1",
             [ref("topic", "604"), ref("figure", "202.5A"), ref("chapter", "610")]),
        node("t", "heading", "Topic 604 – Roles", "604"),
        node("f", "heading", "Figure 202.5A Superelevation Transition", "202.5(5)"),
        node("c", "heading", "CHAPTER 610 – Drainage", None),
    )
    assert {link["to"] for link in links} == {"t", "f", "c"} and not unresolved


def test_a_contents_line_is_not_a_target():
    links, unresolved = resolve(
        node("a", "paragraph", "See Figure 62.2.", "1.1", [ref("figure", "62.2")]),
        node("toc", "heading", "Figure 62.2 Types of Structures ........ 60-3"),
    )
    assert not links and len(unresolved) == 1
