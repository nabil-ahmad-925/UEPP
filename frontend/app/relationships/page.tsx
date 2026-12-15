"use client";
import Browser from "@/components/Browser";

const where = (text: string | null, section: string | null, page: number | null, kind: string) => (
  <>
    <div className="clamp">{text}</div>
    <div className="sub">{kind === "concept" ? "concept" : `page ${page}${section ? ` · §${section}` : ""}`}</div>
  </>
);

export default function Relationships() {
  return (
    <Browser
      title="Relationships" path="relationships" searchLabel="Search the evidence"
      rowKey={r => r.relationship_id}
      filters={[
        { param: "type", label: "Types", facet: "type" },
        { param: "status", label: "Statuses", facet: "status" },
      ]}
      columns={[
        { header: "Type", cell: r => <span className="tag plain">{r.type.replace(/_/g, " ")}</span> },
        { header: "From", cell: r => where(r.source_text, r.source_section, r.source_page, r.source_kind), className: "wide" },
        { header: "To", cell: r => where(r.target_text, r.target_section, r.target_page, r.target_kind), className: "wide" },
        { header: "Status", cell: r => <>{r.evidence_status.replace(/_/g, " ").toLowerCase()}{r.usable_for_governing && <div className="sub">governing</div>}</> },
      ]}
      detail={r => (
        <dl className="facts">
          <dt>Evidence</dt><dd><q>{r.evidence_quote}</q></dd>
          {r.justification && <><dt>Why it matters</dt><dd>{r.justification}</dd></>}
          {r.reasoning_note && <><dt>Check result</dt><dd>{r.reasoning_note}</dd></>}
          {r.status_reason && <><dt>Status reason</dt><dd>{r.status_reason}</dd></>}
          {r.confidence != null && <><dt>Confidence</dt><dd>{r.confidence}</dd></>}
        </dl>
      )}
    />
  );
}
