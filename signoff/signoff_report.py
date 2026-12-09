#!/usr/bin/env python3
"""Pipeline step 11 input: one sign-off page for a drawing, built from every automatic check we have.

    python signoff_report.py result.dxf --out signoff_J1234.html [--source client.pdf] [--purpose sales|manufacture] [--before old.dxf]
                             [--sisters other1.dxf other2.dxf] [--ignore-layers DEFPOINTS]

Runs, on the result DXF:  dr_check.py (orphan lines, stray lines, dimensions that measure to nothing, sisters, before/after),
as1100_201_checks.py (text checks that cite AS 1100.201 / AS 1101.3 clauses, R-009 for N.T.S.), weld_symbol_check.py (weld symbol blocks
against AS 1101.3 Appendix B), and, if --source is given, overlay_check.py (the client's PDF against our drawing).
Writes ONE html page: every finding with a choice (Fixed, or Accepted with a reason), a note box, and a sign-off line. A drawing is not
ready to issue until every finding is ticked and a name is entered; the page counts what is still open. Nothing here changes the drawing.
The tool never decides: it lists what the checks found, and a drafter decides. Needs ezdxf (and the overlay check's libraries if --source).
"""
import argparse
import html
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable


def run(cmd):
    r = subprocess.run([PY] + [str(c) for c in cmd], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def dr_check(a):
    cmd = [ROOT / "dr_check.py", a.dxf, "--ignore-layers", a.ignore_layers]
    if a.before:
        cmd += ["--before", a.before]
    if a.sisters:
        cmd = [ROOT / "dr_check.py", a.dxf, *a.sisters, "--sisters", "--ignore-layers", a.ignore_layers]
    code, out, err = run(cmd)
    items = []
    for ln in out.splitlines():
        m = re.match(r"(ERROR|WARN|INFO)\s+(\S+)\s+(.*)", ln)
        if m and m.group(1) != "INFO":
            items.append({"severity": m.group(1), "where": m.group(2).split(":")[-1], "message": m.group(3)})
    if code not in (0, 1):
        items.append({"severity": "ERROR", "where": "dr_check", "message": "the check itself failed: " + err[-200:]})
    return items


def as1100(a):
    with tempfile.TemporaryDirectory() as td:
        j = Path(td) / "a.json"
        run([ROOT / "as1100-profile" / "as1100_201_checks.py", a.dxf, "--purpose", a.purpose, "--json", j])
        data = json.load(open(j)) if j.exists() else []
    return [{"severity": "ERROR" if d["severity"] == "ERROR" else "ADVISORY", "where": d["item"], "message": d["message"]} for d in data]


def weld(a):
    with tempfile.TemporaryDirectory() as td:
        j = Path(td) / "w.json"
        code, out, err = run([ROOT / "as1100-profile" / "weld_symbol_check.py", a.dxf, "--json", j])
        if "no block with 'weld'" in out:
            return []
        data = json.load(open(j)) if j.exists() else []
    items = []
    for d in data:
        if d.get("mode") == "shape" and not d.get("ok"):
            bad = "; ".join(f"{m['what']} {m['actual']} (std {m['nominal']})" for m in d["measures"] if not m["ok"])
            items.append({"severity": "ERROR", "where": f"weld block {d['block']}", "message": f"{d['symbol']}: {bad}"})
        elif d.get("mode") == "audit" and d.get("outliers"):
            for o in d["outliers"]:
                items.append({"severity": "ADVISORY", "where": f"weld block {d['block']}", "message": o})
    if "mirrored" in out:
        items.append({"severity": "ERROR", "where": "weld inserts", "message": "a weld symbol block is inserted mirrored (perpendicular leg on the right, against AS 1101.3 cl 2.3.11)"})
    return items


def overlay(a):
    if not a.source:
        return None, []
    with tempfile.TemporaryDirectory() as td:
        base = str(Path(td) / "ov")
        code, out, err = run([ROOT / "overlay-check" / "overlay_check.py", a.source, a.dxf, "--out", base])
        rep = json.load(open(base + "_report.json")) if Path(base + "_report.json").exists() else None
        png = Path(base + "_overlay.png")
        img = None
        if png.exists():
            import base64
            img = "data:image/png;base64," + base64.b64encode(png.read_bytes()).decode()
    items = []
    if rep is None:
        return None, [{"severity": "ERROR", "where": "overlay", "message": "the overlay check could not run: " + (err or out)[-200:]}]
    for r in rep["missing_regions"]:
        if r["length_mm"] >= 5:
            items.append({"severity": "ERROR", "where": "overlay", "message": f"{r['length_mm']} mm of line on the client's drawing is not on ours, near ({(r['x0'] + r['x1']) / 2:.0f}, {(r['y0'] + r['y1']) / 2:.0f}) mm"})
    for r in rep["extra_regions"]:
        if r["length_mm"] >= 5:
            items.append({"severity": "ERROR", "where": "overlay", "message": f"{r['length_mm']} mm of line on our drawing is not on the client's, near ({(r['x0'] + r['x1']) / 2:.0f}, {(r['y0'] + r['y1']) / 2:.0f}) mm"})
    n = rep["numbers"]
    for k, v in n["missing_in_result"].items():
        items.append({"severity": "ERROR", "where": "overlay numbers", "message": f"number {k} (x{v}) is on the client's drawing and not on ours"})
    for k, v in n["extra_in_result"].items():
        items.append({"severity": "ERROR", "where": "overlay numbers", "message": f"number {k} (x{v}) is on our drawing and not on the client's"})
    for m in n["moved"]:
        items.append({"severity": "ERROR", "where": "overlay numbers", "message": f"number {m['value']} is {m['nearest_in_result_mm']} mm from where it is on the client's drawing"})
    return {"recall": rep["recall"], "precision": rep["precision"], "img": img}, items


CSS = """
:root{--bg:#f6f5f2;--surface:#fff;--fg:#1d2326;--muted:#5b666b;--line:#d9dcd9;--accent:#1f5f73;--accent-fg:#fff;--focus:#b4580f;--err:#a62a2a;--adv:#8a5a00;--ok:#1d6b3a}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#14191b;--surface:#1c2326;--fg:#e8ecea;--muted:#9aa6a9;--line:#324046;--accent:#6bb6cc;--accent-fg:#0f1a1e;--focus:#f0a35a;--err:#ff8f8f;--adv:#f0c060;--ok:#7fd49a;color-scheme:dark}}
body{background:var(--bg);color:var(--fg);font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;margin:0;padding:24px max(16px,env(safe-area-inset-right,0px)) 48px max(16px,env(safe-area-inset-left,0px))}
main{max-width:860px;margin:0 auto;display:flex;flex-direction:column;gap:16px;min-width:0}
h1{font-size:1.4rem;margin:0}.lede{color:var(--muted);margin:4px 0 0}
fieldset{border:1px solid var(--line);background:var(--surface);border-radius:6px;padding:10px 16px;margin:0;min-width:0}
legend{font-weight:600;padding:0 6px}
.f{padding:10px 0;border-top:1px solid var(--line)}.f:first-of-type{border-top:0}
.sev{font-size:.78rem;font-weight:700;margin-right:8px}.ERROR{color:var(--err)}.ADVISORY,.WARN{color:var(--adv)}
.where{color:var(--muted);font-size:.85rem}
.opts{display:flex;flex-wrap:wrap;gap:14px;margin:6px 0}.opts label{display:flex;gap:6px;align-items:center;cursor:pointer}
input[type=radio]{width:18px;height:18px;accent-color:var(--accent)}
input[type=text]{font:inherit;font-size:.9rem;color:var(--fg);background:var(--bg);border:1px solid var(--line);border-radius:4px;padding:5px 8px;width:100%;box-sizing:border-box}
.bar{display:flex;flex-wrap:wrap;gap:12px;align-items:center;background:var(--surface);border:1px solid var(--line);border-radius:6px;padding:10px 16px}
button{font:inherit;font-weight:600;cursor:pointer;border:0;border-radius:4px;background:var(--accent);color:var(--accent-fg);padding:8px 14px}
#open{font-weight:700}.zero{color:var(--ok)}
textarea{font:.85rem ui-monospace,Consolas,monospace;color:var(--fg);background:var(--surface);border:1px solid var(--line);border-radius:4px;padding:8px;width:100%;box-sizing:border-box;min-height:150px}
img{max-width:100%;border:1px solid var(--line);border-radius:4px}
:focus-visible{outline:2px solid var(--focus);outline-offset:2px}
"""
JS = """
(function(){var KEY=document.body.dataset.key,f=document.getElementById("f"),out=document.getElementById("out");
function items(){return [].slice.call(f.querySelectorAll(".f"));}
function val(el){var r=el.querySelector("input[type=radio]:checked");return {c:r?r.value:"",n:el.querySelector("input[type=text]").value.trim()};}
function save(){try{var s={who:document.getElementById("who").value};items().forEach(function(el){s[el.dataset.id]=val(el);});localStorage.setItem(KEY,JSON.stringify(s));}catch(e){}}
function load(){try{var s=JSON.parse(localStorage.getItem(KEY)||"{}");document.getElementById("who").value=s.who||"";items().forEach(function(el){var v=s[el.dataset.id];if(!v)return;[].slice.call(el.querySelectorAll("input[type=radio]")).forEach(function(r){r.checked=r.value===v.c;});el.querySelector("input[type=text]").value=v.n||"";});}catch(e){}}
function render(){var open=0,lines=[document.title,""];items().forEach(function(el){var v=val(el),bad=!v.c||(v.c==="accepted"&&!v.n);if(bad)open++;lines.push((v.c==="fixed"?"[fixed]    ":v.c==="accepted"?"[accepted] ":"[OPEN]     ")+el.dataset.text+(v.n?"  -- "+v.n:""));});
var who=document.getElementById("who").value.trim();var ready=open===0&&who;
var o=document.getElementById("open");o.textContent=open===0?"All findings dealt with":open+" finding(s) still open (an accepted finding needs a reason)";o.className=open===0?"zero":"";
document.getElementById("state").textContent=ready?"Ready to sign off":"Not ready: "+(open?"open findings":"")+(open&&!who?", ":"")+(who?"":"name needed");
lines.push("");lines.push(ready?"Signed off by "+who+" on "+new Date().toLocaleDateString("en-AU"):"NOT SIGNED OFF");out.value=lines.join("\\n");save();}
f.addEventListener("input",render);f.addEventListener("change",render);document.getElementById("who").addEventListener("input",render);
document.getElementById("copy").addEventListener("click",function(){var st=document.getElementById("st");try{navigator.clipboard.writeText(out.value).then(function(){st.textContent="Copied.";},function(){out.select();st.textContent="Selected. Press Ctrl+C.";});}catch(e){out.select();st.textContent="Selected. Press Ctrl+C.";}});
load();render();})();
"""


def build(a, groups, ov):
    name = Path(a.dxf).name
    h = [f'<!doctype html><html lang="en-AU"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Sign-off: {html.escape(name)}</title><style>{CSS}</style></head>',
         f'<body data-key="signoff-{html.escape(name)}"><main><header><h1>Sign-off: {html.escape(name)}</h1><p class="lede">Purpose: {html.escape(a.purpose)}. Every finding below needs to be marked Fixed, or Accepted with a reason, before this drawing issues. Nothing issues unchecked. This page changes nothing in the drawing.</p></header>']
    total = sum(len(v) for v in groups.values())
    h.append(f'<div class="bar"><span id="open"></span><span id="state"></span></div>')
    if ov:
        h.append(f'<p class="lede">Overlay against the client\'s drawing: {ov["recall"]:.1%} of the client\'s line work is on ours, {ov["precision"]:.1%} of ours is on theirs.</p>')
        if ov.get("img"):
            h.append(f'<img alt="Overlay: grey matched, red on the client\'s only, blue on ours only" src="{ov["img"]}">')
    h.append('<form id="f">')
    idx = 0
    for title, items in groups.items():
        h.append(f'<fieldset><legend>{html.escape(title)} ({len(items)})</legend>')
        if not items:
            h.append('<p class="lede">Nothing found.</p>')
        for it in items:
            idx += 1
            text = f"{it['severity']} {it['where']}: {it['message']}"
            h.append(f'<div class="f" data-id="f{idx}" data-text="{html.escape(text, quote=True)}"><div><span class="sev {it["severity"]}">{it["severity"]}</span>{html.escape(it["message"])}</div><div class="where">{html.escape(it["where"])}</div>'
                     f'<div class="opts"><label><input type="radio" name="f{idx}" value="fixed"> Fixed</label><label><input type="radio" name="f{idx}" value="accepted"> Accepted, reason:</label></div>'
                     f'<input type="text" placeholder="Note or reason" aria-label="Note for finding {idx}"></div>')
        h.append('</fieldset>')
    h.append('</form>')
    h.append('<div class="bar"><label>Signed off by <input type="text" id="who" placeholder="Name" style="width:14em"></label><button type="button" id="copy">Copy the sign-off</button><span id="st"></span></div>')
    h.append('<textarea id="out" readonly aria-label="Sign-off as text"></textarea>')
    h.append(f'</main><script>{JS}</script></body></html>')
    return "\n".join(h), total


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dxf"); ap.add_argument("--out", default="signoff.html"); ap.add_argument("--source")
    ap.add_argument("--purpose", choices=["sales", "manufacture", "unknown"], default="unknown")
    ap.add_argument("--before"); ap.add_argument("--sisters", nargs="*"); ap.add_argument("--ignore-layers", default="DEFPOINTS")
    a = ap.parse_args()
    ov, ov_items = overlay(a)
    groups = {"Drawing hygiene (dr_check)": dr_check(a), "AS 1100 and AS 1101.3 text checks": as1100(a), "Weld symbols (AS 1101.3 Appendix B)": weld(a)}
    if a.source:
        groups["Against the client's drawing (overlay check)"] = ov_items
    page, total = build(a, groups, ov)
    Path(a.out).write_text(page, encoding="utf-8")
    err = sum(1 for v in groups.values() for i in v if i["severity"] == "ERROR")
    print(f"{total} finding(s) ({err} error(s)) -> {a.out}")
    sys.exit(1 if err else 0)


if __name__ == "__main__":
    main()
