"""Tests Check-ClaudeLink.ps1's logic under PowerShell 7 on Linux: link up, link down, recovery with and without auto restart.
   python tests/test_watchdog.py [path/to/pwsh]   (skipped if pwsh is missing)"""
import datetime
import json
import os
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
pwsh = sys.argv[1] if len(sys.argv) > 1 else shutil.which("pwsh") or os.environ.get("PWSH")
if not pwsh or not Path(pwsh).exists():
    print("skipped: pwsh not found"); sys.exit(0)
tmp = Path(tempfile.mkdtemp())
fails = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + (f"  [{detail[-300:]}]" if detail and not cond else ""))
    if not cond:
        fails.append(name)


srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(50); port = srv.getsockname()[1]
threading.Thread(target=lambda: [srv.accept() for _ in range(50)], daemon=True).start()
marker = tmp / "restarted.txt"
fake = tmp / "restart.sh"
fake.write_text(f'#!/bin/sh\necho restarted >> "{marker}"\n'); fake.chmod(fake.stat().st_mode | stat.S_IEXEC)


def run(logdir, hosts, *extra):
    return subprocess.run([pwsh, "-NoProfile", "-File", str(ROOT / "Check-ClaudeLink.ps1"), "-LogDir", str(logdir), "-Hosts", hosts, "-Port", str(port),
                           "-TimeoutMs", "1500", "-ProcessName", "no_such_process", *extra], capture_output=True, text=True)


def age_outage(logdir, **delta):
    st = json.loads((logdir / "state.json").read_text())
    st["outage_start"] = (datetime.datetime.now() - datetime.timedelta(**delta)).isoformat()
    (logdir / "state.json").write_text(json.dumps(st))


# 1 link up: logs, no alert
L = tmp / "up"
r = run(L, "localhost")
check("link up: runs and logs", r.returncode == 0 and "True,True" in (L / "watchdog-log.csv").read_text(), r.stdout + r.stderr)
check("link up: no alert file", not (L / "ALERT.txt").exists())

# 2 link down: alert, streak, outage recorded
L = tmp / "down"
for _ in range(3):
    r = run(L, "no-such-host.invalid")
st = json.loads((L / "state.json").read_text())
check("link down: alert written", (L / "ALERT.txt").exists() and "down since" in (L / "ALERT.txt").read_text())
check("link down: streak counts and outage start is recorded", st["streak"] == 3 and st["outage_start"], str(st))
check("link down: log says down", "link down" in (L / "watchdog-log.csv").read_text())

# 3 recovery after a long outage with auto restart: restarts once
L = tmp / "rec"
run(L, "no-such-host.invalid")
age_outage(L, minutes=10)
r = run(L, "localhost", "-AutoRestart", "-RestartScript", str(fake))
check("recovery after 10 min: Claude restart attempted", marker.exists(), r.stdout + r.stderr)
log = (L / "watchdog-log.csv").read_text()
check("recovery: log says link back and restart", "link back after" in log and "restarting Claude app" in log, log)
check("recovery: alert records the outage", "was down for" in (L / "ALERT.txt").read_text())
st = json.loads((L / "state.json").read_text())
check("recovery: outage cleared", not st["outage_start"] and st["streak"] == 0, str(st))
marker.unlink()
run(L, "localhost", "-AutoRestart", "-RestartScript", str(fake))
check("a healthy run afterwards does not restart again", not marker.exists())

# 4 recovery without auto restart: only an alert
L = tmp / "norestart"
run(L, "no-such-host.invalid")
age_outage(L, minutes=10)
run(L, "localhost", "-RestartScript", str(fake))
check("auto restart off: nothing restarted", not marker.exists())
check("auto restart off: alert says the chats may need reopening", "may need reopening" in (L / "ALERT.txt").read_text())

# 5 a short blip does not restart anything
L = tmp / "blip"
run(L, "no-such-host.invalid")
age_outage(L, seconds=40)
run(L, "localhost", "-AutoRestart", "-RestartScript", str(fake))
check("a 40 second blip does not restart the app and clears the alert", not marker.exists() and not (L / "ALERT.txt").exists())
print("all checks pass" if not fails else f"{len(fails)} failed: {fails}")
sys.exit(1 if fails else 0)
