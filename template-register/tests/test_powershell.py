"""Runs run_template_pipeline.ps1 and dwg_to_dxf_batch.ps1 for real under PowerShell 7 (pwsh), with a fake DWG to DXF converter, on the
synthetic collection. Skips if pwsh is not installed.   python tests/test_powershell.py [path/to/pwsh]"""
import csv
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
pwsh = sys.argv[1] if len(sys.argv) > 1 else shutil.which("pwsh") or os.environ.get("PWSH")
if not pwsh or not Path(pwsh).exists():
    print("skipped: pwsh not found (pass its path or set PWSH)"); sys.exit(0)
tmp = Path(tempfile.mkdtemp())
subprocess.run([sys.executable, HERE / "make_collection.py", tmp / "dxfsrc"], check=True)
# fake "DWGs": the synthetic DXFs under a .dwg name; the fake converter just copies them back to .dxf
rows = [["file_name", "date", "master_id", "ext", "kind", "size", "primary_path", "copies", "other_paths", "client_code", "number_type", "client_or_cad_number", "rev_from_name", "register_match", "status", "reason"]]
n = 0
for f in sorted((tmp / "dxfsrc").rglob("*.dxf")):
    client = f.parent.name
    dwg = tmp / "dwgs" / client / (f.stem + ".dwg")
    dwg.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(f, dwg)
    n += 1
    rows.append([dwg.name, "01/06/2024", f"M{n:05d}", "dwg", "2D", "1", str(dwg), "1", "", client, "CADNAME", "", "", "", "include", ""])
master = tmp / "master.csv"
csv.writer(open(master, "w", newline="", encoding="utf-8")).writerows(rows)
fake = tmp / "fake_dwg2dxf.sh"
fake.write_text('#!/bin/sh\n# usage: fake -y -o OUT IN\ncp "$4" "$3"\n')
fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
work = tmp / "work"
cmd = [pwsh, "-NoProfile", "-File", str(ROOT / "run_template_pipeline.ps1"), "-MasterList", str(master), "-Tools", str(ROOT), "-Work", str(work),
       "-Tool", "libredwg", "-DwgToDxf", str(fake), "-PerClient", "20", "-Python", sys.executable]
fails = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + (f"  [{detail[-400:]}]" if detail and not cond else ""))
    if not cond:
        fails.append(name)


r = subprocess.run(cmd + ["-WhatIf"], capture_output=True, text=True)
check("whatif runs and writes nothing", r.returncode == 0 and not (work / "sample.csv").exists(), r.stdout + r.stderr)
r = subprocess.run(cmd, capture_output=True, text=True)
check("pipeline runs to the end", r.returncode == 0, r.stdout + r.stderr)
check("manifest and sample written", (work / "manifest.csv").exists() and (work / "sample.csv").exists())
log = work / "dxf" / "convert-log.csv"
check("conversion log written with ok rows", log.exists() and log.read_text().count(",\"ok\",") >= 20, log.read_text() if log.exists() else "")
check("DXFs land in one folder per client", all((work / "dxf" / c).is_dir() for c in ("CLIENTA", "CLIENTB", "CLIENTC")))
check("verify.csv written", (work / "verify.csv").exists())
check("miner output written", (work / "mined" / "clusters.json").exists())
res = (work / "RESULT.txt").read_text() if (work / "RESULT.txt").exists() else ""
check("RESULT.txt summarises conversion, verify and miner", "Conversion:" in res and "Verify:" in res and "Miner:" in res, res)
# refuses a protected work folder
r = subprocess.run([pwsh, "-NoProfile", "-File", str(ROOT / "run_template_pipeline.ps1"), "-MasterList", str(master), "-Work", "Q:\\x"], capture_output=True, text=True)
check("refuses a work folder under Q:", r.returncode != 0)
# re-run skips finished conversions
r = subprocess.run(cmd, capture_output=True, text=True)
check("second run is safe", r.returncode == 0, r.stdout + r.stderr)

# ---- AutoCAD branch with a fake accoreconsole: which script variant works is found by trying them in turn
fakeacc = HERE / "fake_accoreconsole.sh"
fakeacc.chmod(fakeacc.stat().st_mode | stat.S_IEXEC)
sample = work / "sample.csv"
for accept, expect in (("plain", ',"plain"\n'), ("ver", ',"plain gave no DXF; ver"\n'), ("saveas", ',"plain gave no DXF; ver gave no DXF; saveas"\n')):
    od = tmp / f"acc_{accept}"
    env = dict(os.environ, FAKE_ACCEPT=accept)
    subprocess.run([pwsh, "-NoProfile", "-File", str(ROOT / "dwg_to_dxf_batch.ps1"), "-Manifest", str(sample), "-OutDir", str(od), "-Work", str(tmp / f"w_{accept}"),
                    "-Tool", "autocad", "-Console", str(fakeacc), "-Limit", "2"], capture_output=True, text=True, env=env)
    lg = (od / "convert-log.csv").read_text() if (od / "convert-log.csv").exists() else ""
    check(f"autocad branch: variant '{accept}' found by trying in turn", expect in lg, lg)
od = tmp / "acc_none"
subprocess.run([pwsh, "-NoProfile", "-File", str(ROOT / "dwg_to_dxf_batch.ps1"), "-Manifest", str(sample), "-OutDir", str(od), "-Work", str(tmp / "w_none"),
                "-Tool", "autocad", "-Console", str(fakeacc), "-Limit", "1"], capture_output=True, text=True, env=dict(os.environ, FAKE_ACCEPT="none"))
check("autocad branch: when no variant works the log says no-output and which were tried", "no-output" in (od / "convert-log.csv").read_text() and "saveas gave no DXF" in (od / "convert-log.csv").read_text())
print("all checks pass" if not fails else f"{len(fails)} failed: {fails}")
sys.exit(1 if fails else 0)
