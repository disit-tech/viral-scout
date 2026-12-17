# Update viral-scout to the latest version without touching your businesses.
#
#   powershell -File scripts\update.ps1     back up your files, pull, reinstall what changed, restart the dashboard
#   powershell -File scripts\update.ps1 -Check only fetch and list what would come in; changes nothing
#   ... -NoBackup                          skip the backup copy (not recommended)
#
# Your profiles, keys, data and reports are git-ignored, so a pull never overwrites them. This script still copies
# them to data/update-backups/<time>/ first (newest 5 kept), and refuses to pull when a tracked file was edited.
# Don't run it while a scout run or film job is going. Full guide: docs/updating.md.
param([switch]$Check, [switch]$NoBackup)
$ErrorActionPreference = "Stop"
$repo = Split-Path $PSScriptRoot -Parent
Set-Location $repo

function Fail($msg) { Write-Host $msg -ForegroundColor Red; exit 1 }
function Git-Out { $out = & git @args 2>&1; if ($LASTEXITCODE) { throw "git $($args -join ' ') failed:`n$out" }; $out }

# 1. Where are we, and what's coming in?
$branch = (Git-Out rev-parse --abbrev-ref HEAD).Trim()
$upstream = & git rev-parse --abbrev-ref --symbolic-full-name "@{u}" 2>$null
if ($LASTEXITCODE -or -not $upstream) { Fail "Branch '$branch' has no upstream to pull from. Switch to main: git switch main" }
Write-Host "Fetching $upstream ..."
Git-Out fetch --quiet | Out-Null
$old = (Git-Out rev-parse HEAD).Trim()
$incoming = @(& git log --oneline "HEAD..@{u}")
$ahead = @(& git log --oneline "@{u}..HEAD")
if (-not $incoming.Count) { Write-Host "Already up to date ($($old.Substring(0,7)))." -ForegroundColor Green; exit 0 }
Write-Host "`n$($incoming.Count) new commit(s):"
$incoming | Select-Object -First 30 | ForEach-Object { "  $_" }
if ($incoming.Count -gt 30) { "  ..." }

# 2. Anything that would block a clean pull?
$problems = @()
$edited = @(& git status --porcelain --untracked-files=no)
if ($edited.Count) {
  $problems += "You changed files that are part of the repo:"
  $problems += $edited | ForEach-Object { "    $_" }
  $problems += "  Keep your own versions under a new name (profiles/_template.yaml -> profiles/mybiz.yaml), then undo the"
  $problems += "  edits: git restore <file>. Or set them aside for now: git stash  (and git stash pop after the update)."
}
if ($ahead.Count) {
  $problems += "Your branch has $($ahead.Count) commit(s) of its own, so it can't simply move forward:"
  $problems += $ahead | ForEach-Object { "    $_" }
  $problems += "  Rebase them on top: git pull --rebase   (or keep code changes in a fork)."
}
$risky = @(& git ls-files --others --exclude-standard -- profiles)
if ($risky.Count) {
  Write-Host "`nWarning: these profile files are NOT git-ignored (names starting with example- are reserved for the repo):" -ForegroundColor Yellow
  $risky | ForEach-Object { "    $_" }
  Write-Host "  Rename them, for example: profiles/example-mybiz.yaml -> profiles/mybiz.yaml" -ForegroundColor Yellow
}
if ($problems.Count) { Write-Host ""; $problems | ForEach-Object { Write-Host $_ -ForegroundColor Red }; exit 1 }

$changed = @(& git diff --name-only HEAD "@{u}")
if ($Check) {
  Write-Host "`nFiles that would change: $($changed.Count). Nothing was changed (-Check)."
  if ($changed -contains "profiles/_template.yaml") { Write-Host "The profile template changed: compare your profiles after updating (docs/updating.md)." }
  exit 0
}

