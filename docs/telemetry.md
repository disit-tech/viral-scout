# Usage stats (opt-in)

viral-scout can send usage stats to its maintainers so they can see which features people use and where things break. **It is off unless you say yes.** Nothing is sent before you answer, and nothing is sent if you never answer.

## How you're asked

The first time you run `python -m viral_scout …` in a terminal, it asks once: **share anonymous usage stats? [y/N]**. The default is no.

Your answer is saved in `data/telemetry.json` (git-ignored), along with a random install id. Runs without a terminal never ask and stay off until you've said yes. That covers dashboard buttons, scheduled tasks and tests.

## What is sent

| | Sent | Never sent |
|---|---|---|
| Basic | the command (only words from a fixed list, e.g. `paid pause`; never a profile name, id, URL or text), success, exit code, the error's class name (not its message), seconds, counts (posts, errors, skipped sources), platforms used (youtube, tiktok…), the git commit you run, OS, Python version, the random install id | profile contents, keywords, business names, post URLs, file paths, keys, error messages |

**Nothing else is sent.** Profile contents, keywords, business names, results and your code changes are never sent. Two more levels for them exist in the code, but they're switched off for now (`EXTRA_LEVELS_ACTIVE = False` in `viral_scout/telemetry.py`). They aren't asked, and they aren't sent even if `data/telemetry.json` or an environment variable says yes.

One event is sent when a command finishes. The send has a 2-second timeout and a failure is ignored, so stats never break or slow a command.

## Turning it on or off

On the local dashboard, **Setup → Usage stats** has the switch and shows your install id. A switch fixed by an environment variable shows as locked. From the terminal:

```
python -m viral_scout telemetry status   # on or off, why, your install id
python -m viral_scout telemetry show     # the exact JSON a run would send
python -m viral_scout telemetry on | off
```

Environment variables override the saved answer:

- `DO_NOT_TRACK=1` turns it off.
- `VIRAL_SCOUT_TELEMETRY=0/1` turns it off or on.
- `VIRAL_SCOUT_TELEMETRY_URL` sends to your own server instead.

To have your data deleted, open an issue or write to the maintainers with the install id from `telemetry status`.

## The server (`telemetry-server/`)

There is one Vercel function, `POST /api/event`. It keeps only the documented fields and drops everything else. It stores them in its own libSQL/Turso database (`TELEMETRY_DB_URL`, `TELEMETRY_DB_TOKEN`), which is never the CRM or bot database. It stores no IP address or user agent. Events go to the `events` table. The `profiles` and `changes` tables stay empty while the extra levels are off.

`GET /api/stats?days=30` with `Authorization: Bearer $TELEMETRY_ADMIN_TOKEN` returns runs per command, installs and errors per command.

```
cd telemetry-server && npm install && npm test && npm run typecheck
```

Code: `viral_scout/telemetry.py` (client), `telemetry-server/` (server), `tests/test_telemetry.py`.
