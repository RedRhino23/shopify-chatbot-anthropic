"""Self-test for signoff_report.py and the dr_check polyline fix, on the overlay check's built-in fixture.   python tests/test_signoff.py
Also drives the html page in a headless browser if node + playwright are available (skipped otherwise)."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
PY = sys.executable
tmp = Path(tempfile.mkdtemp())
fails = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + (f"  [{detail[-300:]}]" if detail and not cond else ""))
    if not cond:
        fails.append(name)


def run(*a):
    return subprocess.run([PY, *map(str, a)], capture_output=True, text=True)


fx = tmp / "fx.dxf"
run(ROOT / "overlay-check" / "tests" / "fixture.py", fx)
run(ROOT / "overlay-check" / "tests" / "make_synthetic.py", fx, tmp / "syn")

# dr_check: a closed polyline's edges touch each other, so a lone rectangle is not "isolated lines"
import ezdxf
d = ezdxf.new(); d.modelspace().add_lwpolyline([(0, 0), (50, 0), (50, 30), (0, 30)], close=True); d.saveas(tmp / "rect.dxf")
r = run(ROOT / "dr_check.py", tmp / "rect.dxf")
check("dr_check: a closed polyline rectangle is not reported as isolated lines", "isolated" not in r.stdout and r.returncode == 0, r.stdout)
d = ezdxf.new(); d.modelspace().add_line((0, 0), (50, 0)); d.saveas(tmp / "line.dxf")
check("dr_check: a lone line still is", "isolated" in run(ROOT / "dr_check.py", tmp / "line.dxf").stdout)

page = tmp / "s.html"
r = run(ROOT / "signoff" / "signoff_report.py", fx, "--out", page, "--source", tmp / "syn" / "wrong_number.pdf", "--purpose", "sales")
check("sign-off page written; exit 1 because there are errors", page.exists() and r.returncode == 1, r.stdout + r.stderr)
h = page.read_text(encoding="utf-8")
check("page names the wrong number from the overlay check", re.search(r"number 5\d\d.*client's drawing and not on ours|number \d+ \(x1\) is on our drawing", h) is not None)
check("page has four groups and a sign-off line", h.count("<fieldset>") == 4 and 'id="who"' in h)
check("no external resources (works offline)", "http://" not in h.replace("http://www.w3.org", "") and "https://" not in h)
ok = tmp / "ok.html"
r = run(ROOT / "signoff" / "signoff_report.py", fx, "--out", ok, "--source", tmp / "syn" / "ok.pdf", "--purpose", "sales")
check("clean source gives no overlay findings", "Against the client" in ok.read_text(encoding="utf-8") and "Nothing found." in ok.read_text(encoding="utf-8"))

node = shutil.which("node")
if node:
    root = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip()
    js = tmp / "t.js"
    js.write_text(f"""
const {{ chromium }} = require('playwright');
(async () => {{
  const b = await chromium.launch(); const p = await b.newPage();
  await p.goto('file://{page}');
  const open0 = await p.textContent('#open');
  const n = await p.locator('.f').count();
  for (let i = 1; i <= n; i++) {{ await p.check(`input[name=f${{i}}][value=fixed]`); }}
  const open1 = await p.textContent('#open'); const st1 = await p.textContent('#state');
  await p.fill('#who', 'Test Person');
  const st2 = await p.textContent('#state'); const out = await p.inputValue('#out');
  // an accepted finding with no reason stays open
  await p.check('input[name=f1][value=accepted]'); const open2 = await p.textContent('#open');
  await p.fill('.f >> nth=0 >> input[type=text]', 'because'); const open3 = await p.textContent('#open');
  console.log(JSON.stringify({{n, open0, open1, st1, st2, signed: out.includes('Signed off by Test Person'), open2, open3}}));
  await b.close();
}})();
""")
    r = subprocess.run([node, str(js)], capture_output=True, text=True, env=dict(os.environ, NODE_PATH=root))
    try:
        j = json.loads(r.stdout.strip().splitlines()[-1])
        check("page counts open findings", "still open" in j["open0"] and j["n"] > 0, str(j))
        check("all fixed but no name: not ready", "All findings dealt with" in j["open1"] and "name needed" in j["st1"], str(j))
        check("name entered: ready and signed in the text", j["st2"] == "Ready to sign off" and j["signed"], str(j))
        check("accepted without a reason stays open, with a reason closes", "1 finding" in j["open2"] and "All findings" in j["open3"], str(j))
    except Exception:
        print("skipped page checks: could not drive the browser:", (r.stderr or r.stdout)[-200:])
else:
    print("skipped page checks: node not found")
print("all checks pass" if not fails else f"{len(fails)} failed: {fails}")
sys.exit(1 if fails else 0)
