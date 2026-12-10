<#
.SYNOPSIS
  Watches QD's link to Claude and brings the chats back after an outage. Meant to run every 2 minutes as a scheduled task.

.DESCRIPTION
  Why: on 09/12/2026 from 8:35 pm QD's DNS servers stopped answering (api.anthropic.com and bridge.claudeusercontent.com timed out for
  hours). Every Claude chat on QD dropped as "computer unreachable" and did not come back by itself when the network did.
  Each run it:
   1. resolves each host in -Hosts through DNS (with a timeout) and opens a TCP connection to port 443;
   2. counts the running Claude processes;
   3. appends one line to <LogDir>\watchdog-log.csv;
   4. keeps an outage record in <LogDir>\state.json: when the link went down and when it came back;
   5. after a failure streak, flushes the DNS cache (harmless);
   6. when the link COMES BACK after an outage of at least -RestartAfterOutageMin minutes and -AutoRestart is on, restarts the Claude app
      once, so the remote chats reattach (they do not on their own);
   7. writes <LogDir>\ALERT.txt while the link is down or a restart was needed, and deletes it when all is well.
  It never touches drawings, the NAS, or any setting. -AutoRestart is OFF by default: with it off the script only logs and alerts.

.EXAMPLE
  .\Check-ClaudeLink.ps1                                  log only
  .\Check-ClaudeLink.ps1 -AutoRestart                     also restart the Claude app after a real outage
#>
param(
  [string]$LogDir = 'C:\dr-staging\watchdog',
  [string[]]$Hosts = @('api.anthropic.com', 'bridge.claudeusercontent.com'),
  [int]$Port = 443,
  [int]$TimeoutMs = 4000,
  [int]$FailStreakFlush = 3,
  [int]$RestartAfterOutageMin = 3,
  [string]$ProcessName = 'claude',
  [string]$ClaudeExe = '',
  [string]$RestartScript = '',
  [switch]$AutoRestart
)
$ErrorActionPreference = 'Continue'
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$log = Join-Path $LogDir 'watchdog-log.csv'
$stateFile = Join-Path $LogDir 'state.json'
$alertFile = Join-Path $LogDir 'ALERT.txt'
if (-not (Test-Path $log)) { 'time,dns_ok,tcp_ok,claude_processes,fail_streak,action' | Out-File -Encoding utf8 $log }

function Test-Host([string]$h) {
  $dns = $false; $tcp = $false
  try {
    $t = [System.Net.Dns]::GetHostAddressesAsync($h)
    if ($t.Wait($TimeoutMs) -and $t.Result.Count -gt 0) {
      $dns = $true
      $c = New-Object System.Net.Sockets.TcpClient
      $ar = $c.BeginConnect($t.Result[0], $Port, $null, $null)
      $tcp = $ar.AsyncWaitHandle.WaitOne($TimeoutMs) -and $c.Connected
      $c.Close()
    }
  } catch { }
  return @{ dns = $dns; tcp = $tcp }
}

$state = @{ streak = 0; outage_start = ''; restarted_for_outage = $false }
if (Test-Path $stateFile) { try { $state = Get-Content $stateFile -Raw | ConvertFrom-Json -AsHashtable } catch { } }
$now = Get-Date
$res = $Hosts | ForEach-Object { Test-Host $_ }
$dnsOk = (@($res | Where-Object { -not $_.dns }).Count -eq 0)
$tcpOk = (@($res | Where-Object { -not $_.tcp }).Count -eq 0)
$procs = @(Get-Process -Name $ProcessName -ErrorAction SilentlyContinue).Count
$action = ''

if ($dnsOk -and $tcpOk) {
  # link is up
  if ($state.outage_start) {
    $mins = [math]::Round(($now - [datetime]$state.outage_start).TotalMinutes, 1)
    $action = "link back after $mins min"
    if ($AutoRestart -and $mins -ge $RestartAfterOutageMin -and -not $state.restarted_for_outage) {
      $action += '; restarting Claude app'
      if ($RestartScript) { & $RestartScript }
      else {
        $exe = $ClaudeExe
        if (-not $exe) { $p = Get-Process -Name $ProcessName -ErrorAction SilentlyContinue | Where-Object { $_.Path } | Select-Object -First 1; if ($p) { $exe = $p.Path } }
        if ($exe -and (Test-Path $exe)) {
          Get-Process -Name $ProcessName -ErrorAction SilentlyContinue | Stop-Process -Force
          Start-Sleep -Seconds 5
          Start-Process -FilePath $exe
        } else { $action += ' (could not find the Claude exe: pass -ClaudeExe)' }
      }
      $state.restarted_for_outage = $true
      "Link was down for $mins minutes ending $now. Claude app restart attempted: $($AutoRestart.IsPresent). Check that the chats reattached." | Out-File -Encoding utf8 $alertFile
    } elseif ($mins -ge $RestartAfterOutageMin) {
      "Link was down for $mins minutes ending $now. Auto restart is off or already done: the Claude chats may need reopening." | Out-File -Encoding utf8 $alertFile
    } else { if (Test-Path $alertFile) { Remove-Item $alertFile -Force } }
    $state.outage_start = ''; $state.streak = 0
  } else {
    $state.streak = 0
    if ((Test-Path $alertFile) -and ((Get-Item $alertFile).LastWriteTime -lt $now.AddHours(-6))) { Remove-Item $alertFile -Force }   # an old alert is cleared after 6 hours
  }
} else {
  $state.streak = [int]$state.streak + 1
  if (-not $state.outage_start) { $state.outage_start = $now.ToString('o'); $state.restarted_for_outage = $false }
  $action = "link down (dns_ok=$dnsOk tcp_ok=$tcpOk)"
  if ($state.streak -ge $FailStreakFlush -and ($state.streak % $FailStreakFlush) -eq 0) { try { ipconfig /flushdns | Out-Null; $action += '; flushed dns' } catch { } }
  "Link to Claude down since $($state.outage_start). dns_ok=$dnsOk tcp_ok=$tcpOk. Streak $($state.streak) checks." | Out-File -Encoding utf8 $alertFile
}
"$($now.ToString('s')),$dnsOk,$tcpOk,$procs,$($state.streak),$action" | Add-Content -Encoding utf8 $log
($state | ConvertTo-Json) | Out-File -Encoding utf8 $stateFile
