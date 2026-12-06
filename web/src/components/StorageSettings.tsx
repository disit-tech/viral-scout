"use client";

import { useEffect, useState } from "react";

type Status = {
  stats_dir: string; backup_dir: string; backup_turso: boolean; backup_after_run: boolean; keep: number;
  last_pull_stats?: string; last_backup?: string; stats_dir_resolved: string; telemetry_db: boolean; backup_db: boolean;
  local: { data: string; sqlite: number; json: number };
  profiles: { profile: string; reports: string; swipe: string; db: string }[];
  message?: string; error?: string;
};

const field = "w-full rounded-md border border-line bg-ink px-2 py-1 text-sm";
const btn = "rounded-md border border-line bg-panel-2 px-3 py-1 text-sm hover:bg-panel disabled:opacity-50";
const when = (iso?: string) => (iso ? new Date(iso).toLocaleString() : "never");

export default function StorageSettings() {
  const [s, setS] = useState<Status | null>(null);
  const [draft, setDraft] = useState({ stats_dir: "", backup_dir: "", keep: "10" });
  const [busy, setBusy] = useState<string | null>(null);
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);

  function take(j: Status) {
    setS(j);
    setDraft({ stats_dir: j.stats_dir, backup_dir: j.backup_dir, keep: String(j.keep) });
  }
  useEffect(() => {
    fetch("/api/storage").then((r) => r.json()).then((j) => (j.error ? setNote({ ok: false, text: j.error }) : take(j)))
      .catch(() => setNote({ ok: false, text: "Could not read the storage settings" }));
  }, []);

  async function post(body: object, label: string) {
    setBusy(label);
    setNote(null);
    const j = await fetch("/api/storage", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body) }).then((r) => r.json()).catch(() => ({ error: "Request failed" }));
    if (j.error) setNote({ ok: false, text: j.error });
    else { take(j); if (j.message) setNote({ ok: true, text: j.message }); }
    setBusy(null);
  }
  const set = (f: string, value: string | boolean) => post({ action: "set", field: f, value }, f);

  if (!s) return (
    <section id="storage"><h2 className="text-xl font-semibold">Storage</h2>
      <p className={`mt-3 text-sm ${note ? "text-mega" : "text-muted"}`}>{note?.text ?? "Loading…"}</p></section>
  );

  return (
    <section id="storage">
      <h2 className="text-xl font-semibold">Storage</h2>
      <p className="mt-1 text-sm text-muted">
        Everything is stored on this PC first: Markdown in the Obsidian vault is what Claude reads, and the SQLite history in
        <code className="mx-1 text-text">data/</code> powers the growth numbers. Cloud databases are backups.{" "}
        <a href="/docs/storage" className="text-accent hover:underline">How it works</a>
      </p>
      {note && <p className={`mt-3 text-sm ${note.ok ? "text-above" : "text-mega"}`}>{note.text}</p>}

      <div className="mt-4 space-y-6">
        <div className="rounded-xl border border-line bg-panel p-4">
          <h3 className="font-medium">Business data</h3>
          <p className="mt-1 text-sm text-muted">
            {s.local.sqlite} SQLite files and {s.local.json} JSON files in <code className="text-text">{s.local.data}</code>.
            Reports, ideas and the swipe file are Markdown, written to each profile&apos;s folders (set in the profile):
          </p>
          <table className="mt-3 w-full text-left text-xs">
            <thead className="text-muted"><tr><th className="py-1 pr-3 font-normal">Business</th><th className="py-1 pr-3 font-normal">Reports (Markdown)</th><th className="py-1 font-normal">History (SQLite)</th></tr></thead>
            <tbody>{s.profiles.map((p) => (
              <tr key={p.profile} className="border-t border-line align-top">
                <td className="py-1 pr-3 text-text">{p.profile}</td>
                <td className="break-all py-1 pr-3"><code>{p.reports}</code></td>
                <td className="break-all py-1"><code>{p.db.split(/[\\/]/).pop()}</code></td>
              </tr>))}</tbody>
          </table>

          <h4 className="mt-5 text-sm font-medium">Backups of data/</h4>
          <div className="mt-2 grid gap-3 text-sm sm:grid-cols-[10rem_1fr]">
            <label className="pt-1 text-muted" htmlFor="backup_dir">Backup folder</label>
            <div className="flex gap-2">
              <input id="backup_dir" className={field} placeholder="e.g. D:\OneDrive\viral-scout-backup (empty = no folder copy)"
                value={draft.backup_dir} onChange={(e) => setDraft({ ...draft, backup_dir: e.target.value })} />
              <button className={btn} disabled={busy !== null || draft.backup_dir === s.backup_dir}
                onClick={() => set("backup_dir", draft.backup_dir)}>Save</button>
            </div>
            <span className="text-muted">Turso backup</span>
            <div>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={s.backup_turso} disabled={busy !== null || (!s.backup_db && !s.backup_turso)}
                  onChange={(e) => set("backup_turso", e.target.checked)} />
                Upload changed files to the Turso DB
              </label>
              {!s.backup_db && <p className="mt-1 text-xs text-muted">
                Set <a href="#key-BACKUP_DB_URL" className="text-accent hover:underline">BACKUP_DB_URL</a> and BACKUP_DB_TOKEN
                in General → Storage first (a Turso DB of its own).</p>}
            </div>
            <label className="pt-1 text-muted" htmlFor="keep">Copies to keep</label>
            <div className="flex gap-2">
              <input id="keep" type="number" min={1} max={1000} className={`${field} w-24`} value={draft.keep}
                onChange={(e) => setDraft({ ...draft, keep: e.target.value })} />
              <button className={btn} disabled={busy !== null || draft.keep === String(s.keep)}
                onClick={() => set("keep", draft.keep)}>Save</button>
            </div>
            <span className="text-muted">Automatic</span>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={s.backup_after_run} disabled={busy !== null}
                onChange={(e) => set("backup_after_run", e.target.checked)} />
              Back up after every scout run
            </label>
          </div>
          <div className="mt-3 flex items-center gap-3 text-sm">
            <button className={btn} disabled={busy !== null || (!s.backup_dir && !s.backup_turso)}
              onClick={() => post({ action: "backup" }, "backup")}>{busy === "backup" ? "Backing up…" : "Back up now"}</button>
            <span className="text-xs text-muted">Last backup: {when(s.last_backup)}. Restore: <code>python -m viral_scout storage restore &lt;file&gt;</code></span>
          </div>
        </div>

        <div className="rounded-xl border border-line bg-panel p-4">
          <h3 className="font-medium">Usage stats from users (maintainers)</h3>
          <p className="mt-1 text-sm text-muted">
            The telemetry server keeps them in Turso. Pulling copies them into Markdown (summary, events per month, shared
            profiles, shared code changes) so Claude and Obsidian can read them.
          </p>
          <div className="mt-3 grid gap-3 text-sm sm:grid-cols-[10rem_1fr]">
            <label className="pt-1 text-muted" htmlFor="stats_dir">Markdown folder</label>
            <div>
              <div className="flex gap-2">
                <input id="stats_dir" className={field} placeholder={s.stats_dir_resolved}
                  value={draft.stats_dir} onChange={(e) => setDraft({ ...draft, stats_dir: e.target.value })} />
                <button className={btn} disabled={busy !== null || draft.stats_dir === s.stats_dir}
                  onClick={() => set("stats_dir", draft.stats_dir)}>Save</button>
              </div>
              <p className="mt-1 text-xs text-muted">Writes to <code className="text-text">{s.stats_dir_resolved}</code>{!s.stats_dir && " (default)"}</p>
            </div>
          </div>
          <div className="mt-3 flex items-center gap-3 text-sm">
            <button className={btn} disabled={busy !== null || !s.telemetry_db}
              onClick={() => post({ action: "pull-stats" }, "pull")}>{busy === "pull" ? "Pulling…" : "Pull now"}</button>
            <span className="text-xs text-muted">
              {s.telemetry_db ? `Last pull: ${when(s.last_pull_stats)}` : <>Set <a href="#key-TELEMETRY_DB_URL" className="text-accent hover:underline">TELEMETRY_DB_URL</a> and its token first.</>}
            </span>
          </div>
        </div>
      </div>
    </section>
  );
}
