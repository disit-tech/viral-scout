"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { Fragment, createContext, useContext, useEffect, useRef, useState } from "react";
import { flashId } from "@/lib/flash";
import { adStatus, ago, stale, when } from "@/lib/format";
import { StageSplit, StageTag } from "@/components/PaidFunnel";
import RetentionChart from "@/components/perf/RetentionChart";
import { MANUAL_PLATFORMS, PLATFORM_NAMES, usd, type Account, type AdDiag, type BusinessAgent, type AdRow, type Brief, type Campaign, type FunnelStage, type Pacing, type PaceHistoryDay, type Paid, type PaidPlatform, type Behavior, type Site, type SiteNums } from "@/lib/paid-format";

const GOALS = ["leads", "sales", "traffic", "awareness", "messages", "calls"];
type Msg = { ok: boolean; text: string } | null;

/** Scroll to a field of this page, focus it and flash it, so a "fill this in" message is one click away. */
const jump = (id: string) => flashId(id, 0);
const KEY_OF: Record<PaidPlatform, string> = { meta: "META_ADS_TOKEN", google: "GOOGLE_ADS_CLIENT_ID", tiktok: "TIKTOK_ADS_TOKEN", openai: "OPENAI_ADS_API_KEY" };
const setupLink = (key: string) => `/setup?use=paid#key-${key}`;
const FIELD = { goal: "brief-goal", daily_budget_usd: "brief-budget", geo: "brief-geo", audience: "brief-audience" } as const;
const FIELD_NAME: Record<keyof typeof FIELD, string> = { goal: "goal", daily_budget_usd: "daily budget", geo: "area", audience: "audience" };

async function post(body: object) {
  return fetch("/api/paid", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) })
    .then((r) => r.json()).catch(() => ({ ok: false, output: "request failed" }));
}

/** The Paid ads page: the month against the cap, every connected account's campaigns, the brief Claude works from,
 *  and the change log. Buttons run `python -m viral_scout paid …` (local dashboard only). */
