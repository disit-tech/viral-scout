"use client";

import { useState } from "react";
import { benchOf, type Bench } from "@/lib/economics";
import { usd, type Campaign, type FunnelStage, type Paid, type PaidPlatform } from "@/lib/paid-format";

/** Two cards from .claude/skills/ads/strategy.md: the funnel planner (jobs wanted → budget, worked backward from the
 *  account's own rates or benchmarks, against the cap) and spend by funnel stage (TOFU / MOFU / BOFU per campaign). */

// Benchmarks come from web/src/lib/economics.ts (plus the profile's paid.benchmarks), shared with Funnel & economics.
const pointsOf = (b: Bench) => ({
  bench: { cpm: b.cpm.plan, ctr: b.ctr.plan, land: b.land.plan, lead: b.lead.plan, close: b.close.plan },
  good: { cpm: b.cpm.fixed, ctr: b.ctr.fixed, land: b.land.fixed, lead: b.lead.fixed, close: b.close.fixed },
});

type Rates = { cpm: number; ctr: number; land: number; lead: number; close: number };
type Key = keyof Rates;

function ownRates(paid: Paid) {
  let imp = 0, spend = 0, clicks = 0, lpvClicks = 0, lpv = 0, leadLpv = 0, leads = 0;
  for (const pl of paid.platforms) {
    const a = paid.snapshot?.platforms[pl];
    if (!a?.ok) continue;
    const leadGoal = ["leads", "calls", "messages", "sales"].includes(a.result_label ?? "leads");
    for (const c of a.campaigns) {
      imp += c.impressions; spend += c.month_spend; clicks += c.clicks;
      if (c.landing_page_views != null) {
        lpv += c.landing_page_views; lpvClicks += c.clicks;
        if (leadGoal) { leadLpv += c.landing_page_views; leads += c.results ?? 0; }
      }
    }
  }
  const own: Partial<Rates> = {};
  if (imp >= 1000) { own.cpm = (spend / imp) * 1000; own.ctr = clicks / imp; }
  if (lpvClicks >= 50) own.land = lpv / lpvClicks;
  if (leadLpv >= 20 && leads >= 3) own.lead = leads / leadLpv;
  return { own, imp, leads };
}

function plan(jobs: number, r: Rates) {
  const leads = jobs / r.close, lpv = leads / r.lead, clicks = lpv / r.land, imp = clicks / r.ctr;
  return { leads, lpv, clicks, imp, budget: (imp * r.cpm) / 1000 };
}

const fmt = (v: number) => Math.ceil(v).toLocaleString("en-US");
const pctS = (v: number) => `${(v * 100).toFixed(v < 0.1 ? 1 : 0)}%`;

