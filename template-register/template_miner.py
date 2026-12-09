#!/usr/bin/env python3
"""Mine draft templates from the drawing collection (2D borders and title blocks).

    python template_miner.py DXF_FOLDER --out MINED [--manifest drawings.csv] [--min-count 3] [--threshold 0.9]
                             [--register ROOT --rev-owner client --projection first]

How it works
1. Every DXF is reduced to its sheet border (the largest rectangle that fits a sheet size) and the title block region
   (bottom-right of the border). Positions are measured from the border corner, so drawings in different places line up.
2. Drawings of one client with the same sheet and border size, and alike title block line work (--similarity), form a cluster (one cluster = one candidate template).
3. For each cluster, only what is shared survives: entities present at the same place in at least --threshold of the drawings.
   Text that sits in the same place but changes (job no., title, date, revision) becomes a field (ATTDEF) in the draft.
3b. End client: the site owner a drawing is for (not the commissioning client). Found from a CLIENT: label and the text beside or below it
   (a per-drawing field), or from fixed title block text that matches end_clients.toml (the border belongs to that end client). A cluster
   gets an end_client when at least --threshold of its drawings agree; otherwise the counts are listed. Rules: end_clients.example.toml.
4. Writes MINED/clusters.json (report), MINED/drafts/<cluster>.dxf (the draft template) and, with --register, adds each
   as a DRAFT to the template register. Nothing is approved here; a person approves.

--manifest is a CSV export from the drawing database: columns path (or file), client, drawing_no, rev. Without it the client is
the name of the drawing's parent folder. Only DXF is read. For DWG, convert first (AutoCAD, Open CAD Studio --export, or ODA File
Converter) and point this at the DXF folder. Outputs carry client data: keep MINED on the NAS, not in git.
"""
import argparse
import csv
import json
import re
import sys
import tomllib
from collections import Counter, defaultdict
from pathlib import Path

import math

import ezdxf
from ezdxf import disassemble
from ezdxf.addons.importer import Importer

SIZES = {"A4": (297, 210), "A3": (420, 297), "A2": (594, 420), "A1": (841, 594), "A0": (1189, 841)}
R = 0.5  # rounding, mm
FRAME_TOL = 1.0  # a frame drawn as four lines may overshoot or fall short at the corners by this much (mm)


def rd(v):
    return round(v / R) * R


def flat(msp):
    """Everything in model space with blocks opened up (frames are often inside a block)."""
    try:
        return list(disassemble.recursive_decompose(msp))
    except Exception:
        return list(msp)


def rects(msp):
    """Axis-aligned rectangles: closed 4-point polylines, and four separate lines that meet at the corners."""
    out = []
    hl, vl = [], []
    for e in flat(msp):
        t = e.dxftype()
        if t == "LWPOLYLINE":
            pts = [(p[0], p[1]) for p in e.get_points("xy")]
            if len(pts) >= 4 and (e.closed or (len(pts) == 5 and pts[0] == pts[-1])):
                xs, ys = [p[0] for p in pts], [p[1] for p in pts]
                x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
                if all((abs(p[0] - x0) < 0.01 or abs(p[0] - x1) < 0.01) and (abs(p[1] - y0) < 0.01 or abs(p[1] - y1) < 0.01) for p in pts):
                    out.append((x0, y0, x1, y1))
        elif t == "LINE":
            s_, f_ = e.dxf.start, e.dxf.end
            if abs(s_.y - f_.y) < 0.01 and abs(s_.x - f_.x) > 1:
                hl.append((round(min(s_.x, f_.x), 1), round(max(s_.x, f_.x), 1), round(s_.y, 1)))
            elif abs(s_.x - f_.x) < 0.01 and abs(s_.y - f_.y) > 1:
                vl.append((round(s_.x, 1), round(min(s_.y, f_.y), 1), round(max(s_.y, f_.y), 1)))
    tol = FRAME_TOL
    for i, (xa, xb, ya) in enumerate(hl):
        for (xc, xd, yb) in hl[i + 1:]:
            if abs(xa - xc) <= tol and abs(xb - xd) <= tol and abs(yb - ya) > 1:
                y0, y1 = min(ya, yb), max(ya, yb)
                left = any(abs(x - xa) <= tol and ylo <= y0 + tol and yhi >= y1 - tol for x, ylo, yhi in vl)
                right = any(abs(x - xb) <= tol and ylo <= y0 + tol and yhi >= y1 - tol for x, ylo, yhi in vl)
                if left and right:
                    out.append((xa, y0, xb, y1))
    return out


