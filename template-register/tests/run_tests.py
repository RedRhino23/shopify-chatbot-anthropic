"""Regression test for the template register, miner and export package, on a synthetic collection.   python tests/run_tests.py
Exit 0 only if every check passes. Needs ezdxf (and numpy for nothing else)."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import ezdxf

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PY = sys.executable
tmp = Path(tempfile.mkdtemp())
fails = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        fails.append(name)


def run(*a, **kw):
    return subprocess.run([PY, *map(str, a)], capture_output=True, text=True, **kw)


subprocess.run([PY, HERE / "make_collection.py", tmp / "coll"], check=True)
reg = tmp / "reg"
r = run(ROOT / "template_miner.py", tmp / "coll", "--out", tmp / "mined", "--register", reg, "--rev-owner", "client", "--projection", "first")
check("miner runs", r.returncode == 0, r.stderr[-300:])
rep = json.load(open(tmp / "mined" / "clusters.json"))
by = {c["cluster"]: c for c in rep["clusters"]}
check("one cluster per construction plus the odd sheet", len(by) == 6, str(list(by)))
check("noborder drawing skipped and listed", len(rep["skipped"]) == 1 and "border" in rep["skipped"][0][1])
a = next((c for c in rep["clusters"] if c["client"] == "CLIENTA"), None)
b = next((c for c in rep["clusters"] if c["client"] == "CLIENTB" and c["drawings"] == 4), None)
c = next((c for c in rep["clusters"] if c["client"] == "CLIENTC"), None)
check("closed-polyline border clustered (6 drawings)", a and a["drawings"] == 6)
check("four-line border clustered (4 drawings)", b is not None)
check("border inside a block clustered (4 drawings)", c and c["drawings"] == 4)
e5 = next((c for c in rep["clusters"] if c["client"] == "CLIENTE"), None)
check("title block made of a block with attributes clustered (4 drawings)", e5 and e5["drawings"] == 4, str(e5 and e5["drawings"]))
check("attribute values that change are reported as fields", e5 and "DRAWING_NO" in [f["tag"] for f in e5["attrib_fields"]], str(e5 and e5["attrib_fields"]))
check("attribute values that stay the same are reported as fixed", e5 and "CLIENT" in [f["tag"] for f in e5["attrib_fixed"]], str(e5 and e5["attrib_fixed"]))
check("end client from a CLIENT attribute", e5 and e5["end_client"] == "ATTRIB MINE", str(e5 and (e5["end_client"], e5["end_client_counts"])))
de = ezdxf.readfile(e5["draft"]) if e5 and e5.get("draft") else None
check("attribute title block copied into the draft with its attribute definitions", de is not None and "TITLEBLK" in de.blocks and {"DRAWING_NO", "CLIENT"} <= {x.dxf.tag for x in de.blocks.get("TITLEBLK") if x.dxftype() == "ATTDEF"})
d4 = next((c for c in rep["clusters"] if c["client"] == "CLIENTD"), None)
check("four lines with corner gaps (0.8 mm) clustered (4 drawings)", d4 and d4["drawings"] == 4, str(d4 and d4["drawings"]))
check("a blank CLIENT: value does not pick up the drawing title", all(c["end_client"] is None and not c["end_client_counts"] for c in (b, c, d4) if c), str([(x["client"], x["end_client_counts"]) for x in (b, c, d4) if x]))
check("changing text became fields", a and len(a["fields"]) >= 3, str(a and a["fields"]))
check("end client from CLIENT: label", a and a["end_client"] == "BIG MINE", str(a and (a["end_client"], a["end_client_counts"])))
for name, cl in (("A", a), ("B", b), ("C", c)):
    if not cl or not cl["draft"]:
        check(f"draft written for {name}", False); continue
    d = ezdxf.readfile(cl["draft"])
    kinds = {e.dxftype() for e in d.modelspace()}
    check(f"draft {name}: arc and circle kept", {"ARC", "CIRCLE"} <= kinds, str(kinds))
    check(f"draft {name}: logo block copied and placed", "LOGO" in d.blocks and "INSERT" in kinds, str(cl.get("blocks_not_copied")))
check("draft C: frame block copied", c and "FRAME" in ezdxf.readfile(c["draft"]).blocks)
check("draft B: four frame lines kept", b and sum(1 for e in ezdxf.readfile(b["draft"]).modelspace() if e.dxftype() == "LINE") >= 4)
check("end-clients.csv written", (tmp / "mined" / "end-clients.csv").exists())
# register and export
r = run(ROOT / "template_register.py", "--root", reg, "list")
check("register lists drafts", r.stdout.count("DRAFT") >= 3, r.stdout)
first = r.stdout.split()[0]
check("register check passes", run(ROOT / "template_register.py", "--root", reg, "check").returncode == 0)
run(ROOT / "template_register.py", "--root", reg, "approve", first, "--by", "Test")
r = run(ROOT / "template_register.py", "--root", reg, "find", "--client", first.split("-")[1])
check("find returns an approved template", r.returncode == 0 and first in r.stdout, r.stdout + r.stderr)
r = run(ROOT / "template_register.py", "--root", reg, "export-package", tmp / "p1", "--approved-only")
r2 = run(ROOT / "template_register.py", "--root", reg, "export-package", tmp / "p2", "--approved-only")
check("export package builds twice identically", r.returncode == 0 and (tmp / "p1" / "templates.jsonl").read_bytes() == (tmp / "p2" / "templates.jsonl").read_bytes())

# ---- register rules: 3D, house scope, versions, locking, retire
import os
import stat
reg2 = tmp / "reg2"
R2 = ["--root", reg2]
tool = ROOT / "template_register.py"
(tmp / "pump.step").write_text("fake step", encoding="utf-8")
sample = next((tmp / "coll" / "CLIENTA").glob("*.dxf"))
r = run(tool, *R2, "add", tmp / "pump.step", "--kind", "3d", "--client", "ACME", "--name", "pump skid", "--rev-owner", "client", "--family", "PUMP")
check("3d template added under the client's folder", r.returncode == 0 and (reg2 / "clients" / "ACME" / "files").exists(), r.stdout + r.stderr)
r = run(tool, *R2, "add", sample, "--scope", "house", "--name", "house A3", "--projection", "third", "--rev-owner", "afj")
check("house template added under house/", r.returncode == 0 and (reg2 / "house" / "files").exists(), r.stdout + r.stderr)
r = run(tool, *R2, "add", sample, "--scope", "client", "--name", "x", "--projection", "first", "--rev-owner", "client")
check("client template without a client is refused", r.returncode != 0)
r = run(tool, *R2, "add", sample, "--client", "ACME", "--name", "acme A3", "--projection", "first", "--rev-owner", "client")
run(tool, *R2, "approve", "TPL-ACME-A3-001", "--by", "Test")
r = run(tool, *R2, "add", sample, "--client", "ACME", "--name", "acme A3", "--projection", "first", "--rev-owner", "client")
check("same name again makes version 2 and keeps version 1", "v2" in r.stdout and (reg2 / "clients" / "ACME" / "files" / "TPL-ACME-A3-001_v1.dxf").exists(), r.stdout)
f1 = reg2 / "clients" / "ACME" / "files" / "TPL-ACME-A3-001_v1.dxf"
check("approved file is read-only", not (f1.stat().st_mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH)))
os.chmod(f1, 0o644)
check("check flags a writable approved file", run(tool, *R2, "check").returncode == 1)
os.chmod(f1, 0o444)
run(tool, *R2, "approve", "TPL-HOUSE-A3-001", "--by", "Test")
check("find does not use a house template unless allowed", run(tool, *R2, "find", "--client", "NOCLIENT", "--sheet", "A3").returncode != 0)
check("find --house returns the approved house template", "TPL-HOUSE-A3-001" in run(tool, *R2, "find", "--client", "NOCLIENT", "--sheet", "A3", "--house").stdout)
run(tool, *R2, "approve", "TPL-ACME-3D-001", "--by", "Test")
check("find --kind 3d returns the 3d template", "TPL-ACME-3D-001" in run(tool, *R2, "find", "--client", "ACME", "--kind", "3d").stdout)
run(tool, *R2, "retire", "TPL-ACME-3D-001", "--by", "Test", "--why", "test")
check("a retired template is no longer found", run(tool, *R2, "find", "--client", "ACME", "--kind", "3d").returncode != 0)
os.chmod(f1, 0o644); f1.write_text("changed", encoding="utf-8"); os.chmod(f1, 0o444)
check("approving or exporting a changed file is refused", run(tool, *R2, "export-package", tmp / "p3").returncode != 0)
check("check reports a changed file", "changed" in run(tool, *R2, "check").stdout.lower())

# ---- pick_sample
import csv
man = tmp / "manifest.csv"
rows = [["path", "client", "drawing_no", "rev", "year", "master_id"]]
for i in range(30):
    rows.append([f"Q:\\AFJ\\{2015 + i % 6}\\J{i}.dwg", "AFJ", f"D{10000 + i}M" if i % 2 == 0 else "", "", str(2015 + i % 6), f"M{i:05d}"])
for i in range(2):
    rows.append([f"Q:\\TINY\\J{i}.dwg", "TINY", "", "", "2020", f"T{i}"])
csv.writer(open(man, "w", newline="", encoding="utf-8")).writerows(rows)
r = run(ROOT / "pick_sample.py", man, "--out", tmp / "sample.csv", "--per-client", "6")
picked = list(csv.DictReader(open(tmp / "sample.csv", encoding="utf-8")))
check("sample picks 6 for a client with 30 and none for a client with 2", len(picked) == 6 and all(p["client"] == "AFJ" for p in picked), str(len(picked)))
check("sample spreads across years (6 drawings, 6 years)", len({p["year"] for p in picked}) == 6, str({p["year"] for p in picked}))
run(ROOT / "pick_sample.py", man, "--out", tmp / "sample2.csv", "--per-client", "6")
check("sample is repeatable", (tmp / "sample.csv").read_bytes() == (tmp / "sample2.csv").read_bytes())

print("all checks pass" if not fails else f"{len(fails)} failed: {fails}")
sys.exit(1 if fails else 0)
