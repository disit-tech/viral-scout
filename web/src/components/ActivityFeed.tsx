"use client";

import { useEffect, useRef, useState } from "react";
import { stamp } from "@/lib/format";
import MachinePanel, { type Machine } from "@/components/MachinePanel";

type PlanStep = { source: string; steps: number; what: string };
type Progress = {
  step: string | null; sources: string[]; queries_done: number; found: number; errors: number;
  total_steps?: number; plan?: PlanStep[];
};
type Job = {
  id: string; profile: string; kind: string; pid: number; started: string; finished?: string;
  status: "running" | "done" | "failed" | "stopped"; error?: string | null; cmd: string; log: string;
  elapsed_s: number; quiet_s: number | null; log_lines: string[]; log_bytes: number; progress: Progress;
};
type ApifyRun = { actor: string; status: string; started: string; seconds: number; usd: number; id: string };
type Apify = {
  configured: boolean; error?: string; used_usd?: number; limit_usd?: number; cycle_end?: string; running?: number;
  window_usd?: number; window_hours?: number; runs?: ApifyRun[]; cap_per_run?: string;
};
type MetaUse = { calls_pct: number; cpu_pct: number; time_pct: number; regain_min: number };
type MetaAccount = {
  account: string; name?: string; profiles: string[]; tier?: string; error?: string;
  ads_management?: MetaUse; ads_insights?: MetaUse; insights_throttle?: { app_pct: number; account_pct: number };
};
type Meta = { configured: boolean; error?: string; checked?: string; every_s?: number; accounts?: MetaAccount[]; dashboard_url?: string };
type Data = { ok: boolean; now: string; jobs: Job[]; apify?: Apify; meta?: Meta; machine?: Machine; output?: string };

const KIND: Record<string, string> = { ads: "Ads scout", run: "Scouting run", perf: "Own performance" };
const SOURCE: Record<string, string> = {
  apify_meta: "Facebook / Instagram", apify_google: "Google", apify_tiktok_top: "TikTok Top Ads", apify_linkedin: "LinkedIn",
  meta_api: "Meta API (EU)", tiktok_api: "TikTok API (EEA)",
};

function dur(s: number) {
  if (s < 60) return `${s} s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m} min ${s % 60} s`;
  return `${Math.floor(m / 60)} h ${m % 60} min`;
}
const usd = (n?: number) => (n == null ? "–" : `$${n.toFixed(2)}`);

type QuickJob = { id: string; profile: string; kind: string; status: string; elapsed_s: number };
type Quick = { jobs: QuickJob[]; renders?: number };

export default function ActivityFeed() {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [updated, setUpdated] = useState<Date | null>(null);
  const [quick, setQuick] = useState<Quick | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let stop = false;
    // The full read asks Apify and Meta and lists this PC's processes: it can take a while on a cold start.
    // The jobs-only read is local files only, so the skeleton can show what's running in the meantime.
    fetch("/api/activity?jobs=1").then((x) => x.json()).then((r) => !stop && r?.ok && setQuick(r)).catch(() => {});
    async function poll() {
      const r: Data | null = await fetch("/api/activity").then((x) => x.json()).catch(() => null);
      if (stop) return;
      if (r?.ok) { setData(r); setError(null); setUpdated(new Date()); }
      else setError(r?.output?.trim() || "The dashboard server did not answer (is `npm run dev` still running?)");
    }
    poll();
    const t = setInterval(() => document.visibilityState === "visible" && poll(), 3000);
    return () => { stop = true; clearInterval(t); };
  }, [attempt]);

  if (!data) return <LoadingActivity error={error} quick={quick} retry={() => { setError(null); setAttempt((n) => n + 1); }} key={attempt} />;
  const running = data.jobs.filter((j) => j.status === "running");
  const recent = data.jobs.filter((j) => j.status !== "running");

  return (
    <div className="mt-5 space-y-5">
      {error && <p className="text-xs text-mega">{error}</p>}

      <MachinePanel m={data.machine} updated={updated} />
      <ApifyPanel a={data.apify} updated={updated} />
      <MetaPanel m={data.meta} />

      <section>
        <h2 className="mb-2 flex flex-wrap items-center gap-2 font-semibold">Running now {running.length > 0 && <span className="text-muted">({running.length})</span>}<Live updated={updated} every="3 s" /></h2>
        {running.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-line p-6 text-sm text-muted">
            Nothing is running. Scheduled runs are weekly (Monday) and currently paused, and paid runs only start from the
            CLI or the scheduled task. A run started any other way shows up here within seconds.
          </div>
        ) : (
          <div className="space-y-4">{running.map((j) => <JobCard key={j.id} j={j} open />)}</div>
        )}
      </section>

      {recent.length > 0 && (
        <section>
          <h2 className="mb-2 font-semibold">Recent runs</h2>
          <div className="space-y-2">{recent.map((j) => <JobCard key={j.id} j={j} />)}</div>
        </section>
      )}
    </div>
  );
}

