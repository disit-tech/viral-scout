"use client";

import Link from "next/link";
import { useState } from "react";
import { FunnelPlanner } from "@/components/PaidFunnel";
import { MIN_IMPRESSIONS, ROI_GREAT, benchOf, campaignsOf, economy, judge, totals, type Verdict } from "@/lib/economics";
import { usd, type Paid } from "@/lib/paid-format";

/** Funnel & economics: is the paid funnel making money? Every number shows once:
 *  scorecard (the five the owner watches) → funnel (counts and step rates) → unit economics (per customer)
 *  → funnel planner (backward from jobs to budget) → formula guide. Follows .claude/skills/ads/strategy.md. */

const TONE: Record<Verdict, string> = {
  good: "bg-above/15 text-above ring-above/40", ok: "bg-viral/15 text-viral ring-viral/40", bad: "bg-mega/15 text-mega ring-mega/40",
  early: "bg-panel-2 text-muted ring-line", info: "bg-rise/10 text-rise ring-rise/30",
};
const WORD: Record<Verdict, string> = { good: "on target", ok: "ok", bad: "off target", early: "too early", info: "" };
const n = (v: number | null | undefined, d = 0) => (v == null ? "—" : v.toLocaleString("en-US", { maximumFractionDigits: d }));
const pct = (v: number | null | undefined) => (v == null ? "—" : `${(v * 100).toFixed(v < 0.1 ? 1 : 0)}%`);

function Tile({ label, value, sub, tone, big }: { label: string; value: string; sub?: string; tone: Verdict; big?: boolean }) {
  return (
    <div className={`rounded-xl px-3 py-2.5 ring-1 ${TONE[tone]}`}>
      <div className="flex items-baseline justify-between gap-2 text-[10px] uppercase tracking-wide opacity-80">
        <span>{label}</span>{WORD[tone] && <span className="normal-case tracking-normal">{WORD[tone]}</span>}
      </div>
      <div className={`${big ? "text-2xl" : "text-xl"} font-bold leading-tight`}>{value}</div>
      {sub && <div className="mt-0.5 text-[11px] text-muted">{sub}</div>}
    </div>
  );
}

