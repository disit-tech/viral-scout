# Paid ads (your own ad accounts)

Each business's own ad accounts on Meta (Facebook and Instagram), Google Ads, TikTok Ads and OpenAI Ads (ads in ChatGPT), in one place: what's running, what it spends this month against a hard monthly cap, what each result costs, and Claude building and launching campaigns from a brief. Competitors' ads are a different feature: the [ads scout](ads-scout.md).

| | Where |
|---|---|
| Dashboard | business page → **Paid ads** tile and tab (`/p/<profile>/paid`) |
| Claude Code | `/ads <profile> [request]` (skill in `.claude/skills/ads/`) |
| CLI | `python -m viral_scout paid <profile> pull \| status \| pacing [--send] \| cap \| pause \| resume \| budget \| log \| ask \| enforce \| autopilot` |
| Data | `data/paid/<profile>.json` (last read), `data/paid/<profile>-log.jsonl` (every change), `web/data/paid/<profile>.json` (dashboard) |

## OpenAI Ads (ChatGPT)

Key `OPENAI_ADS_API_KEY` (ads.openai.com → Settings → Advertiser API key) in `.env`; the account id (`adacct_…`) in the
profile's `paid.accounts.openai`. One key reads one ad account, so a pull refuses a key that belongs to another account.
The card shows campaigns (budget in micros → USD, a lifetime budget counts what's left toward the cap), this month's
spend, clicks and conversions, the ads inside each campaign, and Pause / Resume / Budget. A running campaign with no
conversion events attached gets a note: its conversions stay 0. Code: `viral_scout/paid/openai_ads.py`.

**Business agent** (Sponsored Business Agent: a ChatGPT agent that answers for the business when someone opens the ad).
It is built and published only in Ads Manager (Tools → Business agent; the card links there). The API reads its report:
conversations, user messages, messages per conversation and return visits for 7 and 30 days, partial captured
traffic only, no transcripts, not tied to ads. The card also says which campaigns open the agent. Leads that stay in
the chat never reach the CRM, so the agent should send people to the quote form or the phone.

## Before the first Meta campaign: is the account ready?

Meta's own guide (https://www.facebook.com/business/m/conversion-campaign) has preconditions: a working pixel, the
conversion event set up, **at least 50 events a week** on the event the campaign optimizes for, and the
Conversions API. Claude checks all of them before building anything, and refuses to launch while one fails.
Switching to a "cheaper" goal such as landing page views to get around the rule doesn't count. The checklist,
how to verify each item, and the quirks of Meta's screens (the uneditable "daily spending limit", "ads approved"
emails for paused ads, the CAPI token wizard) are in
[`.claude/skills/ads/meta-readiness.md`](../.claude/skills/ads/meta-readiness.md).

## Ad strategy

How Claude decides what an ad says and to whom: the package of features over one quality, content per funnel stage
(TOFU rankings and stories, MOFU tutorials and lessons, BOFU before/after and case studies), the funnel worked
backward from the jobs wanted to the budget, the offer ladder (lead magnet → tripwire → main product → upsell →
return path) and a growth audit of the business with SMART growth points. All in
[`.claude/skills/ads/strategy.md`](../.claude/skills/ads/strategy.md).

The dashboard shows it on two pages, **Paid ads** (per campaign) and **Funnel & economics** (`/p/<profile>/economics`):

- **Stage tags and Spend by funnel stage.** Each campaign gets a TOFU / MOFU / BOFU tag (hover it for the reason):
  `paid.stages` in the profile first, then `tofu` / `mofu` / `bofu` or "retarget" in the campaign name, then the
  objective (reach, views, engagement, traffic = TOFU; leads, sales, Google Search, Performance Max = BOFU). On
  Meta, a reach or traffic campaign whose ad sets target a custom audience counts as MOFU. The card splits this
  month's spend by stage and says when a stage is missing (nothing building warm audiences, or reach with nothing
  after it).
