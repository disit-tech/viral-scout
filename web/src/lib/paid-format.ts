/** Paid ads types and formatting, safe for client components (no fs). Loader: lib/paid.ts. */
export type PaidPlatform = "meta" | "google" | "tiktok" | "openai";
export const PLATFORM_NAMES: Record<PaidPlatform, string> = { meta: "Meta (Facebook + Instagram)", google: "Google Ads (search + Local Services)", tiktok: "TikTok Ads", openai: "OpenAI Ads (ChatGPT)" };

/** Ad platforms with no API for a small business: run in their own apps, recorded so the cap covers them
 *  (python -m viral_scout paid <p> manual …; same list as viral_scout/paid/core.py MANUAL). */
export const MANUAL_PLATFORMS: { id: string; name: string; why: string }[] = [
  { id: "nextdoor", name: "Nextdoor Ads", why: "neighbors only, by town; older homeowners use it a lot. Small daily budgets work." },
  { id: "yelp", name: "Yelp Ads", why: "pay per click; home-services clicks are pricey, so it pays off only at a few hundred $/month." },
  { id: "thumbtack", name: "Thumbtack", why: "pay per lead (about $15-80), often shared with other pros; good for first reviews." },
  { id: "angi", name: "Angi", why: "pay per lead, shared leads; similar to Thumbtack." },
  { id: "bing", name: "Microsoft (Bing) Ads", why: "cheaper clicks, older audience; imports Google campaigns in one click." },
  { id: "other", name: "Other", why: "anything else you pay for (a local paper, a flyer boost…)." },
];

export type AdRow = {
  id: string; name: string; status: string; running: boolean; image?: string | null; title?: string | null; body?: string | null;
  spend: number; impressions: number; reach: number; frequency: number; link_clicks: number; ctr: number;
  cpc: number | null; cpm: number | null; landing_page_views: number | null; results: number | null;
  cost_per_result: number | null; manage_url?: string;
  verdict?: "keep" | "pause" | "wait" | null; why?: string | null;   // the autopilot's per-ad call (paid/autopilot.py ad_verdicts)
  facebook_url?: string | null; instagram_url?: string | null;        // the ad's post on the Page / on Instagram
};
/** The 28-day diagnosis of one ad (from `perf`, finished days only), shown inside its Campaigns card. */
export type AdDiag = {
  problem: { title: string; evidence: string; investigate: string[] } | null;
  fatigue: string | null; impressions: number; through: string | null;
  curve: import("@/lib/perf").Curve | null; curve_summary: string | null; duration: number | null; platform: string;
};
export type Campaign = {
  id: string; name: string; status: string; running: boolean; objective?: string | null; ads?: AdRow[];
  daily_budget: number | null; budget_remaining: number | null; budget_level: string;
  start?: string | null; stop?: string | null; month_spend: number; impressions: number; clicks: number;
  results: number | null; cost_per_result: number | null; platform?: string; spend_reported?: boolean;
  landing_page_views?: number | null; warm?: boolean; agent?: boolean;
};
export type Account = {
  ok: boolean; account?: string; name?: string; currency?: string; account_status?: string | number; month_spend?: number;
  result_label?: string; campaigns: Campaign[]; manage_url?: string; ads_note?: string | null; error?: string; missing?: "account" | "key"; note?: string;
  agent?: BusinessAgent;
};
/** OpenAI Ads: the Sponsored Business Agent (viral_scout/paid/openai_ads.py _agent). Partial, captured conversations only. */
export type AgentReport = { conversations: number | null; user_turns: number | null; turns_per_conversation: number | null;
  return_events: number | null; revisited_conversations: number | null; window: string; report_date: string | null; coverage: string | null };
export type BusinessAgent = { build_url: string; status?: "published" | "none" | "no_report" | "error"; error?: string; d7?: AgentReport; d30?: AgentReport };
export type LogRow = { at: string; by: string; action: string; platform: string; campaign: string; amount_usd: number | null; text: string };
export type Brief = { goal?: string; daily_budget_usd?: number; geo?: string; audience?: string; offer?: string; landing?: string; notes?: string };
export type PacingTotals = { spend: number; clicks: number; page_views: number; leads: number; ad_leads: number; visitors: number;
  sales: number; sales_usd: number; cpl: number | null; conversion: number | null };
export type PacingPlan = { revenue_usd?: number | null; spend?: number | null; sales?: number | null; leads?: number | null };
export type Pipeline = { stages: { leads: number; qualified: number; booked: number; won: number; lost: number };
  close: { ad_leads: number; won: number; rate: number | null; decided: number };
  speed: { median_min: number | null; over_sla: number; unanswered: number; sla_min: number; n: number } };
