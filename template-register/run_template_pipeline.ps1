<#
.SYNOPSIS
  One command for the first real template run on QD: manifest -> small sample -> DWG to DXF (copies only) -> verify -> miner -> summary.
  Stops before anything is approved. A person approves templates.

.DESCRIPTION
  Steps (each can be skipped by re-running with -From <n>):
   1 manifest   python manifest_from_master_list.py   master list -> manifest.csv (DWG/DXF from 2003 on)
   2 sample     python pick_sample.py                  a few drawings per client, spread over the years (default 12)
   3 convert    dwg_to_dxf_batch.ps1                    copies of the sample -> DXF, one folder per client
   4 verify     python verify_dxf.py                    do they read, do they have a sheet-sized border
   5 mine       python template_miner.py                clusters, draft templates, end clients (drafts go to the register only with -Register)
   6 summary    RESULT.txt                              what to send back to the review chat
  Nothing under Q:, S:, G:, H:, T: or the NAS is written. NOT YET RUN ON QD (written while QD was down). Run with -WhatIf first.

.EXAMPLE
  .\run_template_pipeline.ps1 -MasterList C:\dr-staging\drawing-master-list-2026-11-14.csv -WhatIf
  .\run_template_pipeline.ps1 -MasterList C:\dr-staging\drawing-master-list-2026-11-14.csv -PerClient 12
  .\run_template_pipeline.ps1 -MasterList ... -Register -RegisterRoot \\WHY4RSNAS\...\templates -Projection first -RevOwner client
#>
param(
  [Parameter(Mandatory = $true)][string]$MasterList,
  [string]$Tools = (Split-Path -Parent $MyInvocation.MyCommand.Path),
  [string]$Work = 'C:\dr-staging\template-run',
  [int]$PerClient = 12,
  [string[]]$Clients = @(),
  [ValidateSet('autocad', 'libredwg')][string]$Tool = 'autocad',
  [string]$DwgToDxf = 'dwg2dxf.exe',
  [string]$EndClients = '',
  [string]$Python = 'python',
  [switch]$Register,
  [string]$RegisterRoot = '',
  [ValidateSet('first', 'third')][string]$Projection = 'first',
  [ValidateSet('client', 'afj')][string]$RevOwner = 'client',
  [int]$From = 1,
  [switch]$WhatIf
)
$ErrorActionPreference = 'Stop'
foreach ($r in @('Q:\', 'S:\', 'G:\', 'H:\', 'T:\', '\\WHY4RSNAS', '\\WHY4RSNAS.local')) {
  if ($Work.StartsWith($r, [StringComparison]::OrdinalIgnoreCase)) { throw "Refusing: work folder $Work is under protected root $r." }
}
if ($Register -and -not $RegisterRoot) { throw '-Register needs -RegisterRoot (the NAS template folder).' }
New-Item -ItemType Directory -Force -Path $Work | Out-Null
$manifest = Join-Path $Work 'manifest.csv'
$sample = Join-Path $Work 'sample.csv'
$dxf = Join-Path $Work 'dxf'
$mined = Join-Path $Work 'mined'

function Step($n, $name, [scriptblock]$body) {
  if ($n -lt $From) { Write-Host "[$n] $name : skipped (-From $From)"; return }
  Write-Host "[$n] $name"
  if ($WhatIf) { Write-Host "    would run (WhatIf)"; return }
  & $body
  if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) { throw "step $n ($name) failed with exit code $LASTEXITCODE" }
}

Step 1 'manifest' { & $Python (Join-Path $Tools 'manifest_from_master_list.py') $MasterList --out $manifest }
Step 2 'sample' {
  $a = @((Join-Path $Tools 'pick_sample.py'), $manifest, '--out', $sample, '--per-client', $PerClient)
  if ($Clients.Count) { $a += '--clients'; $a += $Clients }
  & $Python @a
}
Step 3 'convert' { & (Join-Path $Tools 'dwg_to_dxf_batch.ps1') -Manifest $sample -OutDir $dxf -Work (Join-Path $Work 'dwg-copy') -Tool $Tool -DwgToDxf $DwgToDxf }
Step 4 'verify' { & $Python (Join-Path $Tools 'verify_dxf.py') $dxf --out (Join-Path $Work 'verify.csv') }
Step 5 'mine' {
  $a = @((Join-Path $Tools 'template_miner.py'), $dxf, '--out', $mined, '--min-count', '2')
  if ($EndClients) { $a += '--end-clients'; $a += $EndClients }
  if ($Register) { $a += '--register'; $a += $RegisterRoot; $a += '--rev-owner'; $a += $RevOwner; $a += '--projection'; $a += $Projection }
  & $Python @a
}
Step 6 'summary' {
  $res = Join-Path $Work 'RESULT.txt'
  $lines = @("Template run $(Get-Date -Format 'dd/MM/yyyy HH:mm')", '')
  $log = Join-Path $dxf 'convert-log.csv'
  if (Test-Path $log) {
    $rows = Import-Csv $log
    $lines += "Conversion: $(@($rows | Where-Object status -eq 'ok').Count) ok, $(@($rows | Where-Object status -ne 'ok').Count) not ok"
    $lines += ($rows | Where-Object status -ne 'ok' | Select-Object -First 10 | ForEach-Object { "  $($_.status): $($_.source) $($_.error)" })
  }
  $v = Join-Path $Work 'verify.csv'
  if (Test-Path $v) { $vr = Import-Csv $v; $lines += "Verify: $(@($vr | Where-Object status -eq 'ok').Count) read, $(@($vr | Where-Object status -ne 'ok').Count) unreadable, $(@($vr | Where-Object { $_.border -and $_.border -ne 'no border' }).Count) with a border" }
  $cj = Join-Path $mined 'clusters.json'
  if (Test-Path $cj) {
    $c = Get-Content $cj -Raw | ConvertFrom-Json
    $lines += "Miner: $($c.drawings_read) DXF read, $(@($c.clusters).Count) cluster(s), $(@($c.skipped).Count) skipped"
    foreach ($k in $c.clusters) { $lines += "  $($k.cluster): $($k.drawings) drawings, end client $(if ($k.end_client) { $k.end_client } else { 'none or mixed' }), $(@($k.fields).Count) text field(s), $(@($k.attrib_fields).Count) attribute field(s)" + $(if ($k.draft) { ', draft written' } else { ', too few for a draft' }) }
  }
  $lines | Set-Content -Encoding utf8 $res
  Write-Host ($lines -join "`n")
  Write-Host "`nSend RESULT.txt, mined\clusters.json and verify.csv back (client codes only; no drawing files)."
}