- **Funnel & economics page** (one place, each number once). Formulas and names are the ones in
  [performance.md](performance.md) ("E. Conversion and profit", "Max affordable CAC"); the limits are computed by
  the same function (`perf/kpis.py` `unit_economics`) and exported as `limits`, so this page and Your performance
  can't disagree. The math for the page lives in `web/src/lib/economics.ts`.
  - *Scorecard*: leads, CPL, CTR, CPA / CAC, ROAS, ROI, each against its target: CPL ≤ max CPL (first job) ÷ 3 for
    ROI 200%, CAC ≤ target CAC (3 : 1), ROAS 2× ok / 3× good / 5× excellent but never below break-even ROAS
    (1 ÷ gross margin), ROI = contribution margin ÷ spend, 200%+ great. Grey under 1,000 impressions, then green /
    amber / red. Leads come from the CRM's Meta-ad leads when `paid.crm` is set (texts and calls included), else the
    pixel. A campaign picker narrows it to one campaign (pixel leads only until the UTM convention below is in use).
  - *Funnel*: impressions → link clicks → page views → leads → customers (est.) → revenue (est.), each with the rate
    from the step before and its benchmark, plus the cost per step.
  - *Unit economics*: LTV and LTV : CAC (LTV × gross margin ÷ CAC), max CPL and max CAC for the first job and over
    the lifetime, max cost per click, payback CAC, break-even ROAS, contribution margin, MER (Pacing's sales ÷ spend).
    First-job limits are the safe ones while repeat business is a guess.
  - *Formula guide*: every formula with its benchmark and what a bad value means.
  - Inputs: the profile's top-level `economics:` block (below). The lead-to-customer rate is replaced by the CRM's
    measured close rate of Meta-ad leads once there are 10 of them.
- **Funnel planner** (on the Funnel & economics page). Type the jobs you want this month; it works back through close rate, lead rate, landing rate,
  click rate and CPM to the budget, and compares it with the cap and with profit after ads
  (`economics`). Rates come from this month's campaigns once there's enough data (1,000 impressions, 50 clicks,
  3 leads), otherwise rough benchmarks; each is labelled and editable. It names the cheapest step to fix: the one
  whose move to a realistic good level cuts the budget most. Nothing is saved or spent.

### Unit economics: one block for the whole profile

```yaml
economics:                     # top level, shared with Your performance (docs/performance.md)
  avg_order_value: 350         # the average first job
  gross_margin: 0.5            # share of revenue left after materials and labour
  lead_to_customer_rate: 0.3   # share of leads that become a paid job (replaced by the CRM's measured rate at 10+ ad leads)
  ltv: 525                     # revenue per customer over their lifetime
  payback_months: 3            # optional, with monthly_revenue_per_customer, for the payback CAC
```

An older `paid.economics` (`job_value_usd`, `margin`, `close_rate`, `orders_per_customer`) still works: it is mapped
onto this block (`ltv` = job value × orders per customer).

### Benchmarks

The verdicts compare with rules of thumb for a small local-service Meta campaign (CTR 1–2%, landing rate 70%+, lead
rate 2–10%, CPM $10–25, close 20–40%, frequency under 3), in `web/src/lib/economics.ts` `DEFAULT_BENCH`; the Funnel
planner starts from the same values. Replace them per business when there's something better, e.g. Meta's own peer
benchmark (`ads_insights_industry_benchmark` / `ads_insights_performance_vs_peers` in the /ads skill; both return
nothing for a new, low-spend account):

```yaml
paid:
  benchmarks:
    source: "Meta peer benchmark, 2027-01, lead gen, low spend tier"
    values: {ctr: {ok: 0.01, good: 0.018, plan: 0.014, text: "1.0–1.8%"}, cpm: {plan: 18}}
```

### UTM convention (paid social)

Every ad's landing URL carries `utm_source=facebook` (or `instagram`) · `utm_medium=paid_social` ·
`utm_campaign={{campaign.id}}` · `utm_content={{ad.id}}` (Meta fills the `{{…}}` macros; lowercase, no spaces).
The CRM keeps them on the lead, so texts and calls that start from the site count per campaign and per ad, and Pacing
counts a lead as a Meta-ad lead by `utm_medium` = `paid_social` (older links: `paid`, `cpc`, `ads`) or a Meta click id.

### When a number is off (what to change first)

| Off | Check, in this order |
|---|---|
| CPL / CAC above target | the landing page and offer (lead rate) → the audience → the creative's angle → the budget. Fixing the page is cheaper than buying more clicks |
| CTR under 1% | a new hook or angle → the audience → creative fatigue (frequency over 3) |
| CPM above $30 | a wider audience or more placements; the creative can't fix it |
| Landing rate under 50% | page speed, a broken link, accidental clicks (placements) |
| Leads but no jobs | speed to lead (Pacing's reply time; answer within 30 min), the quote, lost reasons |
| Not enough data | under 1,000 impressions per ad or 3–5 days, judge nothing; Meta's lead optimization needs ~50 results a week, which a $150/month account can't reach: judge on the cheaper steps (CTR, landing rate, CPL) |

Budget changes: +20–30% at a time, then wait 3–5 days (each change restarts Meta's learning). The autopilot keeps to
this (`scale_every_days`).

Not for a $150/month local business, even though the playbooks recommend them: a 40/35/25 TOFU/MOFU/BOFU budget split
and three-stage retargeting (the warm audiences are too small), lookalike tiers, lead scoring with points, routing
and SLA escalation chains (one person answers: "a real job in our area?" is the only qualification).

## Pacing (hand on the pulse)

Where the month stands against the plan, for yesterday and the month to date: spend (Meta per day + spend recorded
by hand), leads, cost per lead, conversion (leads ÷ unique site visitors), sales and sales $. Then **after the lead**:
this month's leads by CRM stage (qualified = quoted or further, booked, paid, lost), the reply time (median minutes
from a lead coming in to its first status change away from New; leads still unanswered after 30 minutes are flagged)
and how many Meta-ad leads ever paid (the measured close rate, used from 10 ad leads on). Sales lag leads: this
month's sales can come from last month's leads.

The plan comes from the site's monthly revenue goal: sales needed = goal ÷ `avg_order_value`, leads needed = sales ÷
`lead_to_customer_rate`, spend = the cap; to date = × days gone ÷ days in the month. It shows as a card on the Paid ads
page, in the morning autopilot report, and with `paid <p> pacing [--send]`.

The CRM is read-only and only counts, dates and amounts (never names, phones or messages):

```yaml
paid:
  crm:                                  # the website's CRM database (libsql / Turso)
    env_file: D:/repo/site/.env.local   # the keys stay there, never in the profile
    url_env: DATABASE_URL
    token_env: DATABASE_AUTH_TOKEN
    goal_env: MONTHLY_GOAL_USD          # the revenue goal (else paid.plan.revenue_usd)
```

## Two ways in

Claude and the dashboard reach the accounts differently, because the dashboard can't use Claude's connectors:

| Platform | Claude (build, launch, read) | Dashboard and CLI (numbers, pause, resume, budget) |
|---|---|---|
| Meta | official **Meta Ads MCP** (`meta-ads`, hosted at `https://mcp.facebook.com/ads`, open beta): read, create, update, pause | Marketing API with `META_ADS_TOKEN` (`ads_read` + `ads_management`) |
| Google Ads | official **google-ads-mcp** (`googleads/google-ads-mcp`, runs locally): read-only reports; changes through the `paid` CLI | official Google Ads API (REST v26) with OAuth: campaigns, budgets, spend, conversions; pause / resume / daily budget |
| TikTok | TikTok's hosted **Ads MCP** (`tiktok-ads`, `https://business-api.tiktok.com/open_mcp/tt-ads-mcp-layer`): TikTok has a doc page for it; its tools and write access are only described by third parties so far | TikTok API for Business with `TIKTOK_ADS_TOKEN` |
| Site analytics | Google's official **GA4 MCP** (`analytics-mcp`, read-only): sessions and key events by source / campaign, to judge ads by leads | — |

### Connect Meta (Claude)

Registered at user scope: `claude mcp add --transport http --scope user meta-ads https://mcp.facebook.com/ads`. Then in Claude Code type `/mcp`, pick `meta-ads` and log in with the Facebook account that manages the ad accounts. Meta rolls the connector out to ad accounts in waves: an account outside the rollout gets every request refused, and the skill says so and stops.

### Connect Google Ads

1. Google Cloud console (the same project as YouTube Analytics is fine): enable the **Google Ads API**, create an OAuth client ID of type **Desktop app**, and publish the consent screen (**In production**; in Testing the refresh token dies after 7 days).
2. Setup page → `GOOGLE_ADS_CLIENT_ID`, `GOOGLE_ADS_CLIENT_SECRET` (they fall back to the YouTube Analytics client).
3. `python -m viral_scout keys connect google` (one sign-in for Google Ads and YouTube Analytics; `paid auth google` does Google Ads alone) → sign in with the Google account that manages the businesses' Google Ads accounts → `GOOGLE_ADS_REFRESH_TOKEN` lands in `.env`.
4. Only if needed: `GOOGLE_ADS_LOGIN_CUSTOMER_ID` (you reach the accounts through a manager account) and `GOOGLE_ADS_DEVELOPER_TOKEN` (Google Ads → Tools → API Center). Google's REST auth page now lists only `Authorization` and `login-customer-id`; older guides require the developer token, so it's sent whenever it's set. **Test** on the Setup page lists the accounts the login reaches.
5. The customer id (`123-456-7890`) goes into each business's Paid ads page.

For Claude, Google's own read-only server (`googleads/google-ads-mcp`, runs on this PC) can be added as `google-ads` (`claude mcp add --scope user google-ads …`, see its README). It isn't required: the skill reads Google through `paid <profile> status` too. Creating a Google campaign isn't automated (Google's connector can't, and unofficial write servers aren't used): the skill gives the exact setup to enter in Google Ads.

### Connect TikTok (Claude)

Registered: `claude mcp add --transport http --scope user tiktok-ads https://business-api.tiktok.com/open_mcp/tt-ads-mcp-layer` (the "layer" server, about 40 tools; TikTok also lists a "flat" one with about 400). In Claude Code `/mcp` → `tiktok-ads` → sign in with the TikTok for Business account (authorization lasts about 30 days, per third-party docs). If the sign-in fails, the address is wrong or not open yet: remove it with `claude mcp remove tiktok-ads --scope user`.

### Connect Google Analytics (Claude, read-only)

Google's server (`analytics-mcp`, PyPI, Apache 2.0) is installed in its own environment at `~/.local/mcp/analytics-mcp` and registered at user scope with `GOOGLE_APPLICATION_CREDENTIALS` (gcloud's default credentials file) and `GOOGLE_CLOUD_PROJECT`. One-time: enable the Google Analytics Admin API and Data API in that Cloud project, then sign in with the Google account that can see the sites' GA4 properties:

```
gcloud auth application-default login --scopes https://www.googleapis.com/auth/analytics.readonly,https://www.googleapis.com/auth/cloud-platform
```

The dashboard reads GA4 too, with the same sign-in (official Data API + Admin API, read-only): see **After the click** below.

### Audit

`/ads <profile> audit` runs a read-only checklist (`.claude/skills/ads/audit.md`, condensed from the MIT-licensed claude-ads control catalogs): measurement first (pixels, server-side events, no double counting, the real lead event, UTMs, platform vs GA4 vs real leads), then Meta, Google and TikTok structure, creative, audiences, bidding and budget. Every check is pass / fail / unknown / n/a with its evidence; the 3 most important fixes come first; the result goes to the vault.

### Keys for the dashboard

`META_ADS_TOKEN` and `TIKTOK_ADS_TOKEN` in `.env` (Setup page, filter "paid ads"). One token sees every business's account; the account ids live per business in the profile, never as a shared default, so one business can't show or spend on another's account.

## The `paid:` block

```yaml
paid:
  monthly_cap_usd: 300          # hard limit per calendar month, all platforms; 0 = nothing may start
  platforms: [meta, google, tiktok]
  accounts: {meta: act_123, google: "123-456-7890", tiktok: "7000000000000000000"}
  brief:                        # what Claude starts from
    goal: leads                 # leads | sales | traffic | awareness | messages | calls
    daily_budget_usd: 20
    geo: "Chicago metro, 25 mi around 60601"
    audience: "homeowners 35-65"
    offer: "free outage checklist"
    landing: https://example.com/checklist
    notes: "never mention prices"
  site: {ga4_property: "123456789"}   # optional: GA4 property id → After the click (lead_events / contact_events override the names)
  stages:                       # optional: funnel stage per campaign (id or exact name), when the guess is wrong
    "Spring retargeting": mofu  # tofu | mofu | bofu
```

