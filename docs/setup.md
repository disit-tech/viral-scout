# Setup and keys

Install, point it at your Obsidian vault, add the keys you want, then schedule the weekly run. Only the install is required: every key is optional, and a missing one just skips its source.

## Install

```
git clone https://github.com/disit-tech/viral-scout
cd viral-scout
pip install -r requirements.txt
cp .env.example .env
```

You need Python 3.10+. Instagram and YouTube change often, so pointing `VIRAL_SCOUT_YTDLP` in `.env` at a yt-dlp clone (`git clone https://github.com/yt-dlp/yt-dlp`) gives you newer extractors than the pip package.

On Windows, set `PYTHONIOENCODING=utf-8` for terminal output with emoji and Cyrillic. The scripts already do this.

Test it:
```
python -m viral_scout profiles
python -m viral_scout run example-language-school
```

The dashboard: `cd web && npm install && npm run dev` → http://localhost:3210. See [dashboard](dashboard.md).

## Obsidian vault

Set `OBSIDIAN_VAULT` to your vault's root folder (the one that holds `.obsidian/`). Profiles point their reports, ideas notes and swipe file at it with `${OBSIDIAN_VAULT}`, for example `output_dir: ${OBSIDIAN_VAULT}/projects/mybusiness/05 Marketing/viral`. New business on the dashboard lists the vault's `projects/` folders, and the scheduled AI step gets access to the vault through it.

Set it as a **user environment variable**, so the CLI, the dashboard and the scheduled tasks all see it:
```powershell
[Environment]::SetEnvironmentVariable("OBSIDIAN_VAULT", "D:\Obsidian\vault", "User")   # Windows; then restart the terminal and npm run dev
export OBSIDIAN_VAULT=~/Obsidian/vault                                                 # macOS/Linux: add to ~/.zshrc or ~/.bashrc
```
Putting `OBSIDIAN_VAULT=...` in `.env` (or saving it on the **Setup** page) works for the Python CLI only. The dashboard server and `run-daily.ps1` read the real environment. **Test** on the Setup page checks that the folder is a vault.

No vault? Leave it unset and drop `${OBSIDIAN_VAULT}` from the profile: reports go to `reports/<profile>/` in the repo. If a profile still uses `${OBSIDIAN_VAULT}` while it isn't set, the run prints a warning and uses that default, so nothing lands in a folder literally named `${OBSIDIAN_VAULT}`.

For test runs, point `OBSIDIAN_VAULT` at a scratch folder so reports don't land in the real vault.

## Keys (all optional)

Each key unlocks one source. When a key is missing, that source is listed under **Skipped sources** and the rest still runs.

