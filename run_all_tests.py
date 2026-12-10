#!/usr/bin/env python3
"""Run every self-test in the Drafting Central tools and print one line per suite.   python run_all_tests.py
Needs: pip install ezdxf numpy scipy matplotlib pdfplumber reportlab. The PowerShell and page tests are skipped if pwsh / node are missing.
Exit 0 only if every suite that ran passed. Useful after a machine reset: it shows in a minute whether the tools still work."""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PW = os.environ.get("PWSH") or shutil.which("pwsh") or ""
SUITES = [
    ("template register + miner + export", ["template-register/tests/run_tests.py"]),
    ("PowerShell scripts (fake converters)", ["template-register/tests/test_powershell.py"] + ([PW] if PW else [])),
    ("overlay check", ["overlay-check/tests/run_tests.py"]),
    ("weld symbol check", ["as1100-profile/test_weld_symbols.py"]),
    ("QD watchdog logic", ["qd-watchdog/tests/test_watchdog.py"] + ([PW] if PW else [])),
    ("sign-off page", ["signoff/tests/test_signoff.py"]),
]
bad = 0
for name, args in SUITES:
    t0 = time.time()
    r = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True)
    oks = r.stdout.count("\nok ") + (1 if r.stdout.startswith("ok ") else 0)
    fails = [l for l in r.stdout.splitlines() if l.startswith("FAIL")]
    skipped = "skipped" in r.stdout.splitlines()[0] if r.stdout else False
    status = "PASS" if r.returncode == 0 and not fails else "FAIL"
    if status == "FAIL":
        bad += 1
    print(f"{status}  {name:<40} {oks} checks, {int(time.time() - t0)} s" + ("  (skipped: tool missing)" if skipped else ""))
    for f in fails[:5]:
        print("      " + f)
print("all suites pass" if not bad else f"{bad} suite(s) failed")
sys.exit(1 if bad else 0)
