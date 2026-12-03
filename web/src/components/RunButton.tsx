"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { blockers, loadSetup, type Fix, type SetupItem } from "@/lib/setup-client";

type Job = { status: "running" | "done" | "failed"; error?: string; updated?: string };
export type RunJob = "videos" | "videos-full" | "ads-rescore" | "perf" | "ads" | "demand";

/** A Run button for a dashboard job (api/run), with the same thing as a terminal command underneath ("or in a
 *  terminal", with Copy), so every action has a button first and the command second. `cost` marks a paid run
 *  (Apify credits): it asks before starting. Off the local dashboard (read-only) the button copies the command. */
export default function RunButton({ profile, job, label, command, local, cost, hint = true, needs = true }: {
  profile: string; job: RunJob; label: string; command: string; local: boolean; cost?: string; hint?: boolean;
  /** list what's missing under a disabled button (off where the list is already shown, as in SetupNeeds) */
  needs?: boolean;
}) {
  const router = useRouter();
  const [state, setState] = useState<Job | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [ran, setRan] = useState(false);            // started from this page (so "done" is news)
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);
  const [missing, setMissing] = useState<SetupItem[]>([]);   // required setup this job still lacks
  useEffect(() => {
    if (local && profile) loadSetup(profile).then((d) => setMissing(blockers(d, profile, job)));
  }, [local, profile, job]);

  async function poll() {
    const r = await fetch(`/api/run?profile=${encodeURIComponent(profile)}&job=${job}`).then((x) => x.json()).catch(() => null);
    const j: Job | null = r?.job ?? null;
    setState(j);
    if (j && j.status !== "running" && timer.current) {
      clearInterval(timer.current);
      timer.current = null;
      if (j.status === "done") router.refresh();
    }
    return j;
  }
  useEffect(() => {
    if (!local) return;
    poll().then((j) => { if (j?.status === "running") timer.current = setInterval(poll, 5000); });
    return () => { if (timer.current) clearInterval(timer.current); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [local]);

  async function start() {
    if (!local) {
      await navigator.clipboard?.writeText(command).catch(() => undefined);
      setMsg(`Read-only here: copied the command to run on your PC`);
      return;
    }
    if (cost && !window.confirm(`${label}: this is a paid run (${cost}). Run it now?`)) return;
    setMsg(null);
    const r = await fetch("/api/run", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ profile, job, confirm: !!cost }) })
      .then((x) => x.json()).catch(() => ({ ok: false, output: "request failed" }));
    if (!r.ok) { setMsg(r.output ?? "Could not start"); return; }
    setState({ status: "running" });
    setRan(true);
    if (!timer.current) timer.current = setInterval(poll, 5000);
  }

  const running = state?.status === "running";
  if (!profile) return null;
  const blocked = missing.length > 0 && !running;
  return (
    <span className="inline-flex flex-col items-start gap-1 text-left">
      <button onClick={start} disabled={running || blocked}
        className="rounded-lg border border-accent/50 px-2.5 py-1 text-xs text-accent hover:bg-accent/10 disabled:cursor-not-allowed disabled:border-line disabled:text-muted disabled:hover:bg-transparent"
        title={blocked ? `Needs first: ${missing.map((m) => m.label).join(", ")}` : cost ? `Paid: ${cost}` : "Free"}>
        {running ? "Running… (see Activity)" : `▶ ${label}`}{cost && !running ? <span className="ml-1 text-[10px] opacity-70">· {cost}</span> : null}
      </button>
      {state?.status === "failed" && <span className="text-[11px] text-mega">Last run failed: {state.error?.slice(0, 120)}</span>}
      {ran && state?.status === "done" && !msg && <span className="text-[11px] text-above">Done, data refreshed</span>}
      {msg && <span className="break-all text-[11px] text-muted">{msg}</span>}
      {blocked && needs && (
        <span className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-viral">
          Needs first:
          {missing.map((m) => {
            const href = fixHref(m.fix, profile);
            return href ? <a key={m.id} href={href} className="underline hover:text-text">{m.label}</a> : <span key={m.id}>{m.label}</span>;
          })}
        </span>
      )}
      {hint && !blocked && <TerminalHint command={command} />}
    </span>
  );
}

/** "or in a terminal: <command> [Copy]": the other way to do what a button does (run from the viral-scout folder). */
export function TerminalHint({ command, prefix = "or in a terminal" }: { command: string; prefix?: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <span className="inline-flex max-w-full flex-wrap items-center gap-1 text-[11px] text-muted" title="Run it from the viral-scout folder">
      {prefix}:
      <code className="break-all rounded bg-panel-2 px-1.5 py-0.5 text-text">{command}</code>
      <button type="button" className="rounded border border-line px-1.5 hover:bg-panel-2 hover:text-text"
        onClick={() => { navigator.clipboard?.writeText(command); setCopied(true); setTimeout(() => setCopied(false), 1500); }}>
        {copied ? "copied" : "copy"}
      </button>
    </span>
  );
}

/** Where a missing setup item is fixed: the settings field, the key on Setup, or a page. */
function fixHref(fix: Fix | null, profile: string): string | null {
  if (!fix) return null;
  if (fix.kind === "field") return `/p/${encodeURIComponent(profile)}/settings#f-${fix.path}`;
  if (fix.kind === "key") return `/setup?use=${fix.use}#key-${fix.name}`;
  if (fix.kind === "page" || fix.kind === "doc") return fix.href;
  return null;
}
