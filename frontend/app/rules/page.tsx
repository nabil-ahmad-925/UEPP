"use client";
import Browser from "@/components/Browser";

const NAMES = { unresolved: "Unresolved", not_a_rule: "Not a rule" };

function Class({ c }: { c: any }) {
  if (c.requirement_class) return <span className={`tag ${c.requirement_class.toLowerCase()}`}>{c.requirement_class}</span>;
  if ((c.unresolved_reason ?? "").toLowerCase().startsWith("not a rule")) return <span className="tag plain">Not a rule</span>;
  return <span className="tag unresolved">Unresolved</span>;
}

export default function Rules() {
  return (
    <Browser
      title="Rules" path="clauses" searchLabel="Search the clause text"
      rowKey={c => c.clause_id}
      filters={[{ param: "view", label: "Classes", facet: "view", names: NAMES }]}
      columns={[
        { header: "Where", cell: c => <>#{c.ordinal}<div className="sub">page {c.pdf_page}{c.section_number ? ` · §${c.section_number}` : ""}</div></> },
        { header: "Clause", cell: c => c.clause_text, className: "wide" },
        { header: "Class", cell: c => <Class c={c} /> },
        { header: "Key word", cell: c => <>{c.modal_word ?? ""}<div className="sub">{[c.is_bold && "bold", c.is_underlined && "underlined"].filter(Boolean).join(", ")}</div></> },
        { header: "Why", cell: c => c.unresolved_reason ?? (c.class_basis ? c.class_basis.replace(/_/g, " ") : ""), className: "wide" },
      ]}
    />
  );
}
