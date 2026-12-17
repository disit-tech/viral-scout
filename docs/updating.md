# Updating to a new version

Short answer: `git pull` is safe. Your businesses live in files git ignores, so a pull never overwrites or deletes them. The script below adds a backup and the reinstall steps.

## Update

```
powershell -File scripts\update.ps1          # back up, pull, reinstall what changed, restart the dashboard
powershell -File scripts\update.ps1 -Check   # only show what would come in
```

What it does:

1. Fetches and lists the new commits.
2. Stops if a pull couldn't go cleanly: you edited a file that's part of the repo, or your branch has commits of its own. Nothing is changed in that case. It also warns about a profile whose name starts with `example-` (see below).
3. Copies your own files (profiles, `.env`, `data/*.sqlite`, `data/*.json`, the service's `projects.json`) to `data/update-backups/<date_time>/`. It keeps the newest 5. The SQLite files are copied with SQLite's backup API, so the copy stays consistent even while a run writes to them.
4. Runs `git pull --ff-only`. That either moves forward cleanly or changes nothing.
5. Runs `pip install -r requirements.txt` if it changed, and `npm install` in `web/` or `service/` if their packages changed and you have them installed. If the video tools' requirements changed, it tells you to run `scripts/setup-video.ps1 -Check`.
6. Restarts the local dashboard if it's running and its code changed.
7. Tells you if the profile template changed.

Don't update while a scout run or a film job is running.

By hand, the same thing is:

```
git status                         # must say "nothing to commit" (untracked files are fine)
git pull --ff-only
pip install -r requirements.txt
cd web && npm install              # only if you use the local dashboard
```

## What's yours, and why a pull can't touch it

| Yours | Where | In git? |
|---|---|---|
| Business profiles | `profiles/<name>.yaml`, and the `.yaml.bak*` backups | ignored (all except `_template.yaml` and `example-*.yaml`) |
| Keys | `.env`, `web/.env*.local`, `service/.env*` | ignored |
| History, snapshots, latest results, logs, settings | `data/`, `web/data/`, `service/data/` | ignored |
| Reports | `reports/`, or the vault folder the profile names | ignored, or outside the repo |
| Brand files | `brands/` | ignored |
| Bot service projects | `service/projects.json` | ignored |
| Notes, ideas, swipe file | your Obsidian vault | outside the repo |

## Rules that keep updates painless

- **Never edit `profiles/_template.yaml` or an `example-*.yaml`.** Copy them to a new name: `cp profiles/_template.yaml profiles/mybiz.yaml`.
- **Don't name your own profile `example-something.yaml`.** That name isn't ignored, so it could clash with a file the repo adds later.
- **Want to change the code?** Fork the repo and commit there. To get updates into the fork, run `git pull --rebase upstream main` in it. Edits sitting in `main` without a commit block the pull.
- **Back up what can't be rebuilt.** The snapshot history in `data/*.sqlite` is what growth numbers come from. Turn on backups to a cloud folder or Turso under **Setup → Storage** ([storage](storage.md#backups)).

## When the update stops

| Message | What to do |
|---|---|
| *You changed files that are part of the repo* | If it's a profile template, save your version under a new name. Then `git restore <file>`. Or put it aside with `git stash`, update, and `git stash pop` (you may have to merge by hand). |
| *Your branch has N commit(s) of its own* | `git pull --rebase`, or move those commits to a fork. |
| *Not possible to fast-forward* (from `git pull` by hand) | Same as the line above. |
| *has no upstream* | You're on another branch: `git switch main`. |

## After a big update

- **Profiles:** new settings are optional and have defaults, so an old profile keeps working. To see what's new: `git diff <old> HEAD -- profiles/_template.yaml`. The script prints the command with the right `<old>`.
- **Database:** tables are created when missing, so new ones appear on the next run. Existing tables are not migrated automatically. If a run fails with a database error after an update, open an issue; your database from before the update is in `data/update-backups/`.
- **Something broke?** Your files from before the update are in `data/update-backups/`. Go back to the old code with `git reset --hard <old>`. That only touches tracked files, never your profiles or data. Then open an issue.
