"use client";
import { useState } from "react";
import { useIngestion } from "@/components/IngestionProvider";
import Spinner from "@/components/Spinner";
import { Doc } from "@/lib/api";

const STATUS: Record<string, [string, string]> = {
  complete: ["Complete", "status-ok"], failed: ["Failed", "status-bad"],
  running: ["Running", "status-busy"], registered: ["Waiting", "status-busy"],
};

function Row({ doc, confirming, deleting, onAsk, onCancel, onDelete }: {
  doc: Doc; confirming: boolean; deleting: boolean; onAsk: () => void; onCancel: () => void; onDelete: () => void;
}) {
  const [label, tone] = STATUS[doc.run.status] ?? [doc.run.status, ""];
  const running = doc.run.status === "running";
  return (
    <tr>
      <td>
        <div className="name">{doc.title}</div>
        {doc.file_name !== doc.title && <div className="sub">{doc.file_name}</div>}
      </td>
      <td>{doc.edition}</td>
      <td>{new Date(doc.created_at).toLocaleString()}</td>
      <td>{doc.pages.toLocaleString()}</td>
      <td>{doc.nodes.toLocaleString()}</td>
      <td className={tone}>{label}</td>
      <td className="actions">
        {confirming ? (
          <div className="confirm">
            <span>Delete the file and its {doc.nodes.toLocaleString()} nodes? This cannot be undone.</span>
            <button className="quiet" disabled={deleting} onClick={onCancel}>Cancel</button>
            <button className="danger" disabled={deleting} onClick={onDelete}>
              {deleting ? <Spinner label="Deleting" /> : "Delete"}
            </button>
          </div>
        ) : (
          <button className="danger" disabled={running} onClick={onAsk}
                  title={running ? "Wait until the ingestion has finished or failed" : "Delete this file and all its nodes"}>
            Delete
          </button>
        )}
      </td>
    </tr>
  );
}

export default function Files() {
  const { docs, listError, deleting, remove } = useIngestion();
  const [confirming, setConfirming] = useState<string | null>(null);
  const [message, setMessage] = useState<{ text: string; error: boolean } | null>(null);

  async function destroy(id: string) {
    setMessage(await remove(id));
    setConfirming(null);
  }

  return (
    <>
      <h1>Files</h1>
      {message && <p className={`message ${message.error ? "error" : ""}`} aria-live="polite">{message.text}</p>}
      {listError && <p className="error">{listError}</p>}
      {docs === null && !listError && <div className="center"><Spinner label="Loading files" /></div>}
      {docs?.length === 0 && <p className="muted">No files yet. Upload a PDF on Home.</p>}
      {docs && docs.length > 0 && (
        <div className="tablewrap files">
          <table>
            <thead><tr><th>File</th><th>Edition</th><th>Uploaded</th><th>Pages</th><th>Nodes</th><th>Status</th><th /></tr></thead>
            <tbody>
              {docs.map(d => (
                <Row key={d.document_id} doc={d} confirming={confirming === d.document_id} deleting={deleting === d.document_id}
                     onAsk={() => { setMessage(null); setConfirming(d.document_id); }}
                     onCancel={() => setConfirming(null)} onDelete={() => destroy(d.document_id)} />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
