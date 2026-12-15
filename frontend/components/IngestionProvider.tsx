"use client";
import { createContext, ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";
import { Doc, isActive, readJson } from "@/lib/api";

type Upload = { name: string; percent: number } | null;
type Notice = { text: string; error: boolean } | null;

type Ingestion = {
  docs: Doc[] | null;
  listError: string;
  upload: Upload;
  resuming: string | null;
  deleting: string | null;
  notice: Notice;
  startUpload: (file: File) => void;
  resume: (documentId: string) => Promise<void>;
  remove: (documentId: string) => Promise<{ text: string; error: boolean }>;
};

const Context = createContext<Ingestion | null>(null);

export function useIngestion(): Ingestion {
  const value = useContext(Context);
  if (!value) throw new Error("useIngestion needs IngestionProvider");
  return value;
}

/** Lives in the layout, so an upload and the status polling carry on while the user visits other tabs. */
export default function IngestionProvider({ children }: { children: ReactNode }) {
  const [docs, setDocs] = useState<Doc[] | null>(null);
  const [listError, setListError] = useState("");
  const [upload, setUpload] = useState<Upload>(null);
  const [notice, setNotice] = useState<Notice>(null);
  const [resuming, setResuming] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const uploading = useRef(false);

  const load = useCallback(async () => {
    try {
      setDocs(await readJson(await fetch("/documents", { cache: "no-store" })));
      setListError("");
    } catch (e) {
      setListError(`Could not read the status: ${(e as Error).message}`);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  // The server keeps ingesting by itself. While a run is active, look again every 2 seconds.
  const watching = (docs?.some(d => isActive(d.run)) ?? false) || listError !== "";
  useEffect(() => {
    if (!watching) return;
    const timer = setInterval(load, 2000);
    return () => clearInterval(timer);
  }, [watching, load]);

  const startUpload = useCallback((file: File) => {
    if (uploading.current) return;
    uploading.current = true;
    const data = new FormData();
    data.append("file", file);
    data.append("title", file.name.slice(0, 300));
    setNotice(null);
    setUpload({ name: file.name, percent: 0 });

    // XMLHttpRequest reports upload progress; fetch does not.
    const req = new XMLHttpRequest();
    req.open("POST", "/documents");
    req.setRequestHeader("X-UEPP-Client", "1");
    req.upload.onprogress = e => {
      if (e.lengthComputable) setUpload({ name: file.name, percent: Math.round(e.loaded / e.total * 100) });
    };
    const done = (text: string, error: boolean) => {
      uploading.current = false;
      setUpload(null);
      setNotice({ text, error });
      load();
    };
    req.onerror = () => done("Upload failed: the server is not reachable.", true);
    req.onload = () => {
      let body: any = {};
      try { body = JSON.parse(req.responseText); } catch {}
      if (req.status >= 300) return done(body.error?.message || `Upload failed (${req.status})`, true);
      done(body.duplicate ? "This file was uploaded before. Its run is shown below."
        : "Uploaded. Ingestion continues on the server, so you can use the other tabs.", false);
    };
    req.send(data);
  }, [load]);

  const resume = useCallback(async (documentId: string) => {
    setResuming(documentId);
    try {
      await readJson(await fetch(`/documents/${documentId}/ingest`, { method: "POST", headers: { "X-UEPP-Client": "1" } }));
      setNotice({ text: "Resuming…", error: false });
    } catch (e) {
      setNotice({ text: (e as Error).message, error: true });
    }
    await load();
    setResuming(null);
  }, [load]);

  /** Deletes a file with all its nodes. Resolves to the message to show, so a page can keep it to itself. */
  const remove = useCallback(async (documentId: string) => {
    setDeleting(documentId);
    try {
      const body = await readJson(await fetch(`/documents/${documentId}`, { method: "DELETE", headers: { "X-UEPP-Client": "1" } }));
      await load();
      const warnings: string[] = body.warnings ?? [];
      const nodes = (body.deleted?.source_nodes ?? 0).toLocaleString();
      return { text: `Deleted “${body.title}” and its ${nodes} nodes.${warnings.length ? " " + warnings.join(". ") + "." : ""}`, error: warnings.length > 0 };
    } catch (e) {
      return { text: (e as Error).message, error: true };
    } finally {
      setDeleting(null);
    }
  }, [load]);

  return <Context.Provider value={{ docs, listError, upload, resuming, deleting, notice, startUpload, resume, remove }}>{children}</Context.Provider>;
}
