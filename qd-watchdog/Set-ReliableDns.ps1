<#
.SYNOPSIS
  Gives QD backup DNS servers, so the office router's DNS failing (as on 09/12/2026) no longer cuts QD off from Claude. Run in an ADMIN PowerShell.
  Preview by default. -Apply adds the backups AFTER the current servers (the router's stay first). -Undo -Apply puts the original list back.
  Saves the original list to <LogDir>\dns-before.json so it can be undone.
.EXAMPLE
  .\Set-ReliableDns.ps1                    shows the active adapters and what would change
  .\Set-ReliableDns.ps1 -Apply
  .\Set-ReliableDns.ps1 -Undo -Apply
#>
param([switch]$Apply, [switch]$Undo, [string[]]$Backups = @('1.1.1.1', '8.8.8.8'), [string]$LogDir = 'C:\dr-staging\watchdog')
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$saved = Join-Path $LogDir 'dns-before.json'
$adapters = Get-NetIPConfiguration | Where-Object { $_.NetAdapter.Status -eq 'Up' -and $_.IPv4DefaultGateway }
foreach ($a in $adapters) {
  $cur = @((Get-DnsClientServerAddress -InterfaceIndex $a.InterfaceIndex -AddressFamily IPv4).ServerAddresses)
  if ($Undo) {
    $orig = if (Test-Path $saved) { (Get-Content $saved -Raw | ConvertFrom-Json) | Where-Object { $_.index -eq $a.InterfaceIndex } } else { $null }
    Write-Host "$($a.InterfaceAlias): now $($cur -join ', ')  ->  original $(if ($orig) { @($orig.servers) -join ', ' } else { '(none saved)' })"
    if ($Apply -and $orig) { Set-DnsClientServerAddress -InterfaceIndex $a.InterfaceIndex -ServerAddresses @($orig.servers) }
    continue
  }
  $new = @($cur) + @($Backups | Where-Object { $cur -notcontains $_ })
  Write-Host "$($a.InterfaceAlias): now $($cur -join ', ')  ->  $($new -join ', ')"
  if ($Apply) {
    $all = @(); if (Test-Path $saved) { $all = @(Get-Content $saved -Raw | ConvertFrom-Json) }
    if (-not ($all | Where-Object { $_.index -eq $a.InterfaceIndex })) { $all += [pscustomobject]@{ index = $a.InterfaceIndex; alias = $a.InterfaceAlias; servers = $cur }; $all | ConvertTo-Json | Out-File -Encoding utf8 $saved }
    Set-DnsClientServerAddress -InterfaceIndex $a.InterfaceIndex -ServerAddresses $new
  }
}
if (-not $Apply) { Write-Host 'Preview only. Add -Apply to change.' } else { ipconfig /flushdns | Out-Null; Write-Host 'Done. Original list saved in dns-before.json (use -Undo -Apply to restore).' }