export function FunnelPlanner({ paid }: { paid: Paid }) {
  const e = paid.economics ?? {};
  const { bench: BENCH, good: GOOD } = pointsOf(benchOf(paid));
  const { own } = ownRates(paid);
  const start: Rates = {
    cpm: own.cpm ?? BENCH.cpm, ctr: own.ctr ?? BENCH.ctr, land: own.land ?? BENCH.land, lead: own.lead ?? BENCH.lead,
    close: e.lead_to_customer_rate ?? BENCH.close,
  };
  const [jobs, setJobs] = useState(10);
  const [r, setR] = useState<Rates>(start);
  const src = (k: Key) => (k === "close" ? (e.lead_to_customer_rate ? "your close rate" : "benchmark") : own[k] != null ? "your account" : "benchmark");
  const p = plan(jobs, r);
  const left = Math.max(0, paid.cap - paid.month.projected);
  const fits = paid.cap > 0 && p.budget <= paid.cap;
  const revenue = e.avg_order_value ? jobs * e.avg_order_value : null;
  const profit = revenue != null && e.gross_margin ? revenue * e.gross_margin - p.budget : null;

  // Weakest step: the one whose move to a realistic "good" level saves the most budget.
  const fixes = (["ctr", "land", "lead", "close", "cpm"] as Key[]).map((k) => {
    const better = k === "cpm" ? Math.min(r.cpm, GOOD.cpm) : Math.max(r[k], GOOD[k]);
    return { k, better, budget: plan(jobs, { ...r, [k]: better }).budget };
  }).filter((f) => f.better !== r[f.k]).sort((a, b) => a.budget - b.budget);
  const best = fixes[0];
  const NAME: Record<Key, string> = { cpm: "cost per 1,000 views", ctr: "click rate", land: "landing rate", lead: "lead rate", close: "close rate" };
  const HOW: Record<Key, string> = {
    cpm: "a broader audience or a less crowded time of year",
    ctr: "a new hook or first frame (creative)",
    land: "a faster landing page",
    lead: "the landing page or the offer (a lead magnet, a clearer form, a phone button)",
    close: "faster replies, a fixed quote, follow-ups (sales, not ads)",
  };

  const steps: { label: string; value: number; rateKey?: Key; rateLabel?: string }[] = [
    { label: "impressions", value: p.imp, rateKey: "cpm", rateLabel: "CPM $" },
    { label: "link clicks", value: p.clicks, rateKey: "ctr", rateLabel: "click rate" },
    { label: "page views", value: p.lpv, rateKey: "land", rateLabel: "landing rate" },
    { label: "leads", value: p.leads, rateKey: "lead", rateLabel: "lead rate" },
    { label: "jobs", value: jobs, rateKey: "close", rateLabel: "close rate" },
  ];

  return (
    <section className="rounded-2xl border border-line bg-panel p-4 text-sm">
      <div className="flex flex-wrap items-baseline gap-2">
        <h2 className="font-semibold">Funnel planner</h2>
        <span className="text-xs text-muted">work backward from the jobs you want to the budget it takes</span>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <label htmlFor="plan-jobs">Jobs I want this month</label>
        <input id="plan-jobs" type="number" min={1} value={jobs} onChange={(ev) => setJobs(Math.max(1, Number(ev.target.value) || 1))}
          className="w-20 rounded-lg border border-line bg-panel-2 px-2 py-1" />
        <button onClick={() => setR(start)} className="ml-auto rounded border border-line px-2 py-0.5 text-xs hover:bg-panel-2">reset rates</button>
      </div>

      <div className="mt-3 grid gap-2 sm:grid-cols-5">
        {steps.map((s) => (
          <div key={s.label} className="rounded-xl border border-line bg-panel-2/40 p-2.5">
            <div className="text-lg font-semibold">{fmt(s.value)}</div>
            <div className="text-xs text-muted">{s.label}</div>
            {s.rateKey && (
              <label className="mt-2 block text-[11px] text-muted">
                {s.rateLabel}{" "}
                <input type="number" step="any" min={0}
                  value={s.rateKey === "cpm" ? Number(r.cpm.toFixed(2)) : Number((r[s.rateKey] * 100).toFixed(2))}
                  onChange={(ev) => {
                    const v = Number(ev.target.value);
                    if (!(v > 0)) return;
                    setR({ ...r, [s.rateKey!]: s.rateKey === "cpm" ? v : Math.min(100, v) / 100 });
                  }}
                  className="w-16 rounded border border-line bg-panel px-1 py-0.5 text-xs text-[inherit]" />
                {s.rateKey !== "cpm" && "%"}
                <span className={`block ${src(s.rateKey) === "benchmark" ? "text-viral" : "text-above"}`}>{src(s.rateKey)}</span>
              </label>
            )}
          </div>
        ))}
      </div>

      <div className="mt-3 grid gap-3 sm:grid-cols-3">
        <div>
          <div className="text-xs text-muted">budget needed</div>
          <div className={`text-xl font-semibold ${fits ? "" : "text-mega"}`}>{usd(p.budget)}</div>
          <div className="text-xs text-muted">{usd(p.budget / 30, 0)}/day over 30 days · {usd(p.budget / p.leads, 0)} per lead</div>
        </div>
        <div>
          <div className="text-xs text-muted">monthly cap</div>
          <div className="text-xl font-semibold">{paid.cap > 0 ? usd(paid.cap) : "not set"}</div>
          <div className={`text-xs ${fits ? "text-above" : "text-mega"}`}>
            {paid.cap <= 0 ? "set a cap below to compare" : fits ? `fits, ${usd(paid.cap - p.budget)} to spare` : `${usd(p.budget - paid.cap)} over the cap`}
            {paid.cap > 0 && ` · ${usd(left)} left this month`}
          </div>
        </div>
        <div>
          <div className="text-xs text-muted">profit after ads</div>
          <div className={`text-xl font-semibold ${profit != null && profit < 0 ? "text-mega" : ""}`}>{profit != null ? usd(profit) : "—"}</div>
          <div className="text-xs text-muted">
            {revenue != null && e.gross_margin ? `${fmt(jobs)} × ${usd(e.avg_order_value)} × ${Math.round(e.gross_margin * 100)}% margin − ads` : "add economics (avg_order_value, gross_margin) to the profile"}
          </div>
        </div>
      </div>

      {best && best.budget < p.budget * 0.9 && (
        <p className="mt-3 rounded-lg border border-viral/40 bg-viral/10 p-2.5">
          <b>Cheapest fix: the {NAME[best.k]}.</b> From {best.k === "cpm" ? usd(r.cpm, 2) : pctS(r[best.k])} to{" "}
          {best.k === "cpm" ? usd(best.better, 2) : pctS(best.better)} brings the budget to <b>{usd(best.budget)}</b>{" "}
          ({usd(p.budget - best.budget)} less) for the same {fmt(jobs)} jobs. Work on {HOW[best.k]} before raising the budget.
        </p>
      )}
      <p className="mt-2 text-[11px] text-muted">
        Rates come from this month&apos;s campaigns once there&apos;s enough data (1,000 impressions, 50 clicks, 3 leads); until then
        they&apos;re rough benchmarks for a local service business. Edit any rate to try a scenario; nothing is saved or spent.
      </p>
    </section>
  );
}

