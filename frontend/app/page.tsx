"use client";
import { FormEvent, useEffect, useRef, useState } from "react";

const STAGES: [string, string][] = [["1", "Register"], ["2", "Segment"], ["3a", "Concepts"], ["3b", "Tag"],
  ["3c", "Review queue"], ["4", "Pairs"], ["5", "Relationships"], ["6", "Finalize"]];

type Run = { stage_done: string | null; status: string; failed_stage?: string; error?: string; gaps?: Record<string, number> };

async function readJson(res: Response) {
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.error?.message || `Request failed (${res.status})`);
  return body;
}

export default function Page() {
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [busy, setBusy] = useState(false);
  const [canRetry, setCanRetry] = useState(false);
  const [shown, setShown] = useState(false);
  const [run, setRun] = useState<Run>({ stage_done: null, status: "registered" });
  const [message, setMessage] = useState({ text: "", error: false });
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const runId = useRef<string | null>(null);
  const documentId = useRef<string | null>(null);

  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);

  const say = (text: string, error = false) => setMessage({ text, error });
  const finish = (failed: boolean) => { setBusy(false); setCanRetry(failed); };

  async function poll(id: string) {
    if (id !== runId.current) return;
    try {
      const r: Run = await readJson(await fetch(`/runs/${id}`, { cache: "no-store" }));
      if (id !== runId.current) return;
      setRun(r);
      if (r.status === "complete") {
        const gaps = Object.entries(r.gaps ?? {}).map(([k, v]) => `${k}: ${v}`).join("\n");
        say("Ingestion complete." + (gaps ? "\nProcessing gaps:\n" + gaps : ""));
        return finish(false);
      }
      if (r.status === "failed") {
        say(`Failed at stage ${r.failed_stage}.\n${r.error || ""}`, true);
        return finish(true);
      }
      say(r.status === "registered" ? "Waiting to start…" : "Ingesting…");
    } catch (e) {
      say(`Could not read the status: ${(e as Error).message}. Trying again…`, true);
    }
    timer.current = setTimeout(() => poll(id), 1500);
  }

  function follow(id: string) {
    if (timer.current) clearTimeout(timer.current);
    runId.current = id;
    poll(id);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!file) return;
    if (timer.current) clearTimeout(timer.current);
    runId.current = null;
    const data = new FormData();
    data.append("file", file);
    data.append("title", title.trim() || file.name.slice(0, 300));
    setBusy(true); setCanRetry(false); setShown(true);
    setRun({ stage_done: null, status: "registered" });

    // XMLHttpRequest reports upload progress; fetch does not.
    const req = new XMLHttpRequest();
    req.open("POST", "/documents");
    req.setRequestHeader("X-UEPP-Client", "1");
    req.upload.onprogress = e => { if (e.lengthComputable) say(`Uploading file: ${Math.round(e.loaded / e.total * 100)}%`); };
    req.onerror = () => { say("Upload failed: the server is not reachable.", true); finish(false); };
    req.onload = () => {
      let body: any = {};
      try { body = JSON.parse(req.responseText); } catch {}
      if (req.status >= 300) { say(body.error?.message || `Upload failed (${req.status})`, true); return finish(false); }
      documentId.current = body.document_id;
      if (body.duplicate) say("This file was uploaded before. Showing its run.");
      follow(body.run_id);
    };
    req.send(data);
  }

  async function retry() {
    setCanRetry(false); setBusy(true);
    try {
      const body = await readJson(await fetch(`/documents/${documentId.current}/ingest`,
        { method: "POST", headers: { "X-UEPP-Client": "1" } }));
      runId.current = body.run_id;
      say("Resuming…");
      timer.current = setTimeout(() => poll(body.run_id), 1500);
    } catch (e) {
      say((e as Error).message, true);
      finish(true);
    }
  }

  const done = STAGES.findIndex(s => s[0] === run.stage_done);
  const percent = Math.round((done + 1) / STAGES.length * 100);

  return (
    <>
      <h1>Upload a document</h1>
      <form onSubmit={submit}>
        <label htmlFor="file">PDF file</label>
        <input id="file" type="file" accept="application/pdf,.pdf" required
               onChange={e => setFile(e.target.files?.[0] ?? null)} />
        <label htmlFor="title">Title (optional)</label>
        <input id="title" type="text" maxLength={300} value={title} onChange={e => setTitle(e.target.value)} />
        <button disabled={busy}>Upload and ingest</button>
        {canRetry && <button type="button" onClick={retry}>Resume failed run</button>}
      </form>
      {shown && (
        <section id="status">
          <div className="percent">{percent}%</div>
          <progress max={100} value={percent} />
          <p className={`message ${message.error ? "error" : ""}`} aria-live="polite">{message.text}</p>
          <ul>
            {STAGES.map(([id, name], i) => {
              let cls = "", mark = "○";
              if (i <= done) { cls = "done"; mark = "✓"; }
              else if (run.status === "failed" && id === run.failed_stage) { cls = "failed"; mark = "✗"; }
              else if (run.status !== "failed" && i === done + 1) { cls = "now"; mark = "▶"; }
              return <li key={id} className={cls}>{`${mark}  Stage ${id}: ${name}`}</li>;
            })}
          </ul>
        </section>
      )}
    </>
  );
}
