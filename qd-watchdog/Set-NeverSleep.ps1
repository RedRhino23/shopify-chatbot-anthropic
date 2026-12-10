<#
.SYNOPSIS
  Stops QD sleeping, hibernating or turning its network card off to save power, so the chats on it stay reachable. ADMIN PowerShell.
  Preview by default; -Apply changes the power plan (the screen may still turn off).
#>
param([switch]$Apply)
$cmds = @('powercfg /change standby-timeout-ac 0', 'powercfg /change hibernate-timeout-ac 0', 'powercfg /change standby-timeout-dc 0', 'powercfg /hibernate off')
$cmds | ForEach-Object { Write-Host $_; if ($Apply) { Invoke-Expression $_ } }
Write-Host 'Network card power saving (Device Manager > the card > Power Management > untick "Allow the computer to turn off this device"):'
Get-NetAdapter | Where-Object Status -eq 'Up' | ForEach-Object {
  $n = $_.Name; Write-Host "  $n"
  if ($Apply) { try { Disable-NetAdapterPowerManagement -Name $n -ErrorAction Stop; Write-Host '    power management off' } catch { Write-Host "    could not change: $($_.Exception.Message)" } }
}
if (-not $Apply) { Write-Host 'Preview only. Add -Apply to change.' }
