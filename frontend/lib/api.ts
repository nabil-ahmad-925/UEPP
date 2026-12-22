// [id, name, what the stage is doing]
export const STAGES: [string, string, string][] = [
  ["1", "Register", "Saving the file"],
  ["2", "Segment", "Reading the PDF and splitting it into nodes"],
  ["3a", "Concepts", "Finding the terms and concepts"],
  ["3b", "Tag", "Tagging each node with its concepts"],
  ["3c", "Review queue", "Building the review queue"],
  ["4", "Pairs", "Finding passages that may be related"],
  ["5", "Relationships", "Checking how the passages relate"],
  ["6", "Finalize", "Checking the search indexes"],
];

export function duration(from: string, to: number): string {
  const seconds = Math.max(0, Math.floor((to - new Date(from).getTime()) / 1000));
  const h = Math.floor(seconds / 3600), m = Math.floor(seconds % 3600 / 60), s = seconds % 60;
  return h ? `${h}h ${m}m` : m ? `${m}m ${s}s` : `${s}s`;
}

export type Run = {
  run_id: string; document_id: string; status: string; stage_done: string | null;
  failed_stage: string | null; error: string | null; gaps: Record<string, number>; updated_at: string;
};
export type Doc = {
  document_id: string; title: string; file_name: string; edition: string; pages: number; nodes: number;
  created_at: string; run: Run;
};
export type NodeItem = {
  node_id: string; ordinal: number; kind: string; pdf_page: number; page_end: number | null; printed_page: string | null;
  section_number: string | null; role: string | null; analysis_level: string; clean_text: string;
  table_json: TableJson | null;
};
/** A whole table saved as one node: its header, rows and footnotes. */
export type TableJson = {
  label: string | null; caption: string | null; pages: number[]; columns: number; header: string[];
  rows: { cells: string[]; start: number; end: number; page: number }[];
  footnotes: { mark: string; text: string; start: number; end: number; page: number; rows: number[] }[];
};
export type NodePage = { total: number; offset: number; limit: number; nodes: NodeItem[] };

export async function readJson(res: Response) {
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.error?.message || `Request failed (${res.status})`);
  return body;
}

export const isActive = (run: Run) => run.status === "registered" || run.status === "running";
