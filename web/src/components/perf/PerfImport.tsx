"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { TerminalHint } from "@/components/RunButton";

/** Upload a CSV export (Meta Ads Manager, TikTok Ads Manager, YouTube Studio or generic) and import it: the same as
 *  `perf import <profile> <file> --source …` (api/perf-import). Read-only sites show the command only. */
export default function PerfImport({ name, local }: { name: string; local: boolean }) {
  const router = useRouter();
  const [source, setSource] = useState("meta");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [out, setOut] = useState<{ ok: boolean; output: string } | null>(null);

  async function upload() {
    if (!file) return;
    setBusy(true); setOut(null);
    const f = new FormData();
    f.append("profile", name); f.append("source", source); f.append("file", file);
    const r = await fetch("/api/perf-import", { method: "POST", body: f }).then((x) => x.json()).catch(() => ({ ok: false, output: "request failed" }));
    setOut(r); setBusy(false);
    if (r.ok) router.refresh();
  }

  return (
    <div className="space-y-2">
      {local && (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <select value={source} onChange={(e) => setSource(e.target.value)} className="rounded-lg border border-line bg-panel-2 px-2 py-1 text-text">
            <option value="meta">Meta Ads Manager</option>
            <option value="tiktok">TikTok Ads Manager</option>
            <option value="youtube">YouTube Studio</option>
            <option value="generic">Generic</option>
          </select>
          <input type="file" accept=".csv,text/csv" onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            className="text-xs text-muted file:mr-2 file:rounded-lg file:border file:border-line file:bg-panel-2 file:px-2 file:py-1 file:text-text" />
          <button onClick={upload} disabled={!file || busy}
            className="rounded-lg border border-accent/50 px-2.5 py-1 text-xs text-accent hover:bg-accent/10 disabled:opacity-50">
            {busy ? "Importing…" : "▶ Import CSV"}
          </button>
        </div>
      )}
      {out && <pre className={`max-h-48 overflow-auto whitespace-pre-wrap rounded-lg bg-panel-2 p-2 text-[11px] ${out.ok ? "text-text" : "text-mega"}`}>{out.output || (out.ok ? "Imported." : "Failed.")}</pre>}
      <TerminalHint prefix={local ? "or in a terminal" : "on your PC (this site is read-only)"}
        command={`python -m viral_scout perf import ${name} export.csv --source ${source}`} />
    </div>
  );
}
