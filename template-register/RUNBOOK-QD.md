# Runbook: the first real template run on QD

Written 09/12/2026 while QD was down. The Python tools and both PowerShell scripts are tested on a synthetic collection (PowerShell 7 on Linux, with a fake DWG to DXF converter). What has NOT been tried on QD: the real AutoCAD conversion (`accoreconsole`, DXFOUT answers from memory), Windows PowerShell 5.1 quirks, and your real drawings. So the first run is small and checks itself.

## Before you start (once)
1. Python 3.11 or newer on QD, then `pip install ezdxf numpy scipy matplotlib pdfplumber`. (No PyMuPDF.)
2. Get the tools: `git clone --depth 1 --branch claude/sweet-johnson-x81bzn https://github.com/RedRhino23/shopify-chatbot-anthropic C:\dr-staging\tools` (or `git pull` in that folder). The scripts are in `C:\dr-staging\tools\template-register`.
3. Put `drawing-master-list-2026-11-14.csv` in `C:\dr-staging\`.
4. Q: must be mapped (the master list uses `Q:\` paths).
5. Optional but useful: copy `end_clients.example.toml` to `end_clients.toml` and list the real end clients (BHP and so on).

## Step 1: dry run, then one drawing
    cd C:\dr-staging\tools\template-register
    powershell -ExecutionPolicy Bypass -File .\run_template_pipeline.ps1 -MasterList C:\dr-staging\drawing-master-list-2026-11-14.csv -WhatIf
    powershell -ExecutionPolicy Bypass -File .\dwg_to_dxf_batch.ps1 -Manifest C:\dr-staging\template-run\manifest.csv -Client AFJ -TestOne
(The second command needs `manifest.csv`; make it first with `python manifest_from_master_list.py C:\dr-staging\drawing-master-list-2026-11-14.csv --out C:\dr-staging\template-run\manifest.csv`.)
Open the DXF it wrote in `C:\dr-staging\dxf\AFJ\` in AutoCAD or Open CAD Studio. If it looks right, go on. The script tries three ways of telling AutoCAD to write the DXF (plain DXFOUT, DXFOUT with an explicit 2018 format, SAVEAS) and stops at the first that makes a file. The last column of `convert-log.csv` says which one worked, for example `plain gave no DXF; ver`. If all three say no DXF, send me that log line, or try `-Tool libredwg` (needs `dwg2dxf.exe`).

## Step 2: the real small run
    powershell -ExecutionPolicy Bypass -File .\run_template_pipeline.ps1 -MasterList C:\dr-staging\drawing-master-list-2026-11-14.csv -PerClient 12 -EndClients C:\dr-staging\tools\template-register\end_clients.toml
That takes the master list, picks up to 12 drawings per client spread over the years (so a border that changed over time shows up), converts copies to DXF, checks them, mines the templates and writes `C:\dr-staging\template-run\RESULT.txt`. It stops before anything is approved. It never writes under Q:, S:, G:, H:, T: or the NAS.

## What to send back
`RESULT.txt`, `template-run\mined\clusters.json`, `template-run\verify.csv`, and the `convert-log.csv` lines that are not `ok`. Client codes only, no drawing files.

## Then
- Look at the draft DXFs in `template-run\mined\drafts\`. They hold the shared border and title block; text that changed between drawings is a field.
- To keep a draft: `python template_register.py --root <NAS template folder> add <draft.dxf> --client <code> --name "<name>" --projection first --rev-owner client`, then `approve <id> --by Ross`. Approving locks it. Or re-run step 2 with `-Register -RegisterRoot <folder> -Projection first -RevOwner client` to add every draft as DRAFT.
- Bigger run: `-PerClient 60`, or `-Clients AFJ`. Re-running skips drawings already converted.

## If something fails
- `convert-log.csv` has the reason per file. `unreadable` in `verify.csv` means the DXF did not open; more than 10% unreadable fails the gate (ADR-0010) and the other conversion tool should be tried.
- `skipped ... no sheet-sized border` in the miner means the drawing's frame is not a closed box, four lines, or a block holding either. Send me the file name and I will look at its construction.