// ---- spend by funnel stage ----

const COLD: Record<string, FunnelStage> = {
  OUTCOME_AWARENESS: "tofu", BRAND_AWARENESS: "tofu", REACH: "tofu", VIDEO_VIEWS: "tofu", OUTCOME_ENGAGEMENT: "tofu",
  POST_ENGAGEMENT: "tofu", OUTCOME_TRAFFIC: "tofu", LINK_CLICKS: "tofu", TRAFFIC: "tofu", ENGAGEMENT: "tofu",
  DISPLAY: "tofu", VIDEO: "tofu", DEMAND_GEN: "tofu", DISCOVERY: "tofu",
  OUTCOME_LEADS: "bofu", OUTCOME_SALES: "bofu", CONVERSIONS: "bofu", LEAD_GENERATION: "bofu", MESSAGES: "bofu",
  WEB_CONVERSIONS: "bofu", PRODUCT_SALES: "bofu", SEARCH: "bofu", PERFORMANCE_MAX: "bofu", LOCAL_SERVICES: "bofu", LOCAL: "bofu",
};

/** The campaign's stage: the profile's paid.stages override, a tofu/mofu/bofu or "retarget" in its name, else a guess
 *  from the objective (and, on Meta, whether an ad set targets a custom audience). */
export function stageOf(c: Campaign, overrides: Record<string, FunnelStage> = {}): { stage: FunnelStage | null; why: string } {
  const o = overrides[c.id] ?? overrides[c.name];
  if (o) return { stage: o, why: "set in the profile (paid.stages)" };
  const nm = c.name.toLowerCase();
  for (const s of ["tofu", "mofu", "bofu"] as FunnelStage[]) if (nm.includes(s)) return { stage: s, why: "from the campaign name" };
  if (/retarget|remarket|warm/.test(nm)) return { stage: "mofu", why: "retargeting, from the campaign name" };
  const g = COLD[(c.objective ?? "").toUpperCase()];
  if (!g) return { stage: null, why: "objective unknown: set it in paid.stages" };
  if (c.warm && g === "tofu") return { stage: "mofu", why: `${c.objective} to a custom (warm) audience` };
  return { stage: g, why: `${c.objective}${c.warm ? " to a custom (warm) audience" : c.warm === false ? " to a cold audience" : ""}` };
}

