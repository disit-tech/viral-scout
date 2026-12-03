"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { createContext, useContext, useEffect, useState } from "react";
import { flashId } from "@/lib/flash";
import { ago, when } from "@/lib/format";
import { FunnelPlanner, StageSplit, StageTag } from "@/components/PaidFunnel";
import { MANUAL_PLATFORMS, PLATFORM_NAMES, usd, type Account, type AdRow, type Brief, type Campaign, type Economics, type FunnelStage, type Pacing, type Paid, type PaidPlatform } from "@/lib/paid-format";

const GOALS = ["leads", "sales", "traffic", "awareness", "messages", "calls"];
type Msg = { ok: boolean; text: string } | null;

/** Scroll to a field of this page, focus it and flash it, so a "fill this in" message is one click away. */
const jump = (id: string) => flashId(id, 0);
const KEY_OF: Record<PaidPlatform, string> = { meta: "META_ADS_TOKEN", google: "GOOGLE_ADS_CLIENT_ID", tiktok: "TIKTOK_ADS_TOKEN" };
const setupLink = (key: string) => `/setup?use=paid#key-${key}`;
const FIELD = { goal: "brief-goal", daily_budget_usd: "brief-budget", geo: "brief-geo", audience: "brief-audience" } as const;
const FIELD_NAME: Record<keyof typeof FIELD, string> = { goal: "goal", daily_budget_usd: "daily budget", geo: "area", audience: "audience" };

async function post(body: object) {
  return fetch("/api/paid", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) })
    .then((r) => r.json()).catch(() => ({ ok: false, output: "request failed" }));
}

/** The Paid ads page: the month against the cap, every connected account's campaigns, the brief Claude works from,
 *  and the change log. Buttons run `python -m viral_scout paid …` (local dashboard only). */