**The easy way:** on the local dashboard, open **/setup**. [Connect accounts](#connect-accounts) signs in to Meta, Google and TikTok and fills their keys. Every key is listed with what it unlocks, its cost, how to get it and its docs link, and you can save and test each one. The CLI equivalent is `python -m viral_scout keys`, `keys test` and `keys set NAME -` (the value is read from stdin). Keys go into `.env`, which is git-ignored.

### General and per-business keys
The Setup page has two parts. **General** (the shared `.env`): the developer apps (Meta, Google, TikTok, LinkedIn), the services (Apify, Google Places, the YouTube Data API key, the ideas bot) and the tools, made once for every business. Its **Connect accounts** sign-ins also set the **shared default** accounts. **Per business**: a table of what each business is connected to (✅ its own sign-in, ↪ the shared default, ⚪ nothing), with a **Set up keys** button per row. It opens that business's **Keys** page (`/p/<business>/keys`, also a tab on every business page): the Facebook sign-in (shared or its own account), Instagram + Facebook Page, YouTube, LinkedIn, Threads, TikTok, and its ad account ids, each with its own button. Those keys go to `data/publish/<business>/keys.env` and win over the shared `.env` for posting, performance and paid ads (`python -m viral_scout keys businesses` prints the same table as JSON).

A business whose Pages are managed by **another Facebook account**: its Keys page → **Sign in with another Facebook account** (`publish <business> connect meta --login`). The user token is saved for that business only (also as its `META_ADS_TOKEN`), then its Page and Instagram are picked from it; the shared keys don't change. Without App Review, that Facebook account needs a role on the Meta app (App roles → Add People → Tester, then accept the invite). A Live app refuses the localhost redirect: switch it to Development for the sign-in, then back.

### Connect accounts
Instead of copying tokens and account ids by hand, sign in once per platform. The **Connect accounts** cards at the top of the Setup page do it, or `python -m viral_scout keys connect meta|google|tiktok`. Each one opens the official sign-in in your browser. The browser then returns to a small server on this PC, and the keys land in `.env`.

What a sign-in can't do: create the developer app. Meta, Google and TikTok have no API for that, so each platform needs one app made by hand, once (steps below). App reviews are also manual: Google's developer token for Google Ads, TikTok's approval of the app, and Meta's identity check for the Ad Library. Apify, Telegram, Google Places and the YouTube API key are still pasted.

| Card | Made once by hand | Sign-in fills |
|---|---|---|
| Meta | Meta app: `META_APP_ID`, `META_APP_SECRET` | `IG_GRAPH_TOKEN`, `IG_GRAPH_USER_ID`, `META_AD_ACCOUNT_ID`, `META_ADS_TOKEN`, `META_AD_LIBRARY_TOKEN` |
| Google | Desktop OAuth client: `YT_OAUTH_CLIENT_ID`, `YT_OAUTH_CLIENT_SECRET` | `YT_OAUTH_REFRESH_TOKEN`, `GOOGLE_ADS_REFRESH_TOKEN` |
| TikTok Ads | TikTok for Business app: `TIKTOK_APP_ID`, `TIKTOK_APP_SECRET` | `TIKTOK_ADS_TOKEN`, `TIKTOK_ADVERTISER_ID` |

Each business's own ad account ids still go on its Paid ads page. The sign-in sets the default account and lists the others.

#### Connect Meta
One Facebook sign-in fills every Meta key: `IG_GRAPH_TOKEN` (a Page token, which doesn't expire), `IG_GRAPH_USER_ID`, `META_AD_ACCOUNT_ID`, `META_ADS_TOKEN`, and `META_AD_LIBRARY_TOKEN` when your account has confirmed its identity. It uses the official Facebook Login with a callback on this PC.

Once, by hand (Meta has no API for creating apps):
1. [Meta for Developers](https://developers.facebook.com/apps) → **Create app** → type **Business**. An existing app works too.
2. Add the product **Facebook Login for Business** (or **Facebook Login**). While the app is in Development mode, Meta allows `http://localhost` redirects on its own, so there's nothing to add under **Valid OAuth Redirect URIs**. In Live mode, add `http://localhost:8765/` there.
3. **App settings → Basic**: save the App ID as `META_APP_ID` and the App secret as `META_APP_SECRET` (Setup page, or `keys set`).
4. **Development or Live.** In Development mode people with a role on the app (you) get every permission without App Review, and reading (Instagram, ads, insights) works fully. Switch to **Live** before the tool posts to a Facebook Page: Page posts made by an app in Development mode may be visible only to people with a role on the app. Going Live keeps your access (you are the app's admin; no App Review for your own Pages and ad accounts). Live needs, under **App settings → Basic**: **Privacy policy URL** and **Terms of Service URL** (the business site's pages), **User data deletion → Data deletion instructions URL** (the privacy page is enough), an **App icon** (1024×1024), **Category** (Business and pages) and **App domains**; then **Publish** on the app's go-live page. In Live mode `http://localhost` is no longer allowed on its own, and Meta may refuse to save an `http://` redirect for a Live app. The tokens don't expire, so this only matters for a new sign-in: switch the app back to **Development**, press **Sign in with Facebook**, then switch to **Live** again (switching doesn't break the tokens).
5. **Use cases.** A permission can only be granted if one of the app's use cases contains it. **Use cases → Add use cases**, then add these four:

   | Use case | Permissions to add (its **Customize → Permissions and features**) |
   |---|---|
   | **Manage messaging & content on Instagram**, setup **API setup with Facebook login** (not "with Instagram login") | `instagram_basic`, `instagram_content_publish`, `instagram_manage_insights`, `instagram_manage_comments`, `instagram_manage_messages` |
   | **Manage everything on your Page** (filter *Content management*) | `pages_show_list`, `pages_read_engagement`, `pages_read_user_content`, `pages_manage_posts`, `pages_manage_engagement`, `business_management` |
   | **Create & manage ads with Marketing API** (filter *Ads and monetization*) | `ads_read`, `ads_management`. "Marketing API Access Tier: Limited access" is fine for your own ad accounts |
   | **Access the Threads API** | only for Threads posting ([publish-and-jobs.md](publish-and-jobs.md)) |

   Pick **Create & manage ads with Marketing API**, not *Create & manage app ads with Meta Ads Manager*: that one is for mobile app installs (it asks for iOS/Android store ids) and says "Does not include access to Marketing API". Remove it if you added it by mistake. Skip the `instagram_business_*` permissions (the Instagram-login API) and *Instagram Public Content Access* (needs App Review). `pages_messaging` (a private DM answering a Facebook comment) sits in the Messenger use case; without it, public comment replies still work.
6. **Login configuration** (Facebook Login for Business only). **Facebook Login for Business → Configurations → Create configuration**: token type **User access token** (it can't be changed later; there's no expiry choice and no asset step for it: you pick the Page, Instagram account and ad account in the sign-in window). Under **Permissions**, tick all of the permissions from step 5; a permission only shows there once its use case is added. Save its **Configuration ID** as `META_LOGIN_CONFIG_ID`. Later changes: **Configurations → the configuration → Edit**, then sign in again.

Then press **Sign in with Facebook** on the dashboard's Setup page, or run:

```
python -m viral_scout keys connect meta          # opens the sign-in, saves the keys
python -m viral_scout keys meta accounts         # with several Instagram or ad accounts: list them
python -m viral_scout keys meta use --ig @brand --ad-account 1234567890
python -m viral_scout keys meta status           # each Meta token's type and expiry date
```

Sign in with the Facebook account that manages the Pages and ad accounts, and allow every permission it asks for. With one Instagram account and one ad account, both are picked on their own.

What expires: the sign-in token (`META_USER_TOKEN`, and `META_ADS_TOKEN` when it's made from it) lasts about 60 days. Sign in again before then; **Test** on the Setup page shows the date. The Instagram Page token doesn't expire. `META_ADS_TOKEN` that already holds a system-user token (which never expires) is kept, unless you pass `--replace-ads-token`.

#### Connect Google
One consent covers YouTube Analytics (your channel) and the Google Ads API. The same refresh token is saved as `YT_OAUTH_REFRESH_TOKEN` and `GOOGLE_ADS_REFRESH_TOKEN`. The old `perf auth youtube` and `paid auth google` still work, but they need two sign-ins.

Once, by hand:
1. Google Cloud console → a project → enable **YouTube Analytics API**, **YouTube Data API v3** and **Google Ads API**.
2. **Consent screen** (Google Auth Platform → **Get started**): app name, support email, **Audience: External**, contact email, agree → **Create**. Then **Audience → Test users → Add users**: the Google account that owns the channel. **Publish app** needs the **Branding** page complete (Application home page, privacy policy link and the site's domain under Authorized domains; leave the logo empty, a logo triggers Google's verification). Left in Testing, the sign-in works but the refresh token stops after 7 days: sign in again weekly, or publish. Ignore "Use this client for an AI-powered agent" on the client.
3. **Credentials → Create credentials → OAuth client ID → Desktop app**. Save the id and secret as `YT_OAUTH_CLIENT_ID` and `YT_OAUTH_CLIENT_SECRET`. Desktop clients accept any `127.0.0.1` port, so there's no redirect URL to register.
4. Google Ads only: a developer token from a manager account (Tools → API Center) as `GOOGLE_ADS_DEVELOPER_TOKEN`, if calls are refused without it.

```
python -m viral_scout keys connect google           # both; --only youtube or --only ads for one
python -m viral_scout keys google accounts          # your channel and the Google Ads accounts it reaches
```

Pick the Google account that owns the channel and manages the Google Ads accounts, and tick every box. On "Google hasn't verified this app": **Advanced → Go to <app> (unsafe)** (it's your own app). If Google asks to verify the account first, sign in to Gmail normally before starting, since Google's check can outlast the tool's wait (`keys connect google --timeout 1800` waits 30 min); after "Too many failed attempts", wait an hour instead of retrying.

Brand Account channels: if `keys test YT_OAUTH_REFRESH_TOKEN` says **Forbidden** after a successful sign-in, the Google account manages the channel but owns none itself. Set `YT_CHANNEL_ID` to the channel's `UC…` id (YouTube Studio → Settings → Channel → Advanced settings) and test again.

#### Connect TikTok
The advertiser authorization of TikTok API for Business returns a long-term token, with no expiry date, and the advertiser accounts you ticked.

Once, by hand (TikTok reviews the app, which takes a few days):
1. [TikTok API for Business](https://business-api.tiktok.com/portal) → **My apps → Create** with the **Ad Account Management**, **Campaign Management** and **Reporting** permissions.
2. **Advertiser redirect URL**: `http://localhost:8766/`. If TikTok only accepts https, enter any https address you control and save the same address as `TIKTOK_APP_REDIRECT_URI`.
3. After approval, save the App ID and Secret as `TIKTOK_APP_ID` and `TIKTOK_APP_SECRET`.

```
python -m viral_scout keys connect tiktok                                     # callback on this PC
python -m viral_scout keys connect tiktok --paste "https://…?auth_code=…"     # https redirect: the address you landed on
python -m viral_scout keys tiktok accounts                                    # authorized advertiser accounts
python -m viral_scout keys tiktok use --advertiser 7001234567890
```

With an https redirect, the browser lands on that address after the sign-in (a "not found" page is fine). Paste the whole address into the TikTok card or `--paste`; it holds the one-time code.

### YouTube Data API (free, recommended)
Unlocks **keyword search for Shorts**, with a time window, sorted by views, per language. yt-dlp can't read YouTube's Shorts search results.

1. Go to the Google Cloud console and create a project.
2. In APIs & Services → Library, enable **YouTube Data API v3**.
3. In Credentials, create an **API key**. Restrict it to YouTube Data API v3.
4. Add `YOUTUBE_API_KEY=...` to `.env`.

The free quota is 10,000 units a day, and one keyword costs about 102 units. So about 90 keywords a day, or about 45 if you run twice daily.

### Instagram Graph API (free, needs a business setup)
Unlocks the **watch list for Instagram professional accounts**: recent reels with likes, comments and followers.

What you need:
- an Instagram Business or Creator account linked to a Facebook Page,
- a Meta app with `instagram_basic` and `pages_read_engagement`,
- a long-lived access token.

The easy way is [Connect Meta](#connect-meta) above: one Facebook sign-in fills `IG_GRAPH_TOKEN` and `IG_GRAPH_USER_ID`. By hand: add `IG_GRAPH_TOKEN=...` and `IG_GRAPH_USER_ID=...` (your Instagram business account id) to `.env`.

Limits: it only reads **professional** accounts, and it returns likes, not views.

### Apify (paid per result)
Unlocks **TikTok** hashtags, keyword search and profiles, and the paid ads and search demand routes below. Get a token at apify.com → Settings → Integrations, and add `APIFY_TOKEN=...` to `.env`. The default TikTok actor is `clockworks~tiktok-scraper`; change it with `APIFY_TIKTOK_ACTOR`. Check the actor's price per result before you schedule it.

**Spend controls:** `APIFY_MAX_USD_PER_RUN` (default 0.50, 0 = no cap) is sent with every Apify run as its maximum charge. `VIRAL_SCOUT_MCP_PAID=1` lets MCP clients start paid runs (off by default). Both are on the Setup page. See [costs and spend controls](ads-scout.md#costs-and-spend-controls).

### Trending hashtags (optional)
- **TikTok:** pick a trends actor in the Apify store, then set `APIFY_TRENDS_ACTOR=user~actor` (it uses `APIFY_TOKEN`) and pass its input in the profile under `trends.apify_input`.
- **Instagram:** with the Graph API keys, list hashtags under `trends.instagram_hashtags`. Their top reels join the run. Meta allows 30 unique hashtags per 7 days, and the tool counts them.

### Ads scout (optional)
`python -m viral_scout ads <profile>` reads competitor ads. Every source is optional. Details, coverage and costs are in [ads-scout.md](ads-scout.md).
- **Meta Ad Library API (free):** confirm your identity at facebook.com/ID, create a Meta for Developers app, get a user token in the Graph API Explorer (make it long-lived), then set `META_AD_LIBRARY_TOKEN=...`. It returns **ads delivered in the EU** plus political/issue ads. US commercial ads aren't available through the API.
- **TikTok Commercial Content API (free, by application):** apply on TikTok for Developers. After approval, set `TIKTOK_RESEARCH_CLIENT_KEY` and `TIKTOK_RESEARCH_CLIENT_SECRET`. It covers ads shown in the EEA, without ad copy.
- **Apify (paid):** with `APIFY_TOKEN`, set the actor for each route. The input and output mappings are written and tested for these three:
  - `APIFY_ADS_ACTOR=apify~facebook-ads-scraper`: Meta Ad Library, any country including the US ($3.40–5.80 per 1,000 ads, by Apify plan)
  - `APIFY_GOOGLE_ADS_ACTOR=automation-lab~google-ads-scraper`: Google Ads Transparency Center by competitor domain and name ($1.30 per 1,000 ads)
  - `APIFY_TIKTOK_ADS_ACTOR=pulsedata~tiktok-creative-center-top-ads-scraper`: TikTok Creative Center Top Ads for an industry ($2 per 1,000 ads). Set `ads.tiktok_top_input.industries` in each profile, because it has no keyword search.

  Usage counts toward `budget.apify_items_per_month`.

### Search demand (paid, about $0.005 per term)
Google Trends through `APIFY_TOKEN` and Apify's own `apify~google-trends-scraper` (override with `APIFY_GOOGLE_TRENDS_ACTOR`), only for profiles with a `demand:` block. See [search-demand.md](search-demand.md).

### Google Places API (free monthly credit, then paid)
Unlocks **local competitors**: `python -m viral_scout competitors <profile> "gutter cleaning" --near "Norridge, IL"`. Enable "Places API (New)" in Google Cloud, create a key restricted to it, and add `GOOGLE_PLACES_API_KEY=...`. Each run makes one Text Search request plus one plain request to each competitor's own homepage, to find their YouTube, Instagram, TikTok and Facebook links.

### Your own performance (optional, free)
Reads **your own** accounts' private metrics for the [Your performance](performance.md) report. Each pair is optional:
- **Instagram insights:** the `IG_GRAPH_TOKEN` above, with `instagram_manage_insights` (and `instagram_manage_comments` for comment sentiment) added.
- **YouTube Analytics:** a Desktop OAuth client (`YT_OAUTH_CLIENT_ID`, `YT_OAUTH_CLIENT_SECRET`), then [Connect Google](#connect-google) (or `python -m viral_scout perf auth youtube`) once; it saves `YT_OAUTH_REFRESH_TOKEN`. Step by step in [performance.md](performance.md#youtube-oauth-setup-once).
- **Meta ads:** `META_ADS_TOKEN` (system-user token with `ads_read`, or the [Connect Meta](#connect-meta) sign-in) and `META_AD_ACCOUNT_ID`.
- **TikTok ads:** `TIKTOK_ADS_TOKEN` (TikTok for Business developer app with Reporting) and `TIKTOK_ADVERTISER_ID`, both filled by [Connect TikTok](#connect-tiktok).
- **No keys at all:** `python -m viral_scout perf import <profile> export.csv --source meta|tiktok|youtube|generic`.

### Telegram alerts (free)
1. Create a bot with @BotFather to get the token.
2. Send the bot any message.
3. Open `https://api.telegram.org/bot<token>/getUpdates` and copy `message.chat.id`.
4. Add `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` to `.env`, and an `alerts:` block to the profile ([alerts](profiles.md#alerts)).

To reuse a bot another app already has, point the profile at that app's env file instead of copying the secret:
```yaml
alerts:
  env_file: D:/repo/my-site/.env.local
  token_env: TELEGRAM_BOT_TOKEN
  chat_env: TELEGRAM_CHAT_ID
```

### Your own cookies (only if needed)
`VIRAL_SCOUT_COOKIES=path/to/cookies.txt` passes **your own** Netscape cookies file to yt-dlp, for when a site starts asking for a login on public posts. viral-scout never reads your browser's cookies by itself.

## Scheduling

Runs are **weekly**, Monday by default: one Monday snapshot (trending posts, competitor ads, search demand, ideas note) gives a week of content, and daily runs would bill Apify every day. Each business gets one task, run one after another about 30 minutes apart (YouTube rate-limits bursts), and an optional final task publishes the dashboard.

### Windows (Task Scheduler)
Register them all at once:
```powershell
scripts/schedule.ps1 -Profiles mybusiness,otherbusiness -Start 07:00 -GapMinutes 30 -Analyze -Publish
scripts/schedule.ps1 -Profiles mybusiness -Day Daily     # daily instead (-Day Monday ... Sunday | Daily)
scripts/schedule.ps1 -Remove                             # remove them all
```
- `-Analyze` runs the `/viral-scout` skill headless after each run (Claude Code CLI, your subscription) to write the ideas note.
- `-Publish` adds a `viral-scout publish` task after the last business: it exports and deploys the read-only dashboard ([publish to Vercel](dashboard.md#publish-to-vercel)).
- Keep `-Day` on the ads day of `run-daily.ps1` (`-AdsDay`, Monday), so each weekly run includes the ads scout and search demand.

Then manage them one by one on the local dashboard's **Schedule** page (`/schedule`): turn on or pause, change day and time, toggle the ideas note, run now, stop, add or remove. The same page schedules the **idea generator** per business (days, time, ideas per run; see [publish and jobs](publish-and-jobs.md#the-idea-generator-from-the-dashboard)) and lists older idea tasks from other folders. It calls `scripts/tasks.ps1` (`list | enable | disable | run | stop | set | add | remove | studio-sync`), which you can also run directly.

Each task runs `scripts/run-daily.ps1 -Profile <name> [-Analyze]`, which you can run by hand too. Logs go to `data/logs/<profile>-<date>.log`, and the live log of any run is on the Activity page.

A task can only wake a PC that is **asleep**, not one that's shut down; if the PC was off, it runs as soon as it's back. Allow wake timers in the power plan: Power Options → Sleep → Allow wake timers.

### macOS/Linux (cron)
```
30 7 * * 1 cd ~/viral-scout && python -m viral_scout run mybusiness --quiet >> data/logs/cron.log 2>&1
35 8 * * 1 cd ~/viral-scout && python -m viral_scout ads mybusiness >> data/logs/cron.log 2>&1
```

## Optional extras

### Local transcription (free)
`pip install faster-whisper`, then add `transcribe: {whisper: true, model: base}` to the profile. Posts without captions (Instagram reels, TikTok, uncaptioned Shorts) are transcribed on the CPU: about 5 s per minute of audio with `base`. The model downloads once (~150 MB). Audio is decoded with the system `ffmpeg`, which must be on PATH, and the file is deleted straight after.

### Claude Code skill
The skill lives in `.claude/skills/viral-scout/` in this repo. To use it from any project, link it into your global skills:
- Windows: `New-Item -ItemType Junction -Path "$env:USERPROFILE\.claude\skills\viral-scout" -Target "<repo>\.claude\skills\viral-scout"`
- macOS/Linux: `ln -s <repo>/.claude/skills/viral-scout ~/.claude/skills/viral-scout`

Then run `/viral-scout <profile>`.

## MCP server (optional)
`pip install mcp`, then register it once in Claude Code:
```
claude mcp add viral-scout -s user -- python <repo>/scripts/mcp_server.py
```
The launcher works from any folder. Registered at user scope (`-s user`), it is available in **every Claude Code session in every repo** on this PC. That is how other repos and agents read the results. It gives Claude (or any MCP client) these tools:
- `list_profiles`, `get_results`, `get_post`, `get_ideas`, `search`, `usage`: read the latest runs
- `ads_results`: the ads scout results
- `save_post`, `dismiss_posts`, `track_links`, `set_swipe_status`: the swipe file
- `perf_run` (then `get_job`), `perf_results`, `perf_diagnose`: your own videos and ads (free official APIs)
- `create_project`: a new profile (free; `start=True` is a paid run)
- **Paid, off by default:** `start_run`, `ads_run` (then `get_job`) and `local_competitors`. They spend Apify or Google Places credit, so for MCP clients they return the latest results and the CLI command instead. To allow them, set `VIRAL_SCOUT_MCP_PAID=1` in `.env` (or `claude mcp add ... -e VIRAL_SCOUT_MCP_PAID=1`) and restart the server, which restarts with the Claude Code session. Paid runs stay available from the CLI and the scheduled task.

## Getting the results elsewhere
- **Obsidian:** the reports are Markdown in each profile's `output_dir` (for example `projects/northForge/05 Marketing/viral/` in the vault). Any agent with the Obsidian MCP or file access can read them.
- **JSON:** `data/<profile>-latest.json`, `data/<profile>-ads-latest.json` and the dashboard copies in `web/data/` (`python -m viral_scout export`).
- **MCP:** the server above.
- **Dashboard:** locally at http://localhost:3210, or published read-only on Vercel behind a password for people without access to this PC. See [dashboard](dashboard.md).
