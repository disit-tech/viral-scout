# viral-scout

[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20me%20a%20coffee-disit-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/disit) [![Telegram](https://img.shields.io/badge/Telegram-disit__tech-26A5E4?logo=telegram&logoColor=white)](https://t.me/disit_tech)

Finds what's going viral on a topic right now, for any business: YouTube Shorts, Instagram reels and TikTok, plus the ads competitors keep running. One YAML profile per business; one Markdown report per run (Obsidian-friendly) plus JSON for other tools.

It answers three questions:

1. **What's big on the topic right now, whoever posted it?** Independent discovery: keyword search and hashtag feeds, ranked by views per day.
2. **What's taking off right now?** Every run stores a snapshot of each post's numbers in SQLite, so the next run measures growth per day ("Rise/day").
3. **Which formats work, not just which accounts are big?** Each post is compared with its creator's median post (or follower count). 3× or more is an outlier.

Then it turns the numbers into something you can film: hooks, transcripts, AI breakdowns and ideas adapted to the business.

**Contents:** [See it](#see-it) · [Quick start](#quick-start) · [Features](#features) · [How "viral" is scored](#how-viral-is-scored) · [Commands](#commands) · [Profiles](#profiles) · [Reports](#reports) · [Sources and keys](#sources-and-keys) · [How it compares](#how-it-compares) · [Layout](#layout) · [Docs](#docs) · [Support](#support-and-contact)

## See it

Recorded on the [public demo](https://viral-scout-demo.vercel.app) (sample data: one example business, real public YouTube posts, competitor ads with the advertisers renamed).

| Overview: the week at a glance | Viral videos: outliers, then one post's numbers |
|---|---|
| ![Overview](docs/gifs/overview.gif) | ![Viral videos](docs/gifs/viral-videos.gif) |
| **Competitors' ads: long-runners and their angles** | **Search demand: when each service rises and peaks** |
| ![Competitors' ads](docs/gifs/competitor-ads.gif) | ![Search demand](docs/gifs/search-demand.gif) |

## Quick start

Requirements: Python 3.10+.

```
pip install -r requirements.txt
cp .env.example .env                                  # add keys (all optional, see Sources and keys)
cp profiles/_template.yaml profiles/mybusiness.yaml   # describe the business, keywords, hashtags
python -m viral_scout run mybusiness                  # full run → report
```

Without any key it already works on YouTube (hashtag feeds, channels, single post links). Add `YOUTUBE_API_KEY` (free) for keyword search, then other keys as you need them. Set `VIRAL_SCOUT_YTDLP` to a yt-dlp clone to use newer extractors than the pip package (recommended).

Full guide: [setup and keys](docs/setup.md).

**Updating:** `powershell -File scripts\update.ps1`. Your profiles, keys and data are git-ignored, so `git pull` never touches them. The script also backs them up first, reinstalls what changed and restarts the dashboard. See [updating](docs/updating.md).

## Features

### Find what's viral

- **Discovery**: keyword search and hashtag feeds, ranked by views per day; **growth between runs** (Rise/day); **outliers** against the creator's usual.
- **Watch list** of creators you follow and **seeds**: posts someone sent you, re-measured every run.
- **More ways to judge a hit**: × the niche median, age-matched views/day (YouTube API), 🌱 emerging creators, and **your own posts against your own usual**.
- **Suggested hashtags** that keep appearing on the hits but aren't in your profile yet.
- **Trending hashtags** (Apify) and **Instagram hashtag top posts** (Graph API), when the keys are set.
- **Local competitors**: nearby businesses in your niche (Google Places API) and their public social channels, as watch-list candidates.
- **Telegram alerts** for new mega-outliers and fast risers (official Bot API; each post alerted once).

### Understand why it works

- **Hooks and transcripts**: what the strongest posts say in their first 4 seconds, and the full transcript (YouTube's public captions in the video's own language; post captions for Instagram/TikTok).
- **Hook / CTA / pace**: what's said in the first 4 s and the last 5 s, plus words per minute; **percentile** among the creator's posts.
- **Local Whisper transcripts** for Instagram/TikTok audio (optional, free, CPU) and **cached frames** so the AI step can read on-screen text.
- **Video breakdowns** (optional, `GEMINI_API_KEY`, about a cent a video): Gemini watches the top videos and saved posts, covering the visual hook, on-screen text, beats with seconds, cuts, sound, ending, whether it works muted, and the format to borrow. That's everything a transcript misses. They show up in the report, the swipe note and the dashboard's post page.
- **Comment mining**: the questions viewers ask under the hits are ideas your audience already asked for.
- **AI breakdown and ideas** (the `/viral-scout` Claude Code skill): format, hook type, 3-beat structure and why people watch to the end for the top posts, then 5 ideas adapted to the business described in the profile. Runs on your Claude Code subscription; no extra API key.
- **Video analysis page**: click any tile for the full breakdown: the 5 tests, a **20-criteria / 100-point creative scorecard** (AI; a **Score with AI** button on the local dashboard), every number explained, growth, hook/CTA, viewer questions, transcript. See [video quality framework](docs/video-quality-framework.md).

### Keep and use the best

- **Swipe file**: `save` writes one Obsidian note per post (stats, thumbnail, hook, transcript, "why it works", "our version", status idea → scripted → filmed → posted) plus a `swipe.base` table/cards view. `dismiss` hides a post from future reports.
- **Search posts** across everything ever collected.
- **Pre-publish check** for your own drafts (`check` command or the dashboard's Check a video page): format, loudness, peaks, silences, cuts and pacing, pattern interrupts, speech start, CTA, frames for the AI scorecard.
- **Content studio** (optional): the same profile also drives the rest of the loop, from ideas rated in Telegram to scripts, videos, a posting plan and unattended daily jobs. Other repos only trigger it. See [studio](docs/studio.md).

### Ads and market

- **Ads scout** (`python -m viral_scout ads <profile>`): competitor and category ads that keep running on **Facebook/Instagram, Google (Search, YouTube, Display) and TikTok**: the Meta Ad Library API for EU ads, the TikTok Commercial Content API for EEA ads, and three Apify actors for the US: `apify~facebook-ads-scraper`, `automation-lab~google-ads-scraper` (by competitor domain and name) and `pulsedata~tiktok-creative-center-top-ads-scraper` (top ads for an industry). Scored on days running, variants and reach, with hook, offer, CTA, landing domain and format extracted. Report, JSON, an Ads page per business, and ad ideas from the skill. See [ads scout](docs/ads-scout.md).
- **Ad detail page**: click any ad for why it's worth studying, a copy breakdown (hook, problem, offer, proof, urgency, what shows before "See more"), its variants, the advertiser's timeline and offer mix, and the same angle at other advertisers. Computed from the collected data, no extra cost. Plus, per ad: a **transcript** of video ads (local Whisper, free; the weekly run does the top ones itself), an **AI breakdown with our version** (Claude Code CLI, your subscription) and **save to the swipe file**: `python -m viral_scout ad <profile> <key> transcribe|analyze|save`, or the buttons on the ad page.
- **Search demand** (`python -m viral_scout demand <profile>`): Google Trends for the business's area (a metro such as Chicago, a state or the country). When each service starts rising, peaks and ends (up to two seasons per term), a *start posting by* date, now vs last year and vs normal, rising **buyer** searches, and which wording people use. Weekly, about $0.005 per term via Apify's Google Trends actor. See [search demand](docs/search-demand.md).

### Your own results

- **Your performance** ([docs](docs/performance.md)): the private numbers only your own accounts have (hook rate, watch time, retention curve, completion, shares/saves, CTR, CVR, CPA, CAC, ROAS) from the Instagram Graph API, YouTube Analytics (OAuth), the Meta Marketing API, the TikTok API for Business, or your own CSV exports. KPIs A–E with formulas and denominators, diagnostics against your own medians, the 5 tests, retention drop-offs, creative fatigue, unit economics.
- **Paid ads** ([docs](docs/paid-ads.md)): each business's own Meta, Google and TikTok ad accounts on one page: spend this month against a hard monthly cap, what's running and what each result costs, Pause / Resume / Budget buttons, a change log, and Claude building and launching campaigns from a brief (goal, budget, area, audience) through Meta's official ads connector, with a backstop that pauses anything over the cap. `/ads <profile>` in Claude Code.

### Dashboard, agents and costs

- **Web dashboard** (`web/`, Next.js): cards with thumbnails, hooks and growth sparklines, ideas, a swipe board, **New business** (or a one-off quick research) from a description, and a **Setup** page for keys. Local with actions, or published read-only. See [dashboard](docs/dashboard.md).
- **Activity page** (`/activity`, local dashboard): what is running right now with its live log and progress, plus Apify actor runs and spend this cycle. Every run writes a live log to `data/activity/`, whoever started it.
- **MCP server** (`python -m viral_scout.mcp_server`): Claude or any agent can read results, run free tools and manage the swipe file. Paid tools (`start_run`, `ads_run`, `local_competitors`, `create_project` with `start`) refuse unless the server runs with `VIRAL_SCOUT_MCP_PAID=1`, because it's registered at user scope and any agent in any repo could otherwise spend the Apify budget.
- **Quota meter**: YouTube API units, Apify results, requests and Whisper time per run, with warnings at 80% of your caps.
- **Spend controls**: every Apify run carries a spend cap (`APIFY_MAX_USD_PER_RUN`, default $0.50), scheduled runs are weekly by default, and paid MCP tools are off unless `VIRAL_SCOUT_MCP_PAID=1`. See [costs](docs/ads-scout.md#costs-and-spend-controls).

## How "viral" is scored

| Measure | Formula | Why |
|---|---|---|
| Per day | views ÷ age (age floored at 6 h) | fair between old and new posts |
| × usual | views ÷ the creator's **median** recent views (else ÷ followers) | median ignores the creator's own one-off hits; same idea as 1of10 / vidIQ / Virlo |
| Labels | ↑ ≥1.5×, ⚡ ≥3×, 🔥 ≥10× | Virlo's bands |
| Outlier rank | ln(× usual) × ln(creator baseline) | Virlo's weighting: a 20× hit on a 50-view channel ranks below 5× on a 100K channel |
| Rise/day | growth between two runs ÷ days | what is taking off *now* |
| ⏳ early | under 6 hours old | numbers still settling |

## Commands

```
python -m viral_scout profiles                                         # list profiles
python -m viral_scout run <profile>                                    # full run → report
python -m viral_scout run <profile> --no-discover                      # only watch list, seeds, re-checks
python -m viral_scout add <profile> <url> ...                          # track posts someone sent you
python -m viral_scout save <profile> <ID|url> --note "why it works"    # → swipe file note
python -m viral_scout dismiss <profile> <ID|url> ...                   # never show again
python -m viral_scout status <profile> <note.md> scripted              # move a swipe note
python -m viral_scout ads <profile>                                    # best-performing ads in the niche → ads report
python -m viral_scout demand <profile>                                 # search demand → report
python -m viral_scout perf <profile>                                   # your own videos and ads → performance report
python -m viral_scout perf import <profile> export.csv --source meta   # or tiktok | youtube | generic
python -m viral_scout perf auth youtube                                # one-time OAuth for YouTube Analytics
python -m viral_scout export [profiles]                                # data for the dashboard
```

In Claude Code: `/viral-scout <profile>` runs, analyzes and writes the ideas note; `/viral-scout <profile> analyze` only analyzes the latest run.

**Scheduled runs (Windows):** `scripts/run-daily.ps1 -Profile <name> [-Analyze]` (logs in `data/logs/`). `-Analyze` then runs the skill headless to write the ideas note. `scripts/schedule.ps1 -Profiles a,b,c -Analyze -Publish` registers **weekly** Monday tasks (`-Day Daily` for daily): one Monday snapshot of trending posts and competitor ads, then a week of content made from it. Pause, move or run them on the dashboard's **Schedule** page. See [setup](docs/setup.md#scheduling).

**Getting the results elsewhere:** other repos and agents read them through the `viral-scout` MCP server (user scope, so every Claude Code session on this PC has it), the Markdown reports in the Obsidian vault, or the JSON in `data/` and `web/data/`. See [setup](docs/setup.md#mcp-server-optional).

## Profiles

`profiles/<name>.yaml`, see `profiles/_template.yaml` and `profiles/example-language-school.yaml`. Business profiles are git-ignored (only `_template` and `example-*` are committed), so your keywords and watch lists stay local. `${ENV}` is expanded, so `output_dir: ${OBSIDIAN_VAULT}/projects/x/...` writes into the vault.

Filters matter: hashtag feeds are full of spam (`#english` on gaming clips). `must_match` is checked against the title *without hashtags* plus the channel name; `exclude` against title + channel. Untitled hashtag results are checked again after their details are fetched.

More: [profiles](docs/profiles.md).

## Reports

Each run writes one Markdown report with these sections:

- **Rising now**: growth since the previous run (needs two runs).
- **Fastest new posts on the topic**: independent discovery, by views per day.
- **Outliers**: 3× or more above the creator's usual.
- **Tracked links**: your seeds.
- **Hooks**: first words + transcript of the strongest posts, with thumbnails.
- **Suggested hashtags**: from the hits, not yet in the profile.
- **Creators who keep showing up**: candidates for the watch list.
- **Skipped sources / Errors**: what didn't run and why.

## Sources and keys

| Source | What | Needs |
|---|---|---|
| YouTube hashtag feeds (`/hashtag/<tag>/shorts`) | Shorts for a hashtag | nothing (yt-dlp) |
| YouTube channels | latest Shorts/videos of watched channels, with median | nothing (yt-dlp) |
| YouTube keyword search | Shorts by keyword, last week/month, sorted by views, per language | `YOUTUBE_API_KEY` (free). yt-dlp can't read YouTube's Shorts search results |
| Any post URL (Instagram reel, TikTok, YouTube) | views/likes/comments/date of one post | nothing (yt-dlp) |
| Instagram watch list | another professional account's recent reels, likes, comments, followers | `IG_GRAPH_TOKEN` + `IG_GRAPH_USER_ID` (official Graph API, Business Discovery) |
| TikTok discovery + watch list | hashtags, keyword search, profiles | `APIFY_TOKEN` (Apify, paid per result) |
| Meta Ad Library API (ads scout) | ads delivered in the EU + political ads: copy, dates, platforms, EU reach. **No US commercial ads** | `META_AD_LIBRARY_TOKEN` (free, identity-verified) |
| TikTok Commercial Content API (ads scout) | TikTok ads shown in the EEA: dates, reach, media (no copy) | `TIKTOK_RESEARCH_CLIENT_KEY` + `_SECRET` (free, by application) |
| Meta Ad Library / Google Transparency / TikTok Top Ads via Apify (ads scout) | US and other ads where no official API exists | `APIFY_TOKEN` + `APIFY_ADS_ACTOR=apify~facebook-ads-scraper` / `APIFY_GOOGLE_ADS_ACTOR=automation-lab~google-ads-scraper` / `APIFY_TIKTOK_ADS_ACTOR=pulsedata~tiktok-creative-center-top-ads-scraper` (paid per ad) |
| Telegram alerts | push new outliers/risers | `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID`, or `alerts.env_file` to reuse an existing bot |

Keys go in `.env` (copied from `.env.example`, git-ignored), never in profiles:

- **YouTube Data API key** (free, 10,000 units/day; one keyword ≈ 102 units): Google Cloud console → new project → APIs & Services → Library → enable "YouTube Data API v3" → Credentials → Create credentials → API key. Restrict it to that API.
- **Instagram Graph API**: needs your own Instagram Business/Creator account linked to a Facebook Page and a Meta app with `instagram_basic` + `pages_read_engagement`. Business Discovery reads other *professional* accounts only, and gives likes, not views.
- **Apify**: apify.com → Settings → Integrations → API token. Default actor `clockworks~tiktok-scraper`.

What it deliberately doesn't do: call Instagram's or TikTok's private web APIs, spoof app headers, or log in with someone's account behind their back. Instagram profiles and TikTok lists only come through the official API or a paid provider that handles it.

## How it compares

Built after looking at the open-source [viral-shorts MCP](https://github.com/Xeron2000/shorts), [viral_short_research_tool](https://github.com/wisnuhid7/viral_short_research_tool) and [ViralMint](https://github.com/openclaw-easy/ViralMint), and the paid 1of10, vidIQ Outliers, TubeLab, Virlo, Sandcastles and Apify hook scrapers. Same core (outliers vs the creator's median, hooks, transcripts, swipe file, alerts), but free on YouTube, multi-platform through official APIs or Apify, per-business profiles, growth tracking between runs, and output straight into Obsidian. Not yet: on-screen text (OCR) for silent videos, trending sounds. The rest of the backlog: [similar tools](docs/similar-tools.md#still-not-built-ranked).

## Layout

```
viral_scout/        code (sources/ = one module per platform, perf/ = own performance)
tests/              tests (python tests/test_perf.py runs without pytest)
profiles/           one YAML per business
data/               SQLite history + latest JSON (git-ignored)
reports/            default report folder when a profile has no output_dir (git-ignored)
scripts/            update.ps1 (safe update), run-daily.ps1 (one weekly run), schedule.ps1 / tasks.ps1 (Task Scheduler), publish.ps1 (Vercel), mcp_server.py
web/                the dashboard (Next.js)
docs/               the docs (also at /docs on the dashboard)
.claude/skills/     the /viral-scout skill for Claude Code
```

## Docs

Full index: [docs/README.md](docs/README.md).

- **Get started:** [setup and keys](docs/setup.md) · [profiles](docs/profiles.md) · [updating](docs/updating.md) · [marketing workflow](docs/marketing-workflow.md)
- **Features:** [dashboard](docs/dashboard.md) · [ads scout](docs/ads-scout.md) · [search demand](docs/search-demand.md) · [your performance](docs/performance.md) · [paid ads](docs/paid-ads.md)
- **Better videos:** [video quality framework](docs/video-quality-framework.md) · [originality and duplicate detection](docs/originality-and-duplicate-detection.md)
- **Content studio:** [overview](docs/studio.md) · [ideas](docs/ideas.md) · [video](docs/video.md) · [Telegram service](docs/telegram-service.md) · [publishing and jobs](docs/publish-and-jobs.md)
- **Under the hood:** [how it works](docs/how-it-works.md) · [similar tools](docs/similar-tools.md) · [references](docs/references.md) · [storage and backups](docs/storage.md) · [usage stats (opt-in)](docs/telemetry.md)

## Support and contact

viral-scout is built by DIS IT. If it saves you time, you can [buy us a coffee](https://buymeacoffee.com/disit). News, questions and feedback: [t.me/disit_tech](https://t.me/disit_tech) on Telegram.