export default function PaidView({ paid, local }: { paid: Paid; local: boolean }) {
  const router = useRouter();
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState<Msg>(null);
  const p = paid.profile;

  async function act(key: string, body: object) {
    setBusy(key);
    setMsg(null);
    const r = await post({ profile: p, ...body });
    setBusy("");
    setMsg({ ok: r.ok, text: String(r.output ?? "").trim().split("\n").filter(Boolean).slice(-3).join(" · ") });
    router.refresh();
  }

  const m = paid.month;
  const pct = (v: number) => (paid.cap > 0 ? Math.min(100, (v / paid.cap) * 100) : 0);
  const over = paid.cap > 0 && m.projected > paid.cap;

  return (
    <div className="space-y-5">
      <section className="rounded-2xl border border-line bg-panel p-4">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-xl font-semibold">Paid ads</h1>
          <span className="text-xs text-muted" suppressHydrationWarning title={paid.snapshot ? when(paid.snapshot.pulled) : undefined}>
            {paid.snapshot ? `accounts read ${ago(paid.snapshot.pulled)}` : "accounts not read yet"}
          </span>
          {local && (
            <button disabled={!!busy} onClick={() => act("pull", { action: "pull" })}
              className="ml-auto rounded-lg border border-line px-3 py-1.5 text-sm hover:bg-panel-2 disabled:opacity-40">
              {busy === "pull" ? "Reading accounts…" : "↻ Read accounts now"} <span className="text-xs text-muted">free</span>
            </button>
          )}
        </div>
        <div className="mt-4 grid gap-3 sm:grid-cols-4">
          <Stat label="monthly cap" value={paid.cap > 0 ? usd(paid.cap) : "not set"} warn={paid.cap <= 0} />
          <Stat label="spent this month" value={usd(m.spent, 2)} />
          <Stat label="running ads will add" value={usd(m.running, 2)} hint={`${m.days_left} days left, at today's budgets`} />
          <Stat label="projected month" value={usd(m.projected, 2)} warn={over} />
        </div>
        <div className="mt-3 h-2.5 overflow-hidden rounded-full bg-panel-2" aria-hidden>
          <div className="flex h-full">
            <div className="h-full bg-accent" style={{ width: `${pct(m.spent)}%` }} />
            <div className="h-full bg-accent/40" style={{ width: `${Math.max(0, pct(m.projected) - pct(m.spent))}%` }} />
          </div>
        </div>
        <p className={`mt-2 text-sm ${over || paid.cap <= 0 ? "text-mega" : "text-muted"}`}>{m.check}</p>
        <p className="mt-1 text-[11px] text-muted">
          The cap is a hard limit across every platform: Claude, the dashboard and the CLI refuse to start or raise a budget
          that would take the projected month over it. Pausing always works. Scheduled jobs never spend.
        </p>
        {msg && <p className={`mt-2 text-sm ${msg.ok ? "text-above" : "text-mega"}`}>{msg.text}</p>}
      </section>

      {paid.snapshot?.pacing && !paid.snapshot.pacing.error && <PacingCard p={paid.snapshot.pacing} />}

      {local && <SetupChecklist paid={paid} onRead={() => act("pull", { action: "pull" })} busy={busy} />}

      <AskClaude paid={paid} local={local} busy={busy} onAsk={(extra) => act("ask", { action: "ask", extra })} />

      <EconCtx.Provider value={paid.economics ?? {}}>
        <StagesCtx.Provider value={paid.stages ?? {}}>
          {paid.platforms.map((pl) => (
            <AccountCard key={pl} platform={pl} account={paid.snapshot?.platforms[pl]} accountId={paid.accounts[pl]}
              local={local} busy={busy} act={act} />
          ))}
        </StagesCtx.Provider>
      </EconCtx.Provider>

      <StageSplit paid={paid} />

      <FunnelPlanner paid={paid} />

      <ManualCard account={paid.snapshot?.platforms.manual} local={local} busy={busy} act={act} />

      <BriefForm paid={paid} local={local} />

      <section className="rounded-2xl border border-line bg-panel p-4 text-sm">
        <h2 className="mb-2.5 font-semibold">Change log</h2>
        {paid.log.length === 0 ? <p className="text-muted">No changes yet. Every launch, pause, resume, budget change and refusal lands here, with who did it.</p> : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-muted"><tr><th className="py-1 pr-3">when</th><th className="pr-3">who</th><th className="pr-3">what</th><th className="pr-3">platform</th><th>details</th></tr></thead>
              <tbody>
                {paid.log.map((r, i) => (
                  <tr key={i} className="border-t border-line align-top">
                    <td className="py-1.5 pr-3 whitespace-nowrap" suppressHydrationWarning title={when(r.at)}>{ago(r.at)}</td>
                    <td className="pr-3">{r.by}</td>
                    <td className={`pr-3 font-medium ${r.action === "refused" ? "text-mega" : r.action === "launch" ? "text-above" : ""}`}>{r.action}</td>
                    <td className="pr-3">{r.platform || "—"}</td>
                    <td>{r.text}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

type Conn = { state: "ok" | "sign-in" | "failed" | "missing"; label: string; fix: string; optional?: boolean };
type Item = { done: boolean; label: string; detail?: string; fix?: React.ReactNode; optional?: boolean };

/** A connector's fix: one line = one sentence; several lines = numbered steps, each `command` in its own box with a Copy button. */
function FixSteps({ text, copy }: { text: string; copy: (t: string) => React.ReactNode }) {
  const lines = text.split("\n").filter(Boolean);
  const plain = (s: string) => s.replace(/`/g, "");
  const render = (s: string) => s.split(/`([^`]+)`/).map((part, k) =>
    k % 2 ? (
      <span key={k} className="mt-1 flex items-start gap-1.5">
        <code className="min-w-0 flex-1 break-all rounded bg-panel-2 px-2 py-1 font-mono text-xs text-text">{part}</code>
        {copy(part)}
      </span>
    ) : <span key={k}>{part}</span>);
  if (lines.length === 1) {
    return <span className="flex flex-wrap items-center gap-1.5"><span className="text-muted">{plain(lines[0])}</span>{copy(plain(lines[0]))}</span>;
  }
  return (
    <ol className="mt-1 w-full list-decimal space-y-2 pl-5 text-xs text-muted">
      {lines.map((l, n) => <li key={n}>{render(l)}</li>)}
    </ol>
  );
}

/** Everything this business still needs before Claude can build campaigns, each with a shortcut to where it's set. */
function SetupChecklist({ paid, onRead, busy }: { paid: Paid; onRead: () => void; busy: string }) {
  const [conn, setConn] = useState<Record<string, Conn> | null>(null);
  const [connErr, setConnErr] = useState("");
  const [open, setOpen] = useState(true);
  const [copied, setCopied] = useState("");
  useEffect(() => {
    fetch("/api/paid").then((r) => r.json()).then((d) => (d.error ? setConnErr(String(d.error)) : setConn(d))).catch(() => setConnErr("couldn't ask Claude Code"));
  }, []);
  const btn = "rounded border border-line px-2 py-0.5 text-xs text-rise hover:bg-panel-2";
  const go = (id: string, text = "Set it →") => <button onClick={() => jump(id)} className={btn}>{text}</button>;
  const copy = (text: string) => (
    <button className={`${btn} shrink-0`} onClick={() => { navigator.clipboard?.writeText(text); setCopied(text); setTimeout(() => setCopied(""), 1500); }}>
      {copied === text ? "copied ✓" : "Copy"}
    </button>
  );

  const b = paid.brief;
  const items: Item[] = [
    { done: paid.cap > 0, label: "Monthly cap", detail: paid.cap > 0 ? usd(paid.cap) : "without one nothing may start", fix: go("brief-cap") },
    ...(Object.keys(FIELD) as (keyof typeof FIELD)[]).map((k) => ({
      done: Boolean(b[k]), label: `Brief: ${FIELD_NAME[k]}`, detail: b[k] ? String(b[k]).slice(0, 60) : undefined, fix: go(FIELD[k]),
    })),
  ];
  for (const pl of paid.platforms) {
    const acc = paid.snapshot?.platforms[pl];
    const id = paid.accounts[pl];
    items.push({ done: Boolean(id), label: `${PLATFORM_NAMES[pl]}: account id`, detail: id, fix: go(`acc-${pl}`, "Add it →") });
    if (!id) continue;
    const keyMissing = acc?.missing === "key" || /token|oauth|session|credential/i.test(acc?.error ?? "");
    items.push({
      done: Boolean(acc?.ok), label: `${PLATFORM_NAMES[pl]}: dashboard key`,
      detail: acc?.ok ? `reads ${acc.name ?? acc.account}` : acc ? acc.error : "not read yet",
      fix: !acc ? <button onClick={onRead} disabled={!!busy} className={btn}>Read accounts →</button>
        : keyMissing ? <Link href={setupLink(KEY_OF[pl])} className={btn}>Open Setup →</Link>
          : <button onClick={onRead} disabled={!!busy} className={btn}>Read again →</button>,
    });
  }
  const want = ["analytics-mcp", ...(paid.platforms.includes("meta") ? ["meta-ads"] : []), ...(paid.platforms.includes("tiktok") ? ["tiktok-ads"] : []), ...(paid.platforms.includes("google") ? ["google-ads"] : [])];
  for (const name of want) {
    const c = conn?.[name];
    items.push({
      done: c?.state === "ok", optional: c?.optional, label: c?.label ?? name,
      detail: !conn ? (connErr || "checking…") : c?.state === "sign-in" ? "needs you to sign in" : c?.state === "missing" ? "not installed" : c?.state === "failed" ? "doesn't start" : "signed in",
      fix: c && c.state !== "ok" ? <FixSteps text={c.fix} copy={copy} /> : undefined,
    });
  }
  const needed = items.filter((i) => !i.optional);
  const done = needed.filter((i) => i.done).length;
  const all = done === needed.length;

  return (
    <section className={`rounded-2xl border bg-panel p-4 text-sm ${all ? "border-above/40" : "border-viral/50"}`}>
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="font-semibold">Setup checklist</h2>
        <span className={all ? "text-above" : "text-muted"}>{all ? "✓ everything is set up" : `${done} of ${needed.length} done`}</span>
        <button onClick={() => setOpen(!open)} className="ml-auto text-xs text-muted hover:text-text">{open ? "hide" : "show"}</button>
      </div>
      {open && (
        <ul className="mt-2 divide-y divide-line">
          {items.map((i) => (
            <li key={i.label} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-1.5">
              <span className={i.done ? "text-above" : i.optional ? "text-muted" : "text-viral"}>{i.done ? "✓" : i.optional ? "○" : "✗"}</span>
              <span className="font-medium">{i.label}{i.optional ? <span className="text-muted"> (optional)</span> : null}</span>
              {i.detail && <span className="truncate text-xs text-muted">{i.detail}</span>}
              {!i.done && i.fix && <span className="ml-auto max-w-full">{i.fix}</span>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Stat({ label, value, hint, warn }: { label: string; value: string; hint?: string; warn?: boolean }) {
  return (
    <div className="rounded-lg bg-panel-2 px-3 py-2" title={hint}>
      <div className={`text-lg font-semibold ${warn ? "text-mega" : ""}`}>{value}</div>
      <div className="text-[10px] uppercase tracking-wide text-muted">{label}</div>
    </div>
  );
}

function AskClaude({ paid, local, busy, onAsk }: { paid: Paid; local: boolean; busy: string; onAsk: (extra: string) => void }) {
  const [extra, setExtra] = useState("");
  const b = paid.brief;
  const missing = (Object.keys(FIELD) as (keyof typeof FIELD)[]).filter((k) => !b[k]);
  return (
    <section className="rounded-2xl border border-accent/40 bg-panel p-4 text-sm">
      <h2 className="mb-1 font-semibold">Ask Claude to build a campaign</h2>
      <p className="text-muted">
        Claude reads the ad accounts, your competitors&apos; long-running ads, search demand and your own results, writes a plan from the
        brief below, checks the cap, then builds the campaign through Meta&apos;s official connector and launches it if it fits. You can
        pause it here at any time.
      </p>
      <p className="mt-2">
        Brief: <b>{b.goal ?? "goal?"}</b> · <b>{b.daily_budget_usd ? `${usd(b.daily_budget_usd)}/day` : "budget?"}</b> · <b>{b.geo ?? "area?"}</b> · <b>{b.audience ?? "audience?"}</b>
        {b.offer ? <> · offer: {b.offer}</> : null}
      </p>
      {missing.length > 0 && (
        <p className="mt-1 flex flex-wrap items-center gap-1.5 text-mega">Fill in the brief first:
          {missing.map((k) => (
            <button key={k} onClick={() => jump(FIELD[k])} className="rounded border border-mega/50 px-2 py-0.5 text-xs hover:bg-mega/10">{FIELD_NAME[k]} →</button>
          ))}
        </p>
      )}
      {local ? (
        <div className="mt-3 space-y-2">
          <textarea value={extra} onChange={(e) => setExtra(e.target.value)} rows={2} maxLength={2000}
            placeholder="Anything for this campaign only (e.g. 'promote the winter checklist video', 'test 2 hooks')"
            className="w-full rounded-lg border border-line bg-panel-2 p-2 text-sm" />
          <button disabled={!!busy || missing.length > 0 || paid.cap <= 0} onClick={() => onAsk(extra)}
            className="rounded-lg border border-accent/60 px-3 py-1.5 text-accent hover:bg-accent/10 disabled:opacity-40">
            {busy === "ask" ? "Starting…" : "Build campaign with Claude"} <span className="text-xs opacity-70">Claude subscription · spends ad budget within the cap</span>
          </button>
          <Link href="/activity" target="_blank" className="ml-3 text-xs text-rise hover:underline">watch on Activity ↗</Link>
          {paid.cap <= 0 && (
            <p className="text-xs text-mega">No monthly cap yet: without one nothing may start.{" "}
              <button onClick={() => jump("brief-cap")} className="rounded border border-mega/50 px-2 py-0.5 hover:bg-mega/10">Set the cap →</button>
            </p>
          )}
        </div>
      ) : <p className="mt-2 text-xs text-muted">In Claude Code: <code>/ads {paid.profile}</code></p>}
    </section>
  );
}

function AccountCard({ platform, account, accountId, local, busy, act }: {
  platform: PaidPlatform; account?: Account; accountId?: string; local: boolean; busy: string;
  act: (key: string, body: object) => void;
}) {
  const [showAll, setShowAll] = useState(false);
  const camps = account?.campaigns ?? [];
  const shown = showAll ? camps : camps.filter((c) => c.running || c.month_spend > 0);
  const state = !accountId ? ["no account id", "text-muted"] : account?.ok ? ["connected", "text-above"] : account?.missing === "key" ? ["needs a key", "text-viral"] : account ? ["can't read", "text-mega"] : ["not read yet", "text-muted"];
  const writable = true;
  return (
    <section className="rounded-2xl border border-line bg-panel p-4 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="font-semibold">{PLATFORM_NAMES[platform]}</h2>
        <span className={`rounded-full border border-line px-2 py-0.5 text-[11px] ${state[1]}`}>{state[0]}</span>
        {account?.name && <span className="text-xs text-muted">{account.name} · {account.account}</span>}
        {account?.manage_url && <a href={account.manage_url} target="_blank" rel="noreferrer" className="ml-auto text-xs text-rise hover:underline">open in the ads app ↗</a>}
      </div>
      {!accountId && (
        <p className="mt-2 text-muted">No account id yet ({platform === "meta" ? "act_…" : platform === "google" ? "123-456-7890" : "advertiser id"}).{" "}
          <button onClick={() => jump(`acc-${platform}`)} className="rounded border border-line px-2 py-0.5 text-xs text-rise hover:bg-panel-2">Add it →</button>
        </p>
      )}
      {account && !account.ok && accountId && (
        <p className="mt-2 text-muted">{account.error}{" "}
          {(account.missing === "key" || /token|oauth|session|credential/i.test(account.error ?? "")) && (
            <Link href={setupLink(KEY_OF[platform])} className="rounded border border-line px-2 py-0.5 text-xs text-rise hover:bg-panel-2">Set the key on Setup →</Link>
          )}
        </p>
      )}
      {account?.ok && account.note && <p className="mt-2 text-viral">{account.note}</p>}
      {platform === "google" && <p className="mt-1 text-[11px] text-muted">Local Services ads (&quot;Google Guaranteed&quot;, pay per lead) show here too once set up on Google: they live in the same account. Read and changed through the official Google Ads API (login: <code>python -m viral_scout paid auth google</code>). Campaigns on a shared budget can be paused here; their budget is changed in Google Ads, since it moves every campaign on it.</p>}
      {account?.ok && (
        <>
          <p className="mt-2 text-muted">{usd(account.month_spend, 2)} this month · {camps.filter((c) => c.running).length} running of {camps.length} campaigns</p>
          {shown.length > 0 ? (
            <div className="mt-2 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="text-muted">
                  <tr><th className="py-1 pr-3">campaign</th><th className="pr-3">status</th><th className="pr-3">budget</th><th className="pr-3">spent (month)</th><th className="pr-3">{account.result_label ?? "results"}</th><th className="pr-3">cost each</th><th className="pr-3">clicks</th>{local && writable && <th />}</tr>
                </thead>
                <tbody>
                  {shown.map((c) => <Row key={c.id} c={c} platform={platform} local={local && writable} busy={busy} act={act} />)}
                </tbody>
              </table>
            </div>
          ) : <p className="mt-2 text-muted">Nothing running or spent this month.</p>}
          {camps.length > shown.length || showAll ? (
            <button onClick={() => setShowAll(!showAll)} className="mt-2 text-xs text-rise hover:underline">{showAll ? "only running / spending" : `show all ${camps.length}`}</button>
          ) : null}
        </>
      )}
    </section>
  );
}

/** Platforms without an API (Nextdoor, Yelp, Thumbtack…): the owner runs them in their apps and records them here,
 *  so the one monthly cap covers every platform. `paid <p> manual` underneath. */
function ManualCard({ account, local, busy, act }: { account?: Account; local: boolean; busy: string; act: (key: string, body: object) => void }) {
  const [plat, setPlat] = useState("nextdoor");
  const [daily, setDaily] = useState("");
  const [name, setName] = useState("");
  const camps = account?.campaigns ?? [];
  const field = "mt-1 w-full rounded-lg border border-line bg-panel-2 px-2 py-1.5 text-sm text-text";
  const label = (id?: string) => MANUAL_PLATFORMS.find((x) => x.id === id)?.name ?? id ?? "";
  return (
    <section className="rounded-2xl border border-line bg-panel p-4 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="font-semibold">Run by hand: Nextdoor, Yelp, Thumbtack…</h2>
        <span className="rounded-full border border-line px-2 py-0.5 text-[11px] text-muted">no API · counted in the cap</span>
      </div>
      <p className="mt-1 text-[11px] text-muted">
        These platforms only open their ad APIs to approved partners, so you run the ads in their app and record them here.
        Spend this month = the number you enter from the app, else daily budget × days running. Adding one checks the cap
        first, like any launch.
      </p>
      {camps.length > 0 ? (
        <div className="mt-2 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-muted"><tr><th className="py-1 pr-3">campaign</th><th className="pr-3">status</th><th className="pr-3">budget</th><th className="pr-3">spent (month)</th><th className="pr-3">since</th>{local && <th />}</tr></thead>
            <tbody>
              {camps.map((c) => {
                const key = `manual:${c.id}`;
                return (
                  <tr key={c.id} className="border-t border-line">
                    <td className="py-1.5 pr-3">{c.name.replace(/^[^:]+: /, `${label(c.platform)}: `)}</td>
                    <td className={`pr-3 ${c.running ? "text-above" : "text-muted"}`}>{c.running ? "▶ running" : "⏸ stopped"}</td>
                    <td className="pr-3">{c.daily_budget ? `${usd(c.daily_budget, 2)}/day` : "—"}</td>
                    <td className="pr-3">{usd(c.month_spend, 2)} <span className="text-muted">{c.spend_reported ? "(from the app)" : "(estimate)"}</span></td>
                    <td className="pr-3">{c.start}</td>
                    {local && (
                      <td className="whitespace-nowrap text-right">
                        <button disabled={!!busy} className="rounded border border-line px-2 py-0.5 hover:bg-panel-2 disabled:opacity-40"
                          onClick={() => {
                            const v = window.prompt(`What did "${c.name}" spend this month? (USD, from the ${label(c.platform)} app)`, String(c.month_spend));
                            if (v) act(key, { action: "manual-spent", campaign: c.id, usd: Number(v) });
                          }}>{busy === key ? "…" : "Spent…"}</button>
                        {c.running && (
                          <button disabled={!!busy} className="ml-1 rounded border border-line px-2 py-0.5 hover:bg-panel-2 disabled:opacity-40"
                            title="Stop it in the app too" onClick={() => act(key, { action: "manual-stop", campaign: c.id })}>Stopped</button>
                        )}
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : <p className="mt-2 text-muted">Nothing recorded yet.</p>}
      {local && (
        <div className="mt-3 grid gap-2 sm:grid-cols-[1fr_8rem_2fr_auto] sm:items-end">
          <label className="text-xs text-muted">Platform
            <select className={field} value={plat} onChange={(e) => setPlat(e.target.value)}>
              {MANUAL_PLATFORMS.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
            </select>
          </label>
          <label className="text-xs text-muted">Daily budget (USD)<input type="number" min={1} className={field} value={daily} onChange={(e) => setDaily(e.target.value)} /></label>
          <label className="text-xs text-muted">Name (what it targets)<input className={field} value={name} placeholder="e.g. 4 towns, homeowners 30+" onChange={(e) => setName(e.target.value)} /></label>
          <button disabled={!!busy || !(Number(daily) > 0) || !name.trim()}
            onClick={() => act("manual-add", { action: "manual-add", platform: plat, usd: Number(daily), name: name.trim() })}
            className="rounded-lg border border-line px-3 py-1.5 hover:bg-panel-2 disabled:opacity-40">{busy === "manual-add" ? "Checking the cap…" : "Record"}</button>
        </div>
      )}
      <ul className="mt-3 space-y-0.5 text-[11px] text-muted">
        {MANUAL_PLATFORMS.filter((x) => x.id !== "other").map((x) => <li key={x.id}><span className="text-text">{x.name}</span>: {x.why}</li>)}
      </ul>
    </section>
  );
}

function Row({ c, platform, local, busy, act }: { c: Campaign; platform: PaidPlatform; local: boolean; busy: string; act: (key: string, body: object) => void }) {
  const key = `${platform}:${c.id}`;
  const [open, setOpen] = useState(false);
  const stages = useContext(StagesCtx);
  const ads = c.ads ?? [];
  const budget = c.daily_budget ? `${usd(c.daily_budget, 2)}/day` : c.budget_remaining ? `${usd(c.budget_remaining, 2)} left` : "—";
  return (
    <>
    <tr className="border-t border-line">
      <td className="py-1.5 pr-3">
        {ads.length ? (
          <button onClick={() => setOpen(!open)} className="text-left hover:underline" title="Show each ad with its numbers">
            <span className="text-muted">{open ? "▾" : "▸"}</span> {c.name} <span className="text-muted">· {ads.length} ad{ads.length > 1 ? "s" : ""}</span>
          </button>
        ) : c.name}
        <StageTag c={c} overrides={stages} />
      </td>
      <td className={`pr-3 ${c.running ? "text-above" : "text-muted"}`}>{c.running ? "▶ running" : `⏸ ${c.status.toLowerCase()}`}</td>
      <td className="pr-3 whitespace-nowrap">{budget}{c.budget_level !== "campaign" && c.daily_budget ? <span className="text-muted"> ({c.budget_level}s)</span> : null}</td>
      <td className="pr-3">{usd(c.month_spend, 2)}</td>
      <td className="pr-3 whitespace-nowrap">
        {c.results ?? (c.month_spend > 0 ? 0 : "—")}
        {c.objective === "OUTCOME_TRAFFIC" && (
          <span className="text-muted" title="This campaign optimizes for landing page views, not leads: texts and calls only show here once they're logged in the CRM">
            {" "}· {(c.landing_page_views ?? 0).toLocaleString("en-US")} page views
          </span>
        )}
      </td>
      <td className="pr-3">{usd(c.cost_per_result, 2)}</td>
      <td className="pr-3">{c.clicks.toLocaleString("en-US")}</td>
      {local && (
        <td className="whitespace-nowrap text-right">
          {c.running ? (
            <button disabled={!!busy} onClick={() => act(key, { action: "pause", platform, campaign: c.id })}
              className="rounded border border-line px-2 py-0.5 hover:bg-panel-2 disabled:opacity-40">{busy === key ? "…" : "Pause"}</button>
          ) : (
            <button disabled={!!busy} onClick={() => act(key, { action: "resume", platform, campaign: c.id })}
              title="Only if the month stays under the cap" className="rounded border border-line px-2 py-0.5 hover:bg-panel-2 disabled:opacity-40">{busy === key ? "…" : "Resume"}</button>
          )}
          {c.budget_level === "campaign" && c.daily_budget != null && (
            <button disabled={!!busy} className="ml-1 rounded border border-line px-2 py-0.5 hover:bg-panel-2 disabled:opacity-40"
              onClick={() => {
                const v = window.prompt(`New daily budget for "${c.name}" (USD). Refused if the month would go over the cap.`, String(c.daily_budget));
                if (v) act(key, { action: "budget", platform, campaign: c.id, usd: Number(v) });
              }}>Budget</button>
          )}
        </td>
      )}
    </tr>
    {open && ads.length > 0 && (
      <tr className="border-t border-line bg-panel-2/40">
        <td colSpan={local ? 8 : 7} className="p-3"><Rates c={c} ads={ads} /><AdsDetail c={c} ads={ads} /></td>
      </tr>
    )}
    </>
  );
}

const n = (v: number | null | undefined) => (v == null ? "—" : v.toLocaleString("en-US"));

/** Pacing ("hand on the pulse"): yesterday and the month to date against the plan, from the last pull
 *  (viral_scout/paid/pacing.py; the plan comes from the site's monthly revenue goal and paid.economics). */
const TILE: Record<string, { box: string; text: string; bar: string }> = {
  rise: { box: "border-rise bg-rise/10", text: "text-rise", bar: "bg-rise" },
  above: { box: "border-above bg-above/10", text: "text-above", bar: "bg-above" },
  accent: { box: "border-accent bg-accent/10", text: "text-accent", bar: "bg-accent" },
  violet: { box: "border-[#b48cff] bg-[#b48cff]/10", text: "text-[#b48cff]", bar: "bg-[#b48cff]" },
  viral: { box: "border-viral bg-viral/10", text: "text-viral", bar: "bg-viral" },
  mega: { box: "border-mega bg-mega/10", text: "text-mega", bar: "bg-mega" },
};

function PacingCard({ p }: { p: Pacing }) {
  const y = p.yesterday, m = p.mtd, pt = p.plan_to_date, pl = p.plan;
  const share = p.days_gone / p.days_in_month;
  const fmt = (v: number | null | undefined, money = false) =>
    v == null ? "—" : money ? usd(v, v < 100 ? 2 : 0) : v.toLocaleString("en-US", { maximumFractionDigits: 1 });
  // On pace = at or above the plan to date (spend: at or below). Colour: green on pace, amber 50-99%, red under 50%.
  const tone = (have: number, want: number | null | undefined, lowerIsBetter = false) => {
    if (!want) return "rise";
    const r = lowerIsBetter ? want / Math.max(have, 0.01) : have / want;
    return r >= 1 ? "above" : r >= 0.5 ? "viral" : "mega";
  };
  const rows: { k: string; have: number; want?: number | null; month?: number | null; money?: boolean; lower?: boolean }[] = [
    { k: "Spend", have: m.spend, want: pt.spend, month: pl.spend, money: true, lower: true },
    { k: "Leads", have: m.leads, want: pt.leads, month: pl.leads },
    { k: "Sales", have: m.sales, want: pt.sales, month: pl.sales },
    { k: "Sales $", have: m.sales_usd, want: pt.revenue_usd, month: pl.revenue_usd, money: true },
  ];
  const max = Math.max(1, ...p.days.map((d) => d.spend));
  return (
    <section className="rounded-2xl border border-line bg-panel p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="font-semibold">Pacing <span className="text-sm font-normal text-muted">· hand on the pulse</span></h2>
        <span className="text-[11px] text-muted">yesterday = {p.date} · day {p.days_gone} of {p.days_in_month} · updated each pull, sent to Telegram each morning</span>
      </div>

      <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-6">
        {[
          { k: "Spend", v: fmt(y.spend, true), c: "rise" },
          { k: "Leads", v: fmt(y.leads), c: "above" },
          { k: "Cost per lead", v: fmt(y.cpl, true), c: "accent" },
          { k: "Conversion", v: y.conversion == null ? "—" : `${(y.conversion * 100).toFixed(1)}%`, c: "violet", sub: `${y.visitors} visitors` },
          { k: "Sales", v: fmt(y.sales), c: "viral" },
          { k: "Sales $", v: fmt(y.sales_usd, true), c: "mega" },
        ].map((t) => (
          <div key={t.k} className={`rounded-lg border-t-2 ${TILE[t.c].box} px-3 py-2`}>
            <div className="text-[10px] uppercase tracking-wide text-muted">{t.k} · yesterday</div>
            <div className={`text-xl font-bold leading-tight ${TILE[t.c].text}`}>{t.v}</div>
            {t.sub && <div className="text-[10px] text-muted">{t.sub}</div>}
          </div>
        ))}
      </div>

      <div className="mt-4 text-[11px] uppercase tracking-wide text-muted">Month to date vs plan</div>
      <div className="mt-1 space-y-2">
        {rows.map((r) => {
          const t = tone(r.have, r.want, r.lower);
          const of = r.month ? Math.min(100, (r.have / r.month) * 100) : 0;
          return (
            <div key={r.k} className="grid grid-cols-[6rem_1fr_auto] items-center gap-3 text-sm">
              <span className="text-muted">{r.k}</span>
              <div className="relative h-3 overflow-hidden rounded-full bg-panel-2" title={r.month ? `month plan ${fmt(r.month, r.money)}` : ""}>
                <div className={`h-full rounded-full ${TILE[t].bar}`} style={{ width: `${Math.max(of, r.have ? 2 : 0)}%` }} />
                <div className="absolute inset-y-0 w-0.5 bg-text/70" style={{ left: `${share * 100}%` }} title="where the plan says we should be today" />
              </div>
              <span className="whitespace-nowrap text-right">
                <span className={`font-semibold ${TILE[t].text}`}>{fmt(r.have, r.money)}</span>
                <span className="text-muted"> / {fmt(r.want, r.money)} to date · {fmt(r.month, r.money)} month</span>
              </span>
            </div>
          );
        })}
      </div>
      <p className="mt-2 text-[11px] text-muted">
        Cost per lead {fmt(m.cpl, true)} · conversion {m.conversion == null ? "—" : `${(m.conversion * 100).toFixed(1)}%`} ({m.visitors} visitors → {m.leads} leads
        {m.ad_leads ? `, ${m.ad_leads} from Meta ads` : ""}). The white tick is where the plan says we should be today; green = on pace, amber = half way, red = behind.
        Plan: {fmt(pl.revenue_usd, true)}/month goal ÷ average job = {fmt(pl.sales)} sales ÷ close rate = {fmt(pl.leads)} leads; spend = the cap.
      </p>

      <div className="mt-3 flex h-16 items-end gap-1" aria-label="spend and leads per day">
        {p.days.map((d) => (
          <div key={d.date} className="flex flex-1 flex-col items-center justify-end gap-0.5" title={`${d.date}: ${usd(d.spend, 2)} spent, ${d.leads} leads, ${d.visitors} visitors, ${d.sales} sales`}>
            {d.leads > 0 && <span className="text-[10px] font-semibold text-above">{d.leads}</span>}
            <div className="w-full max-w-6 rounded-t bg-rise/70" style={{ height: `${Math.max(2, (d.spend / max) * 44)}px` }} />
            <span className="text-[9px] text-muted">{d.date.slice(8)}</span>
          </div>
        ))}
      </div>
      {p.notes.length > 0 && <p className="mt-2 text-[11px] text-mega">{p.notes.join(" · ")}</p>}
    </section>
  );
}

const EconCtx = createContext<Economics>({});
const StagesCtx = createContext<Record<string, FunnelStage>>({});
const pct = (a: number | null | undefined, b: number | null | undefined) => (a != null && b ? `${((a / b) * 100).toFixed(1)}%` : "—");
const TYPICAL_LEAD_RATE = 0.05;   // a local-service landing page turns roughly 2-10% of visitors into a text, call or form

type Verdict = "good" | "ok" | "bad" | "early" | "";
const PILL: Record<Verdict, string> = {
  good: "bg-above/15 text-above ring-above/40", ok: "bg-viral/15 text-viral ring-viral/40", bad: "bg-mega/15 text-mega ring-mega/40",
  early: "bg-panel-2 text-muted ring-line", "": "bg-rise/10 text-rise ring-rise/30",
};
const VERDICT_WORD: Record<Verdict, string> = { good: "good", ok: "ok", bad: "weak", early: "too early", "": "" };
/** One colour per funnel stage, so each row shows which step of the funnel it measures. */
type Stage = "see" | "click" | "visit" | "lead" | "money";
const STAGE: Record<Stage, { label: string; text: string; border: string; bg: string }> = {
  see: { label: "seen", text: "text-rise", border: "border-rise", bg: "bg-rise/10" },
  click: { label: "clicked", text: "text-viral", border: "border-viral", bg: "bg-viral/10" },
  visit: { label: "on the site", text: "text-[#b48cff]", border: "border-[#b48cff]", bg: "bg-[#b48cff]/10" },
  lead: { label: "lead", text: "text-above", border: "border-above", bg: "bg-above/10" },
  money: { label: "money", text: "text-mega", border: "border-mega", bg: "bg-mega/10" },
};

/** The campaign's funnel as rates and formulas, with rough benchmarks for a small local-service Meta campaign
 *  (these are rules of thumb, not Meta's numbers) and the break-even maths from the profile's paid.economics. */
function Rates({ c, ads }: { c: Campaign; ads: AdRow[] }) {
  const e = useContext(EconCtx);
  const spend = c.month_spend, imp = c.impressions, clicks = c.clicks;
  const lpv = c.landing_page_views ?? ads.reduce((s, a) => s + (a.landing_page_views ?? 0), 0);
  const reach = ads.reduce((s, a) => s + a.reach, 0);
  const leads = c.results ?? 0;
  const early = imp < 1000;
  const ctr = imp ? clicks / imp : null, cpc = clicks ? spend / clicks : null, cpm = imp ? (spend / imp) * 1000 : null;
  const land = clicks ? lpv / clicks : null, cplpv = lpv ? spend / lpv : null;
  const leadRate = lpv ? leads / lpv : null, cpl = leads ? spend / leads : null;
  const freq = reach ? imp / reach : null;
  const breakEven = e.job_value_usd && e.margin && e.close_rate ? e.job_value_usd * e.margin * e.close_rate : null;
  const usedRate = leadRate && leads >= 3 ? leadRate : TYPICAL_LEAD_RATE;
  const maxCpc = breakEven ? breakEven * usedRate * (land ?? 0.8) : null;
  const expected = lpv * TYPICAL_LEAD_RATE;
  // Jobs and profit are estimates from paid.economics until the CRM reports real jobs.
  const jobs = e.close_rate ? leads * e.close_rate : null;
  const cpa = jobs ? spend / jobs : null;                                   // cost per acquisition = per paid job
  const profit = breakEven != null ? leads * breakEven : null;             // leads × job value × margin × close rate
  const roi = profit != null && spend ? (profit - spend) / spend : null;   // (profit − spend) ÷ spend
  const ROI_GREAT = 2;                                                     // 200%+ = great (owner, 2026-12-02)
  const cplForGreat = breakEven ? breakEven / (1 + ROI_GREAT) : null;     // the CPL that gives ROI 200%
  // Unit economics: LTV = (AVP − VC × AVP) × orders per customer; CAC = marketing spend ÷ new customers; 3:1 is healthy.
  const orders = e.orders_per_customer || 1;
  const ltv = e.job_value_usd && e.margin ? e.job_value_usd * e.margin * orders : null;
  const cac = cpa;                                                          // customers = paid jobs here
  const ltvCac = ltv && cac ? ltv / cac : null;
  const revenue = jobs != null && e.job_value_usd ? jobs * e.job_value_usd : null;
  const gross = revenue != null && e.margin ? revenue * e.margin : null;
  const roiVerdict: Verdict = roi == null ? "" : leads === 0 && early ? "early" : roi >= ROI_GREAT ? "good" : roi >= 0 ? "ok" : "bad";
  const v = (x: number | null, good: (x: number) => boolean, bad: (x: number) => boolean): Verdict =>
    x == null ? "" : early ? "early" : good(x) ? "good" : bad(x) ? "bad" : "ok";

  const rows: { name: string; f: string; val: string; bench: string; verdict: Verdict; why: string; stage: Stage }[] = [
    { stage: "click", name: "Click rate (CTR)", f: "link clicks ÷ impressions", val: pct(clicks, imp), bench: "1–2% is typical",
      verdict: v(ctr, (x) => x >= 0.015, (x) => x < 0.008), why: "Does the picture and first line stop the scroll? Low = change the creative." },
    { stage: "click", name: "Cost per click (CPC)", f: "spend ÷ link clicks", val: usd(cpc, 2), bench: "$1–2 is typical",
      verdict: v(cpc, (x) => x <= 1, (x) => x > (maxCpc ?? 3)), why: maxCpc ? `Above ${usd(maxCpc, 2)} a click loses money at your numbers (max CPC below).` : "What each visitor costs you." },
    { stage: "see", name: "Cost per 1,000 views (CPM)", f: "spend ÷ impressions × 1,000", val: usd(cpm, 2), bench: "$10–25 locally",
      verdict: v(cpm, (x) => x <= 15, (x) => x > 30), why: "The price of the audience. High = small or competitive audience; not fixed by the creative." },
    { stage: "see", name: "Frequency", f: "impressions ÷ reach", val: freq ? freq.toFixed(2) : "—", bench: "under 3",
      verdict: freq == null ? "" : freq > 3 ? "bad" : "good", why: "How often the same person saw it. Above 3, people tune out and the click rate drops." },
    { stage: "visit", name: "Landing rate", f: "page views ÷ link clicks", val: pct(lpv, clicks), bench: "70%+",
      verdict: v(land, (x) => x >= 0.7, (x) => x < 0.5), why: "Clickers who waited for the page to load. Low = slow page or accidental clicks." },
    { stage: "visit", name: "Cost per page view", f: "spend ÷ page views", val: usd(cplpv, 2), bench: "$1–3",
      verdict: v(cplpv, (x) => x <= 1.5, (x) => x > 4), why: "What a real visitor on your site costs." },
    { stage: "lead", name: "Lead rate", f: "leads ÷ page views", val: pct(leads, lpv), bench: "2–10%",
      verdict: lpv < 20 ? "early" : v(leadRate, (x) => x >= 0.05, (x) => x < 0.02), why: "Does the page turn visitors into texts, calls or forms? Low = fix the page or offer, not the ad. Texts count only once logged in the CRM." },
    { stage: "lead", name: "Cost per lead (CPL)", f: "spend ÷ leads", val: cpl ? usd(cpl, 2) : leads ? "—" : "no leads yet", bench: breakEven ? `under ${usd(breakEven, 0)} (break-even)` : "$20–60 for handyman work",
      verdict: cpl == null ? "" : breakEven ? (cpl <= breakEven ? "good" : "bad") : "", why: "The number that matters: what one enquiry costs." },
  ];
  if (breakEven) rows.push(
    { stage: "money", name: "Break-even cost per lead", f: "job value × margin × close rate", val: usd(breakEven, 2),
      bench: `${usd(e.job_value_usd!, 0)} × ${Math.round(e.margin! * 100)}% × ${Math.round(e.close_rate! * 100)}%`, verdict: "",
      why: "The most a lead can cost before the ad loses money on the first job." },
    { stage: "money", name: "Max cost per click", f: "break-even CPL × lead rate × landing rate", val: usd(maxCpc, 2),
      bench: leads >= 3 ? "your lead rate" : `assumes a ${TYPICAL_LEAD_RATE * 100}% lead rate`, verdict: "",
      why: "Pay more than this per click and the ad can't pay for itself." },
  );
  if (breakEven) rows.push({ stage: "money", name: "Return on ad spend (ROAS)", f: "(leads × close rate × job value) ÷ spend",
    val: spend ? `${((leads * e.close_rate! * e.job_value_usd!) / spend).toFixed(1)}×` : "—", bench: `${(1 / (e.margin || 1)).toFixed(1)}× = break-even`,
    verdict: "", why: `Expected revenue per $1 spent. With a ${Math.round(e.margin! * 100)}% margin it needs ${(1 / e.margin!).toFixed(1)}× to break even.` });

  if (breakEven) rows.push(
    { stage: "money", name: "CPA (cost per job)", f: "spend ÷ paid jobs (leads × close rate)", val: cpa ? usd(cpa, 2) : "no jobs yet",
      bench: `under ${usd(e.job_value_usd! * e.margin!, 0)} (profit per job)`, verdict: cpa == null ? (early ? "early" : "") : cpa <= e.job_value_usd! * e.margin! ? "good" : "bad",
      why: "What one paying customer costs. Jobs are estimated from the close rate until the CRM reports real ones." },
    { stage: "money", name: "ROI", f: "(profit − spend) ÷ spend", val: roi == null ? "—" : `${Math.round(roi * 100)}%`,
      bench: "200%+ = great · 0% = break-even", verdict: roiVerdict,
      why: `Profit per $1 spent. ROI 200% needs a lead under ${usd(cplForGreat, 2)}.` },
  );
  const order: Stage[] = ["see", "click", "visit", "lead", "money"];
  rows.sort((a, b) => order.indexOf(a.stage) - order.indexOf(b.stage));
  const funnel: { stage: Stage; label: string; value: number; rate: string | null }[] = [
    { stage: "see", label: "impressions", value: imp, rate: null },
    { stage: "click", label: "link clicks", value: clicks, rate: pct(clicks, imp) },
    { stage: "visit", label: "page views", value: lpv, rate: pct(lpv, clicks) },
    { stage: "lead", label: "leads", value: leads, rate: lpv ? pct(leads, lpv) : null },
  ];
  return (
    <div className="mb-3 rounded-xl border border-line bg-panel p-3">
      <div className="mb-2 font-medium">Rates and formulas</div>
      <div className="mb-3 grid grid-cols-2 gap-2 sm:grid-cols-5">
        {[
          { k: "Leads", v: n(leads), sub: `${usd(spend, 2)} spent`, tone: leads ? "good" : early ? "early" : "bad" },
          { k: "Cost per lead", v: cpl ? usd(cpl, 2) : "—", sub: cplForGreat ? `≤ ${usd(cplForGreat, 2)} for ROI 200%` : "spend ÷ leads",
            tone: cpl == null ? (early ? "early" : "") : cplForGreat && cpl <= cplForGreat ? "good" : breakEven && cpl <= breakEven ? "ok" : "bad" },
          { k: "CTR", v: pct(clicks, imp), sub: "link clicks ÷ impressions", tone: v(ctr, (x) => x >= 0.015, (x) => x < 0.008) },
          { k: "CPA", v: cpa ? usd(cpa, 2) : "—", sub: "spend ÷ paid jobs (est.)", tone: rows.find((r) => r.name.startsWith("CPA"))?.verdict ?? "" },
          { k: "ROI", v: roi == null ? "—" : `${Math.round(roi * 100)}%`, sub: "200%+ = great", tone: roiVerdict },
        ].map((t) => (
          <div key={t.k} className={`rounded-lg px-3 py-2 ring-1 ${PILL[t.tone as Verdict]}`}>
            <div className="text-[10px] uppercase tracking-wide opacity-80">{t.k}</div>
            <div className="text-xl font-bold leading-tight">{t.v}</div>
            <div className="text-[10px] text-muted">{t.sub}</div>
          </div>
        ))}
      </div>
      {ltv != null && (
        <div className="mb-3 rounded-lg border border-line bg-panel-2/40 p-2">
          <div className="mb-1.5 text-[11px] text-muted">
            Unit economics, per customer: does one customer earn more than they cost? LTV = (average job − variable costs) × jobs per customer;
            CAC = marketing spend ÷ new customers. LTV : CAC of 3 : 1 is healthy (the same as ROI 200% on the lifetime).
          </div>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
            {[
              { k: "LTV", v: usd(ltv, 0), sub: `${usd(e.job_value_usd!, 0)} × ${Math.round(e.margin! * 100)}% × ${orders} jobs`, tone: "" },
              { k: "CAC", v: cac ? usd(cac, 2) : "—", sub: `≤ ${usd(ltv / 3, 0)} for 3 : 1`,
                tone: cac == null ? (early ? "early" : "") : cac <= ltv / 3 ? "good" : cac <= ltv ? "ok" : "bad" },
              { k: "LTV : CAC", v: ltvCac ? `${ltvCac.toFixed(1)} : 1` : "—", sub: "3 : 1 = good · under 1 = loss",
                tone: ltvCac == null ? (early ? "early" : "") : ltvCac >= 3 ? "good" : ltvCac >= 1 ? "ok" : "bad" },
              { k: "Revenue", v: usd(revenue, 0), sub: "paid jobs × average job (est.)", tone: "" },
              { k: "Gross profit", v: usd(gross, 0), sub: "revenue − variable costs", tone: gross != null && gross > spend ? "good" : "" },
            ].map((t) => (
              <div key={t.k} className={`rounded-lg px-3 py-1.5 ring-1 ${PILL[t.tone as Verdict]}`}>
                <div className="text-[10px] uppercase tracking-wide opacity-80">{t.k}</div>
                <div className="text-lg font-bold leading-tight">{t.v}</div>
                <div className="text-[10px] text-muted">{t.sub}</div>
              </div>
            ))}
          </div>
        </div>
      )}
      <div className="mb-3 flex flex-wrap items-stretch gap-1.5">
        {funnel.map((f, i) => (
          <div key={f.stage} className="flex items-center gap-1.5">
            {i > 0 && <span className="text-[11px] text-muted">→{f.rate ? <span className={`ml-0.5 ${STAGE[f.stage].text}`}>{f.rate}</span> : null}→</span>}
            <div className={`min-w-24 rounded-lg border-t-2 ${STAGE[f.stage].border} ${STAGE[f.stage].bg} px-3 py-1.5`}>
              <div className={`text-lg font-semibold leading-tight ${STAGE[f.stage].text}`}>{n(f.value)}</div>
              <div className="text-[10px] uppercase tracking-wide text-muted">{f.label}</div>
            </div>
          </div>
        ))}
        <div className="flex items-center gap-1.5">
          <span className="text-[11px] text-muted">→</span>
          <div className={`min-w-24 rounded-lg border-t-2 ${STAGE.money.border} ${STAGE.money.bg} px-3 py-1.5`}>
            <div className={`text-lg font-semibold leading-tight ${STAGE.money.text}`}>{usd(spend, 2)}</div>
            <div className="text-[10px] uppercase tracking-wide text-muted">spent{breakEven ? ` · break-even ${usd(breakEven, 0)}/lead` : ""}</div>
          </div>
        </div>
      </div>
      <p className="mb-2 text-[11px] text-muted">
        The funnel: impressions → clicks → page views → leads → jobs. Benchmarks are rough rules of thumb for a small local-service Meta campaign.
        {early ? ` Under 1,000 impressions (${n(imp)} so far) the rates swing a lot: grey = too early to judge; green / amber / red once there's enough data.` : " Green = good, amber = ok, red = weak; blue = a calculated limit."}
        {lpv > 0 && leads === 0 ? ` At a typical ${TYPICAL_LEAD_RATE * 100}% lead rate, ${n(lpv)} page views would bring ~${expected.toFixed(1)} leads, so 0 so far is ${expected < 1 ? "normal" : "below par"}.` : ""}
        {breakEven ? "" : " Add paid.economics (job_value_usd, margin, close_rate) to the profile for break-even maths."}
      </p>
      <table className="w-full text-[11px]">
        <thead className="text-left text-muted"><tr><th className="pr-3 font-normal">rate</th><th className="pr-3 font-normal">formula</th><th className="pr-3 text-right font-normal">now</th><th className="pr-3 font-normal">benchmark</th><th className="font-normal">what it tells you</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.name} className="border-t border-line align-top">
              <td className={`border-l-2 ${STAGE[r.stage].border} py-1 pl-2 pr-3 whitespace-nowrap`}>
                {r.name}<div className={`text-[10px] ${STAGE[r.stage].text}`}>{STAGE[r.stage].label}</div>
              </td>
              <td className="pr-3 text-muted">{r.f}</td>
              <td className="pr-3 py-1 text-right whitespace-nowrap">
                <span className={`inline-block rounded-full px-2 py-0.5 font-semibold ring-1 ${PILL[r.verdict]}`}>{r.val}</span>
                {VERDICT_WORD[r.verdict] && <div className="mt-0.5 text-[10px] text-muted">{VERDICT_WORD[r.verdict]}</div>}
              </td>
              <td className="pr-3 text-muted">{r.bench}</td>
              <td className="text-muted">{r.why}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** The drill-down of one campaign: every ad with its creative and this month's numbers (from the last pull). */
function AdsDetail({ c, ads }: { c: Campaign; ads: AdRow[] }) {
  const linkCtr = (a: AdRow) => (a.impressions ? a.link_clicks / a.impressions : 0);   // Meta's ctr counts every click (likes, "see more")
  const best = Math.max(...ads.map((a) => (a.impressions >= 300 ? linkCtr(a) : 0)));
  return (
    <div>
      <p className="mb-2 text-[11px] text-muted">
        {c.start ? `Started ${c.start.slice(0, 10)}` : ""}{c.stop ? ` · ends ${c.stop.slice(0, 10)}` : ""} · numbers are this month, from the last pull
        (Read again to refresh). Click rate = link clicks ÷ impressions. An ad with under half the best click rate after ~1,000 impressions is a candidate to pause.
      </p>
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {ads.map((a) => {
          const weak = a.impressions >= 1000 && best > 0 && linkCtr(a) < best / 2;
          return (
            <div key={a.id} className={`rounded-xl border bg-panel p-3 ${weak ? "border-mega/50" : "border-line"}`}>
              <div className="flex gap-3">
                {a.image ? <img src={a.image} alt="" className="h-24 w-20 flex-none rounded object-cover" /> : <div className="h-24 w-20 flex-none rounded bg-panel-2" />}
                <div className="min-w-0">
                  <div className="truncate font-medium" title={a.name}>{a.title || a.name}</div>
                  <div className={`text-[11px] ${a.running ? "text-above" : "text-muted"}`}>{a.running ? "▶ running" : `⏸ ${(a.status || "").toLowerCase().replace(/_/g, " ")}`}{weak ? <span className="text-mega"> · weak click rate</span> : null}</div>
                  {a.body && <p className="mt-1 line-clamp-3 text-[11px] text-muted" title={a.body}>{a.body}</p>}
                </div>
              </div>
              <table className="mt-2 w-full text-[11px]">
                <tbody>
                  <tr><td className="text-muted">spent</td><td className="text-right">{usd(a.spend, 2)}</td><td className="pl-3 text-muted">impressions</td><td className="text-right">{n(a.impressions)}</td></tr>
                  <tr><td className="text-muted">reach</td><td className="text-right">{n(a.reach)}</td><td className="pl-3 text-muted">frequency</td><td className="text-right">{a.frequency || "—"}</td></tr>
                  <tr><td className="text-muted">link clicks</td><td className="text-right">{n(a.link_clicks)}</td><td className="pl-3 text-muted">click rate</td><td className="text-right">{pct(a.link_clicks, a.impressions)}</td></tr>
                  <tr><td className="text-muted">cost / click</td><td className="text-right">{usd(a.cpc, 2)}</td><td className="pl-3 text-muted">cost / 1,000 views</td><td className="text-right">{usd(a.cpm, 2)}</td></tr>
                  <tr><td className="text-muted" title="page views ÷ link clicks: how many clickers waited for the page to load">landing rate</td><td className="text-right">{pct(a.landing_page_views, a.link_clicks)}</td><td className="pl-3 text-muted" title="spend ÷ page views">cost / page view</td><td className="text-right">{a.landing_page_views ? usd(a.spend / a.landing_page_views, 2) : "—"}</td></tr>
                  <tr><td className="text-muted">page views</td><td className="text-right">{n(a.landing_page_views)}</td><td className="pl-3 text-muted">leads</td><td className="text-right">{a.results ?? (a.spend > 0 ? 0 : "—")}{a.cost_per_result ? ` · ${usd(a.cost_per_result, 2)} each` : ""}</td></tr>
                </tbody>
              </table>
              {a.manage_url && <a href={a.manage_url} target="_blank" rel="noreferrer" className="mt-2 inline-block text-[11px] text-rise hover:underline">open this ad in Ads Manager ↗</a>}
            </div>
          );
        })}
      </div>
    </div>
  );
}

function BriefForm({ paid, local }: { paid: Paid; local: boolean }) {
  const router = useRouter();
  const [b, setB] = useState<Brief>(paid.brief);
  const [cap, setCap] = useState(String(paid.cap || ""));
  const [acc, setAcc] = useState<Partial<Record<PaidPlatform, string>>>(paid.accounts);
  const [plats, setPlats] = useState<PaidPlatform[]>(paid.platforms);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<Msg>(null);
  const field = "w-full rounded-lg border border-line bg-panel-2 px-2 py-1.5 text-sm";

  async function save() {
    setSaving(true);
    setMsg(null);
    const g = await fetch(`/api/profile?profile=${encodeURIComponent(paid.profile)}`).then((r) => r.json()).catch(() => ({}));
    const set: Record<string, unknown> = { "paid.monthly_cap_usd": Number(cap || 0), "paid.platforms": plats };
    for (const k of ["goal", "geo", "audience", "offer", "landing", "notes"] as const) if ((b[k] ?? "") !== (paid.brief[k] ?? "")) set[`paid.brief.${k}`] = b[k] ?? "";
    if (b.daily_budget_usd !== paid.brief.daily_budget_usd) set["paid.brief.daily_budget_usd"] = Number(b.daily_budget_usd || 0);
    for (const k of ["meta", "google", "tiktok"] as const) if ((acc[k] ?? "") !== (paid.accounts[k] ?? "")) set[`paid.accounts.${k}`] = (acc[k] ?? "").trim();
    const r = await fetch("/api/profile", { method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ profile: paid.profile, base: g.base, set }) }).then((x) => x.json()).catch(() => ({ ok: false, error: "request failed" }));
    setSaving(false);
    setMsg({ ok: r.ok, text: r.ok ? `Saved (${(r.changed ?? []).length} changes).` : String(r.error ?? "failed") });
    if (r.ok) router.refresh();
  }

  return (
    <section id="brief" className="rounded-2xl border border-line bg-panel p-4 text-sm">
      <h2 className="mb-1 font-semibold">Brief, cap and accounts</h2>
      <p className="mb-3 text-muted">What Claude starts from: goal, budget, area, audience. Saved in this business&apos;s profile (<code>paid:</code>).</p>
      <fieldset disabled={!local} className="grid gap-3 sm:grid-cols-2">
        <label>Goal<select id="brief-goal" className={field} value={b.goal ?? ""} onChange={(e) => setB({ ...b, goal: e.target.value })}>
          <option value="">—</option>{GOALS.map((g) => <option key={g}>{g}</option>)}</select></label>
        <label>Daily budget per campaign (USD)<input id="brief-budget" type="number" min={1} className={field} value={b.daily_budget_usd ?? ""} onChange={(e) => setB({ ...b, daily_budget_usd: Number(e.target.value) })} /></label>
        <label>Area (geo)<input id="brief-geo" className={field} value={b.geo ?? ""} placeholder="Chicago metro, 25 mi around 60601" onChange={(e) => setB({ ...b, geo: e.target.value })} /></label>
        <label>Offer<input className={field} value={b.offer ?? ""} placeholder="free outage checklist" onChange={(e) => setB({ ...b, offer: e.target.value })} /></label>
        <label className="sm:col-span-2">Audience<textarea id="brief-audience" rows={2} className={field} value={b.audience ?? ""} placeholder="homeowners 35–65 who lost power last winter" onChange={(e) => setB({ ...b, audience: e.target.value })} /></label>
        <label>Landing page<input className={field} value={b.landing ?? ""} placeholder="https://…" onChange={(e) => setB({ ...b, landing: e.target.value })} /></label>
        <label>Notes for Claude<input className={field} value={b.notes ?? ""} placeholder="never mention prices" onChange={(e) => setB({ ...b, notes: e.target.value })} /></label>
        <label>Monthly cap, all platforms (USD)<input id="brief-cap" type="number" min={0} className={field} value={cap} placeholder="0 = nothing may start" onChange={(e) => setCap(e.target.value)} /></label>
        <div>Platforms
          <div className="mt-1 flex gap-3">{(["meta", "google", "tiktok"] as const).map((pl) => (
            <label key={pl} className="flex items-center gap-1"><input type="checkbox" checked={plats.includes(pl)}
              onChange={(e) => setPlats(e.target.checked ? [...plats, pl] : plats.filter((x) => x !== pl))} />{pl}</label>))}</div>
        </div>
        {(["meta", "google", "tiktok"] as const).map((pl) => (
          <label key={pl}>{PLATFORM_NAMES[pl]} account id<input id={`acc-${pl}`} className={field} value={acc[pl] ?? ""} onChange={(e) => setAcc({ ...acc, [pl]: e.target.value })}
            placeholder={pl === "meta" ? "act_1234567890" : pl === "google" ? "123-456-7890" : "7000000000000000000"} /></label>
        ))}
      </fieldset>
      {local && (
        <div className="mt-3 flex items-center gap-3">
          <button disabled={saving} onClick={save} className="rounded-lg border border-accent/60 px-3 py-1.5 text-accent hover:bg-accent/10 disabled:opacity-40">{saving ? "Saving…" : "Save"}</button>
          {msg && <span className={msg.ok ? "text-above" : "text-mega"}>{msg.text}</span>}
        </div>
      )}
    </section>
  );
}
