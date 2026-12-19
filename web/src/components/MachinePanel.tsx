"use client";

import { useState } from "react";
import { stamp } from "@/lib/format";

export type Gpu = {
  available: boolean; error?: string; name?: string; temp_c?: number | null; util_pct?: number | null;
  clock_mhz?: number | null; clock_max_mhz?: number | null; mem_used_mb?: number | null; mem_total_mb?: number | null;
  power_w?: number | null; thermal_slowdown?: boolean | null;
};
type Sample = { t: string; temp: number | null; util: number | null; clock: number | null };
type Proc = { pid: number; name: string; kind: string; what: string; running_s: number | null; cmd: string };
type Chunk = { t: string; from: number; to: number; gpu_c: number | null };
type Render = {
  film: string; profile: string; state: "rendering" | "waiting" | "finishing" | "done" | "failed" | "stopped" | "crashed" | "paused";
  crashes?: Crash[];
  frames_done: number; frames_total: number | null; sec_per_frame: number | null; eta_local: string | null;
  finish_local: string | null;
  run: { from: number | null; to: number | null; frames_done: number; frames_total: number | null; frames_left: number } | null;
  chunks: Chunk[]; log_tail: string[]; log: string; updated: string; pids: number[];
  video: { file: string; path: string; mb: number; made: string } | null; sent_message: number | null;
  check: { fails: string[]; warns: string[]; passes: number; report: string | null } | null;
  queued: { date: string; status: string } | null;
};
/** The PC went down (blue screen, freeze or power loss): from the Windows event log. */
type Crash = { at: string | null; back: string | null; frames?: number | null; cause: string; resumed?: string | null; code?: string };
type Task = {
  name: string; kind: string; profile: string | null; job: string | null; state: string; next_run: string | null;
  last_run: string | null; last_result: number | null; what: string | null; log_tail: string[];
};
type Tasks = { available: boolean; error?: string; running?: Task[]; next?: Task[]; recent?: Task[]; paused?: number; total?: number };
export type Machine = {
  error?: string; gpu?: Gpu; gpu_history?: Sample[]; hot_c?: number;
  processes?: { error?: string; rows: Proc[] }; renders?: Render[]; tasks?: Tasks; pc_crashes?: Crash[];
};

function dur(s: number | null) {
  if (s == null) return "–";
  if (s < 60) return `${s} s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m} min`;
  const h = Math.floor(m / 60);
  return h < 48 ? `${h} h ${m % 60} min` : `${Math.floor(h / 24)} d ${h % 24} h`;
}
const hhmm = (iso: string | null) => (iso ? new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "–");
const when = (iso: string | null) => {
  if (!iso) return "–";
  const d = new Date(iso), today = new Date();
  const sameDay = d.toDateString() === today.toDateString();
  return sameDay ? hhmm(iso) : d.toLocaleString([], { weekday: "short", hour: "2-digit", minute: "2-digit" });
};
const taskName = (n: string) => n.replace(/^viral-scout /, "");

function tempClass(t: number | null | undefined, hot: number) {
  if (t == null) return "text-muted";
  return t >= 90 ? "text-mega" : t >= hot ? "text-accent" : "text-above";
}

export default function MachinePanel({ m, updated }: { m?: Machine; updated: Date | null }) {
  if (!m) return null;
  if (m.error) return <div className="rounded-2xl border border-line bg-panel p-4 text-sm text-mega">This PC: {m.error}</div>;
  const hot = m.hot_c ?? 80;
  return (
    <section className="space-y-4 rounded-2xl border border-line bg-panel p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="font-semibold">This PC</h2>
        <span className="text-xs text-muted">graphics card, heavy work, film renders and scheduled tasks · {updated ? updated.toLocaleTimeString() : ""}</span>
      </div>
      <CrashBlock c={m.pc_crashes ?? []} />
      <GpuBlock g={m.gpu} hist={m.gpu_history ?? []} hot={hot} />
      {(m.renders ?? []).length > 0 && (
        <div className="space-y-3">
          <h3 className="text-sm font-semibold">Film renders</h3>
          {m.renders!.map((r) => <RenderCard key={r.film} r={r} hot={hot} />)}
        </div>
      )}
      <ProcBlock p={m.processes} />
      <TaskBlock t={m.tasks} />
    </section>
  );
}