def find_border(msp):
    best = None
    for x0, y0, x1, y1 in rects(msp):
        w, h = x1 - x0, y1 - y0
        L, S = max(w, h), min(w, h)
        for k, (a, b) in SIZES.items():
            if a * 0.85 <= L <= a * 1.02 and b * 0.85 <= S <= b * 1.02:
                if best is None or w * h > best[2] * best[3]:
                    best = (x0, y0, w, h, k)
    if best:
        return best
    # No frame at a standard sheet size: accept an A-series shaped frame (1 : 1.414) drawn at some other scale, as AFJ borders are
    # (model space scaled so the drawing can be done 1:1). Labelled FRAME<width>; the scale to an A1 sheet is in the report.
    for x0, y0, x1, y1 in rects(msp):
        w, h = x1 - x0, y1 - y0
        L, S = max(w, h), min(w, h)
        if S > 0 and abs(L / S - 1.4142) < 0.03 and L > 1300:
            if best is None or w * h > best[2] * best[3]:
                best = (x0, y0, w, h, f"FRAME{int(round(L))}")
    return best


def entities(msp, ox, oy):
    """Keyed entities relative to the border corner. key = what it is and where; text carries its string separately."""
    out = []
    for e in msp:
        t = e.dxftype()
        try:
            if t == "LINE":
                a, b = e.dxf.start, e.dxf.end
                p = sorted([(rd(a.x - ox), rd(a.y - oy)), (rd(b.x - ox), rd(b.y - oy))])
                out.append((("LINE", e.dxf.layer, tuple(p)), None))
            elif t == "LWPOLYLINE":
                pts = tuple((rd(p[0] - ox), rd(p[1] - oy)) for p in e.get_points("xy"))
                out.append((("POLY", e.dxf.layer, pts, bool(e.closed)), None))
            elif t == "ARC":
                c = e.dxf.center
                out.append((("ARC", e.dxf.layer, rd(c.x - ox), rd(c.y - oy), rd(e.dxf.radius), round(e.dxf.start_angle), round(e.dxf.end_angle)), None))
            elif t == "CIRCLE":
                c = e.dxf.center
                out.append((("CIRCLE", e.dxf.layer, rd(c.x - ox), rd(c.y - oy), rd(e.dxf.radius)), None))
            elif t == "TEXT":
                p = e.dxf.insert
                out.append((("TEXT", e.dxf.layer, rd(p.x - ox), rd(p.y - oy), round(e.dxf.height, 1)), e.dxf.text.strip()))
            elif t == "MTEXT":
                p = e.dxf.insert
                out.append((("MTEXT", e.dxf.layer, rd(p.x - ox), rd(p.y - oy), round(e.dxf.char_height, 1)), e.plain_text().strip()))
            elif t == "INSERT":
                p = e.dxf.insert
                out.append((("INSERT", e.dxf.layer, e.dxf.name, rd(p.x - ox), rd(p.y - oy), round(e.dxf.xscale, 3), round(e.dxf.yscale, 3), round(e.dxf.rotation)), None))
                for at in e.attribs:    # title blocks are often a block with attributes: the values are the job's text
                    ap_ = at.dxf.insert
                    out.append((("ATTRIB", at.dxf.layer, at.dxf.tag, rd(ap_.x - ox), rd(ap_.y - oy), round(at.dxf.height, 1)), at.dxf.text.strip()))
        except Exception:
            pass
    return out


def in_title_region(key, w, h):
    """Bottom-right of the border: right 45 percent, bottom 35 percent."""
    def pts():
        if key[0] == "LINE":
            return list(key[2])
        if key[0] == "POLY":
            return list(key[2])
        if key[0] in ("TEXT", "MTEXT"):
            return [(key[2], key[3])]
        if key[0] == "ATTRIB":
            return [(key[3], key[4])]
        if key[0] == "INSERT":
            return [(key[3], key[4])]
        return [(key[2], key[3])]
    return all(x >= w * 0.55 and y <= h * 0.35 for x, y in pts())


def region_lines(ents, border):
    """Set of title block line work: lines and polylines in the bottom-right region."""
    x0, y0, w, h, sheet = border
    return frozenset(k for k, _ in ents if k[0] in ("LINE", "POLY") and in_title_region(k, w, h))


