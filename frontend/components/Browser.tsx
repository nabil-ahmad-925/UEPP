"use client";
import { Fragment, ReactNode, useEffect, useState } from "react";
import { useIngestion } from "@/components/IngestionProvider";
import Pager from "@/components/Pager";
import Spinner from "@/components/Spinner";
import { readJson } from "@/lib/api";

export type Column = { header: string; cell: (item: any) => ReactNode; className?: string };
export type Filter = { param: string; label: string; facet: string; names?: Record<string, string> };

type Result = { total: number; items: any[]; facets: Record<string, Record<string, number>> };

type Props = {
  title: string;
  path: string;                                   // the part after /documents/{id}/
  columns: Column[];
  rowKey: (item: any) => string;
  filters?: Filter[];
  searchLabel?: string;
  detail?: (item: any, documentId: string, reload: () => void) => ReactNode;   // opens when a row is clicked
};

export const humanize = (text: string) => text.replace(/_/g, " ").replace(/^./, c => c.toUpperCase());

/** A document picker, filters, search, a table and pagination: the shape every review page shares. */
export default function Browser({ title, path, columns, rowKey, filters = [], searchLabel = "Search the text", detail }: Props) {
  const { docs: loaded } = useIngestion();
  const docs = loaded ?? [];
  const [documentId, setDocumentId] = useState("");
  const [chosen, setChosen] = useState<Record<string, string>>({});
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [size, setSize] = useState(100);
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const [version, setVersion] = useState(0);          // bumped by a detail panel that changed the data

  // Pick a document, and pick another when the chosen one is deleted.
  useEffect(() => {
    if (loaded === null || docs.some(d => d.document_id === documentId)) return;
    const next = docs.find(d => d.run.stage_done) ?? docs[0];
    setDocumentId(next ? next.document_id : "");
    setResult(null);
  }, [loaded, documentId]);

  useEffect(() => {
    if (!documentId) return;
    const params = new URLSearchParams({ offset: String(offset), limit: String(size) });
    for (const [key, value] of Object.entries(chosen)) if (value) params.set(key, value);
    if (query) params.set("q", query);
    let stale = false;
    setLoading(true);
    fetch(`/documents/${documentId}/${path}?${params}`, { cache: "no-store" }).then(readJson)
      .then(r => { if (!stale) { setResult(r); setError(""); } })
      .catch(e => { if (!stale) setError(e.message); })
      .finally(() => { if (!stale) setLoading(false); });
    return () => { stale = true; };
  }, [documentId, path, chosen, query, offset, size, version]);

  const current = docs.find(d => d.document_id === documentId);
  const unfinished = current && current.run.status !== "complete";
  const reset = () => { setOffset(0); setOpen(null); };

  return (
    <>
      <h1>{title}</h1>
      <div className="toolbar">
        <select value={documentId} aria-label="Document"
                onChange={e => { setDocumentId(e.target.value); setChosen({}); setResult(null); reset(); }}>
          {docs.length === 0 && <option value="">No documents</option>}
          {docs.map(d => <option key={d.document_id} value={d.document_id}>{d.title}</option>)}
        </select>
        {loaded === null && <Spinner label="Loading documents" />}
        {filters.map(f => {
          const counts = result?.facets[f.facet] ?? {};
          return (
            <select key={f.param} value={chosen[f.param] ?? ""} aria-label={f.label}
                    onChange={e => { setChosen({ ...chosen, [f.param]: e.target.value }); reset(); }}>
              <option value="">{`All ${f.label.toLowerCase()}`}</option>
              {Object.entries(counts).map(([name, n]) => (
                <option key={name} value={name}>{`${f.names?.[name] ?? humanize(name)} (${n})`}</option>
              ))}
            </select>
          );
        })}
        <form onSubmit={e => { e.preventDefault(); setQuery(search.trim()); reset(); }}>
          <input type="search" placeholder={searchLabel} value={search} onChange={e => setSearch(e.target.value)} />
          <button>Search</button>
        </form>
      </div>
      {unfinished && (
        <p className="muted">This document is still being ingested ({current.run.status}). Results appear as the stages finish.</p>
      )}
      {error && <p className="error">{error}</p>}
      {!result && loading && <div className="center"><Spinner label="Loading" /></div>}
      {result && (
        <>
          {loading && <p><Spinner label="Updating" /></p>}
          <div className={`tablewrap ${loading ? "busy" : ""}`}>
            <table>
              <thead><tr>{columns.map(c => <th key={c.header}>{c.header}</th>)}</tr></thead>
              <tbody>
                {result.items.map(item => {
                  const key = rowKey(item);
                  return (
                    <Fragment key={key}>
                      <tr className={detail ? "clickable" : ""} onClick={detail ? () => setOpen(open === key ? null : key) : undefined}>
                        {columns.map(c => <td key={c.header} className={c.className}>{c.cell(item)}</td>)}
                      </tr>
                      {detail && open === key && (
                        <tr className="detail"><td colSpan={columns.length}>{detail(item, documentId, () => setVersion(v => v + 1))}</td></tr>
                      )}
                    </Fragment>
                  );
                })}
                {result.items.length === 0 && <tr><td colSpan={columns.length} className="muted">Nothing found.</td></tr>}
              </tbody>
            </table>
          </div>
          <Pager total={result.total} offset={offset} size={size}
                 onOffset={o => { setOffset(o); setOpen(null); window.scrollTo({ top: 0 }); }}
                 onSize={n => { setSize(n); reset(); }} />
        </>
      )}
    </>
  );
}
