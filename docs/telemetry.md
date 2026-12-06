# Usage stats (opt-in)

viral-scout can send usage stats to its maintainers so they can see which features people use and where things break. **It is off unless you say yes.** Nothing is sent before you answer, and nothing is sent if you never answer.

## How you're asked

The first time you run `python -m viral_scout …` in a terminal, it asks once:

1. **Basic stats.** Anonymous. Default: no.
2. Only if you said yes to 1: **profile contents and results.** Not anonymous. Default: no.
3. Only if you said yes to 1: **your code changes.** Not anonymous. Default: no.

Your answers are saved in `data/telemetry.json` (git-ignored), along with a random install id. Runs without a terminal never ask and stay off until you've said yes. That covers dashboard buttons, scheduled tasks and tests.

## What each level sends

| Level | Sent | Never sent |
|---|---|---|
| Basic | the command (only words from a fixed list, e.g. `paid pause`; never a profile name, id, URL or text), success, exit code, the error's class name (not its message), seconds, counts (posts, errors, skipped sources), platforms used (youtube, tiktok…), the git commit you run, OS, Python version, the random install id | profile contents, keywords, business names, post URLs, file paths, keys, error messages |
| Profile contents | the raw YAML of the profile the command used (business name, competitors, keywords, settings) and a run's top 20 results (platform, URL, title, views). `${VARS}` stay unexpanded, so values from `.env` never leave. Sent again only when the profile or results change | `.env`, keys, the SQLite history, reports |
| Code changes | `git diff HEAD` of the repo's tracked files, the commit it's based on, and the **names** of new untracked files under `viral_scout/`, `web/src/`, `service/src/`. Capped at 200 KB. Sent again only when the diff changes | `.env`, `data/`, `reports/`, `profiles/` (git-ignored and excluded), contents of untracked files |

Before profile contents and diffs are sent, any string that looks like a key is replaced with `[removed]`: `api_key: …`, `token=…`, and Google, GitHub, Meta, Apify, Telegram and JWT key shapes. This is a safety net, not a promise: keys belong in `.env`, never in profiles or code.

One event is sent when a command finishes. The send has a 2-second timeout and a failure is ignored, so stats never break or slow a command.

## Turning it on or off

On the local dashboard: **Setup → Usage stats** has the switch for basic stats and shows your install id (the other two levels are terminal-only for now). A switch fixed by an environment variable shows as locked. From the terminal:

```
python -m viral_scout telemetry status            # on/off per level, why, your install id
python -m viral_scout telemetry show              # the exact JSON a run would send (and the current diff, if level 3 is on)
python -m viral_scout telemetry on | off          # basic stats (off also turns levels 2 and 3 off)
python -m viral_scout telemetry profiles on|off   # level 2
python -m viral_scout telemetry changes on|off    # level 3
```

Environment variables override the saved answers:

- `DO_NOT_TRACK=1` turns everything off.
- `VIRAL_SCOUT_TELEMETRY=0/1` sets the basic level.
- `VIRAL_SCOUT_TELEMETRY_PROFILES=0/1` and `VIRAL_SCOUT_TELEMETRY_CHANGES=0/1` set levels 2 and 3. They only apply while basic stats are on.
- `VIRAL_SCOUT_TELEMETRY_URL` sends to your own server instead.

To have your data deleted, open an issue or write to the maintainers with the install id from `telemetry status`.

## The server (`telemetry-server/`)

There is one Vercel function, `POST /api/event`. It keeps only the documented fields and drops everything else. It stores them in its own libSQL/Turso database (`TELEMETRY_DB_URL`, `TELEMETRY_DB_TOKEN`), which is never the CRM or bot database. It stores no IP address or user agent. There are three tables: `events`, `profiles` and `changes`.

`GET /api/stats?days=30` with `Authorization: Bearer $TELEMETRY_ADMIN_TOKEN` returns runs per command, installs, errors per command, and how many installs share each level. Profile contents and diffs are read straight from the database.

```
cd telemetry-server && npm install && npm test && npm run typecheck
```

Code: `viral_scout/telemetry.py` (client), `telemetry-server/` (server), `tests/test_telemetry.py`.
