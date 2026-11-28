# One studio job for one profile. Task Scheduler starts this (install: scripts/schedule-studio.ps1 -Profile <p>).
#   scripts/studio.ps1 -Profile myhomes -Job film      (ideas | script | notes | film | blog | posts | post | autopost | paid)
# The work (lock, .done markers, tries, the claude -p call, logs in data/logs/studio/) is in
# `python -m viral_scout jobs <profile> run <job>`. This wrapper fixes the environment a scheduled task lacks, and
# when its window is visible, names it ("viral-scout · <profile> · <job> · <state>") and shows the job's log live.
param([Parameter(Mandatory)][string]$Profile, [Parameter(Mandatory)][ValidateSet("ideas", "script", "notes", "film", "blog", "posts", "post", "autopost", "paid")][string]$Job)
$ErrorActionPreference = "Stop"
$repo = Split-Path $PSScriptRoot -Parent
$logs = Join-Path $repo "data\logs\studio"
New-Item -ItemType Directory -Force $logs | Out-Null
$log = Join-Path $logs ("{0}-{1}-{2}.log" -f $Profile, $Job, (Get-Date -Format yyyy-MM-dd))
function Log([string]$m) { "{0} {1}" -f (Get-Date -Format HH:mm:ss), $m | Out-File -FilePath $log -Append -Encoding utf8 }

$name = "viral-scout · $Profile · $Job"
function Title([string]$state) { try { $Host.UI.RawUI.WindowTitle = if ($state) { "$name · $state" } else { $name } } catch {} }
function Show([string]$m, [string]$color = "Gray") { try { Write-Host $m -ForegroundColor $color } catch {} }
function Since([datetime]$t) { $s = [int]((Get-Date) - $t).TotalSeconds; if ($s -lt 60) { "${s}s" } else { "{0}m{1:00}s" -f [int][math]::Floor($s / 60), ($s % 60) } }

# Print the complete lines added to a file since byte offset $pos; returns the new offset. Other processes keep
# writing the file, so it opens shared and leaves a half-written last line for the next call.
function Drain([string]$path, [long]$pos, [string]$color) {
  if (-not (Test-Path $path)) { return $pos }
  $fs = [IO.File]::Open($path, "Open", "Read", "ReadWrite, Delete")
  try {
    if ($fs.Length -lt $pos) { $pos = 0 }
    if ($fs.Length -eq $pos) { return $pos }
    $fs.Seek($pos, "Begin") | Out-Null
    $buf = New-Object byte[] ($fs.Length - $pos)
    $n = $fs.Read($buf, 0, $buf.Length)
  } finally { $fs.Dispose() }
  $end = [Array]::LastIndexOf($buf, [byte]10, $n - 1)
  if ($end -lt 0) { return $pos }
  $text = [Text.Encoding]::UTF8.GetString($buf, 0, $end + 1)
  foreach ($line in ($text.TrimEnd("`r", "`n") -split "`r?`n")) {
    $c = if ($line -match 'ERROR|Traceback|failed') { "Red" } elseif ($line -match '===|^\d\d:\d\d:\d\d run ') { "Cyan" } else { $color }
    Show $line $c
  }
  return $pos + $end + 1
}

$started = Get-Date
Title "starting"
Show ("=== {0}  started {1:yyyy-MM-dd HH:mm:ss}" -f $name, $started) "Yellow"
Show "    log: $log" "DarkGray"

$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUNBUFFERED = "1"
# A task started at logon may not see user-scope variables set later: read them from the registry.
if (-not $env:OBSIDIAN_VAULT) { $env:OBSIDIAN_VAULT = [Environment]::GetEnvironmentVariable("OBSIDIAN_VAULT", "User") }
$python = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $python) { Log "ERROR: python not on PATH"; Show "ERROR: python not on PATH" "Red"; Title "ERROR: no python"; exit 1 }

$stdout = [IO.Path]::GetTempFileName()
$stderr = [IO.Path]::GetTempFileName()
$quiet = $false
try {
  $logPos = if (Test-Path $log) { (Get-Item $log).Length } else { 0 }
  $errPos = 0
  $p = Start-Process -FilePath $python -ArgumentList "-m", "viral_scout", "jobs", $Profile, "run", $Job -WorkingDirectory $repo `
    -NoNewWindow -PassThru -RedirectStandardOutput $stdout -RedirectStandardError $stderr
  $null = $p.Handle                     # keeps the handle so ExitCode is readable after the process ends
  $state = "checking"
  while (-not $p.WaitForExit(2000)) {
    $before = $logPos
    $logPos = Drain $log $logPos "Gray"
    $errBefore = $errPos
    $errPos = Drain $stderr $errPos "DarkYellow"
    if ($logPos -ne $before) {
      $tail = (Get-Content $log -Tail 20 -Encoding utf8) -join "`n"
      if ($tail -match "=== job $Job start") { $state = "claude running" }
      elseif ($tail -match "=== waited") { $state = "lock acquired" }
    }
    if ($errPos -ne $errBefore -and $state -eq "checking" -and (Get-Content $stderr -Encoding utf8 -Tail 1) -match '^waiting for the lock') {
      $state = "waiting for lock"
    }
    Title "$state $(Since $started)"
  }
  $code = $p.ExitCode
  $logPos = Drain $log $logPos "Gray"
  $errPos = Drain $stderr $errPos "DarkYellow"
  $out = @(Get-Content $stdout -Encoding utf8 | ForEach-Object { "$_" })
  if ($code -ne 0) { $out += @(Get-Content $stderr -Encoding utf8 | Where-Object { $_ -notmatch '^waiting for the lock' } | ForEach-Object { "$_" }) }
  # Quiet exits (job off, already done, busy, nothing waiting) every 15 min would flood the log: keep one line.
  $quiet = $code -eq 0 -and ($out -join " ") -match '^(nothing waiting|.* already done|busy: |.* is off for |.* tries used|before \d+:00|already sent|nothing due)'
  if ($out -and -not $quiet) { Log ("run {0}: {1}" -f $Job, (($out | Select-Object -Last 3) -join " | ")) }
  foreach ($line in $out) { Show $line $(if ($code -eq 0) { "Green" } else { "Red" }) }
} catch { Log "ERROR: $_"; Show "ERROR: $_" "Red"; $code = 1 } finally { Remove-Item $stdout, $stderr -ErrorAction SilentlyContinue }

$result = if ($quiet) { "nothing to do" } elseif ($code -eq 0) { "done" } else { "FAILED exit $code" }
Title "$result ($(Since $started))"
Show ("=== {0}  {1}  after {2}" -f $name, $result, (Since $started)) $(if ($code -eq 0) { "Yellow" } else { "Red" })
# A run that did something stays on screen briefly so its outcome can be read before the window closes.
if (-not $quiet) { Start-Sleep -Seconds $(if ($code -eq 0) { 15 } else { 120 }) }
exit $code