/** Before the first full read: the page's own layout, each section saying what it waits on, a seconds counter,
 *  and the running jobs from the fast jobs-only read. On failure: the error, a hint and a retry. */
function LoadingActivity({ error, quick, retry }: { error: string | null; quick: Quick | null; retry: () => void }) {
  const [secs, setSecs] = useState(0);
  useEffect(() => {
    const t = setInterval(() => setSecs((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, []);
  const running = quick?.jobs.filter((j) => j.status === "running") ?? [];
  const recent = quick?.jobs.filter((j) => j.status !== "running").slice(0, 5) ?? [];
  const parts = [
    { title: "This PC", what: "reading the graphics card temperature, heavy processes, film renders and scheduled tasks" },
    { title: "Apify", what: "asking Apify for this cycle's spend and the latest actor runs" },
    { title: "Meta Marketing API limits", what: "checking each ad account's share of Meta's hourly limit" },
  ];

  return (
    <div className="mt-5 space-y-5" aria-busy={!error}>
      {error ? (
        <div className="rounded-2xl border border-mega/40 bg-mega/5 p-4 text-sm">
          <p className="font-semibold text-mega">Could not load activity</p>
          <pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap rounded-lg bg-ink p-2 font-mono text-[12px] text-text">{error}</pre>
          <p className="mt-2 text-xs text-muted">
            The page reads <code className="text-text">python -m viral_scout activity</code>. Run it in a terminal to see the full error.
            The page keeps trying every 3 s.
          </p>
          <button onClick={retry} className="mt-3 rounded-lg border border-line px-3 py-1.5 text-sm hover:bg-panel-2">↻ Try again now</button>
        </div>
      ) : (
        <p className="flex items-center gap-2 text-sm text-muted">
          <span className="h-3 w-3 animate-spin rounded-full border-2 border-line border-t-accent" />
          Loading activity · {secs} s
          {secs >= 10 && <span>· the first read after starting the dashboard is slower (it compiles the page and asks Apify and Meta)</span>}
        </p>
      )}

      {parts.map((p) => (
        <section key={p.title} className="rounded-2xl border border-line bg-panel p-4">
          <h2 className="font-semibold">{p.title}</h2>
          <p className="mt-1 text-xs text-muted">{error ? "not loaded" : `${p.what}…`}</p>
          {!error && <div className="mt-3 h-2.5 animate-pulse rounded-full bg-panel-2" />}
        </section>
      ))}

      <section>
        <h2 className="mb-2 font-semibold">Running now {quick && running.length > 0 && <span className="text-muted">({running.length})</span>}</h2>
        {!quick ? (
          <div className="h-14 animate-pulse rounded-2xl border border-line bg-panel" />
        ) : running.length === 0 && !quick.renders ? (
          <div className="rounded-2xl border border-dashed border-line p-4 text-sm text-muted">Nothing is running.</div>
        ) : (
          <div className="space-y-2">
            {running.map((j) => (
              <div key={j.id} className="flex flex-wrap items-center gap-2 rounded-2xl border border-above/40 bg-panel px-4 py-3">
                <span className="font-semibold">{j.profile}</span>
                <span className="text-sm text-muted">{KIND[j.kind] ?? j.kind}</span>
                <StatusPill s={j.status} />
                <span className="text-xs text-muted">running for {dur(j.elapsed_s)} · log and progress load with the rest</span>
              </div>
            ))}
            {!!quick.renders && <p className="text-sm text-muted">{quick.renders} film render{quick.renders > 1 ? "s" : ""} in progress (details under This PC).</p>}
          </div>
        )}
      </section>

      {recent.length > 0 && (
        <section>
          <h2 className="mb-2 font-semibold">Recent runs</h2>
          <div className="space-y-2">
            {recent.map((j) => (
              <div key={j.id} className="flex flex-wrap items-center gap-2 rounded-2xl border border-line bg-panel px-4 py-2 text-sm">
                <span className="font-semibold">{j.profile}</span>
                <span className="text-muted">{KIND[j.kind] ?? j.kind}</span>
                <StatusPill s={j.status} />
                <span className="text-xs text-muted">took {dur(j.elapsed_s)}</span>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

function StatusPill({ s }: { s: string }) {
  const cls: Record<string, string> = {
    running: "bg-above/15 text-above border-above/40", done: "bg-panel-2 text-text border-line",
    failed: "bg-mega/15 text-mega border-mega/40", stopped: "bg-mega/10 text-mega border-mega/30",
    RUNNING: "bg-above/15 text-above border-above/40", READY: "bg-above/10 text-above border-above/30",
    SUCCEEDED: "bg-panel-2 text-muted border-line", FAILED: "bg-mega/15 text-mega border-mega/40",
    "TIMED-OUT": "bg-mega/15 text-mega border-mega/40", ABORTED: "bg-mega/10 text-mega border-mega/30",
  };
  return <span className={`rounded-full border px-2 py-0.5 text-[11px] ${cls[s] ?? "border-line text-muted"}`}>{s.toLowerCase()}</span>;
}

/** The pulsing "live" dot with when this card last refreshed. */
function Live({ updated, every }: { updated: Date | null; every: string }) {
  return (
    <span className="flex items-center gap-1.5 text-xs font-normal text-muted">
      <span className="relative flex h-2 w-2">
        <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-above opacity-60" />
        <span className="relative inline-flex h-2 w-2 rounded-full bg-above" />
      </span>
      live · every {every}{updated ? ` · ${updated.toLocaleTimeString()}` : ""}
    </span>
  );
}

function ApifyPanel({ a, updated }: { a?: Apify; updated: Date | null }) {
  if (!a) return null;
  if (!a.configured) return <div className="rounded-2xl border border-line bg-panel p-4 text-sm text-muted">Apify: no APIFY_TOKEN, so no paid sources run.</div>;
  if (a.error) return <div className="rounded-2xl border border-line bg-panel p-4 text-sm text-mega">Apify: {a.error}</div>;
  const pct = a.limit_usd ? Math.min(100, ((a.used_usd ?? 0) / a.limit_usd) * 100) : 0;
  const runs = a.runs ?? [];
  return (
    <section className="rounded-2xl border border-line bg-panel p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="flex flex-wrap items-center gap-2 font-semibold">Apify <Live updated={updated} every="3–8 s" /></h2>
        <span className="text-xs text-muted">
          {a.running ? <span className="text-above">{a.running} actor run{a.running > 1 ? "s" : ""} in progress · </span> : null}
          cap per run ${a.cap_per_run} · cycle resets {a.cycle_end}
        </span>
      </div>
      <div className="mt-3 flex items-center gap-3">
        <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-panel-2">
          <div className={`h-full rounded-full ${pct >= 80 ? "bg-mega" : "bg-accent"}`} style={{ width: `${pct}%` }} />
        </div>
        <span className="whitespace-nowrap text-sm"><b>{usd(a.used_usd)}</b> <span className="text-muted">of ${a.limit_usd} this cycle</span></span>
      </div>
      <p className="mt-1 text-xs text-muted">Last {a.window_hours} h: {usd(a.window_usd)} across {runs.length} actor run{runs.length === 1 ? "" : "s"}.</p>
      {runs.length > 0 && (
        <div className="mt-3 max-h-72 overflow-auto rounded-lg border border-line">
          <table className="w-full text-left text-xs">
            <thead className="sticky top-0 bg-panel-2 text-muted">
              <tr><th className="px-2 py-1.5">Started</th><th className="px-2">Actor</th><th className="px-2">Status</th><th className="px-2 text-right">Time</th><th className="px-2 text-right">Cost</th></tr>
            </thead>
            <tbody>
              {runs.map((r) => (
                <tr key={r.id} className={`border-t border-line ${r.status === "RUNNING" ? "bg-above/5" : ""}`}>
                  <td className="px-2 py-1 text-muted">{stamp(r.started)}</td>
                  <td className="px-2"><a href={`https://console.apify.com/actors/runs/${r.id}`} target="_blank" rel="noreferrer" className="hover:underline">{r.actor}</a></td>
                  <td className="px-2"><StatusPill s={r.status} /></td>
                  <td className="px-2 text-right text-muted">{dur(r.seconds)}</td>
                  <td className="px-2 text-right">{r.status === "RUNNING" ? <span className="text-muted">billing…</span> : usd(r.usd)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

const TIER: Record<string, string> = { development_access: "development tier", standard_access: "standard tier" };

function UseBar({ label, pct }: { label: string; pct: number }) {
  const p = Math.min(100, Math.max(0, pct));
  return (
    <div className="flex items-center gap-2 text-xs">
      <span className="w-20 text-muted">{label}</span>
      <div className="h-2 flex-1 overflow-hidden rounded-full bg-panel-2">
        <div className={`h-full rounded-full ${p >= 75 ? "bg-mega" : "bg-accent"}`} style={{ width: `${Math.max(p, p > 0 ? 2 : 0)}%` }} />
      </div>
      <span className="w-24 text-right">{p}% used</span>
    </div>
  );
}

function UseBlock({ title, u }: { title: string; u?: MetaUse }) {
  if (!u) return <div className="text-xs text-muted">{title}: no reading yet</div>;
  return (
    <div className="space-y-1">
      <div className="text-sm">
        {title}
        {u.regain_min > 0 && <span className="ml-2 text-mega">throttled · access back in ~{u.regain_min} min</span>}
      </div>
      <UseBar label="calls" pct={u.calls_pct} />
      <UseBar label="CPU time" pct={u.cpu_pct} />
      <UseBar label="total time" pct={u.time_pct} />
    </div>
  );
}

function MetaPanel({ m }: { m?: Meta }) {
  if (!m) return null;
  if (!m.configured) return <div className="rounded-2xl border border-line bg-panel p-4 text-sm text-muted">Meta Marketing API: no META_ADS_TOKEN, so no limits to show.</div>;
  if (m.error) return <div className="rounded-2xl border border-line bg-panel p-4 text-sm text-mega">Meta Marketing API: {m.error}</div>;
  const accounts = m.accounts ?? [];
  return (
    <section className="rounded-2xl border border-line bg-panel p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="font-semibold">Meta Marketing API limits</h2>
        <span className="text-xs text-muted">
          per ad account, rolling hour · checked {m.checked ? stamp(m.checked) : "–"} · every {Math.round((m.every_s ?? 300) / 60)} min (each check uses 2 calls)
        </span>
      </div>
      {accounts.length === 0 && <p className="mt-2 text-sm text-muted">No profile has paid.accounts.meta set.</p>}
      <div className="mt-3 grid gap-4 md:grid-cols-2">
        {accounts.map((a) => (
          <div key={a.account} className="rounded-xl border border-line p-3">
            <div className="flex flex-wrap items-baseline gap-2">
              <a href={`https://www.facebook.com/adsmanager/manage/campaigns?act=${a.account}`} target="_blank" rel="noreferrer" className="font-medium hover:underline">{a.name ?? a.account}</a>
              <span className="text-xs text-muted">{a.account} · {a.profiles.join(", ")}{a.tier ? ` · ${TIER[a.tier] ?? a.tier}` : ""}</span>
            </div>
            {a.error ? (
              <p className="mt-2 text-xs text-mega">{a.error}</p>
            ) : (
              <div className="mt-2 space-y-3">
                <UseBlock title="Ads management (read + change campaigns)" u={a.ads_management} />
                <UseBlock title="Ads insights (reports)" u={a.ads_insights} />
                {a.insights_throttle && (
                  <p className="text-[11px] text-muted">Insights throttle: app {a.insights_throttle.app_pct}% · this account {a.insights_throttle.account_pct}%</p>
                )}
              </div>
            )}
          </div>
        ))}
      </div>
      <p className="mt-2 text-[11px] text-muted">
        Same numbers as Meta&apos;s app dashboard (
        <a href={m.dashboard_url ?? "https://developers.facebook.com/apps/"} target="_blank" rel="noreferrer" className="text-accent hover:underline">Rate limit details ↗</a>
        ), shown as a share of the limit. At 100% Meta refuses calls until the
        hour rolls over. The development tier has the lowest limits.
      </p>
    </section>
  );
}

function JobCard({ j, open = false }: { j: Job; open?: boolean }) {
  const [expanded, setExpanded] = useState(open);
  const [follow, setFollow] = useState(true);
  const box = useRef<HTMLPreElement>(null);
  const p = j.progress;
  const total = p.total_steps ?? 0;
  const pct = total ? Math.min(100, (p.queries_done / total) * 100) : 0;

  useEffect(() => {
    if (follow && box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [j.log_lines, follow, expanded]);

  return (
    <div className={`rounded-2xl border bg-panel ${j.status === "running" ? "border-above/40" : "border-line"}`}>
      <button onClick={() => setExpanded(!expanded)} className="flex w-full flex-wrap items-center gap-2 px-4 py-3 text-left">
        <span className="font-semibold">{j.profile}</span>
        <span className="text-sm text-muted">{KIND[j.kind] ?? j.kind}</span>
        <StatusPill s={j.status} />
        <span className="text-xs text-muted">
          started {stamp(j.started)} · {j.status === "running" ? "running for" : "took"} {dur(j.elapsed_s)}
          {j.status === "running" && j.quiet_s != null && ` · last output ${dur(j.quiet_s)} ago`}
        </span>
        <span className="ml-auto text-xs text-muted">{expanded ? "hide log ▲" : "show log ▼"}</span>
      </button>

      {j.status === "running" && (
        <div className="space-y-2 px-4 pb-3">
          {total > 0 && (
            <div className="flex items-center gap-3">
              <div className="h-2 flex-1 overflow-hidden rounded-full bg-panel-2">
                <div className="h-full rounded-full bg-above transition-all" style={{ width: `${pct}%` }} />
              </div>
              <span className="whitespace-nowrap text-xs text-muted">{p.queries_done} of {total} steps · {p.found} ads so far</span>
            </div>
          )}
          {p.step && <p className="text-sm">Now: <span className="text-text">{p.step}</span></p>}
          {p.plan && (
            <ul className="flex flex-wrap gap-1.5 text-[11px]">
              {p.plan.map((s) => {
                const started = p.sources.includes(s.source);
                const current = p.sources[p.sources.length - 1] === s.source;
                return (
                  <li key={s.source} title={s.what}
                    className={`rounded-full border px-2 py-0.5 ${current ? "border-above/50 text-above" : started ? "border-line text-text" : "border-line text-muted"}`}>
                    {current ? "▶ " : started ? "✓ " : "· "}{SOURCE[s.source] ?? s.source}: {s.what}
                  </li>
                );
              })}
            </ul>
          )}
          {j.quiet_s != null && j.quiet_s > 120 && (
            <p className="text-xs text-muted">No new output for {dur(j.quiet_s)}: usually it&apos;s waiting on an Apify run (see the Apify table above).</p>
          )}
          {p.errors > 0 && <p className="text-xs text-mega">{p.errors} error line{p.errors > 1 ? "s" : ""} in the log so far.</p>}
        </div>
      )}
      {j.error && <p className="px-4 pb-2 text-xs text-mega">{j.error}</p>}

      {expanded && (
        <div className="border-t border-line px-4 py-3">
          <div className="mb-2 flex flex-wrap items-center gap-3 text-xs text-muted">
            <code className="truncate">{j.cmd}</code>
            <span>pid {j.pid}</span>
            <span>{(j.log_bytes / 1024).toFixed(1)} KB log</span>
            <label className="ml-auto flex items-center gap-1"><input type="checkbox" checked={follow} onChange={(e) => setFollow(e.target.checked)} /> follow</label>
          </div>
          <pre ref={box} className="max-h-96 overflow-auto rounded-lg bg-ink p-3 font-mono text-[12px] leading-relaxed text-text">
            {j.log_lines.length ? j.log_lines.join("\n") : "(no output yet)"}
          </pre>
          <p className="mt-1 truncate text-[11px] text-muted">Full log: {j.log}</p>
        </div>
      )}
    </div>
  );
}
