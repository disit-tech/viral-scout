# Profiles

Each business has one YAML file in `profiles/`. Business profiles are **git-ignored**: only `_template.yaml` and `example-*.yaml` are committed, so your keywords, watch lists and business description stay on your machine.

Start from `profiles/_template.yaml`, or copy `profiles/example-language-school.yaml` (a working profile for an online English school). `${ENV_VAR}` is expanded, which is handy for `${OBSIDIAN_VAULT}` ([set it up first](setup.md#obsidian-vault); unset, the run warns and writes to `reports/<profile>/`).

## Fields

| Field | What | Tips |
|---|---|---|
| `name` | profile id | file name without `.yaml` |
| `business` | who the ideas are for: audience, offer, who films, language, tone, liked formats, hard rules | the skill adapts every idea to this, so be specific |
| `taste_note` | path to a likes/dislikes note | optional; the skill respects it |
| `output_dir` | where reports go | default `reports/<name>/` |
| `swipe_dir` | where saved posts go | default `<output_dir>/swipe` |
| `discover.youtube.keywords` | search terms | needs `YOUTUBE_API_KEY` for Shorts. Mix **formats** ("how native speakers say") with **customer situations** ("english at the doctor") |
| `discover.youtube.languages` | keyword → ISO code | e.g. `английский идиомы: ru`, so the API favours that language |
| `discover.youtube.region` | ISO country | e.g. `US`: keyword search favours videos for that country |
| `discover.youtube.hashtags` | hashtag feeds | free; noisy, so `must_match` matters |
| `discover.youtube.window` | hour, today, week, month, year | `month` with per-day ranking works well |
| `discover.youtube.shorts` | under 4 minutes | `true` for short-form |
| `discover.tiktok.*` | hashtags and keywords | needs `APIFY_TOKEN` |
| `watch.youtube` | `@handle`, channel URL or `UC…` id | creators you want to follow |
| `watch.instagram` | usernames | needs the Graph API, professional accounts only |
| `watch.tiktok` | usernames | needs Apify |
| `seeds` | post URLs to track | the posts people send you, and your own posts |
| `filters.min_views` | ignore smaller posts | 5,000 is a good start |
| `filters.max_age_days` | ignore older discoveries | 30–60 |
| `filters.must_match` | regex the title (hashtags removed) + channel must match | your topic words, in every language |
| `filters.exclude` | regex on title + channel | competitors' niches you don't serve, kids' content, news, live streams |
| `filters.languages` | ISO 639-1 codes, e.g. `[en, pl, uk, ru]` | Posts found in none of these languages are dropped; the language is read from the post's own title, caption and description (scripts, plus common words, incl. Hindi written in Latin letters), because platforms mislabel it. Tracked and watched posts stay; unsure means kept. The first code is asked for in YouTube keyword search (`relevanceLanguage`). Empty: any language. |
| `enrich_top` | YouTube videos opened per run for full stats when there is no `YOUTUBE_API_KEY` (with a key, the Data API fills all of them) | 60–90 |
| `recheck` | re-measure recent posts | `{max_age_days: 30, limit: 60}` |
| `report` | `top` rows per section, `hooks` shown, `transcripts` fetched | `{top: 25, hooks: 20, transcripts: 40}` |
| `alerts` | Telegram thresholds | see [below](#alerts) |
| `ads` | ads scout: competitors, keywords, countries, sources | see [below](#ads-block) |
| `demand` | search demand terms and area | see [below](#search-demand-block) |
| `economics`, `perf` | unit economics and own-performance settings | see [below](#own-performance-economics-and-perf) |

## Optional blocks

Everything below is optional; leave a block out and its feature stays off.

### Other options

```yaml
own:                      # your own posts, scored against your own usual ("Your posts" tab)
  youtube: ["@yourhandle"]
  urls: [https://www.instagram.com/reel/...]
comments: {top_posts: 6, max: 40}     # comment mining on the strongest posts (YouTube); 0 turns it off
trends:
  instagram_hashtags: [christmaslights]   # Graph API top posts (30 unique hashtags / 7 days)
  apify_input: {country: US, period: 7}   # passed as-is to APIFY_TRENDS_ACTOR
local: {query: "gutter cleaning", near: "Norridge, IL", limit: 15}   # python -m viral_scout competitors <profile>
transcribe: {whisper: true, model: base, max_per_run: 8, max_seconds: 180}
breakdown: {max_per_run: 5, max_seconds: 180, fps: 2}   # Gemini watches the top videos (GEMINI_API_KEY); model: …; false = off
budget: {youtube_api_units_per_day: 10000, apify_items_per_month: 500}
```

### Ads block

For `python -m viral_scout ads <profile>`, see [ads-scout.md](ads-scout.md).

```yaml
ads:
  advertisers:                      # competitors: Meta page names, numeric page ids, or a dict
    - Sunrun
    - "1234567890"                  # a page id (exact, no name matching needed)
    - {name: Palmetto, match: "^Palmetto( Solar)?$|LightReach", domain: palmetto.com}
  keywords: [home battery backup, solar panels illinois]   # category searches, in the ads' language
  domains: [sunrun.com]             # landing domains: Google Transparency (Apify) and lookup links
  countries: [US]                   # the first one is used for Apify and the lookup links
  meta_countries: [DE, PL]          # EU countries for the official Meta API (it has no US commercial ads)
  sources: [meta_api, tiktok_api, apify_meta, apify_tiktok_top, apify_google]   # default: all
  days: 180                         # look-back window
  per_query: 50                     # ads per advertiser/keyword query
  top: 30                           # rows in "Winning ads"
  meta_video_pass: true             # one extra Meta API call per search to tag video ads
  apify_input: {}                   # merged into the APIFY_ADS_ACTOR input
  tiktok_top_input: {industries: [Home Improvement], period: "180"}   # TikTok Top Ads has no keyword search: pick a Creative Center industry
  google_input: {}                  # merged into the Google input (domains, searchTerms = names, maxAds = per_query)
  topic: [gutter, handyman, roof]   # noise filter: ads found only by keyword/category searches must mention one of these
  transcribe: {max_per_run: 6, model: base, max_seconds: 240}   # video ads worth studying, transcribed after each run (false = off)
  exclude_advertisers: [DramaBox, '\bgames?\b']   # regexes on the advertiser name, always dropped (single quotes keep \b)
  # output_dir: ...                 # default: the profile's output_dir
```

Tips:
- **Names match loosely.** A name search also returns other advertisers who mention the brand (dealers, affiliates, reviewers), so only pages whose name matches are kept. Set `match:` (a regex) when the page name differs from the brand, or use the numeric page id.
- **Keywords are the category:** they keep every advertiser, which is how you find competitors you didn't know about. Move the ones that keep showing up into `advertisers`.
- **US businesses:** the official Meta API has EU ads only. Use `apify_meta` for US ads, and optionally `meta_countries` to see the European versions of the same angles.

### Search demand block

For `python -m viral_scout demand <profile>`, see [search-demand.md](search-demand.md).

```yaml
demand:
  terms: [gutter cleaning, christmas light installation]    # one seasonal curve each, as customers type them
  compare: [permanent lights, christmas light installation]  # up to 5 phrasings on one scale
  geo: US-IL-602        # US, a state (US-IL) or a metro DMA (US-IL-602 = Chicago)
  time: today 5-y
  every_days: 7         # refetch at most this often
  lead_weeks: 3         # start posting this many weeks before a season starts
```

### Own performance: `economics` and `perf`

Used by `python -m viral_scout perf <profile>` ([Your performance](performance.md)). Profiles are git-ignored, so your numbers stay local.

```yaml
economics:
  avg_order_value: 120        # AOV; also estimates revenue from purchases when the platform reports none
  gross_margin: 0.6           # 0–1 → break-even ROAS = 1 ÷ margin, contribution margin
  ltv: 480                    # lifetime revenue per customer → max CAC, LTV:CAC
  lead_to_customer_rate: 0.2  # lead-gen: CAC = spend ÷ (leads × rate); max CPL
  target_cpa: 40              # diagnostics flag CPA above this
  payback_months: 3           # with monthly_revenue_per_customer → payback CAC limit
  monthly_revenue_per_customer: 60
  total_revenue: 25000        # optional: real MER = total revenue ÷ total marketing spend (same period)
  total_marketing_spend: 6000
perf:
  goal: sales                 # sales | leads | awareness: paid priorities and diagnosis weights
  days: 28                    # API lookback (TikTok max 30)
  sources: [instagram, youtube, meta_ads, tiktok_ads]   # default: every source whose keys are set
  instagram: {limit: 30, comments: true, comment_posts: 10}
  youtube: {limit: 50, retention_videos: 10, comments: true, comment_posts: 10}
```

### Alerts

```yaml
alerts:
  min_outlier: 20          # ≥20× the creator's usual…
  min_baseline: 5000       # …and the creator normally gets 5K+ (avoids tiny-channel flukes)
  min_rise_per_day: 100000 # or growing 100K+/day between runs
  min_per_day: ""          # optional
  max: 3                   # per run
  # env_file / token_env / chat_env: reuse another app's bot (see setup.md)
```

Start strict and loosen it later. Each post alerts only once.

## Tuning loop

1. **Run it:** `python -m viral_scout run <name>`.
2. **Open "Fastest new posts".** For each off-topic hit, ask why it got in:
   - Title off-topic but channel name matches (e.g. "… English" news channels) → add the channel's words to `exclude`.
   - Matched only through a hashtag → that's already ignored; check that `must_match` isn't too broad (`word` alone matches a lot).
   - Wrong audience (exams, kids) → add to `exclude`.
3. **Too few results:**
   - Add keywords and the API key.
   - Add the hashtags listed under **Suggested hashtags**.
   - Widen `window`, or lower `min_views`.
4. **Dismiss** the leftovers: `python -m viral_scout dismiss <name> <ID> ...`.