Edit it on the Paid ads page (**Brief, cap and accounts**). Meta and TikTok ids fall back to `perf.meta_ad_account_id` / `perf.tiktok_advertiser_id`.

## After the click (Google Analytics)

The ad platforms stop counting at the click (or the landing page view). Whether that visit becomes a lead happens on
the site, so `paid <profile> pull` also reads the business's GA4 property (`paid.site.ga4_property`), last 28 days, and
`paid <profile> site` prints it fresh:

- **ad visits** (utm_medium containing `paid`, or `cpc`), engaged rate, average time, **form starts**
  (`form_start`), **phone/text taps** (`click_to_call`, `click_to_text`, `contact`) and **leads** (`generate_lead`,
  `book_appointment`, `form_submit`), per landing page and per ad (`utm_content` = the ad id, see the UTM convention);
- social visits **without UTMs** (a Facebook/Instagram referral: in-app browsers often drop the parameters);
- findings, most important first: no lead event marked as a GA4 key event, ads whose visitors never start the form,
  landing pages that lose people (under 15 s and under 40% engaged, 5+ visits), the page that holds attention best,
  mixed `utm_medium` on one source, a large share of untagged social visits.

**Behaviour** (`viral_scout/paid/behavior.py`) reads the site's own event log through the same read-only `paid.crm`
connection as Pacing (grouped counts only: no IPs, user agents or per-person rows leave it). It sees visitors whose
browser blocks Google, and more of each visit:

