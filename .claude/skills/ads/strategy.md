# Ad strategy: funnel, offers, growth audit

Read this when you plan a campaign (SKILL.md step 4), write ad creative, or the owner asks why the ads don't sell or
where to grow. It decides *what* to say to *whom* at *which stage*. The hard rules in SKILL.md (readiness gate, cap,
build paused, log) still apply to everything here.

## 1. Sell the whole package, not one quality

People are no longer won over by one quality alone: build quality, the lowest price or the most comfort. Every
serious competitor claims one of those. What makes them choose is the **set of features that comes with it**: the
ecosystem, the way Tesla, Apple or the newer Chinese car brands sell a whole experience instead of one spec.

For a local service business that means: the job itself **plus** what surrounds it, e.g. a fixed quote before
work starts, photo updates, cleanup, warranty, a maintenance reminder, one number that answers, financing where
legal. In the plan, list the 3–5 package features the competitors' ads (`ads_results`) don't mention and lead with
those. Only features the business really delivers (profile `business`, `studio`, vault notes); ask the owner when
unsure.

## 2. Match the content to the funnel stage

Reach = the first contact: an impression of the ad (or the first view of a post). Everything after it is a step
down the funnel.

| Stage | Who | Goal | What works | Ad setup |
|---|---|---|---|---|
| **TOFU** (top) | many people, cold, mildly interested | attention, cheap reach | rankings, tier lists, stories, quick surprises; **not** in-depth lessons | broad audience, video views / reach, judged on hook rate and cost per 1,000 |
| **MOFU** (middle) | people who watched or visited | connection, authority | in-depth explainers, step-by-step tutorials, our wins, losses and lessons from real jobs | retarget video viewers, page engagers, site visitors |
| **BOFU** (bottom) | people close to buying | the lead | before / after, case studies with numbers, "what I would do if…" for their exact situation, a clear offer | retarget warm audiences + the conversion objective (readiness gate applies) |

- Name the stage of every campaign and every creative in the plan. A cold audience gets TOFU content; don't send
  a BOFU "book now" ad to people who've never heard of the business, and don't run a 3-minute tutorial as reach.
- Organic videos (`/studio-video`) feed the same funnel: TOFU reels build the viewer audiences MOFU and BOFU ads
  retarget. Pick one goal per video (views / follows / trust / leads), which maps to TOFU / TOFU / MOFU / BOFU.
- Before / after and case studies: only real jobs, with the customer's permission, and only where the platform and
  `studio.compliance` allow them.

## 3. Decompose the funnel (work backward from the goal)

Before you set a budget, write the funnel as numbers, one row per step, with the rate from the step before and the
cost of each step. Use the business's own numbers (`paid status`, the dashboard's Funnel & economics page,
`perf_results`); where there are none yet, say the figure is an assumption.

```
impressions → clicks (CTR) → landing page views (landing rate) → leads (lead rate)
            → booked estimates (booking rate) → jobs won (close rate) → revenue (job value)
```

Work it backward: jobs wanted this month ÷ close rate = leads needed; ÷ lead rate = page views needed; and so on up
to impressions and the budget (impressions × CPM ÷ 1,000). Compare the result with the monthly cap. If the budget
the funnel needs is far above the cap, say so and propose the cheapest step to fix (usually the lead rate on the
landing page or the close rate) instead of spending more. The weakest step against its benchmark is where the next
test goes. The dashboard's **Funnel & economics** page (`/p/<profile>/economics`) has this as the **Funnel planner** (own rates once there's enough data,
benchmarks before, the cheapest step to fix); point the owner there, or offer the table as a spreadsheet.
The profile's top-level `economics:` block (`avg_order_value`, `gross_margin`, `lead_to_customer_rate`, `ltv`; docs/performance.md) holds the business half; the CRM's measured close rate of ad leads replaces the estimate once there are 10. After the lead, track qualified → booked → paid and the reply time (Pacing): a lead answered after 30 minutes is far less likely to book, and that costs more than any ad metric. Campaign stages show as
TOFU / MOFU / BOFU tags on the Paid ads page; correct a wrong guess in `paid.stages`.

## 4. Product matrix (offer ladder)

A business with only one product (the main job) has nothing to offer a cold visitor and nothing to sell after the
job. Map what exists and what's missing; ads at each funnel stage point to a different rung.

1. **Lead magnet**: something useful for free in exchange for contact details (a checklist, a price guide, a
   self-check). TOFU/MOFU ads point here.
2. **Tripwire**: a small, cheap first purchase or a sample of the product (a paid inspection, a small fixed-price
   job, a giveaway). Lowers the risk of the first yes.
3. **OTO (one-time offer)**: shown once, right after the first yes. Must be a real one-time offer; no fake
   deadlines (SKILL.md rule 6).
4. **Main product**: where most of the sales and margin are. BOFU ads point here.
5. **Downsell**: for those who said no to the main product: a smaller, cut-down or cheaper version.
6. **Upsell**: an add-on to the same purchase (a better tier, an extra service on the same visit).
7. **Cross-sell**: a different product for the same customer.
8. **Return path**: a reason to come back (maintenance, a refresh or renewal of part of the product, a seasonal
   check). Custom audiences of past customers go here, and are excluded from cold campaigns.

In the plan, say which rung the campaign sells. Don't invent prices or products: propose missing rungs to the owner
as ideas, never launch an ad for an offer the business hasn't agreed to.

## 5. Growth audit (business, not just the ad account)

When the owner asks why ads don't pay off, where to grow, or before a new business's first campaign. `audit.md`
checks the ad account; this checks the business around it. Read only, evidence or `unknown`, as in `audit.md`.

**Competitors and our own offer** (from `ads_results`, `local_competitors` results, their sites, our profile):
- packaging of the product (how it's named, bundled and presented)
- selling points and angles they repeat
- ad strategies and channels (which platforms, how long their ads have run)
- what's in the product and what it includes
- price
- the customer experience (booking, response time, follow-up)
- reviews, **negative reviews most of all**: they name what customers miss, which is the opening for our package

**The business's current funnels:**
- ad channels: data per platform (Google Ads, Meta, TikTok, others), for up to the last 12 months: key metrics
  (CPA, CPC, ROI) and the budgets spent
- the sales funnel: conversion at each main step (visit → request → booked → sold) and the cost of each step
  (section 3)

**Report: growth points.** Each point as a SMART goal (specific, measurable, achievable, relevant, time-bound),
with:
- the budget it needs (checked against the cap),
- the content plan for it (which funnel stage, which videos / ads),
- integration and automation (tracking, CRM, follow-up messages, Telegram alerts) it needs.

Save to the vault: `<vault>/projects/<project>/05 Marketing/ads/<date>-growth-audit.md`.
