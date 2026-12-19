---
name: ads
description: Run a business's own paid ads (Meta Facebook/Instagram, Google Ads, TikTok Ads) from viral-scout - read the ad accounts, review what's running and what each result costs, plan a campaign from a brief (goal, budget, area, audience), check it against the business's monthly cap, then build and launch it through Meta's official ads connector, and pause or rebudget campaigns. Use when the user asks to launch, set up, check, pause, scale or fix ads or a campaign, asks what their ads cost or return, or names a goal, budget, geo or audience for ads. Also audits an ad account (read-only checklist: tracking, structure, creative, budget). Args - /ads <profile> [audit | brief or request].
---

# Ads (your own ad accounts)

Repo: `D:\repo\viral-scout`. Run from there with `PYTHONIOENCODING=utf-8`. Docs: `docs/paid-ads.md`.
Competitors' ads are the ads scout (`/viral-scout <profile> ads`); this skill is the business's OWN accounts.

**This spends real money.** Every euro or dollar comes from the owner's ad account. The rules below are not optional.

## Hard rules

0. **Readiness gate (Meta).** Before building any Meta campaign, read `meta-readiness.md` in this skill's folder
   and Meta's guide (https://www.facebook.com/business/m/conversion-campaign). Every check must pass: pixel firing,
   Lead event set up, **≥ 50 events a week** on the optimization event, Conversions API on, a budget that can reach
   50 a week, and creative the owner approved. Any check fails → don't build, don't launch, and don't switch the
   optimization goal to get around it. Tell the owner what's missing and stop. A request to "run an ad" doesn't
   override this. Only an explicit, informed owner decision does: tell them which check fails and what it costs
   (Meta optimizing with almost no data), ask once, and run it only as a small, labeled test. Log it as such.
1. **The cap.** Before you launch, resume or raise anything, run
   `python -m viral_scout paid <profile> cap <daily_usd>` (or `--lifetime <usd>` for a lifetime budget).
   Exit code 3 / "REFUSED" → do not create or start it. Say why (the numbers it printed) and stop.
   No cap set (0) → nothing may start: ask the owner to set one on the dashboard's Paid ads page.
2. **Build paused, then start.** Create the campaign, ad sets and ads PAUSED, read them back, check the targeting,
   budget, schedule, landing URL and copy, and only then set them ACTIVE. One campaign per request unless the
   owner asked for more.
3. **Record it.** After launching (or changing) anything through a connector, run
   `python -m viral_scout paid <profile> log launch "<campaign name>: <goal>, $<daily>/day, <geo>, <audience>" --platform meta --campaign <id> --amount <daily> --by claude`
   then `python -m viral_scout paid <profile> pull`. Use `log change`, `log pause` the same way.
4. **Pausing is always fine.** `python -m viral_scout paid <profile> pause <meta|google|tiktok> <campaign_id> --by claude`.
   Resume / budget changes: `paid <profile> resume|budget …` (they run the cap check themselves).
5. **Unattended means no spend.** In a scheduled job, only read and report.
6. **Ads rules.** Meta special ad categories (housing, employment, credit/financing, social issues): declare them
   when they apply and accept the targeting limits. No claims we can't prove ("#1", "best", savings promises,
   fake urgency), no before/after where banned, FTC endorsement rules. The business's compliance note (profile
   `studio.compliance`) wins over anything here. Never copy a competitor's wording, brand or creative.
7. **Ask when the brief is thin.** Missing goal, daily budget, area or audience → ask (in a live session) or stop
   and say what's missing (headless). Never guess the budget.

## Audit (`/ads <profile> audit`)

Read-only. Follow `audit.md` in this skill's folder: measurement first, then each platform, every check pass / fail /
unknown / n/a with its evidence, the 3 most important fixes, saved to the vault. Change nothing.

For the business around the account (competitors' packaging, offers, prices, negative reviews, the sales funnel's
conversion and cost per step, SMART growth points), use the growth audit in `strategy.md` section 5.

## Steps

1. **State.** `python -m viral_scout paid <profile> status` (pull first if the snapshot is older than a day):
   the cap, spent, projected month, what's running, cost per result. The brief is in `profiles/<profile>.yaml`
   under `paid.brief`; the owner's request overrides it.
2. **Own history first:** `python -m viral_scout paid <profile> history`: every ad this business ever ran, deleted ones
   included, best cost per lead first, with all-time totals, the text, why each one stopped and the owner's own
   verdicts (`owner:` lines). Build on what brought leads or cheap page views; never rebuild an angle, format or
   creative the owner rejected there. Its "By tag" block (from 10 ads with 1,000+ impressions) says which services,
   offers and angles bring leads cheapest: lead with those. When the owner rejects or deletes an ad, keep why:
   `paid <profile> note <ad_id> "<their words>"`; fix a wrong auto tag with `paid <profile> tag <ad_id> +x -y`.
