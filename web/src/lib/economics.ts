/** The paid funnel and unit economics for the Funnel & economics page and the Funnel planner (client-safe).
 *  Formulas and names follow docs/performance.md ("E. Conversion and profit", "Max affordable CAC") and the
 *  profile's top-level `economics:` block; the limits themselves come precomputed from perf/kpis.py unit_economics()
 *  as `paid.limits`, so Your performance and this page can't disagree. The chain follows
 *  .claude/skills/ads/strategy.md section 3:
 *    impressions → link clicks (CTR) → landing page views (LPV rate) → leads (lead rate / CVR) → customers (lead-to-customer rate) → revenue (AOV)
 *  Leads: the CRM's Meta-ad leads (Pacing) when the CRM is connected, else the ad platform's result count.
 *  Customers: leads × lead_to_customer_rate (docs/performance.md CAC for lead-gen) until the CRM ties a paid job to an ad. */
import type { Campaign, Economics, Paid } from "@/lib/paid-format";

/** Benchmarks: rough rules of thumb for a small local-service Meta campaign (not Meta's numbers). A profile can
 *  override any of them under paid.benchmarks, e.g. with Meta's own peer benchmark once the account has enough data
 *  (ads_insights_industry_benchmark / ads_insights_performance_vs_peers in the /ads skill). `plan` is the point value
 *  the Funnel planner starts from, `fixed` a realistic "fixed" level for its cheapest-step advice. */
export const DEFAULT_BENCH = {
  ctr: { ok: 0.008, good: 0.015, plan: 0.012, fixed: 0.015, text: "1–2%" },
  land: { ok: 0.5, good: 0.7, plan: 0.75, fixed: 0.8, text: "70%+" },
  lead: { ok: 0.02, good: 0.05, plan: 0.05, fixed: 0.08, text: "2–10%" },
  close: { plan: 0.3, fixed: 0.4, text: "20–40%" },
  cpm: { good: 15, bad: 30, plan: 15, fixed: 12, text: "$10–25" },
  freq: { bad: 3, text: "under 3" },
};
export type Bench = typeof DEFAULT_BENCH;

/** The defaults with the profile's paid.benchmarks on top ({ctr: {good: 0.02, text: "…"}}…). */
export function benchOf(paid: Paid): Bench & { source: string } {
  const o = paid.benchmarks ?? {};
  const out = structuredClone(DEFAULT_BENCH) as Bench;
  for (const [k, v] of Object.entries(o.values ?? {})) if (k in out) Object.assign((out as Record<string, object>)[k], v);
  return { ...out, source: o.source || (o.values ? "the profile (paid.benchmarks)" : "rules of thumb for a small local-service campaign") };
}

export const ROI_GREAT = 2;          // ROI 200%+ = great (owner, 2026-12-02); the same bar as LTV : CAC = 3 : 1
export const MIN_IMPRESSIONS = 1000; // under this the rates swing too much to judge

export type Verdict = "good" | "ok" | "bad" | "early" | "info";

export type Totals = { spend: number; impressions: number; reach: number; clicks: number; page_views: number; leads: number; leadsFrom: string };

export function campaignsOf(paid: Paid): (Campaign & { platform: string })[] {
  const out: (Campaign & { platform: string })[] = [];
  for (const pl of paid.platforms) {
    const a = paid.snapshot?.platforms[pl];
    if (a?.ok) for (const c of a.campaigns) if (c.month_spend > 0 || c.running) out.push({ ...c, platform: pl });
  }
  return out;
}

export function totals(paid: Paid, only?: string): Totals {
  const cs = campaignsOf(paid).filter((c) => !only || c.id === only);
  const sum = (f: (c: Campaign) => number) => cs.reduce((s, c) => s + f(c), 0);
  const reach = sum((c) => (c.ads ?? []).reduce((s, a) => s + a.reach, 0));
  const platformLeads = sum((c) => c.results ?? 0);
  const crm = paid.snapshot?.pacing?.mtd;
  // The CRM sees texts and calls the pixel misses; it can't split them by campaign, so only for "all campaigns".
  const useCrm = !only && crm && !paid.snapshot?.pacing?.error && crm.ad_leads >= platformLeads;
  return {
    spend: sum((c) => c.month_spend), impressions: sum((c) => c.impressions), reach, clicks: sum((c) => c.clicks),
    page_views: sum((c) => c.landing_page_views ?? (c.ads ?? []).reduce((s, a) => s + (a.landing_page_views ?? 0), 0)),
    leads: useCrm ? crm!.ad_leads : platformLeads, leadsFrom: useCrm ? "the CRM (Meta-ad leads, texts and calls included)" : "the ad platform's pixel",
  };
}

export type Economy = ReturnType<typeof economy>;

export function economy(t: Totals, e: Economics, limits: Paid["limits"] = {}, bench: Bench = DEFAULT_BENCH) {
  const div = (a: number, b: number) => (b ? a / b : null);
  const early = t.impressions < MIN_IMPRESSIONS;
  const aov = e.avg_order_value ?? null, gm = e.gross_margin ?? null, l2c = e.lead_to_customer_rate ?? null;
  const customers = l2c != null ? t.leads * l2c : null;
  const revenue = customers != null && aov != null ? customers * aov : null;
  const contribution = revenue != null && gm != null ? revenue * gm - t.spend : null;   // docs: revenue × gross margin − spend
  const cpl = div(t.spend, t.leads);
  const cac = customers ? t.spend / customers : null;                                    // = CPA for lead-gen
  const ltvProfit = e.ltv && gm ? e.ltv * gm : null;                                     // perf/kpis.py ltv_profit()
  const rates = { ctr: div(t.clicks, t.impressions), land: div(t.page_views, t.clicks), lead: div(t.leads, t.page_views) };
  const usedLead = rates.lead && t.leads >= 3 ? rates.lead : bench.lead.plan;
  const firstCpl = limits?.max_cpl_first_order ?? null;
  return {
    early, customers, revenue, contribution, cpl, cac, ltvProfit, rates,
    cpc: div(t.spend, t.clicks), cpm: t.impressions ? (t.spend / t.impressions) * 1000 : null, freq: div(t.impressions, t.reach),
    costPerView: div(t.spend, t.page_views),
    roas: revenue != null && t.spend ? revenue / t.spend : null,
    roi: contribution != null && t.spend ? contribution / t.spend : null,                 // contribution margin ÷ spend
    ltvCac: ltvProfit && cac ? ltvProfit / cac : null,
    limits: limits ?? {},
    cplForGreat: firstCpl ? firstCpl / (1 + ROI_GREAT) : null,                             // the lead price that gives ROI 200%
    maxCpc: firstCpl ? firstCpl * usedLead * (rates.land ?? bench.land.plan) : null,
    usedLeadIsOwn: usedLead !== bench.lead.plan,
    expectedLeads: t.page_views * bench.lead.plan,
  };
}

/** good / ok / bad for a rate where higher is better; "early" under MIN_IMPRESSIONS. */
export function judge(v: number | null, b: { ok: number; good: number }, early: boolean): Verdict {
  if (v == null) return "info";
  if (early) return "early";
  return v >= b.good ? "good" : v >= b.ok ? "ok" : "bad";
}
