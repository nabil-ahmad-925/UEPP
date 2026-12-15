"use client";
import { useEffect, useState } from "react";
import Browser from "@/components/Browser";
import Spinner from "@/components/Spinner";
import { readJson } from "@/lib/api";

function Mentions({ documentId, conceptId }: { documentId: string; conceptId: string }) {
  const [rows, setRows] = useState<any[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    fetch(`/documents/${documentId}/concepts/${conceptId}`, { cache: "no-store" }).then(readJson)
      .then(setRows).catch(e => setError(e.message));
  }, [documentId, conceptId]);
  if (error) return <p className="error">{error}</p>;
  if (!rows) return <Spinner label="Loading where it is written" />;
  return (
    <ul className="mentions">
      {rows.map((r, i) => (
        <li key={i}>
          <span className="where">#{r.ordinal} · page {r.pdf_page}{r.section_number ? ` · §${r.section_number}` : ""}</span>
          <span className="name">{r.alias}</span>
          <q>{r.quote}</q>
        </li>
      ))}
    </ul>
  );
}

export default function Concepts() {
  return (
    <Browser
      title="Concepts" path="concepts" searchLabel="Search concepts"
      rowKey={c => c.concept_id}
      columns={[
        { header: "Concept", cell: c => <><strong>{c.canonical_name}</strong>{c.description && <div className="sub">{c.description}</div>}</>, className: "wide" },
        { header: "Also written as", cell: c => c.aliases.length ? c.aliases.join(", ") : <span className="muted">–</span> },
        { header: "Mentions", cell: c => c.mentions },
        { header: "Uncertainty", cell: c => c.uncertainty ?? "" },
      ]}
      detail={(c, documentId) => <Mentions documentId={documentId} conceptId={c.concept_id} />}
    />
  );
}