export const STAGE_INFO: Record<FunnelStage, { label: string; color: string; bar: string; what: string }> = {
  tofu: { label: "TOFU", color: "text-rise", bar: "bg-rise", what: "reach: rankings, stories, quick surprises" },
  mofu: { label: "MOFU", color: "text-viral", bar: "bg-viral", what: "trust: tutorials, lessons from real jobs, to people who saw us" },
  bofu: { label: "BOFU", color: "text-above", bar: "bg-above", what: "the lead: before/after, case studies, the offer" },
};

export function StageTag({ c, overrides }: { c: Campaign; overrides?: Record<string, FunnelStage> }) {
  const { stage, why } = stageOf(c, overrides);
  if (!stage) return null;
  const s = STAGE_INFO[stage];
  return <span title={`${s.what} · ${why}`} className={`ml-1.5 rounded px-1 text-[10px] font-semibold ring-1 ring-current/30 ${s.color}`}>{s.label}</span>;
}

export function StageSplit({ paid }: { paid: Paid }) {
  const spend: Record<FunnelStage | "unknown", number> = { tofu: 0, mofu: 0, bofu: 0, unknown: 0 };
  let n = 0, coldBofu = 0;
  for (const pl of paid.platforms as PaidPlatform[]) {
    for (const c of paid.snapshot?.platforms[pl]?.campaigns ?? []) {
      if (!c.month_spend) continue;
      const { stage } = stageOf(c, paid.stages);
      spend[stage ?? "unknown"] += c.month_spend;
      n++;
      if (stage === "bofu" && c.warm === false && pl === "meta") coldBofu += c.month_spend;
    }
  }
  const total = spend.tofu + spend.mofu + spend.bofu + spend.unknown;
  if (!n || !total) return null;
  const share = (v: number) => (v / total) * 100;
  const notes: string[] = [];
  if (!spend.tofu && !spend.mofu) notes.push("Nothing builds warm audiences: all spend asks for the lead. Cheap TOFU video reach (or boosted organic reels) gives MOFU and BOFU ads viewers to retarget.");
  if (spend.tofu && !spend.mofu && !spend.bofu) notes.push("Reach with nothing after it: retarget the video viewers and page visitors with a MOFU or BOFU ad.");
  if (coldBofu && coldBofu === spend.bofu && spend.bofu / total > 0.8) notes.push("The lead campaigns go to cold audiences only. That's normal at the start; once there are viewers and visitors, a retargeting ad set usually gets cheaper leads.");
  if (spend.unknown) notes.push(`${usd(spend.unknown, 0)} is on campaigns whose stage can't be guessed: set them in paid.stages in the profile.`);

  return (
    <section className="rounded-2xl border border-line bg-panel p-4 text-sm">
      <div className="flex flex-wrap items-baseline gap-2">
        <h2 className="font-semibold">Spend by funnel stage</h2>
        <span className="text-xs text-muted">this month, {n} campaign{n > 1 ? "s" : ""} with spend</span>
      </div>
      <div className="mt-3 flex h-3 overflow-hidden rounded-full bg-panel-2" aria-hidden>
        {(["tofu", "mofu", "bofu"] as FunnelStage[]).map((s) => <div key={s} className={STAGE_INFO[s].bar} style={{ width: `${share(spend[s])}%` }} />)}
      </div>
      <div className="mt-2 grid gap-2 sm:grid-cols-3">
        {(["tofu", "mofu", "bofu"] as FunnelStage[]).map((s) => (
          <div key={s}>
            <span className={`font-semibold ${STAGE_INFO[s].color}`}>{STAGE_INFO[s].label}</span>{" "}
            {usd(spend[s], 0)} <span className="text-muted">({Math.round(share(spend[s]))}%)</span>
            <div className="text-[11px] text-muted">{STAGE_INFO[s].what}</div>
          </div>
        ))}
      </div>
      {notes.map((t) => <p key={t} className="mt-2 text-xs">{t}</p>)}
      <p className="mt-2 text-[11px] text-muted">
        Stages are guessed from each campaign&apos;s objective and audience (hover a tag in the table to see why); override in
        the profile under paid.stages.
      </p>
    </section>
  );
}
