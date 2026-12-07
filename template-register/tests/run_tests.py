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
check("one cluster per construction plus the odd sheet", len(by) == 4, str(list(by)))
check("noborder drawing skipped and listed", len(rep["skipped"]) == 1 and "border" in rep["skipped"][0][1])
a = next((c for c in rep["clusters"] if c["client"] == "CLIENTA"), None)
b = next((c for c in rep["clusters"] if c["client"] == "CLIENTB" and c["drawings"] == 4), None)
c = next((c for c in rep["clusters"] if c["client"] == "CLIENTC"), None)
check("closed-polyline border clustered (6 drawings)", a and a["drawings"] == 6)
check("four-line border clustered (4 drawings)", b is not None)
check("border inside a block clustered (4 drawings)", c and c["drawings"] == 4)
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
print("all checks pass" if not fails else f"{len(fails)} failed: {fails}")
sys.exit(1 if fails else 0)
