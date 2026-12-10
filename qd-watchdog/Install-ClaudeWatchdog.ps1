<#
.SYNOPSIS
  Registers (or removes) the scheduled task that runs Check-ClaudeLink.ps1 every 2 minutes. Run once on QD in an ADMIN PowerShell.
  Shows what it will do first; nothing changes unless -Apply is given. Remove with -Remove -Apply.
.EXAMPLE
  .\Install-ClaudeWatchdog.ps1                      (preview)
  .\Install-ClaudeWatchdog.ps1 -Apply -AutoRestart  (install; also restart the Claude app after a real outage)
#>
param([switch]$Apply, [switch]$Remove, [switch]$AutoRestart, [string]$LogDir = 'C:\dr-staging\watchdog', [int]$EveryMinutes = 2)
$name = 'ClaudeLinkWatchdog'
$script = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'Check-ClaudeLink.ps1'
$arg = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`" -LogDir `"$LogDir`"" + $(if ($AutoRestart) { ' -AutoRestart' } else { '' })
if ($Remove) {
  Write-Host "Would remove scheduled task $name"
  if ($Apply) { Unregister-ScheduledTask -TaskName $name -Confirm:$false; Write-Host 'Removed.' }
  return
}
Write-Host "Task: $name  every $EveryMinutes minutes  as $env:USERNAME (runs while you are logged on)"
Write-Host "Command: powershell.exe $arg"
Write-Host $(if ($AutoRestart) { 'Auto restart of the Claude app after a real outage: ON' } else { 'Auto restart: OFF (log and alert only)' })
if (-not $Apply) { Write-Host 'Preview only. Add -Apply to install.'; return }
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arg
$trig = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes $EveryMinutes)
$set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 5)
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trig -Settings $set -User $env:USERNAME -RunLevel Limited -Force | Out-Null
Write-Host "Installed. Log: $LogDir\watchdog-log.csv . ALERT.txt appears there when the link is down."