def jaccard(a, b):
    return len(a & b) / len(a | b) if a | b else 1.0


def load_end_clients(path):
    """Rules from end_clients.toml (see end_clients.example.toml). Without a file: only the CLIENT: label rule and a guess from company-looking text."""
    cfg = {"own_names": ["AUSTRALIAN FLEXIBLE JOINTS", "AFJ", "DRAFTING CENTRAL"], "labels": ["CLIENT", "CUSTOMER"], "end_client": []}
    p = Path(path) if path else Path(__file__).with_name("end_clients.toml")
    if p.exists():
        cfg.update(tomllib.loads(p.read_text(encoding="utf-8")))
    return cfg


def norm_client(s):
    s = re.sub(r"[^A-Z0-9 &-]", " ", s.upper())
    s = re.sub(r"\b(PTY|LTD|PL|LIMITED|CORPORATION|CORP|THE)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def to_code(text, cfg):
    for rule in cfg.get("end_client", []):
        if any(re.search(p, text, re.I) for p in rule["patterns"]):
            return rule["code"]
    return None


def end_client_of(ents, border, cfg):
    """(end client, how found, source text) for one drawing, or (None, "", "").
    1. a label (CLIENT:) and the nearest text to its right or below: a per-drawing field.
    2. fixed text in the title block region that matches a known end client, or (guess) looks like a company name that is not ours."""
    x0, y0, w, h, sheet = border
    texts = [(k[2], k[3], s) for k, s in ents if k[0] in ("TEXT", "MTEXT") and s]
    lab_rx = r"(?:" + "|".join(cfg["labels"]) + r")"
    for k, sv in ents:           # an attribute whose tag is CLIENT (or CUSTOMER) holds the end client directly
        if k[0] == "ATTRIB" and sv and re.fullmatch(lab_rx + r"[_ ]?(NAME)?", k[2].strip(), re.I):
            code = to_code(sv, cfg)
            return (code or norm_client(sv) or None), "attribute " + k[2], sv
    labels = [t for t in texts if re.fullmatch(r"(?:" + "|".join(cfg["labels"]) + r")\s*:?", t[2].strip(), re.I)]
    for lx, ly, _ in labels:
        best = None
        for tx, ty, s in texts:
            dx, dy = tx - lx, ty - ly
            # beside the label (to the right, a little lower is fine) or directly below it, close. Not further: a blank value would otherwise
            # pick up the drawing title underneath.
            if (0 < dx <= 0.20 * w and -0.045 * h <= dy <= 0.012 * h) or (abs(dx) <= 0.02 * w and -0.025 * h <= dy < 0):
                if re.fullmatch(r"[A-Za-z ]{1,14}:", s.strip()) or s.strip().rstrip(":").upper() in ("CLIENT", "CUSTOMER"):
                    continue
                d = math.hypot(dx, dy * 3)
                if best is None or d < best[0]:
                    best = (d, s.strip())
        if best:
            code = to_code(best[1], cfg)
            return (code or norm_client(best[1]) or None), "field", best[1]
    own = [re.compile(p, re.I) for p in cfg["own_names"]]
    for k, s in ents:
        if k[0] in ("TEXT", "MTEXT") and s and in_title_region(k, w, h):
            code = to_code(s, cfg)
            if code:
                return code, "fixed text", s
    for k, s in ents:
        if k[0] in ("TEXT", "MTEXT") and s and in_title_region(k, w, h) and re.search(r"\b(PTY|LTD|LIMITED|CORPORATION|CORP)\b", s, re.I):
            if not any(o.search(s) for o in own):
                return norm_client(s) or None, "guess: company-like text", s
    return None, "", ""


def load_manifest(p):
    m = {}
    if p:
        for r in csv.DictReader(open(p, encoding="utf-8-sig")):
            path = r.get("path") or r.get("file") or ""
            m[Path(path).name.lower()] = r
    return m


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder"); ap.add_argument("--out", required=True); ap.add_argument("--manifest")
    ap.add_argument("--min-count", type=int, default=3, help="smallest cluster that becomes a draft")
    ap.add_argument("--threshold", type=float, default=0.9, help="share of drawings an entity must appear in to count as shared")
    ap.add_argument("--end-clients", help="end_clients.toml (default: next to this script, if present)")
    ap.add_argument("--similarity", type=float, default=0.8, help="title block line work must overlap this much (Jaccard) to be one template")
    ap.add_argument("--register"); ap.add_argument("--rev-owner", choices=["client", "afj"]); ap.add_argument("--projection", choices=["first", "third"])
    a = ap.parse_args()
    man = load_manifest(a.manifest)
    ecfg = load_end_clients(a.end_clients)
    out = Path(a.out); (out / "drafts").mkdir(parents=True, exist_ok=True)
    clusters = {}; groups = defaultdict(list); skipped = []
    files = sorted(Path(a.folder).rglob("*.dxf"))
    for f in files:
        try:
            doc = ezdxf.readfile(f)
        except Exception as e:
            skipped.append((str(f), f"unreadable: {e}")); continue
        msp = doc.modelspace()
        b = find_border(msp)
        if not b:
            skipped.append((str(f), "no sheet-sized border rectangle found")); continue
        ents = entities(msp, b[0], b[1])
        client = (man.get(f.name.lower(), {}).get("client") or f.parent.name).upper()
        ec = end_client_of(ents, b, ecfg)
        groups[(client, b[4], rd(b[2]), rd(b[3]))].append({"file": str(f), "border": b, "ents": ents, "client": client, "region": region_lines(ents, b), "end_client": ec})
    # within a client + sheet + border size, join drawings whose title block line work is alike (a stray drawing line does not split them)
    for (client, sheet, bw, bh), members in groups.items():
        freq = Counter(k for m in members for k in m["region"])
        keep = {k for k, c in freq.items() if c >= max(2, 0.3 * len(members))}   # structure: lines many drawings share; stray drawing lines drop out
        for m in members:
            m["core"] = m["region"] & keep
        cl = []
        for m in members:
            for c in cl:
                if jaccard(m["core"], c[0]["core"]) >= a.similarity:
                    c.append(m); break
            else:
                cl.append([m])
        for i, c in enumerate(cl, 1):
            clusters[(client, f"{sheet}-{i:02d}")] = c
    report = []
    for (client, sig), members in sorted(clusters.items(), key=lambda kv: -len(kv[1])):
        n = len(members)
        cid = f"{client}-{sig}"
        ecs = Counter(m["end_client"][0] for m in members if m["end_client"][0])
        how = Counter(m["end_client"][1] for m in members if m["end_client"][0])
        top = ecs.most_common(1)[0] if ecs else None
        end_client = top[0] if top and top[1] >= a.threshold * n else None   # one end client for (almost) every drawing: the border belongs to it
        row = {"end_client": end_client, "end_client_counts": dict(ecs.most_common(10)), "end_client_found_by": dict(how), "cluster": cid, "client": client, "sheet": members[0]["border"][4], "drawings": n, "examples": [m["file"] for m in members[:3]], "draft": None, "fields": [], "shared_entities": 0}
        if n >= a.min_count:
            cnt = Counter(); texts = defaultdict(list)
            for m in members:
                seen = set()
                for k, s in m["ents"]:
                    if k[0] in ("TEXT", "MTEXT", "ATTRIB"):
                        texts[k].append(s)
                    if k not in seen:
                        seen.add(k); cnt[k] += 1
            need = a.threshold * n
            shared = [k for k, c in cnt.items() if c >= need]
            d = ezdxf.new("R2010"); m2 = d.modelspace(); ox = oy = 0.0; blk = d.blocks.new("TITLE_FIELDS"); fields = []; inserts = []; attrib_fields = []; attrib_fixed = []
            for k in shared:
                kind = k[0]
                if kind == "ATTRIB":
                    vals = Counter(texts[k])
                    rec = {"tag": k[2], "examples": [v for v, _ in vals.most_common(3)]}
                    (attrib_fields if len(vals) > 1 and vals.most_common(1)[0][1] < need else attrib_fixed).append(rec)
                elif kind in ("TEXT", "MTEXT"):
                    vals = Counter(texts[k])
                    if len(vals) > 1 and vals.most_common(1)[0][1] < need:   # same place, changing value: a field
                        tag = f"FIELD_{len(fields) + 1}"
                        blk.add_attdef(tag, (k[2], k[3]), dxfattribs={"height": k[4], "layer": k[1]})
                        fields.append({"tag": tag, "x": k[2], "y": k[3], "height": k[4], "examples": [v for v, _ in vals.most_common(3)]})
                    else:
                        m2.add_text(vals.most_common(1)[0][0], height=k[4], dxfattribs={"layer": k[1]}).set_placement((k[2], k[3]))
                elif kind == "LINE":
                    m2.add_line(k[2][0], k[2][1], dxfattribs={"layer": k[1]})
                elif kind == "POLY":
                    m2.add_lwpolyline(list(k[2]), close=k[3], dxfattribs={"layer": k[1]})
                elif kind == "ARC":
                    m2.add_arc((k[2], k[3]), k[4], k[5], k[6], dxfattribs={"layer": k[1]})
                elif kind == "CIRCLE":
                    m2.add_circle((k[2], k[3]), k[4], dxfattribs={"layer": k[1]})
                elif kind == "INSERT":
                    inserts.append(k)
            copied, not_copied = [], []
            if inserts:   # copy each shared block's definition from a member drawing, then place it
                try:
                    srcdoc = ezdxf.readfile(members[0]["file"])
                except Exception:
                    srcdoc = None
                imp = Importer(srcdoc, d) if srcdoc is not None else None
                for k in inserts:
                    name = k[2]
                    try:
                        if imp is None or name not in srcdoc.blocks:
                            raise KeyError(name)
                        if name not in copied:
                            imp.import_block(name)
                            copied.append(name)
                        m2.add_blockref(name, (k[3], k[4]), dxfattribs={"xscale": k[5], "yscale": k[6], "rotation": k[7], "layer": k[1]})
                    except Exception:
                        if name not in not_copied:
                            not_copied.append(name)
                if imp is not None:
                    try:
                        imp.finalize()
                    except Exception:
                        pass
            image_paths = []                     # linked (external) images such as a logo: the file is NOT copied; its path is listed so it can be kept with the template
            try:
                _d0 = ezdxf.readfile(members[0]["file"])
                for _im in _d0.modelspace().query("IMAGE"):
                    _def = _im.image_def
                    image_paths.append(getattr(_def.dxf, "filename", "") if _def is not None else "")
            except Exception:
                pass
            n_images = len(image_paths)
            if fields:
                m2.add_blockref("TITLE_FIELDS", (0, 0))
            draft = out / "drafts" / f"{cid}.dxf"
            d.saveas(draft)
            row.update(draft=str(draft), fields=fields, shared_entities=len(shared), blocks_copied=copied, blocks_not_copied=not_copied, attrib_fields=attrib_fields, attrib_fixed=attrib_fixed,
                       linked_images=n_images, linked_image_files=image_paths)
            if a.register and row["sheet"].startswith("FRAME"):
                print(f"  {cid}: scaled frame ({row['sheet']}); not auto-registered. Add by hand with --sheet once the real sheet size is known.")
            elif a.register:
                if not (a.rev_owner and a.projection):
                    sys.exit("--register needs --rev-owner and --projection")
                import subprocess
                subprocess.run([sys.executable, str(Path(__file__).with_name("template_register.py")), "--root", a.register, "add", str(draft), "--client", client,
                                "--name", f"mined {cid}", "--projection", a.projection, "--rev-owner", a.rev_owner, "--sheet", row["sheet"],
                                "--source", f"mined from {n} drawings"] + (["--end-client", end_client] if end_client else []), check=True)
        report.append(row)
    with open(out / "end-clients.csv", "w", newline="", encoding="utf-8") as fh:   # one row per drawing: for the register's end client / site field
        w = csv.writer(fh); w.writerow(["file", "client", "end_client", "found_by", "source_text"])
        for (client, _), members in sorted(clusters.items()):
            for m in members:
                w.writerow([m["file"], client, m["end_client"][0] or "", m["end_client"][1], m["end_client"][2]])
    json.dump({"drawings_read": len(files), "skipped": skipped, "clusters": report}, open(out / "clusters.json", "w", encoding="utf-8"), indent=1)
    print(f"{len(files)} DXF read, {sum(r['drawings'] for r in report)} clustered, {len(skipped)} skipped, {len(report)} cluster(s)")
    for r in report:
        print(f"  {r['cluster']:<34} {r['drawings']:>4} drawings  end client {r['end_client'] or ('mixed ' + str(r['end_client_counts']) if r['end_client_counts'] else '-'):<24} fields {len(r['fields'])}+{len(r.get('attrib_fields', []))}  " + ("DRAFT written" if r["draft"] else f"under --min-count {a.min_count}, no draft"))
    for s, why in skipped[:10]:
        print(f"  skipped {s}: {why}")


if __name__ == "__main__":
    main()