- every source compared (Facebook, Google, ChatGPT, direct…): visits, share on a phone, pages, engaged, saw the form
  section, started, sent, call/text taps;
- for Facebook/Instagram visitors: per landing page, the share that saw each `<section id>` ("how far down"), left
  before scrolling, saw the quote/contact section; devices, returning visitors, busiest hours (the profile's time zone),
  towns against `paid.site.towns`;
- CRM leads per ad (`Lead.utmContent`) and per landing page; Clarity's site-wide numbers when the site syncs them
  (rage / dead clicks, quick backs, scroll depth, in-app browsers).

**Meta's crawlers are left out.** Meta fetches every ad's landing page from its data centers (Prineville, Luleå, Clonee,
Fort Worth, Forest City, Altoona…) with ordinary browser user agents, so they look like Facebook visitors. On
2026-12-04 they were 68 of 92 "Facebook visits" for one business. Visits from those towns or from outside
`paid.site.country` (default US) are counted apart; `paid.site.crawler_towns` overrides the list.

```yaml
paid:
  site: {ga4_property: "123456789", towns: [Springfield, Shelbyville], country: US}
```

The Campaigns page shows it as **After the click** with the findings, plus each ad's own site numbers on its card. The
`/ads` skill reads it before every new ad (step 2b): it picks the landing page and puts measurement fixes before any
budget. Sign-in: the `gcloud auth application-default login` above (no new key). Without a property or a sign-in the
pull just notes it.

## The cap

The projected month = spend so far + every running campaign's daily budget for the days left (today included) + what remains of lifetime budgets + the new or changed budget. Above `monthly_cap_usd` → refused. It's checked by:

- `paid <profile> cap <daily>`: the skill runs it before any launch; exit code 3 means refused.
- `paid <profile> resume|budget …` and the dashboard's Resume and Budget buttons (fresh numbers each time).
- The **backstop** after every dashboard **Build campaign with Claude** run (`paid <profile> ask`): it reads the accounts again and, if the month is over the cap or can't be totalled, pauses every campaign created during the run, newest first, and logs `auto-pause`. `paid <profile> enforce` does the same for today's campaigns by hand.

It also refuses when no cap is set, when an account isn't in USD (the cap is USD), and when a listed account can't be read (its spend is unknown), for example a Google account id without the Google keys. A Google shared budget is counted once for all its campaigns. Pausing is always allowed. Scheduled jobs never spend (publish-and-jobs.md, safety rules), except the paid autopilot of a business whose owner set `paid.autopilot.enabled`, and only within the cap.

As a second backstop outside viral-scout, set an account spending limit in each platform's billing settings.

A Google Ads account that Google hasn't enabled yet (setup or billing never finished) or has closed answers "not yet enabled or has been deactivated". It can't serve ads, so the pull counts it as $0 with a note instead of blocking the cap for the other platforms. (A closed account's spend from earlier in the month is no longer readable.)

### Google Local Services Ads

Local Services ("Google Guaranteed") campaigns live in the same Google Ads account, so the pull reads them with the search campaigns (channel `LOCAL_SERVICES`) and the cap counts their budget and spend. The profile itself (background check, licence, insurance) is set up by the owner on Google; there is no API for that step.

### Platforms without an API (Nextdoor, Yelp, Thumbtack…)

Nextdoor's, Yelp's and Thumbtack's ad APIs are for approved partners and agencies only, and scraping a logged-in ads account is off limits (official access only). The owner runs these in the app and records them, so the one monthly cap still covers every platform:

```
paid <profile> manual add nextdoor 1 "two towns, homeowners 30+"   # cap check first; exit 3 = refused
paid <profile> manual spent m1 12.40                                      # the real number from the app this month
paid <profile> manual stop m1                                             # stopped in the app today
paid <profile> manual                                                     # list
```

Until a real number is reported, the month's spend is estimated as daily budget × the days it ran before today. The records live in `data/paid/<profile>-manual.json`, every change goes to the change log, and the pull adds them as the `manual` platform. The autopilot never touches them (it can't), but its cap checks count them.

## Autopilot (daily job)

The owner's opt-in per business: `paid.autopilot.enabled: true`. The task `viral-scout <p>.paid` (`jobs <p> install-plan`, or the Schedule page) runs `paid <p> autopilot` daily at `paid.autopilot.at`. While `enabled` is false it only reports.

```yaml
paid:
  monthly_cap_usd: 150
  autopilot:
    enabled: false          # the owner's switch
    at: "08:30"
    target_cost_usd: 40     # what one result may cost
    min_spend_usd: 20       # no verdict before this spend (this month)
    kill_multiple: 2.0      # pause above target × this, or no result after target × this spend
    scale_pct: 20           # winners (cost < target × 0.7): daily budget +20%, cap-checked
    scale_every_days: 4     # at most one budget change per campaign in this many days (Meta's learning phase)
    max_daily_usd: 10       # never above this per campaign
    tests: true             # one A/B test every test_every_days when the cap has room
    test_daily_usd: 4
    test_every_days: 7
    ad_min_impressions: 1000  # per-ad verdicts start here
    ad_cost_multiple: 2.0     # pause an ad > best sibling's cost per lead / page view × this
    ad_ctr_floor: 0.5         # nothing else to compare: pause below half the best click rate
```

Each run: read the accounts → pause losers → raise winners within the cap (not within `scale_every_days` of their last budget change) → resume campaigns the autopilot or the backstop paused for the cap once the month has room (not ones the owner touched since) → maybe one A/B test (`paid ask` with an A/B brief: headless Claude, the /ads skill, the backstop) → every change in the change log (by `autopilot`) → one Telegram report through the business's bot. Verdicts use this month's numbers per campaign.

**Per ad.** Inside a campaign that stays on, every running ad is compared with its best running sibling (same budget, audience and goal), on the most meaningful number they all have: cost per lead when any ad has a lead, else cost per landing page view, else link click rate. No verdict before `ad_min_impressions`; the weak ones are paused, the best one never is, so a campaign always keeps an ad. Campaigns shows the same call on every ad's card (verdict, reason, the numbers it's judged on, the ad's 28-day diagnosis from `perf`, links to its Facebook / Instagram post and Ads Manager, Pause ad / Resume ad). The cards open by themselves when a running campaign has several ads. There is no separate ad page. `paid <p> pause meta <ad_id>` pauses one ad from the CLI.

The cap check counts a new budget for every day left in the month, so a test's daily budget must fit `cap / 31` on the 1st (a $5/day test doesn't fit a $150 cap). An unreadable listed account blocks every check: take it out of `paid.platforms` until it works. A/B tests need the `meta-ads` connector signed in for Claude Code (`/mcp`).