export type PaceHistoryDay = { date: string; spend: number; clicks: number; visitors: number; leads: number; sales: number; sales_usd: number;
  by: Record<string, { spend: number; clicks: number; leads?: number }>;
  ch?: Record<string, { visitors: number; leads: number; sales: number; sales_usd: number; spend?: number; clicks?: number }> };
export type PaceChannel = { k: string; label: string; paid: boolean };
export type Pacing = { history?: PaceHistoryDay[]; channels?: PaceChannel[]; pipeline?: Pipeline | null; date: string; month: string; days_gone: number; days_in_month: number; notes: string[]; error?: string;
  days: (Omit<PacingTotals, "cpl" | "conversion"> & { date: string; pixel_leads: number })[];
  yesterday: PacingTotals; mtd: PacingTotals; plan: PacingPlan; plan_to_date: PacingPlan };
/** The profile's top-level economics block (docs/performance.md), shared with Your performance. */
export type Economics = { avg_order_value?: number; gross_margin?: number; ltv?: number; lead_to_customer_rate?: number;
  payback_months?: number; monthly_revenue_per_customer?: number; target_cpa?: number;
  /** "measured" when the CRM's close rate of ad leads (10+) replaced the profile's estimate. */
  lead_to_customer_source?: string };
/** perf/kpis.py unit_economics(): what a customer, lead or click may cost. */
export type Limits = Partial<Record<"max_cpa_first_order" | "break_even_roas" | "max_cac_lifetime" | "target_cac_3to1" | "max_cpl"
  | "max_cpl_first_order" | "max_cac_payback" | "target_cpa", number>>;
export type FunnelStage = "tofu" | "mofu" | "bofu";
/** After the click: what people from the ads do on the site (GA4, viral_scout/paid/site.py), last 28 days. */
export type SiteNums = { sessions: number; engaged: number; seconds: number; starts: number; contacts: number; leads: number;
  engaged_rate: number | null; avg_seconds: number | null };
export type SiteFinding = { level: "fix" | "watch" | "good"; title: string; evidence: string; fix: string };
export type Site = { ok: boolean; error?: string; missing?: string; property?: string; since?: string; until?: string;
  totals?: Record<"paid" | "social_untagged" | "other", SiteNums>;
  pages?: (SiteNums & { page: string })[];
  ads?: Record<string, SiteNums & { campaign: string; pages: Record<string, number> }>;
  key_events?: string[] | null; findings?: SiteFinding[] };

/** Behaviour on the site from its own event log (viral_scout/paid/behavior.py); Meta's crawlers left out. */
export type Behavior = { ok: boolean; error?: string; since?: string; until?: string; crawlers?: Record<string, number>;
  sources?: { source: string; visits: number; mobile: number; pages: number; engaged: number; reached_form: number; started: number; sent: number; tapped: number }[];
  ads?: { visits: number; returning: number | null; devices: Record<string, number>; hours: Record<string, number>;
    pages: { page: string; visits: number; reached_form: number; saw_nothing: number; sections: { section: string; share: number }[] }[];
    geo: { towns: { town: string; visits: number; in_area: boolean | null }[]; in_area_share: number | null } };
  leads?: { all: number; meta: number; by_ad: Record<string, number>; by_page: Record<string, number> };
  clarity?: { sessions: number; rage: number; dead: number; quickback: number; errors: number; scroll_depth: number | null; in_app: number } | null;
  findings?: SiteFinding[] };

export type Paid = {
  economics?: Economics;
  limits?: Limits;
  /** paid.benchmarks in the profile: overrides of web/src/lib/economics.ts DEFAULT_BENCH, and where they came from. */
  benchmarks?: { source?: string; values?: Record<string, Record<string, number | string>> }; stages?: Record<string, FunnelStage>;
  profile: string; cap: number; platforms: PaidPlatform[]; accounts: Partial<Record<PaidPlatform, string>>; brief: Brief;
  snapshot: { pulled: string; platforms: Partial<Record<PaidPlatform | "manual", Account>>; pacing?: Pacing; site?: Site; behavior?: Behavior } | null;
  month: { spent: number; running: number; projected: number; days_left: number; check: string;
    rows: { platform: string; campaign: string; id: string; to_spend: number }[] };
  log: LogRow[];
};

export const usd = (v: number | null | undefined, digits = 0) =>
  v == null ? "—" : `$${v.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits })}`;
