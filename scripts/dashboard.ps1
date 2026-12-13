# Keep the local dashboard (web/, http://localhost:3210) running on this PC: starts at logon, hidden, restarts if it stops.
#   dashboard.ps1 install     register the "viral-scout-dashboard" task (at logon, current user) and start it now
#   dashboard.ps1 uninstall   stop it and remove the task
#   dashboard.ps1 status      task state, whether port 3210 answers, log tail
#   dashboard.ps1 restart     stop and start again (after a git pull or npm install)
#   dashboard.ps1 serve       what the task runs: `npm run dev` bound to 127.0.0.1, log in data/logs/dashboard.log
# It runs `next dev`, not a production build: the business pages are pre-rendered in a build, so `next start` would
# show the data as it was at build time, while dev re-reads web/data/*.json after every run.
# Task name has no space after "viral-scout", so the Schedule page (tasks.ps1, "viral-scout *") doesn't list it.
param(
  [Parameter(Position = 0, Mandatory = $true)]
  [ValidateSet("install", "uninstall", "status", "restart", "serve")]
  [string]$Command
)
$ErrorActionPreference = "Stop"
$repo = Split-Path $PSScriptRoot -Parent
$web = Join-Path $repo "web"
$task = "viral-scout-dashboard"
$port = 3210
$logDir = Join-Path $repo "data\logs"
$log = Join-Path $logDir "dashboard.log"

function Get-Listener { Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1 }

function Stop-Dashboard {
  $t = Get-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue
  if ($t -and $t.State -eq "Running") { Stop-ScheduledTask -TaskName $task }
  $l = Get-Listener   # next dev runs in a child node process the task stop doesn't always reach
  if ($l) { Stop-Process -Id $l.OwningProcess -Force -ErrorAction SilentlyContinue }
}

switch ($Command) {
  "serve" {
    New-Item -ItemType Directory -Force $logDir | Out-Null
    if (Get-Listener) { "port $port already in use; not starting a second dashboard" | Out-File $log -Append; exit 0 }
    if (-not (Test-Path (Join-Path $web "node_modules"))) { & cmd /c "cd /d `"$web`" && npm install >> `"$log`" 2>&1" }
    "=== $(Get-Date -Format s) starting dashboard ===" | Out-File $log -Encoding utf8   # one run per log, no growth
    # When the window is visible, say what it is: title, address, log, how to stop it; then the live server output.
    try { $Host.UI.RawUI.WindowTitle = "viral-scout dashboard - http://localhost:$port" } catch {}
    try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}   # read next's check/triangle marks as UTF-8, not the OEM code page
    Write-Host ""
    Write-Host "  viral-scout dashboard (task '$task', scripts\dashboard.ps1 serve)" -ForegroundColor Cyan
    Write-Host "  open:    http://localhost:$port" -ForegroundColor Green
    Write-Host "  started: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
    Write-Host "  log:     $log"
    Write-Host "  closing this window stops the dashboard; the task restarts it within a minute." -ForegroundColor DarkGray
    Write-Host "  status / restart: scripts\dashboard.ps1 status | restart" -ForegroundColor DarkGray
    Write-Host "  this window shows startup, warnings and errors only; every line (requests too) is in the log." -ForegroundColor DarkGray
    Write-Host ""
    & cmd /c "cd /d `"$web`" && npm run dev -- -H 127.0.0.1 2>&1" | ForEach-Object {
      $line = "$_"
      Add-Content -Path $log -Value $line -Encoding utf8
      # Window: skip noise - successful requests, blank lines, npm script echoes, next's address/config lines.
      $req = [regex]::Match($line, '^\s*(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS) \S+ (\d{3}) in ')
      if ($req.Success -and [int]$req.Groups[2].Value -lt 400) { return }
      if ($line -match '^\s*$|^> |^copy-docs:|^\s*- (Local|Network):|Running next\.config') { return }
      $color = if ($req.Success -or $line -match '(?i)\berror\b|\bfailed\b|⨯') { "Red" } elseif ($line -match '(?i)\bwarn') { "Yellow" } else { "Gray" }
      Write-Host "[$(Get-Date -Format HH:mm:ss)] $line" -ForegroundColor $color
    }
    exit $LASTEXITCODE
  }
  "install" {
    $ps = (Get-Command powershell.exe).Source   # Windows PowerShell: the Store pwsh alias doesn't start from Task Scheduler
    $action = New-ScheduledTaskAction -Execute "$env:WINDIR\System32\conhost.exe" -WorkingDirectory $repo `
      -Argument "--headless `"$ps`" -NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$PSCommandPath`" serve"
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
      -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
    $principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $task -Action $action -Trigger $trigger -Settings $settings -Principal $principal `
      -Description "viral-scout local dashboard on http://localhost:$port (scripts/dashboard.ps1)" -Force | Out-Null
    Start-ScheduledTask -TaskName $task
    "installed '$task'; starting on http://localhost:$port (log: $log)"
  }
  "uninstall" {
    Stop-Dashboard
    Unregister-ScheduledTask -TaskName $task -Confirm:$false -ErrorAction SilentlyContinue
    "removed '$task'"
  }
  "restart" {
    Stop-Dashboard
    Start-Sleep -Seconds 2
    Start-ScheduledTask -TaskName $task
    "restarted; http://localhost:$port"
  }
  "status" {
    $t = Get-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue
    "task:   $(if ($t) { $t.State } else { 'not installed' })"
    "port:   $(if (Get-Listener) { "listening on $port" } else { 'not listening' })"
    if (Test-Path $log) { "log:    $log"; Get-Content $log -Tail 8 }
  }
}
