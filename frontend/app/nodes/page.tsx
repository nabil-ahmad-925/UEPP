"use client";
import { useEffect, useState } from "react";
import { useIngestion } from "@/components/IngestionProvider";
import Pager from "@/components/Pager";
import Spinner from "@/components/Spinner";
import { NodePage, TableJson, readJson } from "@/lib/api";

const KINDS = ["", "concept", "table"];

/** A table node drawn as a grid, with its caption above and its footnotes below. */
function TableView({ table }: { table: TableJson }) {
  return (
    <div className="nodetable">
      {table.caption && <div className="caption">{table.caption}</div>}
      <table>
        {table.header.some(Boolean) && (
          <thead><tr>{table.header.map((h, i) => <th key={i}>{h}</th>)}</tr></thead>
        )}
        <tbody>
          {table.rows.map((row, r) => (
            <tr key={r}>{row.cells.map((c, i) => <td key={i}>{c}</td>)}</tr>
          ))}
        </tbody>
      </table>
      {table.footnotes.map((f, i) => <div key={i} className="muted footnote">{f.text}</div>)}
    </div>
  );
}

export default function SourceNodes() {
  const { docs: loaded } = useIngestion();
  const docs = loaded ?? [];
  const [documentId, setDocumentId] = useState("");
  const [kind, setKind] = useState("");
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [size, setSize] = useState(100);
  const [page, setPage] = useState<NodePage | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  // Pick a document, and pick another when the chosen one is deleted.
  useEffect(() => {
    if (loaded === null || docs.some(d => d.document_id === documentId)) return;
    const next = docs.find(d => d.run.stage_done) ?? docs[0];
    setDocumentId(next ? next.document_id : "");
    setPage(null);
  }, [loaded, documentId]);

  useEffect(() => {
    if (!documentId) return;
    const params = new URLSearchParams({ offset: String(offset), limit: String(size) });
    if (kind) params.set("kind", kind);
    if (query) params.set("q", query);
    let stale = false;
    setLoading(true);
    fetch(`/documents/${documentId}/nodes?${params}`, { cache: "no-store" }).then(readJson)
      .then(p => { if (!stale) { setPage(p); setError(""); } })
      .catch(e => { if (!stale) setError(e.message); })
      .finally(() => { if (!stale) setLoading(false); });
    return () => { stale = true; };
  }, [documentId, kind, query, offset, size]);

  const current = docs.find(d => d.document_id === documentId);
  const total = page?.total ?? 0;
  const onOffset = (o: number) => { setOffset(o); window.scrollTo({ top: 0 }); };
  const onSize = (n: number) => { setSize(n); setOffset(0); };
  const unfinished = current && current.run.status !== "complete";

  return (
    <>
      <h1>Source nodes</h1>
      <div className="toolbar">
        <select value={documentId} onChange={e => { setDocumentId(e.target.value); setOffset(0); }} aria-label="Document">
          {docs.length === 0 && <option value="">No documents</option>}
          {docs.map(d => <option key={d.document_id} value={d.document_id}>{d.title}</option>)}
        </select>
        {loaded === null && <Spinner label="Loading documents" />}
        <select value={kind} onChange={e => { setKind(e.target.value); setOffset(0); }} aria-label="Kind">
          {KINDS.map(k => <option key={k} value={k}>{k || "All kinds"}</option>)}
        </select>
        <form onSubmit={e => { e.preventDefault(); setQuery(search.trim()); setOffset(0); }}>
          <input type="search" placeholder="Search the text" value={search} onChange={e => setSearch(e.target.value)} />
          <button>Search</button>
        </form>
      </div>
      {unfinished && (
        <p className="muted">This document is still being ingested ({current.run.status}). Nodes appear once the Segment stage is done.</p>
      )}
      {error && <p className="error">{error}</p>}
      {!page && loading && <div className="center"><Spinner label="Loading" /></div>}
      {page && (
        <>
          {loading && <p><Spinner label="Updating" /></p>}
          <div className={`tablewrap ${loading ? "busy" : ""}`}>
            <table>
              <thead><tr><th>#</th><th>Page</th><th>Section</th><th>Kind</th><th>Role</th><th>Text</th></tr></thead>
              <tbody>
                {page.nodes.map(n => (
                  <tr key={n.node_id} title={n.node_id}>
                    <td>{n.ordinal}</td>
                    <td>{n.page_end && n.page_end > n.pdf_page ? `${n.pdf_page}–${n.page_end}` : (n.printed_page ?? n.pdf_page)}</td>
                    <td>{n.section_number ?? ""}</td>
                    <td>{n.kind}</td>
                    <td>{n.role ?? ""}</td>
                    <td className="text">{n.table_json ? <TableView table={n.table_json} /> : n.clean_text}</td>
                  </tr>
                ))}
                {page.nodes.length === 0 && <tr><td colSpan={6} className="muted">No nodes found.</td></tr>}
              </tbody>
            </table>
          </div>
          <Pager total={total} offset={offset} size={size} onOffset={onOffset} onSize={onSize} />
        </>
      )}
    </>
  );
}
