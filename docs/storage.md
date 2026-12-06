# Storage: where data lives, and its backups

Everything is stored on your PC first. Markdown is what Claude and Obsidian read. The SQLite history is what the growth numbers come from. Cloud databases only hold backups.

The settings are on the local dashboard under **Setup → Storage**, or in `python -m viral_scout storage …`. They're saved in `data/storage.json`, which git ignores.

## Business data

| What | Where | Format |
|---|---|---|
| Reports, ideas notes, swipe file | each profile's `output_dir` / `swipe_dir`, usually `${OBSIDIAN_VAULT}/projects/<project>/…` ([profiles](profiles.md)) | Markdown |
| Post history: snapshots, transcripts, flags | `data/<profile>.sqlite` | SQLite |
| Latest results per profile (ads, performance, demand) | `data/<profile>-*.json` | JSON |

The SQLite files stay the working store. Growth per day compares each post's snapshots between runs, and that needs a database. Markdown can't do it.

### Backups

`storage backup` (or **Back up now**) takes a consistent copy of every `data/*.sqlite`, while a run may be writing to it, plus every `data/*.json`. It writes them to one or both of these:

- **A folder** (`backup_dir`), for example a OneDrive or Google Drive folder. Each backup is its own `YYYY-MM-DD_HHMMSS/` folder, and the newest `keep` (default 10) are kept.
- **A Turso database** (`backup_turso`, needs `BACKUP_DB_URL` and `BACKUP_DB_TOKEN`). It uses a table called `files`, with one compressed row per file version. Only files that changed since the last backup are uploaded, and the newest `keep` versions per file are kept. Use a database of its own, not the telemetry DB or a CRM DB. Turso's free plan is enough: all of `data/*.sqlite` and `*.json` is a few MB.

Turn on **Back up after every scout run** (`backup_after_run`) to make backups automatic. A failed backup prints a line but never fails the run.

To restore, write a backed-up file to `data/restored/`. The live file is never overwritten, so check the restored copy and replace the original yourself:

```
python -m viral_scout storage restore bright-solar.sqlite               # from Turso
python -m viral_scout storage restore bright-solar.sqlite --from folder # newest copy in backup_dir
```

## Usage stats (maintainers)

The [opt-in usage stats](telemetry.md) users send are stored by the telemetry server in its Turso DB. `storage pull-stats` (or **Pull now**) copies them into Markdown, so Claude and Obsidian can read them:

```
<stats_dir>/summary.md                        last 30 days: installs, runs per command, success, errors, OS
<stats_dir>/events/YYYY-MM.md                 every event of the month
<stats_dir>/profiles/<install>-<profile>.md   the latest shared profile YAML and top results (empty: that level is off for now)
<stats_dir>/changes/<install>/<date>-<id>.md  each shared diff (empty: that level is off for now)
```

The default `stats_dir` is `${OBSIDIAN_VAULT}/shared/viral-scout-usage`, or `reports/usage` without a vault. A file is only rewritten when its content changed. This needs `TELEMETRY_DB_URL` and `TELEMETRY_DB_TOKEN` in `.env`.

## Settings

| Setting | CLI | Default |
|---|---|---|
| Markdown folder for usage stats | `storage set stats_dir <path>` | vault `shared/viral-scout-usage` |
| Backup folder | `storage set backup_dir <path>` | none |
| Turso backup | `storage set backup_turso on` | off |
| Back up after every run | `storage set backup_after_run on` | off |
| Copies to keep | `storage set keep 10` | 10 |

`storage json` prints the settings, the paths they resolve to, the last pull and backup times, and each business's report and history locations.

Code: `viral_scout/storage.py`, `web/src/components/StorageSettings.tsx`, `tests/test_storage.py`.