export default function PaidView({ paid, local, diag = {} }: { paid: Paid; local: boolean; diag?: Record<string, AdDiag> }) {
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

  const S = "scroll-mt-44";
  const pacing = !!(paid.snapshot?.pacing && !paid.snapshot.pacing.error);
  const site = !!paid.snapshot?.site;
  const behavior = !!paid.snapshot?.behavior?.ok;
  return (
    <div className="space-y-5">
      <PaidNav paid={paid} local={local} has={{ pacing, site, behavior }} />
      <section id="month" className={`${S} rounded-2xl border border-line bg-panel p-4`}>
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-xl font-semibold">Paid ads</h1>
          <span className={`text-xs ${paid.snapshot && stale(paid.snapshot.pulled) ? "rounded bg-mega/15 px-1.5 py-0.5 font-medium text-mega" : "text-muted"}`} suppressHydrationWarning
            title={paid.snapshot ? `${when(paid.snapshot.pulled)}${stale(paid.snapshot.pulled) ? ": over a day old, statuses and numbers may be out of date: read the accounts now" : ""}` : undefined}>
            {paid.snapshot ? `accounts read ${ago(paid.snapshot.pulled)}${stale(paid.snapshot.pulled) ? ": out of date" : ""}` : "accounts not read yet"}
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

      {pacing && <div id="pacing" className={S}><PacingCard p={paid.snapshot!.pacing!} /></div>}
      {pacing && paid.snapshot!.pacing!.history?.some((d) => d.ch) && <div id="channels" className={S}><ChannelsCard p={paid.snapshot!.pacing!} /></div>}

      {site && <div id="site" className={S}><SiteCard s={paid.snapshot!.site!} /></div>}
      {behavior && <div id="behavior" className={S}><BehaviorCard b={paid.snapshot!.behavior!} /></div>}

      {local && <div id="setup" className={S}><SetupChecklist paid={paid} onRead={() => act("pull", { action: "pull" })} busy={busy} /></div>}

      <div id="ask" className={S}><AskClaude paid={paid} local={local} busy={busy} onAsk={(extra) => act("ask", { action: "ask", extra })} /></div>

      <DiagCtx.Provider value={diag}>
      <SiteCtx.Provider value={paid.snapshot?.site?.ads ?? {}}>
      <LeadsCtx.Provider value={paid.snapshot?.behavior?.leads?.by_ad ?? {}}>
      <StagesCtx.Provider value={paid.stages ?? {}}>
        {paid.platforms.map((pl) => (
          <div key={pl} id={`acct-${pl}`} className={S}>
            <AccountCard platform={pl} account={paid.snapshot?.platforms[pl]} accountId={paid.accounts[pl]}
              local={local} busy={busy} act={act} />
          </div>
        ))}
      </StagesCtx.Provider>
      </LeadsCtx.Provider>
      </SiteCtx.Provider>
      </DiagCtx.Provider>

      <div id="stages" className={S}><StageSplit paid={paid} /></div>
      <p className="-mt-3 text-sm">
        <Link href={`/p/${paid.profile}/economics`} className="text-rise hover:underline">Profit &amp; planning →</Link>
        <span className="text-muted"> leads, cost per lead, CTR, CPA, ROI, LTV : CAC and the funnel planner on one page</span>
      </p>

      <div id="manual" className={S}><ManualCard account={paid.snapshot?.platforms.manual} local={local} busy={busy} act={act} /></div>

      <BriefForm paid={paid} local={local} />

      <section id="log" className={`${S} rounded-2xl border border-line bg-panel p-4 text-sm`}>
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

const SHORT: Record<PaidPlatform, string> = { meta: "Meta", google: "Google", tiktok: "TikTok", openai: "ChatGPT" };

/** Sticky jump bar under the site header: the month, each ad platform (spend + a status dot), what happens after the
 *  click, setup, brief and log. The chip of the section on screen is highlighted. */
function PaidNav({ paid, local, has }: { paid: Paid; local: boolean; has: { pacing: boolean; site: boolean; behavior: boolean } }) {
  const m = paid.month;
  const over = paid.cap > 0 && m.projected > paid.cap;
  const plats = paid.platforms.map((pl) => {
    const a = paid.snapshot?.platforms[pl];
    const running = a?.campaigns?.filter((c) => c.running).length ?? 0;
    const dot = !paid.accounts[pl] || !a ? "bg-muted/40" : !a.ok ? "bg-mega" : a.note ? "bg-viral" : running ? "bg-above" : "bg-muted";
    const title = !paid.accounts[pl] ? "no account id" : !a ? "not read yet" : !a.ok ? (a.error ?? "can't read") : a.note ?? `${running} running`;
    return { id: `acct-${pl}`, label: SHORT[pl], extra: a?.ok ? usd(a.month_spend ?? 0) : "", dot, title };
  });
  const groups: { name: string; items: { id: string; label: string; extra?: string; dot?: string; title?: string }[] }[] = [
    { name: "", items: [{ id: "month", label: "Month", extra: `${usd(m.projected)} / ${paid.cap > 0 ? usd(paid.cap) : "no cap"}`, dot: over ? "bg-mega" : "bg-above", title: m.check }] },
    { name: "Platforms", items: [...plats, ...(paid.snapshot?.platforms.manual ? [{ id: "manual", label: "By hand", extra: usd(paid.snapshot.platforms.manual.month_spend ?? 0) }] : [{ id: "manual", label: "By hand" }])] },
    { name: "Results", items: [
      ...(has.pacing ? [{ id: "pacing", label: "Pacing" }] : []),
      ...(has.pacing && paid.snapshot?.pacing?.history?.some((d) => d.ch) ? [{ id: "channels", label: "Channels" }] : []),
      ...(has.site ? [{ id: "site", label: "After the click" }] : []),
      ...(has.behavior ? [{ id: "behavior", label: "Behaviour" }] : []),
      { id: "stages", label: "Funnel stages" },
    ] },
    { name: "Plan", items: [
      ...(local ? [{ id: "setup", label: "Setup" }] : []),
      { id: "ask", label: "Ask Claude" }, { id: "brief", label: "Brief & cap" }, { id: "log", label: "Change log" },
    ] },
  ];
  const ids = groups.flatMap((g) => g.items.map((i) => i.id));
  const [active, setActive] = useState("month");
  const navRef = useRef<HTMLElement>(null);
  useEffect(() => {
    // The section on screen = the last one whose top has passed just under the sticky bars.
    const pick = () => {
      const line = Math.max((navRef.current?.getBoundingClientRect().bottom ?? 120) + 24, 192);   // jumps land at scroll-mt-44 (176px)
      // Chips aren't in page order (platforms come after Setup on the page), so take the passed section lowest down.
      let cur = ids[0], best = -Infinity;
      for (const id of ids) {
        const top = document.getElementById(id)?.getBoundingClientRect().top;
        if (top !== undefined && top <= line && top > best) [cur, best] = [id, top];
      }
      if (window.innerHeight + window.scrollY >= document.body.scrollHeight - 4) cur = "log";
      setActive(cur);
    };
    pick();
    window.addEventListener("scroll", pick, { passive: true });
    return () => window.removeEventListener("scroll", pick);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ids.join(",")]);
  useEffect(() => {   // phones: keep the active chip visible in the scrolling row
    navRef.current?.querySelector<HTMLElement>(`a[href="#${active}"]`)?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [active]);
  const go = (id: string) => (e: React.MouseEvent) => {
    e.preventDefault();
    document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
    history.replaceState(null, "", `#${id}`);
  };
  return (
    <nav ref={navRef} aria-label="Paid ads sections" className="sticky top-[57px] z-10 overflow-x-auto rounded-2xl border border-line bg-ink/95 px-2 py-2 backdrop-blur">
      <div className="flex min-w-max items-center gap-x-1.5 gap-y-1.5 text-xs md:min-w-0 md:flex-wrap">
        {groups.map((g, gi) => (
          <div key={gi} className="flex items-center gap-1.5">
            {gi > 0 && <span className="mx-1 h-4 w-px bg-line" aria-hidden />}
            {g.name && <span className="text-[10px] uppercase tracking-wide text-muted">{g.name}</span>}
            {g.items.map((i) => (
              <a key={i.id} href={`#${i.id}`} onClick={go(i.id)} title={i.title}
                className={`flex items-center gap-1.5 rounded-full border px-2.5 py-1 whitespace-nowrap ${active === i.id ? "border-accent bg-accent/15 text-text" : "border-line text-muted hover:bg-panel-2 hover:text-text"}`}>
                {i.dot && <span className={`h-1.5 w-1.5 rounded-full ${i.dot}`} aria-hidden />}
                {i.label}
                {i.extra && <span className="text-muted">{i.extra}</span>}
              </a>
            ))}
          </div>
        ))}
      </div>
    </nav>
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
        <p className="mt-2 text-muted">No account id yet ({platform === "meta" ? "act_…" : platform === "google" ? "123-456-7890" : platform === "openai" ? "adacct_…" : "advertiser id"}).{" "}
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
      {platform === "openai" && account?.ok && account.agent && <AgentBox agent={account.agent} usedBy={camps.filter((c) => c.agent || c.ads?.some((a) => (a as { agent?: boolean }).agent)).map((c) => c.name)} />}
      {platform === "google" && <p className="mt-1 text-[11px] text-muted">Local Services ads (&quot;Google Guaranteed&quot;, pay per lead) show here too once set up on Google: they live in the same account. Read and changed through the official Google Ads API: sign in under <Link href="/setup#connect" className="text-rise hover:underline">Setup → Connect Google</Link> (or in a terminal: <code>python -m viral_scout paid auth google</code>). Campaigns on a shared budget can be paused here; their budget is changed in Google Ads, since it moves every campaign on it.</p>}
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

/** OpenAI's Sponsored Business Agent: built and published in Ads Manager only; here its report (conversations, turns,
 *  return visits; partial captured traffic, never transcripts) and which campaigns open it. */
function AgentBox({ agent, usedBy }: { agent: BusinessAgent; usedBy: string[] }) {
  const n = (v: number | null | undefined, d = 0) => (v == null ? "–" : v.toLocaleString("en-US", { maximumFractionDigits: d }));
  const msg = agent.status === "none" ? "No agent published yet."
    : agent.status === "no_report" ? "No agent report yet (none published, or OpenAI hasn't made the first report)."
      : agent.status === "error" ? `Couldn't read the agent report: ${agent.error}` : null;
  return (
    <div className="mt-3 rounded-xl border border-line bg-panel-2 p-3">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="font-semibold">Business agent</h3>
        <span className="text-xs text-muted">a ChatGPT agent that answers for the business when someone opens the ad</span>
        <a href={agent.build_url} target="_blank" rel="noreferrer" className="ml-auto text-xs text-rise hover:underline">{agent.status === "published" ? "edit the agent ↗" : "build the agent ↗"}</a>
      </div>
      {msg && <p className="mt-1 text-xs text-muted">{msg}</p>}
      {agent.status === "published" && (
        <table className="mt-2 w-full text-left text-xs">
          <thead className="text-muted"><tr><th className="py-1 pr-3">window</th><th className="pr-3">conversations</th><th className="pr-3">user messages</th><th className="pr-3">per conversation</th><th className="pr-3">came back</th></tr></thead>
          <tbody>
            {([["7 days", agent.d7], ["30 days", agent.d30]] as const).filter(([, r]) => r).map(([label, r]) => (
              <tr key={label} title={`${r!.window} (UTC), report ${r!.report_date ?? "?"}, coverage ${r!.coverage ?? "?"}`}>
                <td className="py-1 pr-3">{label}</td><td className="pr-3">{n(r!.conversations)}</td><td className="pr-3">{n(r!.user_turns)}</td>
                <td className="pr-3">{n(r!.turns_per_conversation, 1)}</td><td className="pr-3">{n(r!.revisited_conversations)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="mt-1 text-[11px] text-muted">
        {usedBy.length ? `Opened by: ${usedBy.join(", ")}. ` : "No campaign opens the agent yet. "}
        Counts cover captured conversations only (OpenAI publishes no transcripts and doesn&apos;t tie them to ads); leads from the agent
        don&apos;t reach the CRM unless the chat sends people to the site or phone.
      </p>
    </div>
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
  const ads = c.ads ?? [];
  // Campaigns with several ads open on their per-ad comparison: that's where pause decisions are made.
  const [open, setOpen] = useState(c.running && ads.length > 1);
  const stages = useContext(StagesCtx);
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
      <td className={`pr-3 ${c.running ? "text-above" : "text-muted"}`}>{adStatus(c.status, c.running)}</td>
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
        <td colSpan={local ? 8 : 7} className="p-3"><AdsDetail c={c} ads={ads} platform={platform} local={local} busy={busy} act={act} /></td>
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

/** Day by day: any date range the pull kept (paid.pacing.history_days, 90 by default), several metrics at once
 *  (one chart strip each, same days underneath), grouped by day, by week or by platform. */
type HDay = PaceHistoryDay;
type Agg = { spend: number; clicks: number; visitors: number; leads: number; sales: number; sales_usd: number };
const PLATFORMS: { k: string; label: string; color: string }[] = [
  { k: "meta", label: "Meta", color: "#5b8def" },
  { k: "google", label: "Google", color: "#34a853" },
  { k: "tiktok", label: "TikTok", color: "#ff3b5c" },
  { k: "openai", label: "OpenAI", color: "#b48cff" },
  { k: "manual", label: "By hand", color: "#f5a623" },
  { k: "other", label: "Not from ads", color: "#8a8f98" },
];
// split: whether the number exists per platform (spend and clicks from each ad account, leads from the lead's UTM / click id).
const METRICS: { k: string; label: string; color: string; get: (a: Agg) => number | null; money?: boolean; pct?: boolean; split?: boolean }[] = [
  { k: "spend", label: "Spend", color: "#3ecf8e", get: (a) => a.spend, money: true, split: true },
  { k: "clicks", label: "Clicks", color: "#5b8def", get: (a) => a.clicks, split: true },
  { k: "visitors", label: "Visitors", color: "#b48cff", get: (a) => a.visitors },
  { k: "leads", label: "Leads", color: "#facc15", get: (a) => a.leads, split: true },
  { k: "sales", label: "Sales", color: "#f5a623", get: (a) => a.sales },
  { k: "sales_usd", label: "Sales $", color: "#f97316", get: (a) => a.sales_usd, money: true },
  { k: "cpv", label: "Cost / visitor", color: "#ef4444", get: (a) => (a.visitors ? a.spend / a.visitors : null), money: true },
  { k: "cpc", label: "Cost / click", color: "#ef4444", get: (a) => (a.clicks ? a.spend / a.clicks : null), money: true, split: true },
  { k: "cpl", label: "Cost / lead", color: "#ef4444", get: (a) => (a.leads ? a.spend / a.leads : null), money: true, split: true },
  { k: "conv", label: "Visitor → lead", color: "#06b6d4", get: (a) => (a.visitors ? a.leads / a.visitors : null), pct: true },
];
const ZERO: Agg = { spend: 0, clicks: 0, visitors: 0, leads: 0, sales: 0, sales_usd: 0 };
const addAgg = (a: Agg, d: Partial<Agg>): Agg => ({
  spend: a.spend + (d.spend || 0), clicks: a.clicks + (d.clicks || 0), visitors: a.visitors + (d.visitors || 0),
  leads: a.leads + (d.leads || 0), sales: a.sales + (d.sales || 0), sales_usd: a.sales_usd + (d.sales_usd || 0) });
const dayOf = (iso: string) => new Date(`${iso}T12:00:00`);
const isoOf = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const shift = (iso: string, n: number) => { const d = dayOf(iso); d.setDate(d.getDate() + n); return isoOf(d); };
const monday = (iso: string) => shift(iso, -((dayOf(iso).getDay() + 6) % 7));
const short = (iso: string) => dayOf(iso).toLocaleDateString("en-US", { month: "short", day: "numeric" });

function DailyBreakdown({ history }: { history: HDay[] }) {
  const first = history[0].date, last = history[history.length - 1].date;
  const monthStart = `${last.slice(0, 8)}01`;
  const prevEnd = shift(monthStart, -1), prevStart = `${prevEnd.slice(0, 8)}01`;
  const clamp = (iso: string) => (iso < first ? first : iso > last ? last : iso);
  const presets = [
    { k: "7", label: "7 days", from: shift(last, -6), to: last },
    { k: "30", label: "30 days", from: shift(last, -29), to: last },
    { k: "month", label: "This month", from: monthStart, to: last },
    { k: "prev", label: "Last month", from: prevStart, to: prevEnd },
    { k: "all", label: `All ${history.length} days`, from: first, to: last },
  ].filter((p) => p.to >= first).map((p) => ({ ...p, from: clamp(p.from), to: clamp(p.to) }));
  const [from, setFrom] = useState(clamp(monthStart));
  const [to, setTo] = useState(last);
  const [group, setGroup] = useState<"day" | "week" | "platform">("day");
  const [picked, setPicked] = useState<string[]>(["spend", "visitors", "leads"]);
  const [sort, setSort] = useState<{ k: string; desc: boolean }>({ k: "key", desc: true });

  const days = history.filter((d) => d.date >= from && d.date <= to);
  const metrics = METRICS.filter((m) => picked.includes(m.k));
  const toggle = (k: string) => setPicked((p) => (p.includes(k) ? (p.length > 1 ? p.filter((x) => x !== k) : p) : [...p, k]));
  const fmtV = (v: number | null, m: (typeof METRICS)[number]) =>
    v == null ? "—" : m.pct ? `${(v * 100).toFixed(1)}%` : m.money ? usd(v, 2) : v.toLocaleString("en-US");
  const used = PLATFORMS.filter((pl) => days.some((d) => d.by?.[pl.k]));
  const platAgg = (d: HDay, k: string): Agg => ({ ...ZERO, ...(d.by?.[k] || {}) } as Agg);

  // Chart buckets: days, or weeks (Monday first). Platform grouping keeps days on the chart, split by colour.
  const buckets: { key: string; label: string; title: string; agg: Agg; rows: HDay[] }[] = [];
  for (const d of days) {
    const key = group === "week" ? monday(d.date) : d.date;
    let b = buckets[buckets.length - 1];
    if (!b || b.key !== key) {
      b = { key, label: group === "week" ? short(key) : d.date.slice(8), title: group === "week" ? `week of ${short(key)}` : `${dayOf(d.date).toLocaleDateString("en-US", { weekday: "short" })} ${short(d.date)}`, agg: ZERO, rows: [] };
      buckets.push(b);
    }
    b.agg = addAgg(b.agg, d);
    b.rows.push(d);
  }
  const total = days.reduce((a, d) => addAgg(a, d), ZERO);
  const tableRows = group === "platform"
    ? used.map((pl) => ({ key: pl.k, label: pl.label, color: pl.color, agg: days.reduce((a, d) => addAgg(a, platAgg(d, pl.k)), ZERO) }))
    : buckets.map((b) => ({ key: b.key, label: b.title, color: "", agg: b.agg }));
  const sorted = [...tableRows].sort((x, y) => {
    const m = METRICS.find((q) => q.k === sort.k);
    const a = m ? m.get(x.agg) ?? -1 : x.key, b = m ? m.get(y.agg) ?? -1 : y.key;
    return (a < b ? -1 : a > b ? 1 : 0) * (sort.desc ? -1 : 1);
  });

  const chip = (on: boolean) => `rounded-full border px-2.5 py-0.5 text-[12px] ${on ? "border-accent bg-accent/15 text-text" : "border-line text-muted hover:text-text"}`;
  const head = (k: string, label: string, left = false) => (
    <th key={k} className={`cursor-pointer select-none whitespace-nowrap px-2 py-1 font-normal hover:text-text ${left ? "text-left" : "text-right"} ${sort.k === k ? "text-text" : ""}`}
      onClick={() => setSort((s) => ({ k, desc: s.k === k ? !s.desc : true }))}>
      {label}{sort.k === k ? (sort.desc ? " ↓" : " ↑") : ""}
    </th>
  );
  const many = buckets.length > 16;
  return (
    <div className="mt-5">
      <div className="text-[11px] uppercase tracking-wide text-muted">Day by day</div>
      <div className="mt-2 flex flex-wrap items-center gap-1">
        {presets.map((p) => <button key={p.k} className={chip(from === p.from && to === p.to)} onClick={() => { setFrom(p.from); setTo(p.to); }}>{p.label}</button>)}
        <span className="ml-1 flex items-center gap-1 text-[12px] text-muted">
          <input type="date" value={from} min={first} max={to} onChange={(e) => e.target.value && setFrom(clamp(e.target.value))} className="rounded border border-line bg-panel-2 px-1.5 py-0.5 text-text" />
          –
          <input type="date" value={to} min={from} max={last} onChange={(e) => e.target.value && setTo(clamp(e.target.value))} className="rounded border border-line bg-panel-2 px-1.5 py-0.5 text-text" />
        </span>
        <span className="ml-auto flex gap-1">
          {(["day", "week", "platform"] as const).map((g) => <button key={g} className={chip(group === g)} onClick={() => setGroup(g)}>By {g}</button>)}
        </span>
      </div>
      <div className="mt-2 flex flex-wrap gap-1">
        {METRICS.map((m) => (
          <button key={m.k} className={chip(picked.includes(m.k))} onClick={() => toggle(m.k)}>
            <span className="mr-1 inline-block h-2 w-2 rounded-full" style={{ background: picked.includes(m.k) ? m.color : "transparent", border: `1px solid ${m.color}` }} />{m.label}
          </button>
        ))}
      </div>
      {group === "platform" && (
        <div className="mt-2 flex flex-wrap gap-3 text-[11px] text-muted">
          {used.map((pl) => <span key={pl.k}><span className="mr-1 inline-block h-2 w-2 rounded-sm" style={{ background: pl.color }} />{pl.label}</span>)}
          <span>· visitors and sales aren&apos;t split by platform (grey)</span>
        </div>
      )}

      <div className="mt-3 space-y-1">
        {metrics.map((m, mi) => {
          const vals = buckets.map((b) => m.get(b.agg));
          const top = Math.max(0, ...vals.map((v) => v ?? 0)) || 1;
          const stacked = group === "platform" && m.split && !["cpc", "cpl"].includes(m.k);
          return (
            <div key={m.k} className="grid grid-cols-[7.5rem_1fr] items-end gap-2">
              <div className="pb-1 text-[11px] leading-tight">
                <div className="text-muted">{m.label}</div>
                <div className="font-semibold" style={{ color: m.color }}>{fmtV(m.get(total), m)}</div>
              </div>
              <div>
                <div className="flex h-14 items-end gap-[3px] border-b border-line">
                  {buckets.map((b, i) => {
                    const v = vals[i];
                    const h = v ? Math.max(2, (v / top) * 44) : 0;
                    return (
                      <div key={b.key} className="group flex h-full min-w-0 flex-1 flex-col items-center justify-end"
                        title={`${b.title}: ${m.label} ${fmtV(v, m)}${stacked ? used.map((pl) => { const pv = m.get(b.rows.reduce((a, d) => addAgg(a, platAgg(d, pl.k)), ZERO)); return pv ? ` · ${pl.label} ${fmtV(pv, m)}` : ""; }).join("") : ""}`}>
                        {!many && v != null && v !== 0 && <span className="text-[9px] tabular-nums text-muted">{fmtV(v, m)}</span>}
                        {stacked ? (
                          <div className="flex w-full max-w-10 flex-col-reverse overflow-hidden rounded-t" style={{ height: `${h}px` }}>
                            {used.map((pl) => {
                              const pv = m.get(b.rows.reduce((a, d) => addAgg(a, platAgg(d, pl.k)), ZERO)) || 0;
                              return pv ? <div key={pl.k} style={{ height: `${(pv / (v || 1)) * 100}%`, background: pl.color }} /> : null;
                            })}
                          </div>
                        ) : (
                          <div className="w-full max-w-10 rounded-t" style={{ height: `${h}px`, background: group === "platform" ? "#8a8f98" : m.color, opacity: 0.8 }} />
                        )}
                      </div>
                    );
                  })}
                </div>
                {mi === metrics.length - 1 && (
                  <div className="flex gap-[3px] pt-0.5">
                    {buckets.map((b, i) => (
                      <div key={b.key} className="min-w-0 flex-1 text-center text-[9px] tabular-nums text-muted">
                        {!many || i % Math.ceil(buckets.length / 16) === 0 ? b.label : ""}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>

      <div className="mt-3 max-h-72 overflow-auto rounded-lg border border-line">
        <table className="w-full text-sm" aria-label="numbers per day, week or platform">
          <thead className="sticky top-0 bg-panel text-[11px] text-muted">
            <tr>{head("key", group === "platform" ? "Platform" : group === "week" ? "Week" : "Day", true)}{metrics.map((m) => head(m.k, m.label))}</tr>
          </thead>
          <tbody>
            <tr className="border-t border-line bg-panel-2/40 font-semibold">
              <td className="px-2 py-1">Total · {short(from)} – {short(to)}</td>
              {metrics.map((m) => <td key={m.k} className="px-2 py-1 text-right tabular-nums">{fmtV(m.get(total), m)}</td>)}
            </tr>
            {sorted.map((r) => (
              <tr key={r.key} className="border-t border-line">
                <td className="whitespace-nowrap px-2 py-1">
                  {r.color && <span className="mr-1.5 inline-block h-2 w-2 rounded-sm" style={{ background: r.color }} />}{r.label}
                </td>
                {metrics.map((m) => {
                  const v = group === "platform" && !m.split ? null : m.get(r.agg);
                  return <td key={m.k} className={`px-2 py-1 text-right tabular-nums ${v ? "" : "text-muted/50"}`}>{fmtV(v, m)}</td>;
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {days.length === 0 && <p className="mt-2 text-[12px] text-muted">No days in this range.</p>}
    </div>
  );
}

/** Channels: every source of visitors side by side (ads and free), for any range the pull kept. Visits by where each
 *  visit came from (bots and our own tests left out); leads and sales by the channel that first brought that person;
 *  spend from the ad account behind the channel (paid/pacing.py CHANNELS). */
type ChNums = { visitors: number; leads: number; sales: number; sales_usd: number; spend: number; clicks: number };
const CH_ZERO: ChNums = { visitors: 0, leads: 0, sales: 0, sales_usd: 0, spend: 0, clicks: 0 };
const chAdd = (a: ChNums, b?: Partial<ChNums>): ChNums => b ? {
  visitors: a.visitors + (b.visitors || 0), leads: a.leads + (b.leads || 0), sales: a.sales + (b.sales || 0),
  sales_usd: a.sales_usd + (b.sales_usd || 0), spend: a.spend + (b.spend || 0), clicks: a.clicks + (b.clicks || 0) } : a;
const CH_COLS: { k: string; label: string; get: (n: ChNums) => number | null; fmt: (v: number) => string; low?: boolean; title: string }[] = [
  { k: "visitors", label: "Visitors", get: (n) => n.visitors, fmt: (v) => v.toLocaleString("en-US"), title: "people who opened the site (one per day)" },
  { k: "leads", label: "Leads", get: (n) => n.leads, fmt: (v) => v.toLocaleString("en-US"), title: "quote requests, calls and texts logged in the CRM" },
  { k: "rate", label: "Visit → lead", get: (n) => (n.visitors ? n.leads / n.visitors : null), fmt: (v) => `${(v * 100).toFixed(1)}%`, title: "leads ÷ visitors: how well this channel's people convert" },
  { k: "spend", label: "Spend", get: (n) => n.spend || null, fmt: (v) => usd(v, 2), title: "from the ad account behind the channel" },
  { k: "cpv", label: "Cost / visitor", get: (n) => (n.spend && n.visitors ? n.spend / n.visitors : null), fmt: (v) => usd(v, 2), low: true, title: "spend ÷ visitors" },
  { k: "cpl", label: "Cost / lead", get: (n) => (n.spend && n.leads ? n.spend / n.leads : null), fmt: (v) => usd(v, 2), low: true, title: "spend ÷ leads" },
  { k: "sales", label: "Sales", get: (n) => n.sales, fmt: (v) => v.toLocaleString("en-US"), title: "paid jobs + referral fees received" },
  { k: "sales_usd", label: "Sales $", get: (n) => n.sales_usd || null, fmt: (v) => usd(v, 0), title: "value of those sales" },
];

function ChannelsCard({ p }: { p: Pacing }) {
  const history = p.history ?? [];
  const channels = p.channels ?? [];
  const last = history[history.length - 1]?.date ?? p.date;
  const first = history[0]?.date ?? last;
  const monthStart = `${last.slice(0, 8)}01`;
  const prevEnd = shift(monthStart, -1);
  const ranges = [
    { k: "7", label: "7 days", from: shift(last, -6), to: last },
    { k: "30", label: "30 days", from: shift(last, -29), to: last },
    { k: "month", label: "This month", from: monthStart, to: last },
    { k: "prev", label: "Last month", from: `${prevEnd.slice(0, 8)}01`, to: prevEnd },
    { k: "all", label: `${history.length} days`, from: first, to: last },
  ];
  const [rk, setRk] = useState("30");
  const [sort, setSort] = useState<{ k: string; desc: boolean }>({ k: "visitors", desc: true });
  const [open, setOpen] = useState<string | null>(null);
  const [showAll, setShowAll] = useState(false);
  const r = ranges.find((x) => x.k === rk)!;
  const len = Math.round((dayOf(r.to).getTime() - dayOf(r.from).getTime()) / 864e5) + 1;
  const prevFrom = shift(r.from, -len), prevTo = shift(r.from, -1);
  const inR = history.filter((d) => d.date >= r.from && d.date <= r.to);
  const inPrev = history.filter((d) => d.date >= prevFrom && d.date <= prevTo);
  const hasPrev = prevFrom >= first;
  const sum = (days: HDay[], k: string) => days.reduce((a, d) => chAdd(a, d.ch?.[k]), CH_ZERO);

  const rows = channels.map((c) => ({ ...c, n: sum(inR, c.k), before: sum(inPrev, c.k) }))
    .filter((c) => showAll || c.n.visitors || c.n.leads || c.n.spend || c.n.sales);
  const total = rows.reduce((a, c) => chAdd(a, c.n), CH_ZERO);
  const col = CH_COLS.find((c) => c.k === sort.k);
  rows.sort((a, b) => {
    const x = col ? col.get(a.n) ?? -1 : 0, y = col ? col.get(b.n) ?? -1 : 0;
    return (x - y) * (sort.desc ? -1 : 1);
  });
  // The best channel on each rate (enough visitors to mean something): green.
  const best: Record<string, number | null> = {};
  for (const c of CH_COLS.filter((q) => ["rate", "cpv", "cpl"].includes(q.k))) {
    const vals = rows.filter((x) => x.n.visitors >= 10).map((x) => c.get(x.n)).filter((v): v is number => v != null && v > 0);
    best[c.k] = vals.length > 1 ? (c.low ? Math.min(...vals) : Math.max(...vals)) : null;
  }
  const maxV = Math.max(1, ...rows.map((x) => x.n.visitors));
  const delta = (now: number, was: number) => {
    if (!hasPrev || (!now && !was)) return null;
    if (!was) return { t: "new", cls: "text-above" };
    const d = (now - was) / was;
    return { t: `${d >= 0 ? "▲" : "▼"} ${Math.abs(d * 100).toFixed(0)}%`, cls: d >= 0 ? "text-above" : "text-mega" };
  };
  const chip = (on: boolean) => `rounded-full border px-2.5 py-0.5 text-[12px] ${on ? "border-accent bg-accent/15 text-text" : "border-line text-muted hover:text-text"}`;
  const head = (k: string, label: string, title: string) => (
    <th key={k} title={title} className={`cursor-pointer select-none whitespace-nowrap px-2 py-1.5 text-right font-normal hover:text-text ${sort.k === k ? "text-text" : ""}`}
      onClick={() => setSort((s) => ({ k, desc: s.k === k ? !s.desc : !CH_COLS.find((q) => q.k === k)?.low }))}>
      {label}{sort.k === k ? (sort.desc ? " ↓" : " ↑") : ""}
    </th>
  );

  if (!history.some((d) => d.ch)) return null;
  return (
    <section className="rounded-2xl border border-line bg-panel p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="font-semibold">Channels <span className="text-sm font-normal text-muted">· what each source brings</span></h2>
        <div className="flex flex-wrap gap-1">
          {ranges.filter((x) => x.to >= first).map((x) => <button key={x.k} className={chip(rk === x.k)} onClick={() => setRk(x.k)}>{x.label}</button>)}
        </div>
      </div>
      <p className="mt-1 text-[11px] text-muted">
        {short(r.from)} – {short(r.to)}{hasPrev ? `, compared with the ${len} days before (${short(prevFrom)} – ${short(prevTo)})` : ""}. Click a channel to see its days.
      </p>

      <div className="mt-3 overflow-x-auto">
        <table className="w-full text-sm" aria-label="results per channel">
          <thead className="text-[11px] text-muted">
            <tr>
              <th className="px-2 py-1.5 text-left font-normal">Channel</th>
              {CH_COLS.map((c) => head(c.k, c.label, c.title))}
              <th className="px-2 py-1.5 text-right font-normal" title="visitors per day, leads marked">Trend</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((c) => {
              const dv = delta(c.n.visitors, c.before.visitors), dl = delta(c.n.leads, c.before.leads);
              const daily = inR.map((d) => d.ch?.[c.k]);
              const top = Math.max(1, ...daily.map((x) => x?.visitors || 0));
              return (
                <Fragment key={c.k}>
                  <tr className={`cursor-pointer border-t border-line hover:bg-panel-2/50 ${open === c.k ? "bg-panel-2/50" : ""}`} onClick={() => setOpen(open === c.k ? null : c.k)}>
                    <td className="whitespace-nowrap px-2 py-1.5">
                      <span className={`mr-2 rounded px-1.5 py-px text-[10px] uppercase ${c.paid ? "bg-viral/15 text-viral" : "bg-above/15 text-above"}`}>{c.paid ? "ad" : "free"}</span>
                      {c.label}
                    </td>
                    {CH_COLS.map((col) => {
                      const v = col.get(c.n);
                      const good = v != null && best[col.k] != null && v === best[col.k] && c.n.visitors >= 10;
                      return (
                        <td key={col.k} className={`whitespace-nowrap px-2 py-1.5 text-right tabular-nums ${v ? "" : "text-muted/40"} ${good ? "font-semibold text-above" : ""} ${col.k === "leads" && v ? "font-semibold" : ""}`}>
                          {col.k === "visitors" ? (
                            <span className="inline-flex items-center justify-end gap-2">
                              {c.n.visitors > 0 && <span className="h-1.5 rounded-full bg-accent/60" style={{ width: `${Math.max(2, (c.n.visitors / maxV) * 56)}px` }} />}
                              {v ? col.fmt(v) : "—"}
                            </span>
                          ) : v ? col.fmt(v) : "—"}
                          {col.k === "visitors" && dv && <div className={`text-[10px] ${dv.cls}`}>{dv.t}</div>}
                          {col.k === "leads" && dl && <div className={`text-[10px] ${dl.cls}`}>{dl.t}</div>}
                        </td>
                      );
                    })}
                    <td className="px-2 py-1.5">
                      <div className="ml-auto flex h-6 w-28 items-end gap-px" aria-hidden>
                        {daily.map((x, i) => (
                          <div key={i} className={`min-w-0 flex-1 rounded-t-sm ${x?.leads ? "bg-[#facc15]" : "bg-accent/50"}`}
                            style={{ height: x?.leads ? "100%" : `${x?.visitors ? Math.max(8, (x.visitors / top) * 100) : 0}%` }} />
                        ))}
                      </div>
                    </td>
                  </tr>
                  {open === c.k && (
                    <tr className="bg-panel-2/30">
                      <td colSpan={CH_COLS.length + 2} className="px-2 pb-3 pt-1">
                        <div className="flex h-24 items-end gap-[3px] border-b border-line">
                          {inR.map((d) => {
                            const x = d.ch?.[c.k];
                            return (
                              <div key={d.date} className="flex h-full min-w-0 flex-1 flex-col items-center justify-end"
                                title={`${short(d.date)}: ${x?.visitors || 0} visitors, ${x?.leads || 0} leads${x?.spend ? `, ${usd(x.spend, 2)} spent` : ""}${x?.sales ? `, ${x.sales} sales` : ""}`}>
                                {x?.leads ? <span className="text-[10px] font-semibold text-[#facc15]">★{x.leads > 1 ? x.leads : ""}</span> : null}
                                {inR.length <= 31 && x?.visitors ? <span className="text-[9px] tabular-nums text-muted">{x.visitors}</span> : null}
                                <div className="w-full max-w-8 rounded-t bg-accent/60" style={{ height: `${x?.visitors ? Math.max(3, (x.visitors / top) * 60) : 0}px` }} />
                              </div>
                            );
                          })}
                        </div>
                        <div className="flex gap-[3px] pt-0.5">
                          {inR.map((d, i) => (
                            <div key={d.date} className="min-w-0 flex-1 text-center text-[9px] tabular-nums text-muted">
                              {inR.length <= 16 || i % Math.ceil(inR.length / 16) === 0 ? d.date.slice(8) : ""}
                            </div>
                          ))}
                        </div>
                        {c.n.spend > 0 && (
                          <div className="mt-1 text-[11px] text-muted">
                            Spend per day: {inR.map((d) => d.ch?.[c.k]?.spend || 0).some(Boolean)
                              ? inR.filter((d) => d.ch?.[c.k]?.spend).map((d) => `${d.date.slice(8)} ${usd(d.ch![c.k].spend!, 2)}`).join(" · ") : "—"}
                          </div>
                        )}
                      </td>
                    </tr>
                  )}
                </Fragment>
              );
            })}
            <tr className="border-t border-line font-semibold">
              <td className="px-2 py-1.5">All channels</td>
              {CH_COLS.map((col) => { const v = col.get(total); return <td key={col.k} className="px-2 py-1.5 text-right tabular-nums">{v ? col.fmt(v) : "—"}</td>; })}
              <td />
            </tr>
          </tbody>
        </table>
      </div>
      <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted">
        <span>
          Visitors = people per day by where the visit came from (link tags, then the referring site); Meta&apos;s crawlers, foreign bots and our own test
          visits are left out. A lead counts for the channel that first brought that person. Green = best rate among channels with 10+ visitors.
        </span>
        <button className="underline hover:text-text" onClick={() => setShowAll(!showAll)}>{showAll ? "hide empty channels" : "show every channel"}</button>
      </div>
    </section>
  );
}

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

      {(p.history?.length || p.days.length) > 0 && <DailyBreakdown history={p.history?.length ? p.history : p.days.map((d) => ({ ...d, by: {} }))} />}
      {p.pipeline && (
        <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 rounded-lg border border-line bg-panel-2/40 px-3 py-2 text-sm">
          <span className="text-[11px] uppercase tracking-wide text-muted">After the lead</span>
          {(["leads", "qualified", "booked", "won", "lost"] as const).map((k) => (
            <span key={k}><span className={`font-semibold ${k === "won" ? "text-above" : k === "lost" ? "text-mega" : "text-text"}`}>{p.pipeline!.stages[k]}</span>
              <span className="text-muted"> {k === "won" ? "paid" : k}</span></span>
          ))}
          <span className="text-muted">·</span>
          <span title={`first status change away from New; over ${p.pipeline.speed.sla_min} min the odds of reaching the lead drop sharply`}>
            reply <span className="font-semibold">{p.pipeline.speed.median_min == null ? "—" : `${p.pipeline.speed.median_min} min`}</span>
            <span className="text-muted"> median</span>
            {p.pipeline.speed.unanswered > 0 && <span className="font-semibold text-mega"> · {p.pipeline.speed.unanswered} not answered</span>}
          </span>
          <span className="text-muted">· ad leads that paid {p.pipeline.close.won} of {p.pipeline.close.ad_leads}</span>
        </div>
      )}
      {p.notes.length > 0 && <p className="mt-2 text-[11px] text-mega">{p.notes.join(" · ")}</p>}
    </section>
  );
}

const StagesCtx = createContext<Record<string, FunnelStage>>({});
const DiagCtx = createContext<Record<string, AdDiag>>({});
const SiteCtx = createContext<NonNullable<Site["ads"]>>({});
const LeadsCtx = createContext<Record<string, number>>({});
const pct = (a: number | null | undefined, b: number | null | undefined) => (a != null && b ? `${((a / b) * 100).toFixed(1)}%` : "—");
/** The drill-down of one campaign: every ad with its creative and this month's numbers (from the last pull). */
const VERDICT: Record<string, { label: string; cls: string }> = {
  pause: { label: "pause", cls: "bg-mega/15 text-mega" },
  keep: { label: "keep", cls: "bg-above/15 text-above" },
  wait: { label: "too early", cls: "bg-panel-2 text-muted" },
};

/** One card per ad: picture, verdict, the numbers it's judged on, actions. Green = best running ad on that number. */
function AdsDetail({ c, ads, platform, local, busy, act }: {
  c: Campaign; ads: AdRow[]; platform: PaidPlatform; local: boolean; busy: string; act: (key: string, body: object) => void;
}) {
  const diags = useContext(DiagCtx);
  const site = useContext(SiteCtx);
  const crmLeads = useContext(LeadsCtx);
  const linkCtr = (a: AdRow) => (a.impressions ? a.link_clicks / a.impressions : 0);   // Meta's ctr counts every click (likes, "see more")
  const perView = (a: AdRow) => (a.landing_page_views ? a.spend / a.landing_page_views : null);
  const live = ads.filter((a) => a.running);
  const bestCtr = Math.max(0, ...live.map(linkCtr));
  const views = live.map(perView).filter((v): v is number => v != null);
  const bestView = views.length ? Math.min(...views) : null;
  const canAct = local && platform === "meta";
  return (
    <div>
      <p className="mb-2 text-[11px] text-muted">
        {c.start ? `Started ${c.start.slice(0, 10)}` : ""}{c.stop ? ` · ends ${c.stop.slice(0, 10)}` : ""} · this month, from the last pull (Read again to refresh).
        Each ad is compared with the best running ad in this campaign: cost per lead once any ad has a lead, else cost per page view, else click rate.
        No verdict before 1,000 impressions; the autopilot pauses what says &quot;pause&quot; and never the best ad. <span className="text-above">Green</span> = best running ad on that number.
      </p>
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {ads.map((a) => {
          const v = a.verdict ? VERDICT[a.verdict] : null;
          const key = `${platform}:${a.id}`;
          const best = (on: boolean) => (a.running && on ? "font-semibold text-above" : "");
          const pv = perView(a);
          return (
            <div key={a.id} className={`rounded-xl border bg-panel p-3 ${a.verdict === "pause" ? "border-mega/50" : "border-line"} ${a.running ? "" : "opacity-70"}`}>
              <div className="flex gap-3">
                {a.image ? <img src={a.image} alt="" className="h-24 w-20 flex-none rounded object-cover" /> : <div className="h-24 w-20 flex-none rounded bg-panel-2" />}
                <div className="min-w-0 flex-1">
                  <div className="truncate font-medium" title={a.name}>{a.title || a.name}</div>
                  <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px]">
                    <span className={a.running ? "text-above" : "text-muted"}>{adStatus(a.status, a.running)}</span>
                    {v && <span className={`rounded-full px-2 py-0.5 ${v.cls}`}>{v.label}</span>}
                  </div>
                  {a.why && <div className="mt-0.5 text-[11px] text-muted">{a.why}</div>}
                  {a.body && <p className="mt-1 line-clamp-3 text-[11px] text-muted" title={a.body}>{a.body}</p>}
                </div>
              </div>
              <table className="mt-2 w-full text-[11px]">
                <tbody>
                  <tr><td className="text-muted">spent</td><td className="text-right">{usd(a.spend, 2)}</td><td className="pl-3 text-muted">impressions</td><td className="text-right">{n(a.impressions)}</td></tr>
                  <tr><td className="text-muted">link clicks</td><td className="text-right">{n(a.link_clicks)}</td>
                    <td className="pl-3 text-muted">click rate</td><td className={`text-right ${best(bestCtr > 0 && linkCtr(a) === bestCtr)}`}>{pct(a.link_clicks, a.impressions)}</td></tr>
                  <tr><td className="text-muted">page views</td><td className="text-right">{n(a.landing_page_views)}</td>
                    <td className="pl-3 text-muted">cost / page view</td><td className={`text-right ${best(bestView != null && pv === bestView)}`}>{pv != null ? usd(pv, 2) : "—"}</td></tr>
                  <tr><td className="text-muted">cost / click</td><td className="text-right">{usd(a.cpc, 2)}</td>
                    <td className="pl-3 text-muted">leads</td><td className="text-right">{a.results ?? (a.spend > 0 ? 0 : "—")}{a.cost_per_result ? ` · ${usd(a.cost_per_result, 2)} each` : ""}</td></tr>
                  <tr><td className="text-muted">reach</td><td className="text-right">{n(a.reach)}</td><td className="pl-3 text-muted">frequency</td><td className="text-right">{a.frequency || "—"}</td></tr>
                </tbody>
              </table>
              <AfterClick s={site[a.id]} crm={crmLeads[a.id]} />
              <Diagnosis d={diags[a.id]} />
              <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px]">
                {a.facebook_url && <a href={a.facebook_url} target="_blank" rel="noreferrer" className="rounded-full border border-line px-2 py-0.5 text-rise hover:bg-panel-2" title="The ad's post on your Page: comments and reactions">on Facebook ↗</a>}
                {a.instagram_url && <a href={a.instagram_url} target="_blank" rel="noreferrer" className="rounded-full border border-line px-2 py-0.5 text-rise hover:bg-panel-2">on Instagram ↗</a>}
                {a.manage_url && <a href={a.manage_url} target="_blank" rel="noreferrer" className="rounded-full border border-line px-2 py-0.5 text-rise hover:bg-panel-2">Ads Manager ↗</a>}
                {canAct && (
                  <button disabled={!!busy} onClick={() => act(key, { action: a.running ? "pause" : "resume", platform, campaign: a.id })}
                    title={a.running ? "Pause only this ad; the campaign keeps running" : "Turn this ad back on (the campaign budget doesn't change)"}
                    className="ml-auto rounded border border-line px-2 py-0.5 hover:bg-panel-2 disabled:opacity-40">{busy === key ? "…" : a.running ? "Pause ad" : "Resume ad"}</button>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

/** This ad's visitors on the site (GA4, matched by utm_content = the ad id). Nothing when the ad's link has no utm_content. */
function AfterClick({ s, crm }: { s?: SiteNums & { pages: Record<string, number> }; crm?: number }) {
  if (!s || !s.sessions) return crm ? <div className="mt-2 rounded-lg bg-panel-2 px-2.5 py-1.5 text-[11px] font-semibold text-above">{crm} leads in the CRM from this ad (28 days)</div> : null;
  const page = Object.keys(s.pages)[0];
  return (
    <div className="mt-2 rounded-lg bg-panel-2 px-2.5 py-1.5 text-[11px]">
      <span className="text-muted">On the site, last 28 days: </span>
      {s.sessions} visits · {s.avg_seconds != null ? `${Math.round(s.avg_seconds)} s` : "—"} each ·{" "}
      <span className={s.starts ? "" : "text-mega"}>{s.starts} form starts</span> · {s.contacts} phone/text taps ·{" "}
      <span className={s.leads ? "font-semibold text-above" : ""}>{s.leads} leads</span>
      {page && <span className="text-muted"> → {page}</span>}
      {crm ? <span className="font-semibold text-above"> · {crm} leads in the CRM</span> : null}
    </div>
  );
}

const LEVEL = { fix: { mark: "✗", cls: "text-mega" }, watch: { mark: "!", cls: "text-viral" }, good: { mark: "✓", cls: "text-above" } };

/** After the click: ad visitors per landing page and what to fix (GA4, `paid <profile> site`). The ad platforms stop at
 *  the click; this is where a click turns into a lead or doesn't. */
function SiteCard({ s }: { s: Site }) {
  if (!s.ok || !s.totals) {
    return (
      <section className="rounded-2xl border border-line bg-panel p-4 text-sm">
        <h2 className="font-semibold">After the click</h2>
        <p className="mt-1 text-muted">Google Analytics not read: {s.error}. Set <code>paid.site.ga4_property</code> in the profile
          (GA4 → Admin → Property details) and sign in for the analytics connector (Setup checklist below).</p>
      </section>
    );
  }
  const t = s.totals.paid, u = s.totals.social_untagged;
  const pct = (v: number | null) => (v == null ? "—" : `${Math.round(v * 100)}%`);
  return (
    <section className="rounded-2xl border border-line bg-panel p-4">
      <div className="flex flex-wrap items-baseline gap-2">
        <h2 className="font-semibold">After the click</h2>
        <span className="text-xs text-muted">Google Analytics, {s.since} to {s.until}: what people from the ads do on the site</span>
      </div>
      <div className="mt-3 grid gap-3 sm:grid-cols-5">
        <Stat label="ad visits" value={String(t.sessions)} hint={u.sessions ? `+${u.sessions} social visits without UTMs` : undefined} />
        <Stat label="engaged" value={pct(t.engaged_rate)} />
        <Stat label="form starts" value={String(t.starts)} warn={t.sessions >= 20 && !t.starts} />
        <Stat label="phone / text taps" value={String(t.contacts)} />
        <Stat label="leads" value={String(t.leads)} warn={t.sessions >= 20 && !t.leads} />
      </div>
      {(s.findings ?? []).length > 0 && (
        <ul className="mt-3 space-y-1.5 text-sm">
          {s.findings!.map((f) => (
            <li key={f.title} className="flex gap-2">
              <span className={`flex-none font-bold ${LEVEL[f.level].cls}`}>{LEVEL[f.level].mark}</span>
              <span><span className="font-medium">{f.title}</span> <span className="text-muted">· {f.evidence}.</span> {f.fix}</span>
            </li>
          ))}
        </ul>
      )}
      {(s.pages ?? []).length > 0 && (
        <table className="mt-3 w-full text-left text-xs">
          <thead className="text-muted"><tr><th className="py-1 pr-3">landing page</th><th className="pr-3 text-right">ad visits</th>
            <th className="pr-3 text-right">engaged</th><th className="pr-3 text-right">avg time</th><th className="pr-3 text-right">form starts</th>
            <th className="pr-3 text-right">taps</th><th className="text-right">leads</th></tr></thead>
          <tbody>
            {s.pages!.slice(0, 10).map((p) => (
              <tr key={p.page} className="border-t border-line">
                <td className="py-1 pr-3">{p.page}</td><td className="pr-3 text-right">{p.sessions}</td><td className="pr-3 text-right">{pct(p.engaged_rate)}</td>
                <td className="pr-3 text-right">{p.avg_seconds != null ? `${Math.round(p.avg_seconds)} s` : "—"}</td>
                <td className="pr-3 text-right">{p.starts}</td><td className="pr-3 text-right">{p.contacts}</td><td className="text-right">{p.leads}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="mt-2 text-[11px] text-muted">
        Key events in GA4: {s.key_events == null ? "unknown" : s.key_events.join(", ") || "none"}. Each ad&apos;s own numbers are on its card
        below (matched by utm_content = the ad id).
      </p>
    </section>
  );
}

const pc = (v: number | null | undefined) => (v == null ? "—" : `${Math.round(v * 100)}%`);

/** Behaviour on the site from its own event log (paid/behavior.py): sources compared, how far down the page ad visitors
 *  get, devices / towns / hours, Clarity. Meta's data-center crawlers are left out (they fetch every ad's page). */
function BehaviorCard({ b }: { b: Behavior }) {
  const a = b.ads!;
  const crawled = Object.values(b.crawlers ?? {}).reduce((x, y) => x + y, 0);
  const hours = Object.entries(a.hours).sort((x, y) => y[1] - x[1]).slice(0, 4);
  const c = b.clarity;
  return (
    <section className="rounded-2xl border border-line bg-panel p-4">
      <div className="flex flex-wrap items-baseline gap-2">
        <h2 className="font-semibold">How visitors behave</h2>
        <span className="text-xs text-muted">the site&apos;s own log, {b.since} to {b.until}; {crawled} crawler / foreign visits left out
          ({b.crawlers?.facebook ?? 0} of them &quot;from Facebook&quot;: Meta&apos;s data centers)</span>
      </div>
      {(b.findings ?? []).length > 0 && (
        <ul className="mt-3 space-y-1.5 text-sm">
          {b.findings!.map((f) => (
            <li key={f.title} className="flex gap-2">
              <span className={`flex-none font-bold ${LEVEL[f.level].cls}`}>{LEVEL[f.level].mark}</span>
              <span><span className="font-medium">{f.title}</span> <span className="text-muted">· {f.evidence}.</span> {f.fix}</span>
            </li>
          ))}
        </ul>
      )}
      <h3 className="mt-4 text-sm font-medium">Where visitors come from, and who acts</h3>
      <table className="mt-1 w-full text-left text-xs">
        <thead className="text-muted"><tr><th className="py-1 pr-3">source</th><th className="pr-3 text-right">visits</th><th className="pr-3 text-right">on a phone</th>
          <th className="pr-3 text-right">pages</th><th className="pr-3 text-right">engaged</th><th className="pr-3 text-right">saw the form</th>
          <th className="pr-3 text-right">started</th><th className="pr-3 text-right">sent</th><th className="text-right">call/text taps</th></tr></thead>
        <tbody>
          {(b.sources ?? []).slice(0, 8).map((s) => (
            <tr key={s.source} className="border-t border-line">
              <td className="py-1 pr-3">{s.source}</td><td className="pr-3 text-right">{s.visits}</td><td className="pr-3 text-right">{pc(s.mobile)}</td>
              <td className="pr-3 text-right">{s.pages.toFixed(1)}</td><td className="pr-3 text-right">{pc(s.engaged)}</td>
              <td className="pr-3 text-right">{pc(s.reached_form)}</td><td className="pr-3 text-right">{s.started}</td>
              <td className={`pr-3 text-right ${s.sent ? "font-semibold text-above" : ""}`}>{s.sent}</td><td className="text-right">{s.tapped}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {a.pages.length > 0 && (
        <>
          <h3 className="mt-4 text-sm font-medium">How far down the page Facebook/Instagram visitors get</h3>
          <div className="mt-1 grid gap-3 md:grid-cols-2">
            {a.pages.slice(0, 4).map((p) => (
              <div key={p.page} className="rounded-lg bg-panel-2 p-2.5 text-xs">
                <div className="flex justify-between"><span className="font-medium">{p.page}</span><span className="text-muted">{p.visits} visits</span></div>
                <div className="mt-0.5 text-muted">
                  <span className={p.saw_nothing >= 0.5 ? "text-mega" : ""}>{pc(p.saw_nothing)} left before scrolling</span> ·{" "}
                  <span className={p.reached_form < 0.3 ? "text-mega" : "text-above"}>{pc(p.reached_form)} saw the form</span>
                </div>
                {p.sections.slice(0, 6).map((x) => (
                  <div key={x.section} className="mt-1 flex items-center gap-2">
                    <span className="w-28 truncate text-muted">{x.section}</span>
                    <div className="h-1.5 flex-1 rounded-full bg-panel"><div className="h-full rounded-full bg-accent" style={{ width: `${x.share * 100}%` }} /></div>
                    <span className="w-9 text-right">{pc(x.share)}</span>
                  </div>
                ))}
              </div>
            ))}
          </div>
        </>
      )}
      <div className="mt-4 grid gap-3 text-xs sm:grid-cols-3">
        <div><div className="text-muted">Facebook/Instagram visitors' devices</div>
          {Object.entries(a.devices).map(([k, v]) => `${k} ${v}`).join(" · ") || "—"}
          {a.returning != null && <div className="text-muted">returning: {pc(a.returning)}</div>}</div>
        <div><div className="text-muted">Their towns {a.geo.in_area_share != null && `(in the service area: ${pc(a.geo.in_area_share)})`}</div>
          {a.geo.towns.slice(0, 8).map((t) => <span key={t.town} className={t.in_area === false ? "text-muted" : t.in_area ? "text-above" : ""}>{t.town} {t.visits}{t.in_area === false ? " ✗" : t.in_area ? " ✓" : ""} · </span>)}</div>
        <div><div className="text-muted">Busiest hours (local)</div>{hours.map(([h, n]) => `${h}:00 (${n})`).join(" · ") || "—"}</div>
      </div>
      <p className="mt-3 text-[11px] text-muted">
        Leads in the CRM: {b.leads?.all ?? 0} ({b.leads?.meta ?? 0} from Meta ads).
        {c && ` Clarity (whole site, ${c.sessions} sessions): ${c.rage} with rage clicks, ${c.dead} with dead clicks, ${c.quickback} quick backs, scroll depth ${c.scroll_depth ?? "—"}%, ${pc(c.in_app)} in an in-app browser.`}
      </p>
    </section>
  );
}

/** What's wrong with one ad over the last 28 days (finished days), from the `perf` diagnosis. Quiet until ~1,000 impressions. */
function Diagnosis({ d }: { d?: AdDiag }) {
  if (!d) return null;
  const early = d.impressions < 1000;
  return (
    <div className="mt-2 rounded-lg bg-panel-2 px-2.5 py-1.5 text-[11px]">
      <span className="text-muted">Diagnosis, last 28 days{d.through ? ` to ${d.through}` : ""}: </span>
      {early ? <span className="text-muted">too early ({d.impressions.toLocaleString("en-US")} impressions; needs about 1,000)</span>
        : d.problem ? <><span className="font-semibold text-mega">{d.problem.title}</span> <span className="text-muted">· {d.problem.evidence}</span>
            {d.problem.investigate.length > 0 && <ul className="mt-1 list-disc pl-4 text-muted">{d.problem.investigate.slice(0, 3).map((x) => <li key={x}>{x}</li>)}</ul>}</>
        : <span className="text-above">no clear problem</span>}
      {d.fatigue && <div className="mt-1 text-viral">Fatigue: {d.fatigue}</div>}
      {d.curve && <div className="mt-2"><RetentionChart curve={d.curve} duration={d.duration} platform={d.platform} />{d.curve_summary && <p className="mt-1 text-muted">{d.curve_summary}</p>}</div>}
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
    for (const k of ["meta", "google", "tiktok", "openai"] as const) if ((acc[k] ?? "") !== (paid.accounts[k] ?? "")) set[`paid.accounts.${k}`] = (acc[k] ?? "").trim();
    const r = await fetch("/api/profile", { method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ profile: paid.profile, base: g.base, set }) }).then((x) => x.json()).catch(() => ({ ok: false, error: "request failed" }));
    setSaving(false);
    setMsg({ ok: r.ok, text: r.ok ? `Saved (${(r.changed ?? []).length} changes).` : String(r.error ?? "failed") });
    if (r.ok) router.refresh();
  }

  return (
    <section id="brief" className="scroll-mt-44 rounded-2xl border border-line bg-panel p-4 text-sm">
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
          <div className="mt-1 flex gap-3">{(["meta", "google", "tiktok", "openai"] as const).map((pl) => (
            <label key={pl} className="flex items-center gap-1"><input type="checkbox" checked={plats.includes(pl)}
              onChange={(e) => setPlats(e.target.checked ? [...plats, pl] : plats.filter((x) => x !== pl))} />{pl}</label>))}</div>
        </div>
        {(["meta", "google", "tiktok", "openai"] as const).map((pl) => (
          <label key={pl}>{PLATFORM_NAMES[pl]} account id<input id={`acc-${pl}`} className={field} value={acc[pl] ?? ""} onChange={(e) => setAcc({ ...acc, [pl]: e.target.value })}
            placeholder={pl === "meta" ? "act_1234567890" : pl === "google" ? "123-456-7890" : pl === "openai" ? "adacct_…" : "7000000000000000000"} /></label>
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
