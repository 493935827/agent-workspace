# dsh-web-restart.ps1 — FORCE-restart the DeepSeek Harness web service.
# The desktop shortcut only reopens the browser window: if the background
# service is still healthy it is reused and never restarted. This script
# stops the recorded service process first, then lets the launcher boot a
# fresh one (needed after installing/removing plugins or changing profile
# config). Safe to re-run.
#
# 2026-12-08: the launcher refuses to kill processes it did not start, so it
# needs DSH_SKIP_REUSE=1 AND a free port. This script therefore does every stop
# itself (recorded pid + any stale dsh web service still holding the preferred
# port), waits for the port to be released, and only then starts the launcher.
# Run it from OUTSIDE the DSH process tree, e.g.
#   cmd /c start "" cmd /c "pwsh -File %USERPROFILE%\.dsh\dsh-web-restart.ps1 > %USERPROFILE%\.dsh\dsh-web-restart.log 2>&1"
# Stopping the web service terminates every DSH tool process, so starting it
# inline from inside a DSH command kills the caller mid-script.
$ErrorActionPreference = 'SilentlyContinue'
$appDir   = Join-Path $env:USERPROFILE '.dsh\dsh-desktop-app'
$pidFile  = Join-Path $appDir 'web.pid'
$launcher = Join-Path $env:USERPROFILE '.dsh\dsh-desktop-app.ps1'
$prefPort = 5719

function Get-PortOwner([int]$p) {
  $c = Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($c) { return [int]$c.OwningProcess } else { return 0 }
}

$saved = Get-Content $pidFile | Select-Object -First 1
if ($saved) {
  $p = Get-Process -Id ([int]$saved) -ErrorAction SilentlyContinue
  if ($p -and $p.ProcessName -like 'node*') {
    "stopping dsh web service (pid $saved) ..."
    Stop-Process -Id $saved -Force
    Start-Sleep -Seconds 2
  } else {
    "recorded pid $saved is not a live node process; nothing to stop"
  }
} else {
  "no pid file found at $pidFile"
}

# a dsh web service that owns the preferred port but is no longer the recorded pid
$owner = Get-PortOwner $prefPort
if ($owner -gt 0 -and "$owner" -ne "$saved") {
  $p = Get-Process -Id $owner -ErrorAction SilentlyContinue
  if ($p -and $p.ProcessName -like 'node*') {
    "stopping stale dsh web service holding port $prefPort (pid $owner) ..."
    Stop-Process -Id $owner -Force
    Start-Sleep -Seconds 2
  }
}

# wait for the port to be released (a closed listener can linger briefly)
for ($i = 0; $i -lt 20 -and (Get-PortOwner $prefPort) -gt 0; $i++) { Start-Sleep -Milliseconds 500 }

"launching a fresh web profile ..."
$env:DSH_SKIP_REUSE = '1'
& $launcher