## Ad history

`data/paid/<profile>-ad-history.json`, updated by every pull: every ad the business ever ran, deleted and archived ones included (Meta's `effective_status` filter), with its text, picture, links, first/last seen, all-time totals, the autopilot's last verdict, the change-log lines that paused or resumed it, and `note`, the owner's own verdict. Not a dashboard page (Ads Manager browses old ads); it is what Claude reads before writing new ads (the /ads skill, step 2):

```
python -m viral_scout paid <profile> history                    # best cost per lead first
python -m viral_scout paid <profile> note <ad_id> "ugly for ads"  # keep why the owner stopped it
python -m viral_scout paid <profile> tag <ad_id> +angle:winter -offer:price-shown   # fix the automatic tags
```

Every ad is tagged automatically from its own text (the campaign name only when the text names no service):
`service:` lights / grout / handyman, `offer:` price-shown / free-quote / free-takedown / guarantee, `angle:` ladder /
tangle-storage / no-damage / vs-permanent / local, `voice:owner`, `format:video` (`AUTO_TAGS` in paid/history.py).
From 10 ads with 1,000+ impressions, `history` opens with a **By tag** block: ads, spend, click rate, cost per page
view and cost per lead per tag, cheapest lead first. Before that, one lucky ad would decide the ranking.

## Change log

Every launch, pause, resume, budget change, refusal and auto-pause is a line in `data/paid/<profile>-log.jsonl` with when, who (`dashboard`, `claude`, `cli`, `backstop`), platform, campaign and amount. The page shows the latest 50. Claude records launches made through the Meta connector with `paid <profile> log launch "…" --platform meta --campaign <id> --amount <daily> --by claude`.

## Build campaign with Claude

The button (or `paid <profile> ask "<extra>"`) runs Claude Code headless on your subscription with the `/ads` skill. It may only read files and the web, use the `meta-ads` and `google-ads` connectors and the viral-scout MCP's read tools, and run `python -m viral_scout paid <profile> …`. It reads the account, competitors' long-running ads, search demand and your own results, plans one campaign, checks the cap, builds it paused, reads it back, starts it and logs it. Its log is in `data/logs/paid/`, and the run shows on the Activity page.
