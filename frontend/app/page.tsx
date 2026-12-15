"use client";
import { FormEvent, useEffect, useRef, useState } from "react";
import { useIngestion } from "@/components/IngestionProvider";
import Spinner from "@/components/Spinner";
import { Doc, STAGES, duration } from "@/lib/api";

function useNow(active: boolean): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [active]);
  return now;
}

function Card({ doc, onResume, resuming }: { doc: Doc; onResume: (id: string) => void; resuming: boolean }) {
  const { run } = doc;
  const complete = run.status === "complete";
  const failed = run.status === "failed";
  const active = !complete && !failed;
  const now = useNow(active);
  const done = STAGES.findIndex(s => s[0] === run.stage_done);   // last finished stage, -1 if none
  const current = failed ? STAGES.findIndex(s => s[0] === run.failed_stage) : done + 1;
  const percent = complete ? 100 : Math.round((done + 1) / STAGES.length * 100);
  const gapCount = Object.values(run.gaps ?? {}).reduce((n, v) => n + v, 0);

  const headline = complete ? "Ingestion complete"
    : failed ? `Failed at stage ${run.failed_stage}: ${STAGES[current]?.[1] ?? ""}`
    : run.status === "registered" ? "Waiting to start"
    : STAGES[current]?.[2] ?? "Working";
  const elapsed = complete || failed ? duration(doc.created_at, new Date(run.updated_at).getTime())
    : duration(doc.created_at, now);

  return (
    <article className={`card ${complete ? "ok" : failed ? "bad" : "busy"}`}>
      <header>
        <h3>{doc.title}</h3>
        <span className="percent">{percent}%</span>
      </header>
      <progress max={100} value={percent} />
      <p className="headline">{headline}{active && <span className="dots" aria-hidden />}</p>

      <ol className="stepper">
        {STAGES.map(([id, name], i) => {
          const state = complete || i <= done ? "done" : i === current ? (failed ? "failed" : "now") : "";
          return (
            <li key={id} className={state}>
              <span className="dot">{state === "done" ? "✓" : state === "failed" ? "!" : id}</span>
              <span className="label">{name}</span>
            </li>
          );
        })}
      </ol>

      <footer>
        <span>{complete ? "Took" : failed ? "Ran for" : "Running for"} {elapsed}</span>
        <span>Uploaded {new Date(doc.created_at).toLocaleString()}</span>
        {complete && gapCount > 0 && (
          <details>
            <summary>{gapCount} processing gaps</summary>
            <ul>{Object.entries(run.gaps).map(([k, v]) => <li key={k}>{k}: {v}</li>)}</ul>
          </details>
        )}
      </footer>

      {failed && (
        <div className="failure">
          <p className="error">{run.error}</p>
          <button disabled={resuming} onClick={() => onResume(doc.document_id)}>
            {resuming ? <Spinner label="Resuming" /> : "Resume failed run"}
          </button>
        </div>
      )}
    </article>
  );
}

export default function Home() {
  const { docs, listError, upload, resuming, notice, startUpload, resume } = useIngestion();
  const [file, setFile] = useState<File | null>(null);
  const form = useRef<HTMLFormElement>(null);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!file) return;
    startUpload(file);
    form.current?.reset();
    setFile(null);
  }

  return (
    <>
      <h1>Home</h1>
      <section className="panel">
        <h2>Upload a document</h2>
        <form ref={form} onSubmit={submit}>
          <label htmlFor="file">PDF file</label>
          <input id="file" type="file" accept="application/pdf,.pdf" required
                 onChange={e => setFile(e.target.files?.[0] ?? null)} />
          <button disabled={!!upload || !file}>{upload ? <Spinner label="Uploading" /> : "Upload and ingest"}</button>
        </form>
        {upload && (
          <div className="uploading">
            <span>Uploading {upload.name}: {upload.percent}%</span>
            <progress max={100} value={upload.percent} />
          </div>
        )}
        {notice && <p className={`message ${notice.error ? "error" : ""}`} aria-live="polite">{notice.text}</p>}
      </section>

      <h2>Ingestion status</h2>
      {listError && <p className="error">{listError}</p>}
      {docs === null && !listError && <div className="center"><Spinner label="Loading documents" /></div>}
      {docs?.length === 0 && <p className="muted">No documents yet. Upload a PDF above.</p>}
      {docs?.map(d => <Card key={d.document_id} doc={d} onResume={resume} resuming={resuming === d.document_id} />)}
    </>
  );
}