# 3. Back up everything that is yours (all git-ignored, so outside git's reach anyway)
if (-not $NoBackup) {
  $stamp = Get-Date -Format "yyyy-MM-dd_HHmmss"
  $root = Join-Path $repo "data\update-backups"
  $dest = Join-Path $root $stamp
  New-Item -ItemType Directory -Force $dest | Out-Null
  $mine = @(& git ls-files --others --ignored --exclude-standard -- profiles .env web/.env* service/.env* service/projects.json ":(glob)data/*.json" ":(glob)data/*.sqlite") + $risky
  foreach ($f in $mine) {
    $to = Join-Path $dest $f
    New-Item -ItemType Directory -Force (Split-Path $to) | Out-Null
    if ($f -like "*.sqlite") {
      # consistent copy even if something is writing to it
      & python -I -c "import sqlite3,sys; s=sqlite3.connect(sys.argv[1]); d=sqlite3.connect(sys.argv[2]); s.backup(d); d.close(); s.close()" $f $to
      if ($LASTEXITCODE) { Copy-Item $f $to }
    } else { Copy-Item $f $to }
  }
  Write-Host "`nBacked up $($mine.Count) file(s) to data\update-backups\$stamp"
  Get-ChildItem $root -Directory | Sort-Object Name -Descending | Select-Object -Skip 5 | Remove-Item -Recurse -Force
}

# 4. Pull (fast-forward only: it either moves cleanly or changes nothing)
Write-Host "`nPulling ..."
& git pull --ff-only --quiet
if ($LASTEXITCODE) { Fail "git pull failed; nothing was changed. See the message above and docs/updating.md." }
$new = (Git-Out rev-parse HEAD).Trim()
Write-Host "Updated $($old.Substring(0,7)) -> $($new.Substring(0,7))" -ForegroundColor Green

# 5. Reinstall what changed
function Changed($pattern) { [bool]($changed | Where-Object { $_ -like $pattern }) }
if (Changed "requirements.txt") {
  Write-Host "`nPython packages changed: pip install -r requirements.txt"
  & python -m pip install -q -r requirements.txt
  if ($LASTEXITCODE) { Write-Host "pip install failed; run it yourself: python -m pip install -r requirements.txt" -ForegroundColor Yellow }
}
foreach ($app in "web", "service") {
  if ((Changed "$app/package*.json") -and (Test-Path "$app\node_modules")) {
    Write-Host "`n$app packages changed: npm install in $app"
    Push-Location $app; & npm install --no-audit --no-fund --loglevel=error; $code = $LASTEXITCODE; Pop-Location
    if ($code) { Write-Host "npm install failed in $app; run it yourself there." -ForegroundColor Yellow }
  }
}
if ((Changed "requirements-video.txt") -or (Changed "requirements-voice.txt") -or (Changed "viral_scout/video/node/package*.json")) {
  Write-Host "`nVideo tool requirements changed. If you use the video tools: pwsh scripts/setup-video.ps1 -Check" -ForegroundColor Yellow
}

# 6. Restart the local dashboard if it's running and its code changed
if ((Changed "web/*") -and (Get-NetTCPConnection -LocalPort 3210 -State Listen -ErrorAction SilentlyContinue)) {
  if (Get-ScheduledTask -TaskName "viral-scout-dashboard" -ErrorAction SilentlyContinue) {
    Write-Host "`nRestarting the dashboard ..."
    & powershell -NoProfile -File (Join-Path $PSScriptRoot "dashboard.ps1") restart | Out-Null
  } else { Write-Host "`nThe dashboard is running: restart it (Ctrl+C, then npm run dev in web/)." -ForegroundColor Yellow }
}

# 7. Things only you can check
if (Changed "profiles/_template.yaml") {
  Write-Host "`nThe profile template changed. New settings are optional, but see what's new:" -ForegroundColor Yellow
  Write-Host "  git diff $($old.Substring(0,7)) HEAD -- profiles/_template.yaml"
}
Write-Host "`nDone. Check a profile still loads: python -m viral_scout profiles"
