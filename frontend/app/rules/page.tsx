"use client";
import { useEffect, useState } from "react";
import Browser from "@/components/Browser";
import Spinner from "@/components/Spinner";
import { readJson } from "@/lib/api";

const NAMES = { unresolved: "Needs a decision", reviewed: "Decided by a reviewer", not_a_rule: "Not a rule" };
const WHY = {
  no_rule: "Key word, no formatting, no rule for it",
  formatted_no_row: "Formatted, no matching table row",
  formatting_mismatch: "Formatting and wording disagree",
  conflicting: "Conflicting rules",
};
const NOT_A_RULE = "not_a_rule";
const label = (c: string) => (c === NOT_A_RULE ? "Not a rule" : c);

function Class({ c }: { c: any }) {
  if (c.decision) return <span className="tag decided">{label(c.decision)}</span>;
  if (c.requirement_class) return <span className={`tag ${c.requirement_class.toLowerCase()}`}>{c.requirement_class}</span>;
  if ((c.unresolved_reason ?? "").toLowerCase().startsWith("not a rule")) return <span className="tag plain">Not a rule</span>;
  return <span className="tag unresolved">Unresolved</span>;
}

const classCache: Record<string, string[]> = {};

/** What a reviewer sees when a row is opened: why the pipeline could not decide, and a way to decide. */
function Decide({ c, documentId, reload }: { c: any; documentId: string; reload: () => void }) {
  const [classes, setClasses] = useState<string[] | null>(classCache[documentId] ?? null);
  const [choice, setChoice] = useState(c.decision ?? "");
  const [note, setNote] = useState(c.note ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const url = `/documents/${documentId}/clauses/${c.clause_id}/decision`;
  const headers = { "X-UEPP-Client": "1", "Content-Type": "application/json" };

  useEffect(() => {
    if (classes) return;
    fetch(`/documents/${documentId}/clause-classes`, { cache: "no-store" }).then(readJson)
      .then(r => { classCache[documentId] = r.classes; setClasses(r.classes); })
      .catch(e => setError(e.message));
  }, [documentId, classes]);

  async function send(init: RequestInit) {
    setBusy(true); setError("");
    try { await readJson(await fetch(url, { ...init, headers })); reload(); }
    catch (e: any) { setError(e.message); }
    finally { setBusy(false); }
  }

  const path = (c.section_path ?? []).map((h: any) => [h.number, h.title].filter(Boolean).join(" ")).join(" › ");
  const open = c.class_status === "UNRESOLVED";
  return (
    <div className="decide">
      <dl className="facts">
        <dt>Why it is open</dt><dd>{c.unresolved_reason ?? "—"}</dd>
        {path && <><dt>Where</dt><dd>{path}</dd></>}
        {c.matched_subject && <><dt>Closest table row</dt><dd>{c.matched_subject}</dd></>}
      </dl>
      {!open && <p className="muted">The pipeline classified this clause ({c.class_basis?.replace(/_/g, " ") ?? "rule"}). Only open clauses can be decided.</p>}
      {open && (
        <>
          <div className="choices" role="radiogroup" aria-label="Class">
            {(classes ?? []).map(k => (
              <button key={k} type="button" className={choice === k ? "" : "quiet"} onClick={() => setChoice(k)}>{label(k)}</button>
            ))}
            {!classes && !error && <Spinner label="Loading classes" />}
          </div>
          <textarea rows={2} maxLength={1000} placeholder="Why (optional)" value={note} onChange={e => setNote(e.target.value)} />
          <div className="actions">
            <button disabled={!choice || busy} onClick={() => send({ method: "PUT", body: JSON.stringify({ decision: choice, note }) })}>
              {c.decision ? "Update decision" : "Save decision"}
            </button>
            {c.decision && <button className="quiet" disabled={busy} onClick={() => send({ method: "DELETE" })}>Undo decision</button>}
            {c.decision && <span className="sub">Decided by {c.reviewer}</span>}
          </div>
        </>
      )}
      {error && <p className="error">{error}</p>}
    </div>
  );
}

export default function Rules() {
  return (
    <Browser
      title="Rules" path="clauses" searchLabel="Search the clause text"
      rowKey={c => c.clause_id}
      filters={[
        { param: "view", label: "Classes", facet: "view", names: NAMES },
        { param: "why", label: "Reasons", facet: "why", names: WHY },
      ]}
      detail={(c, documentId, reload) => <Decide c={c} documentId={documentId} reload={reload} />}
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
