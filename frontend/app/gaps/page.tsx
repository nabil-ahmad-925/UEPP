"use client";
import Browser from "@/components/Browser";

export default function Gaps() {
  return (
    <Browser
      title="Processing gaps" path="gaps" searchLabel="Search the detail"
      rowKey={g => g.gap_id}
      filters={[{ param: "kind", label: "Kinds", facet: "kind" }]}
      columns={[
        { header: "Kind", cell: g => g.kind.replace(/_/g, " ") },
        { header: "Stage", cell: g => g.stage },
        { header: "Step", cell: g => g.step.replace(/_/g, " ") },
        { header: "Detail", cell: g => g.detail, className: "wide" },
        { header: "Subject", cell: g => <span className="sub">{g.subject_id}</span> },
      ]}
    />
  );
}