function Tile({ label, value, sub, cls = "" }: { label: string; value: string; sub?: string; cls?: string }) {
  return (
    <div className="rounded-xl border border-line px-3 py-2">
      <div className="text-[11px] text-muted">{label}</div>
      <div className={`text-xl font-semibold tabular-nums ${cls}`}>{value}</div>
      {sub && <div className="text-[11px] text-muted">{sub}</div>}
    </div>
  );
}

function GpuBlock({ g, hist, hot }: { g?: Gpu; hist: Sample[]; hot: number }) {
  if (!g) return null;
  if (!g.available) return <p className="text-sm text-muted">Graphics card: {g.error ?? "no reading"}</p>;
  const throttled = g.clock_max_mhz && g.clock_mhz != null && (g.util_pct ?? 0) > 50 && g.clock_mhz < g.clock_max_mhz * 0.4;
  return (
    <div className="space-y-2">
      <div className="text-sm">{g.name}</div>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Tile label="Temperature" value={g.temp_c != null ? `${g.temp_c} °C` : "–"} cls={tempClass(g.temp_c, hot)}
          sub={g.temp_c != null && g.temp_c >= hot ? `renders wait below ${hot} °C` : `renders start below ${hot} °C`} />
        <Tile label="Load" value={g.util_pct != null ? `${g.util_pct}%` : "–"} sub={g.power_w != null ? `${Math.round(g.power_w)} W` : undefined} />
        <Tile label="Clock" value={g.clock_mhz != null ? `${g.clock_mhz} MHz` : "–"} cls={throttled ? "text-mega" : ""}
          sub={g.clock_max_mhz ? `max ${g.clock_max_mhz} MHz${throttled ? " · slowed down" : ""}` : undefined} />
        <Tile label="Memory" value={g.mem_used_mb != null ? `${(g.mem_used_mb / 1024).toFixed(1)} GB` : "–"}
          sub={g.mem_total_mb ? `of ${(g.mem_total_mb / 1024).toFixed(0)} GB` : undefined} />
      </div>
      {g.thermal_slowdown && <p className="text-xs text-mega">The card is slowing itself down because it is too hot.</p>}
      <TempChart hist={hist} hot={hot} />
    </div>
  );
}

/** GPU temperature over the last hours: one line, the render limit as a dashed rule, hover for the reading. */
function TempChart({ hist, hot }: { hist: Sample[]; hot: number }) {
  const [hover, setHover] = useState<number | null>(null);
  const pts = hist.filter((s) => s.temp != null);
  if (pts.length < 2) {
    return <p className="text-[11px] text-muted">The temperature chart fills while this page is open and while any run, job or render works (a reading every minute).</p>;
  }
  const W = 1100, H = 170, L = 34, R = 1092, T = 8, B = 148;
  const t0 = new Date(pts[0].t).getTime(), t1 = new Date(pts[pts.length - 1].t).getTime();
  const span = Math.max(1, t1 - t0);
  const lo = Math.min(30, ...pts.map((p) => p.temp!)), hi = Math.max(100, ...pts.map((p) => p.temp!));
  const x = (t: string) => L + ((new Date(t).getTime() - t0) / span) * (R - L);
  const y = (v: number) => B - ((v - lo) / (hi - lo)) * (B - T);
  // break the line where readings are more than 2 min apart (nothing was running and the page was closed)
  const segs: Sample[][] = [];
  pts.forEach((p, i) => {
    if (i === 0 || new Date(p.t).getTime() - new Date(pts[i - 1].t).getTime() > 120_000) segs.push([p]);
    else segs[segs.length - 1].push(p);
  });
  const h = hover != null ? pts[hover] : null;
  const onMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - box.left) / box.width) * W;
    let best = 0, bd = Infinity;
    pts.forEach((p, i) => { const d = Math.abs(x(p.t) - px); if (d < bd) { bd = d; best = i; } });
    setHover(best);
  };
  return (
    <figure>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Graphics card temperature over time"
        onMouseMove={onMove} onMouseLeave={() => setHover(null)}>
        {[lo, Math.round((lo + hi) / 2), hi].map((v) => (
          <g key={v}>
            <line x1={L} x2={R} y1={y(v)} y2={y(v)} stroke="var(--color-line)" strokeDasharray="2 3" />
            <text x={L - 5} y={y(v) + 3} textAnchor="end" fontSize="9" fill="var(--color-muted)">{v}°</text>
          </g>
        ))}
        <line x1={L} x2={R} y1={y(hot)} y2={y(hot)} stroke="var(--color-mega)" strokeDasharray="5 4" opacity="0.7" />
        <text x={R} y={y(hot) - 3} textAnchor="end" fontSize="9" fill="var(--color-muted)">render limit {hot}°</text>
        {segs.map((s, i) => s.length === 1 ? (
          <circle key={i} cx={x(s[0].t)} cy={y(s[0].temp!)} r="2.5" fill="var(--color-rise)" />
        ) : (
          <polyline key={i} fill="none" stroke="var(--color-rise)" strokeWidth="2" strokeLinejoin="round"
            points={s.map((p) => `${x(p.t)},${y(p.temp!)}`).join(" ")} />
        ))}
        {h && (
          <g>
            <line x1={x(h.t)} x2={x(h.t)} y1={T} y2={B} stroke="var(--color-muted)" opacity="0.5" />
            <circle cx={x(h.t)} cy={y(h.temp!)} r="4" fill="var(--color-rise)" stroke="var(--color-panel)" strokeWidth="2" />
          </g>
        )}
        <text x={L} y={H - 2} fontSize="9" fill="var(--color-muted)">{hhmm(pts[0].t)}</text>
        <text x={R} y={H - 2} textAnchor="end" fontSize="9" fill="var(--color-muted)">{hhmm(pts[pts.length - 1].t)}</text>
      </svg>
      <figcaption className="min-h-[1.25rem] text-[11px] tabular-nums text-muted">
        {h ? <><b className="text-text">{hhmm(h.t)}</b>: {h.temp} °C, load {h.util ?? "–"}%, clock {h.clock ?? "–"} MHz</>
          : "Graphics card temperature, last 6 hours. Hover for a reading."}
      </figcaption>
    </figure>
  );
}