2b. **After the click:** `python -m viral_scout paid <profile> site` (Google Analytics, last 28 days; needs
   `paid.site.ga4_property`): ad visits, form starts, phone/text taps and leads per landing page and per ad
   (utm_content = ad id), and ✗ / ! / ✓ findings. It decides the plan: send each ad to the landing page that holds
   attention best for that service (✓), never to a page marked "loses people"; make the ad's headline and offer match
   that page's first screen. A ✗ on measurement ("Google Analytics doesn't count leads", "Nobody from the ads reaches
   the form") goes first in the report to the owner: more spend can't fix a page that doesn't convert, so say so before
   proposing a budget. Every ad's link carries the UTM convention below (utm_content={{ad.id}}), or its visits can't be
   matched to it next time. The same command prints **behaviour** from the site's own log (`paid.crm`), with Meta's
   data-center crawlers left out: which sources bring people who act (send, tap), how far down each landing page ad
   visitors get (sections seen, "left before scrolling", "saw the form"), devices, towns vs `paid.site.towns`, busiest
   hours, CRM leads per ad (`utm_content`). Use it: write for a phone in the Facebook app when most are mobile, put the
   offer and next step in the first screen when most leave before scrolling, tighten locations when many are out of
   area, schedule around the busiest hours, and judge ads by CRM leads per ad, never by Meta's link clicks (crawlers
   count there). In a live session the `analytics-mcp` connector can dig further (events by page, by day).
3. **Context** (read, don't run paid tools): MCP `viral-scout` → `ads_results` (competitors' long-running angles,
   offers, hooks), `demand_results` (what people search now, start-posting-by dates), `perf_results` (own ads:
   CTR, CPA, fatigue). The business: `profiles/<profile>.yaml` (`business`, `studio`) and its vault notes.
4. **Read the account** through the connector (Meta: the `meta-ads` MCP; Google: `paid status` or the `google-ads`
   MCP; TikTok: `paid status`). Pixel / conversion event set up? Existing audiences? Past winners? On Meta also try
   `ads_insights_performance_vs_peers` / `ads_insights_industry_benchmark`; when they return numbers, offer to save
   them as `paid.benchmarks` (docs/paid-ads.md "Benchmarks") with the date and peer group as `source`.
5. **Plan** in a few lines. Every ad image or video uses the business's site look: `python -m viral_scout video <profile> brand` (colors + fonts) and `data/brand/<profile>/brand.css` (`@font-face` + `--brand-*` variables) in any HTML creative. A video creative is made with `/studio-video` first (its §0, script and shot list, and the owner's OK on the plan before rendering); this skill takes over to build and launch it. (Read `strategy.md` first: funnel stage, offer rung, package features, the funnel
   decomposition that sets the budget): funnel stage (TOFU / MOFU / BOFU) and the offer it sells, objective →
   optimization event, budget and schedule, geo (radius / zips / metro),
   audience (broad + the brief's signals; exclusions such as current customers), placements, 2–3 creatives with
   hook / primary text (first 125 characters carry it) / headline ≤ 40 / CTA / landing URL with UTM
   (`utm_source=facebook&utm_medium=paid_social&utm_campaign={{campaign.id}}&utm_content={{ad.id}}`, docs/paid-ads.md
   "UTM convention": the CRM splits text and call leads per campaign by it), what success looks like (target cost per
   result from `economics.target_cpa`, else the max CPL in `paid status` / the Profit & planning page), and when to
   judge it (not before ~1,000 impressions per ad or 3–5 days; ~50 results for conversion optimization).
6. **Cap check** (rule 1). Refused → stop and report.
7. **Build** paused (rule 2), read back, start, **log** (rule 3), **pull**.
8. **Report** to the owner: what runs, budget, projected month vs cap, what to watch, when to look again. Write a
   short note to the vault: `<vault>/projects/<project>/05 Marketing/ads/<date>-<slug>.md` (plan, ids, budget, the
   check output).

## Platforms

- **Meta** (`meta-ads` MCP, official, hosted at mcp.facebook.com/ads): read, create, update, pause. If every call
  fails with a rollout/permission error, the account isn't in Meta's rollout yet: say so and stop.
- **Google Ads**: read with `paid <profile> status` (official Google Ads API) or the `google-ads` MCP (official,
  read-only: reports, keywords, search terms). Pause / resume / daily budget with the `paid` CLI (official API; a
  shared budget is refused). Creating a Google campaign: give the owner the exact setup to enter in Google Ads;
  don't use unofficial write servers.
- **TikTok Ads** (`tiktok-ads` MCP, TikTok's own hosted server, registered 2026-11-16; its tools and write access
  are only documented by third parties so far): read through it; before creating anything, list its tools and
  read back what each one did. Build paused, cap check and log exactly as for Meta. If it fails, fall back to
  `paid <profile> status` for reading, the `paid` CLI for pause / resume / budget, and give the owner the exact
  setup for TikTok Ads Manager.
- **Google Analytics 4** (`analytics-mcp`, Google's official server, read-only): sessions and key events on the
  business's site by source / medium / campaign. This is how a campaign is judged by leads, not clicks.