export default function EconomicsView({ paid }: { paid: Paid }) {
  const cs = campaignsOf(paid);
  const [only, setOnly] = useState("");
  const e = paid.economics ?? {};
  const t = totals(paid, only || undefined);
  const BENCH = benchOf(paid);
  const x = economy(t, e, paid.limits, BENCH);
  const L = x.limits;
  const hasEcon = !!(e.avg_order_value && e.gross_margin && e.lead_to_customer_rate);
  const base = `/p/${paid.profile}`;
  const pm = paid.snapshot?.pacing?.mtd;
  const mer = pm && pm.spend ? pm.sales_usd / pm.spend : null;   // MER: total revenue ÷ total marketing spend

  // 1. Scorecard
  const cplTone: Verdict = x.cpl == null ? (x.early ? "early" : "info") : x.cplForGreat && x.cpl <= x.cplForGreat ? "good"
    : L.max_cpl_first_order && x.cpl <= L.max_cpl_first_order ? "ok" : "bad";
  const cacTone: Verdict = x.cac == null ? (x.early ? "early" : "info") : L.target_cac_3to1 && x.cac <= L.target_cac_3to1 ? "good"
    : L.max_cpa_first_order && x.cac <= L.max_cpa_first_order ? "ok" : "bad";
  const roiTone: Verdict = x.roi == null ? "info" : t.leads === 0 && x.early ? "early" : x.roi >= ROI_GREAT ? "good" : x.roi >= 0 ? "ok" : "bad";
  // ROAS bands for local services (market-ads): 2× acceptable, 3× good, 5× excellent; on revenue, so below
  // 1 ÷ gross margin (break_even_roas) it still loses money whatever the band says.
  const roasTone: Verdict = x.roas == null ? "info" : t.leads === 0 && x.early ? "early"
    : L.break_even_roas && x.roas < L.break_even_roas ? "bad" : x.roas >= 3 ? "good" : "ok";

  // 2. Funnel steps (strategy.md section 3)
  const steps: { label: string; count: string; rate?: string; rateName?: string; tone: Verdict; note?: string }[] = [
    { label: "Impressions", count: n(t.impressions), tone: "info", note: t.reach ? `${n(t.reach)} people · seen ${x.freq?.toFixed(1)}× each` : undefined },
    { label: "Link clicks", count: n(t.clicks), rate: pct(x.rates.ctr), rateName: `CTR · ${BENCH.ctr.text}`, tone: judge(x.rates.ctr, BENCH.ctr, x.early) },
    { label: "Page views", count: n(t.page_views), rate: pct(x.rates.land), rateName: `landing rate · ${BENCH.land.text}`, tone: judge(x.rates.land, BENCH.land, x.early) },
    { label: "Leads", count: n(t.leads), rate: pct(x.rates.lead), rateName: `lead rate · ${BENCH.lead.text}`,
      tone: t.page_views < 20 ? "early" : judge(x.rates.lead, BENCH.lead, false) },
    { label: "Customers (est.)", count: n(x.customers, 1), rate: e.lead_to_customer_rate ? pct(e.lead_to_customer_rate) : undefined,
      rateName: e.lead_to_customer_source === "measured" ? "close rate of your ad leads (CRM)" : "lead-to-customer rate (profile estimate)", tone: "info" },
    { label: "Revenue (est.)", count: usd(x.revenue, 0), rate: e.avg_order_value ? usd(e.avg_order_value, 0) : undefined, rateName: "average job (AOV)", tone: "info" },
  ];

  return (
    <div className="space-y-5">
      <section className="rounded-2xl border border-line bg-panel p-5">
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <div>
            <h1 className="text-lg font-semibold">Profit &amp; planning</h1>
            <p className="text-sm text-muted">Is the paid funnel making money? This month, from the last pull ({paid.snapshot?.pulled?.replace("T", " ").slice(0, 16) ?? "never"}).</p>
          </div>
          <label className="text-xs text-muted">Campaign{" "}
            <select value={only} onChange={(ev) => setOnly(ev.target.value)} className="ml-1 rounded-lg border border-line bg-panel-2 px-2 py-1 text-sm text-text">
              <option value="">All campaigns</option>
              {cs.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </label>
        </div>

        <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-6">
          <Tile big label="Leads" value={n(t.leads)} tone={t.leads ? "good" : x.early ? "early" : "bad"}
            sub={t.leads ? `from ${t.leadsFrom}` : t.page_views ? `~${x.expectedLeads.toFixed(1)} expected at a ${pct(BENCH.lead.plan)} lead rate` : "no site visits yet"} />
          <Tile big label="Cost per lead" value={usd(x.cpl, 2)} tone={cplTone}
            sub={x.cplForGreat ? `≤ ${usd(x.cplForGreat, 2)} for ROI 200% · break-even ${usd(L.max_cpl_first_order, 0)}` : "spend ÷ leads"} />
          <Tile big label="CTR" value={pct(x.rates.ctr)} tone={judge(x.rates.ctr, BENCH.ctr, x.early)} sub={`link clicks ÷ impressions · ${BENCH.ctr.text}`} />
          <Tile big label="CPA / CAC" value={usd(x.cac, 2)} tone={cacTone}
            sub={L.target_cac_3to1 ? `per customer · ≤ ${usd(L.target_cac_3to1, 0)} for 3 : 1` : "spend ÷ new customers"} />
          <Tile big label="ROAS" value={x.roas == null ? "—" : `${x.roas.toFixed(1)}×`} tone={roasTone}
            sub={`revenue ÷ spend · 3×+ good${L.break_even_roas ? ` · under ${L.break_even_roas.toFixed(1)}× loses money` : ""}`} />
          <Tile big label="ROI" value={x.roi == null ? "—" : `${Math.round(x.roi * 100)}%`} tone={roiTone}
            sub={`(gross profit − spend) ÷ spend · ${ROI_GREAT * 100}%+ great`} />
        </div>
        <p className="mt-2 text-[11px] text-muted">
          {usd(t.spend, 2)} spent · {n(t.impressions)} impressions.
          {x.early ? ` Under ${n(MIN_IMPRESSIONS)} impressions the rates swing a lot: grey = too early to judge.` : ""}
          {" "}Green = on target, amber = ok, red = off target.
        </p>
      </section>

      <section className="rounded-2xl border border-line bg-panel p-5">
        <h2 className="font-semibold">Funnel</h2>
        <p className="text-[11px] text-muted">Each step with the share of the step before it. The red one is where the next test goes.</p>
        <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-6">
          {steps.map((s, i) => (
            <div key={s.label} className={`relative rounded-xl px-3 py-2.5 ring-1 ${TONE[s.tone]}`}>
              {i > 0 && <span className="absolute -left-2 top-1/2 hidden -translate-y-1/2 text-muted xl:inline">›</span>}
              <div className="text-[10px] uppercase tracking-wide opacity-80">{s.label}</div>
              <div className="text-xl font-bold leading-tight">{s.count}</div>
              {s.rate && <div className="text-[11px]"><span className="font-semibold">{s.rate}</span> <span className="text-muted">{s.rateName}</span></div>}
              {s.note && <div className="text-[11px] text-muted">{s.note}</div>}
            </div>
          ))}
        </div>
        <p className="mt-2 text-[11px] text-muted">
          Cost per step: {usd(x.cpm, 2)} per 1,000 impressions · {usd(x.cpc, 2)} per click · {usd(x.costPerView, 2)} per page view
          (cost per lead and per customer are in the scorecard). Leads come from {t.leadsFrom}; texts and calls count once they&apos;re logged in the CRM.
        </p>
      </section>

      <section className="rounded-2xl border border-line bg-panel p-5">
        <h2 className="font-semibold">Unit economics <span className="text-sm font-normal text-muted">· per customer</span></h2>
        {hasEcon ? (
          <>
            <div className="mt-3 grid grid-cols-2 gap-2 lg:grid-cols-4">
              <Tile label="LTV" value={usd(e.ltv ?? null, 0)} tone="info"
                sub={e.ltv && e.gross_margin ? `revenue per customer · ${usd(x.ltvProfit, 0)} gross profit` : "add economics.ltv"} />
              <Tile label="LTV : CAC" value={x.ltvCac ? `${x.ltvCac.toFixed(1)} : 1` : "—"}
                tone={x.ltvCac == null ? (x.early ? "early" : "info") : x.ltvCac >= 3 ? "good" : x.ltvCac >= 1 ? "ok" : "bad"}
                sub="LTV × gross margin ÷ CAC · 3 : 1 healthy · under 1 a loss" />
              <Tile label="Max CPL" value={usd(L.max_cpl_first_order, 2)} tone="info"
                sub={`first job: AOV × margin × lead-to-customer · lifetime ${usd(L.max_cpl, 2)}`} />
              <Tile label="Max CAC" value={usd(L.max_cpa_first_order, 0)} tone="info"
                sub={`first job: AOV × margin · lifetime ${usd(L.max_cac_lifetime, 0)}`} />
              <Tile label="Max per click" value={usd(x.maxCpc, 2)} tone={x.cpc != null && x.maxCpc ? (x.cpc <= x.maxCpc ? "good" : "bad") : "info"}
                sub={`max CPL × lead rate (${x.usedLeadIsOwn ? "yours" : `${pct(BENCH.lead.plan)} assumed`}) × landing rate · now ${usd(x.cpc, 2)}`} />
              <Tile label="Max CAC, payback" value={usd(L.max_cac_payback ?? null, 0)} tone="info"
                sub={L.max_cac_payback ? `recovered within ${e.payback_months} months` : "add economics.payback_months + monthly_revenue_per_customer"} />
              <Tile label="Break-even ROAS" value={L.break_even_roas ? `${L.break_even_roas.toFixed(1)}×` : "—"} tone="info" sub="1 ÷ gross margin" />
              <Tile label="Gross profit after ads" value={x.contribution == null ? "—" : `${x.contribution < 0 ? "−" : ""}${usd(Math.abs(x.contribution), 0)}`}
                tone={x.contribution == null ? "info" : x.contribution >= 0 ? "good" : x.early ? "early" : "bad"}
                sub="contribution margin: revenue × margin − spend (est.)" />
            </div>
            <p className="mt-2 text-[11px] text-muted">
              Same formulas as the per-ad diagnosis on <Link href={`${base}/paid`} className="text-rise hover:underline">Campaigns</Link> (docs/performance.md). First-job limits are the safe ones while
              repeat business is a guess. ROI 200% on the first job is stricter than LTV : CAC 3 : 1 over the lifetime. From the profile&apos;s <code>economics</code> block:
              AOV {usd(e.avg_order_value!, 0)}, gross margin {Math.round(e.gross_margin! * 100)}%, lead-to-customer {Math.round(e.lead_to_customer_rate! * 100)}%{e.ltv ? `, LTV ${usd(e.ltv, 0)}` : ""}.
              {mer != null ? ` MER this month (all sales ÷ ad spend, every channel): ${mer.toFixed(1)}×.` : ""}
            </p>
          </>
        ) : (
          <p className="mt-2 text-sm text-muted">Add an <code>economics</code> block (avg_order_value, gross_margin, lead_to_customer_rate, ltv) to the profile to see the limits. Format: docs/performance.md.</p>
        )}
      </section>

      <FunnelPlanner paid={paid} />

      <details className="rounded-2xl border border-line bg-panel p-5">
        <summary className="cursor-pointer font-semibold">Formula guide</summary>
        <table className="mt-3 w-full text-[12px]">
          <tbody>
            {[
              ["CTR", "link clicks ÷ impressions", BENCH.ctr.text, "Does the picture and first line stop the scroll? Low → change the creative."],
              ["CPM", "spend ÷ impressions × 1,000", BENCH.cpm.text, "The price of the audience. High → small or competitive audience."],
              ["Frequency", "impressions ÷ reach", BENCH.freq.text, "Above 3 people tune out and CTR drops."],
              ["CPC", "spend ÷ link clicks", "$1–2", "What one visitor costs."],
              ["Landing rate", "page views ÷ link clicks", BENCH.land.text, "Low → slow page or accidental clicks."],
              ["Lead rate", "leads ÷ page views", BENCH.lead.text, "Low → fix the page or the offer, not the ad."],
              ["CPL", "spend ÷ leads", "Meta B2C $5–20 · ≤ max CPL", "What one enquiry costs."],
              ["CPA / CAC", "ad spend ÷ new customers", "≤ LTV × margin ÷ 3", "What one customer costs. Customers = leads × lead-to-customer rate until the CRM ties jobs to ads. Blended CAC (all marketing ÷ all new customers) is MER's job."],
              ["ROI", "(gross profit − spend) ÷ spend", "200%+", "Profit per $1 of ads on the first job."],
              ["ROAS", "revenue ÷ spend", "2× ok · 3× good · 5× excellent", "Revenue per $1 of ads. Below 1 ÷ gross margin it loses money whatever the band."],
              ["MER", "all revenue ÷ all marketing spend", "", "The honest total, every channel together (Pacing's sales ÷ spend)."],
              ["LTV", "revenue per customer over their lifetime", "", "economics.ltv. LTV × gross margin is the profit side used for LTV : CAC."],
              ["LTV : CAC", "LTV × gross margin ÷ CAC", "3 : 1", "Under 1 : 1 every customer loses money."],
              ["Max CPL", "AOV × margin × lead-to-customer (first job) · LTV × margin × lead-to-customer (lifetime)", "", "The most a lead may cost before ads lose money."],
              ["Gross profit", "revenue − variable costs", "", "What's left for ads, rent and you."],
            ].map(([k, f, b, w]) => (
              <tr key={k} className="border-t border-line align-top">
                <td className="py-1.5 pr-3 font-medium whitespace-nowrap">{k}</td>
                <td className="pr-3 text-muted">{f}</td>
                <td className="pr-3 whitespace-nowrap text-rise">{b}</td>
                <td className="text-muted">{w}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-2 text-[11px] text-muted">Benchmarks: {BENCH.source}. Daily numbers against the plan: <Link href={`${base}/paid`} className="text-rise hover:underline">Paid ads → Pacing</Link>.</p>
      </details>
    </div>
  );
}