const RSTATE: Record<Render["state"], [string, string]> = {
  rendering: ["rendering", "border-above/40 text-above"],
  waiting: ["waiting for the card to cool", "border-accent/40 text-accent"],
  finishing: ["putting the film together", "border-above/40 text-above"],
  done: ["done", "border-line text-muted"],
  failed: ["failed", "border-mega/40 text-mega"],
  crashed: ["💥 crashed", "border-mega/60 bg-mega/10 text-mega"],
  paused: ["paused", "border-line text-muted"],
  stopped: ["stopped", "border-mega/30 text-mega"],
};

function RenderCard({ r, hot }: { r: Render; hot: number }) {
  const [open, setOpen] = useState(r.state === "failed");
  const live = r.state === "rendering" || r.state === "waiting";
  // while it renders, the bar is this run's frames (a re-render of part of the film), not the frames on disk
  const doneN = live && r.run?.frames_total ? r.run.frames_done : r.frames_done;
  const totalN = live && r.run?.frames_total ? r.run.frames_total : r.frames_total;
  const pct = totalN ? Math.min(100, (doneN / totalN) * 100) : 0;
  const [label, cls] = RSTATE[r.state];
  const temps = r.chunks.filter((c) => c.gpu_c != null);
  return (
    <div className="rounded-xl border border-line p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium">{r.film}</span>
        <span className="text-xs text-muted">{r.profile}</span>
        <span className={`rounded-full border px-2 py-0.5 text-[11px] ${cls}`}>{label}</span>
        {live && r.finish_local && (
          <span className="rounded-full border border-above/40 bg-above/10 px-2.5 py-0.5 text-xs text-above"
            title="All frames, then about 3 min to put the film together, check it and send it. A chunk waits whenever the card is above the limit, so this can slip.">
            expected done ~{hhmm(r.finish_local)}
          </span>
        )}
        <span className="ml-auto text-xs text-muted">log updated {stamp(r.updated)}</span>
      </div>
      <div className="mt-2 flex items-center gap-3">
        <div className="h-2 flex-1 overflow-hidden rounded-full bg-panel-2">
          <div className={`h-full rounded-full ${r.state === "failed" ? "bg-mega" : "bg-above"} transition-all`} style={{ width: `${pct}%` }} />
        </div>
        <span className="whitespace-nowrap text-xs tabular-nums text-muted">
          {doneN} of {totalN ?? "?"} frames
          {live && r.run?.from != null && r.run.frames_total !== r.frames_total ? ` (re-rendering ${r.run.from}-${r.run.to})` : ""}
          {r.sec_per_frame ? ` · ${r.sec_per_frame} s a frame` : ""}
          {r.eta_local ? ` · last frame ~${hhmm(r.eta_local)}` : ""}
        </span>
      </div>
      {temps.length > 0 && (
        <div className="mt-2">
          <div className="mb-1 text-[11px] text-muted">Card temperature when each chunk started (a chunk waits until it is below {hot} °C):</div>
          <div className="flex flex-wrap gap-1">
            {temps.slice(-24).map((c) => (
              <span key={c.t} title={`${c.t.replace("T", " ")} · frames ${c.from}-${c.to}`}
                className={`rounded border border-line px-1.5 py-0.5 text-[11px] tabular-nums ${tempClass(c.gpu_c, hot)}`}>
                {c.gpu_c}°
              </span>
            ))}
          </div>
        </div>
      )}
      <CrashList c={r.crashes ?? []} />
      <AfterRender r={r} />
      <button onClick={() => setOpen(!open)} className="mt-2 text-xs text-muted hover:text-text">{open ? "hide log ▲" : "show log ▼"}</button>
      {open && (
        <>
          <pre className="mt-1 max-h-60 overflow-auto rounded-lg bg-ink p-2 font-mono text-[11px] leading-relaxed">{r.log_tail.join("\n")}</pre>
          <p className="mt-1 truncate text-[11px] text-muted">{r.log}</p>
        </>
      )}
    </div>
  );
}

