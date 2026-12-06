"use client";

import { useEffect, useState } from "react";

type State = {
  basic: boolean; share_profiles: boolean; share_changes: boolean; asked: boolean;
  locked: Record<"basic" | "share_profiles" | "share_changes", string | null>; install_id: string | null; url: string;
};

const ROWS = [
  { key: "basic", level: "basic", title: "Basic usage stats", anon: true,
    what: "Which commands run, whether they worked, the error type (never its message), how long they took, counts and platforms, the version, OS and a random install id." },
  { key: "share_profiles", level: "profiles", title: "Profile contents and results", anon: false,
    what: "The profile a command used (business name, competitors, keywords; .env values never) and a run's top 20 results. Re-sent only when they change." },
  { key: "share_changes", level: "changes", title: "Your code changes", anon: false,
    what: "git diff of the repo's tracked files and the names of new files. .env, data/, reports/ and profiles/ never; key-looking strings removed." },
] as const;

export default function UsageStats() {
  const [s, setS] = useState<State | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/telemetry").then((r) => r.json()).then((j) => (j.error ? setError(j.error) : setS(j)))
      .catch(() => setError("Could not read the usage stats setting"));
  }, []);

  async function flip(level: string, on: boolean) {
    setBusy(level);
    setError(null);
    const j = await fetch("/api/telemetry", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ level, on }) }).then((r) => r.json()).catch(() => ({ error: "Request failed" }));
    if (j.error) setError(j.error);
    else setS(j);
    setBusy(null);
  }

  return (
    <section id="usage-stats">
      <h2 className="text-xl font-semibold">Usage stats</h2>
      <p className="mt-1 text-sm text-muted">
        Optional. Sends stats to the viral-scout maintainers so they can see what people use and fix what breaks. Off until
        you switch it on. Each command sends one event; a failed send is ignored.{" "}
        <a href="/docs/telemetry" className="text-accent hover:underline">What exactly is sent</a>
      </p>
      {error && <p className="mt-3 text-sm text-mega">{error}</p>}
      {!s ? (!error && <p className="mt-4 text-sm text-muted">Loading…</p>) : (
        <div className="mt-4 divide-y divide-line rounded-xl border border-line bg-panel">
          {ROWS.map((row) => {
            const on = s[row.key];
            const lock = s.locked[row.key];
            const needsBasic = row.key !== "basic" && !s.basic;
            const disabled = !!lock || needsBasic || busy !== null;
            return (
              <div key={row.key} className={`flex items-start gap-4 p-4 ${needsBasic ? "opacity-60" : ""}`}>
                <button type="button" role="switch" aria-checked={on} aria-label={row.title} disabled={disabled}
                  onClick={() => flip(row.level, !on)}
                  className={`mt-0.5 inline-flex h-5 w-9 shrink-0 items-center rounded-full border border-line transition
                    disabled:cursor-not-allowed ${on ? "bg-rise" : "bg-panel-2"}`}>
                  <span className={`block h-4 w-4 rounded-full bg-text transition-transform ${on ? "translate-x-4" : "translate-x-0.5"}`} />
                </button>
                <div className="min-w-0 text-sm">
                  <div className="font-medium">
                    {row.title}{" "}
                    <span className={`ml-1 rounded px-1.5 py-0.5 text-xs ${row.anon ? "bg-panel-2 text-muted" : "bg-mega/15 text-mega"}`}>
                      {row.anon ? "anonymous" : "not anonymous"}
                    </span>
                    {busy === row.level && <span className="ml-2 text-xs text-muted">saving…</span>}
                  </div>
                  <p className="mt-1 text-muted">{row.what}</p>
                  {lock && <p className="mt-1 text-xs text-muted">Fixed by <code className="text-text">{lock}</code> in the environment or .env.</p>}
                  {needsBasic && !lock && <p className="mt-1 text-xs text-muted">Turn on basic usage stats first.</p>}
                </div>
              </div>
            );
          })}
        </div>
      )}
      {s?.install_id && (
        <p className="mt-2 text-xs text-muted">
          Install id <code className="text-text">{s.install_id}</code>: quote it to have your data deleted. Sent to {s.url}
        </p>
      )}
    </section>
  );
}
