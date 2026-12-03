/** The paid funnel and unit economics, computed once for the Funnel & economics page (safe for client components).
 *  The chain follows .claude/skills/ads/strategy.md section 3:
 *    impressions → clicks (CTR) → page views (landing rate) → leads (lead rate) → jobs (close rate) → revenue (job value)
 *  Leads: the CRM's Meta-ad leads (Pacing) when the CRM is connected, else the ad platforms' own result count.
 *  Jobs: estimated from leads × paid.economics.close_rate (the CRM can't tie a paid job to an ad yet). */
import type { Campaign, Economics, Paid } from "@/lib/paid-format";

/** Rough rules of thumb for a small local-service Meta campaign, not Meta's numbers. */
export const BENCH = {
  ctr: { ok: 0.008, good: 0.015, text: "1–2%" },
  land: { ok: 0.5, good: 0.7, text: "70%+" },
  lead: { ok: 0.02, good: 0.05, text: "2–10%" },
  cpm: { good: 15, bad: 30, text: "$10–25" },
  freq: { bad: 3, text: "under 3" },
};
export const TYPICAL_LEAD_RATE = 0.05;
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
    leads: useCrm ? crm!.ad_leads : platformLeads, leadsFrom: useCrm ? "CRM (Meta-ad leads, texts and calls included)" : "the ad platform's pixel",
  };
}

export type Economy = ReturnType<typeof economy>;

export function economy(t: Totals, e: Economics) {
  const div = (a: number, b: number) => (b ? a / b : null);
  const early = t.impressions < MIN_IMPRESSIONS;
  const job = e.job_value_usd ?? null, margin = e.margin ?? null, close = e.close_rate ?? null;
  const orders = e.orders_per_customer || 1;
  const jobs = close != null ? t.leads * close : null;
  const revenue = jobs != null && job != null ? jobs * job : null;
  const gross = revenue != null && margin != null ? revenue * margin : null;
  const breakEvenCpl = job && margin && close ? job * margin * close : null;
  const ltv = job && margin ? job * margin * orders : null;
  const cpl = div(t.spend, t.leads);
  const cpa = jobs ? t.spend / jobs : null;
  const rates = { ctr: div(t.clicks, t.impressions), land: div(t.page_views, t.clicks), lead: div(t.leads, t.page_views) };
  const usedLead = rates.lead && t.leads >= 3 ? rates.lead : TYPICAL_LEAD_RATE;
  return {
    early, jobs, revenue, gross, ltv, orders, cpl, cpa, rates,
    cpc: div(t.spend, t.clicks), cpm: t.impressions ? (t.spend / t.impressions) * 1000 : null, freq: div(t.impressions, t.reach),
    costPerView: div(t.spend, t.page_views),
    roi: gross != null && t.spend ? (gross - t.spend) / t.spend : null,
    ltvCac: ltv && cpa ? ltv / cpa : null,
    breakEvenCpl,
    cplForGreat: breakEvenCpl ? breakEvenCpl / (1 + ROI_GREAT) : null,     // the lead price that gives ROI 200%
    cacForGreat: ltv ? ltv / 3 : null,                                     // the customer price that gives 3 : 1
    maxCpc: breakEvenCpl ? breakEvenCpl * usedLead * (rates.land ?? 0.8) : null,
    usedLeadIsOwn: usedLead !== TYPICAL_LEAD_RATE,
    expectedLeads: t.page_views * TYPICAL_LEAD_RATE,
  };
}

/** good / ok / bad for a rate where higher is better; "early" under MIN_IMPRESSIONS. */
export function judge(v: number | null, b: { ok: number; good: number }, early: boolean): Verdict {
  if (v == null) return "info";
  if (early) return "early";
  return v >= b.good ? "good" : v >= b.ok ? "ok" : "bad";
}