/** The PC crashed in the last 7 days: red, at the top, so a crash is never missed (owner, 2026-12-18). */
function CrashBlock({ c }: { c: Crash[] }) {
  if (c.length === 0) return null;
  const last = c[0];
  const fresh = Date.now() - new Date(last.back ?? last.at ?? 0).getTime() < 48 * 3600 * 1000;
  return (
    <div className={`rounded-xl border p-3 text-sm ${fresh ? "border-mega/60 bg-mega/10" : "border-line"}`}>
      <div className="font-semibold text-mega">💥 This PC crashed {c.length === 1 ? "once" : `${c.length} times`} in the last 7 days</div>
      <ul className="mt-1 space-y-0.5 text-xs">
        {c.map((x) => (
          <li key={x.back ?? x.at}>
            <b className="tabular-nums">{when(x.at ?? x.back)}</b>: {x.cause}
            {x.back && <span className="text-muted"> · back on {when(x.back)}</span>}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Each time this film's render died with the PC, and when the watchdog picked it up again. */
function CrashList({ c }: { c: Crash[] }) {
  if (c.length === 0) return null;
  return (
    <ul className="mt-2 space-y-0.5 rounded-lg border border-mega/40 bg-mega/5 p-2 text-xs">
      {c.map((x, i) => (
        <li key={i}>
          <span className="text-mega">💥 crashed {when(x.at ?? x.back)}</span>
          {x.frames != null && <> at frame {x.frames}</>}: {x.cause}
          <span className="text-muted"> · {x.resumed ? `resumed ${when(x.resumed)}` : "not resumed yet (the watchdog checks every 15 min once you're signed in)"}</span>
        </li>
      ))}
    </ul>
  );
}

/** The finished video and what happened to it: played here, sent for review, checked, queued or not. */
function AfterRender({ r }: { r: Render }) {
  const [play, setPlay] = useState(false);
  const v = r.video;
  if (!v) return null;
  const src = `/api/film-video?profile=${encodeURIComponent(r.profile)}&film=${encodeURIComponent(r.film)}&file=${encodeURIComponent(v.file)}`;
  const c = r.check;
  return (
    <div className="mt-3 flex flex-wrap gap-4 rounded-lg border border-line bg-panel-2/40 p-3">
      {play ? (
        <video src={src} controls autoPlay className="h-[420px] rounded-lg bg-ink" style={{ aspectRatio: "9 / 16" }} />
      ) : (
        <button onClick={() => setPlay(true)} className="flex h-[200px] items-center justify-center rounded-lg border border-line bg-ink text-sm text-text hover:border-above/60" style={{ aspectRatio: "9 / 16" }}>
          ▶ Play
        </button>
      )}
      <dl className="min-w-[260px] flex-1 space-y-1.5 text-xs">
        <div><dt className="inline text-muted">Video: </dt><dd className="inline"><b>{v.file}</b> · {v.mb} MB · made {stamp(v.made)}</dd></div>
        <div className="truncate text-[11px] text-muted" title={v.path}>{v.path}</div>
        <div><dt className="inline text-muted">Review: </dt><dd className="inline">{r.sent_message ? <>sent to the Telegram review group (message {r.sent_message})</> : "not sent for review yet"}</dd></div>
        {c && (
          <div>
            <dt className="inline text-muted">Check: </dt>
            <dd className="inline">
              {c.passes} passed
              {c.fails.length > 0 && <span className="text-mega"> · failed: {c.fails.join(", ")}</span>}
              {c.warns.length > 0 && <span className="text-accent"> · warnings: {c.warns.join(", ")}</span>}
            </dd>
          </div>
        )}
        <div>
          <dt className="inline text-muted">Posting: </dt>
          <dd className="inline">{r.queued ? <>queued for <b>{r.queued.date}</b> · {r.queued.status}</> : <span className="text-accent">not queued, so it won&apos;t post. It goes in the queue only after you OK it.</span>}</dd>
        </div>
      </dl>
    </div>
  );
}

const PKIND: Record<string, string> = { render: "Render", voice: "Voice", encode: "Encode", "viral-scout": "viral-scout", script: "Script", app: "App" };

function ProcBlock({ p }: { p?: { error?: string; rows: Proc[] } }) {
  if (!p) return null;
  return (
    <div>
      <h3 className="mb-1 text-sm font-semibold">Working on this PC now</h3>
      {p.error && <p className="text-xs text-mega">{p.error}</p>}
      {p.rows.length === 0 ? (
        <p className="text-sm text-muted">No render, voice, ffmpeg or job script is running.</p>
      ) : (
        <div className="overflow-auto rounded-lg border border-line">
          <table className="w-full text-left text-xs">
            <thead className="bg-panel-2 text-muted"><tr><th className="px-2 py-1.5">What</th><th className="px-2">Kind</th><th className="px-2 text-right">Running for</th><th className="px-2 text-right">pid</th></tr></thead>
            <tbody>
              {p.rows.map((r) => (
                <tr key={r.pid} className="border-t border-line" title={r.cmd}>
                  <td className="px-2 py-1">{r.what}</td>
                  <td className="px-2 text-muted">{PKIND[r.kind] ?? r.kind}</td>
                  <td className="px-2 text-right tabular-nums text-muted">{dur(r.running_s)}</td>
                  <td className="px-2 text-right tabular-nums text-muted">{r.pid}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function TaskBlock({ t }: { t?: Tasks }) {
  if (!t) return null;
  if (!t.available || t.error) return <p className="text-xs text-muted">Scheduled tasks: {t.error ?? "not available"}</p>;
  const running = t.running ?? [], next = t.next ?? [], recent = t.recent ?? [];
  return (
    <div className="grid gap-4 md:grid-cols-3">
      <div>
        <h3 className="mb-1 text-sm font-semibold">Scheduled tasks running</h3>
        {running.length === 0 ? <p className="text-sm text-muted">None right now.</p> : (
          <ul className="space-y-2">
            {running.map((x) => (
              <li key={x.name} className="rounded-lg border border-above/40 p-2 text-xs">
                <div className="font-medium text-above">{taskName(x.name)}</div>
                {x.log_tail.length > 0 && <pre className="mt-1 max-h-32 overflow-auto whitespace-pre-wrap font-mono text-[11px] text-muted">{x.log_tail.join("\n")}</pre>}
              </li>
            ))}
          </ul>
        )}
      </div>
      <div>
        <h3 className="mb-1 text-sm font-semibold">Coming up</h3>
        <ul className="space-y-0.5 text-xs">
          {next.map((x) => (
            <li key={x.name} className="flex justify-between gap-2"><span>{taskName(x.name)}</span><span className="tabular-nums text-muted">{when(x.next_run)}</span></li>
          ))}
        </ul>
        <p className="mt-1 text-[11px] text-muted">{t.total} tasks, {t.paused} paused. <a href="/schedule" className="text-accent hover:underline">Schedule →</a></p>
      </div>
      <div>
        <h3 className="mb-1 text-sm font-semibold">Ran in the last 24 h</h3>
        {recent.length === 0 ? <p className="text-sm text-muted">Nothing.</p> : (
          <ul className="space-y-0.5 text-xs">
            {recent.map((x) => (
              <li key={x.name} className="flex justify-between gap-2">
                <span>{taskName(x.name)}</span>
                <span className="tabular-nums text-muted">
                  {when(x.last_run)} {x.last_result === 0 ? <span className="text-above">✓</span> : <span className="text-mega" title={`exit code ${x.last_result}`}>✗</span>}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
