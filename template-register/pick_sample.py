#!/usr/bin/env python3
"""Pick a small, spread-out sample from the miner manifest for the FIRST run on QD, so the first DWG to DXF conversion is 100 files, not 2,000.

    python pick_sample.py manifest.csv --out sample.csv [--per-client 12] [--min-per-client 3] [--seed 1] [--clients AFJ ESS STH]

For each client with at least --min-per-client drawings it takes up to --per-client, spread across the years the client has work in (one
from each year in turn, so a border that changed over time shows up), preferring drawings whose name looks like a client drawing number
(D#####M) when the manifest has drawing_no. Deterministic for a given seed. Writes the same columns as the manifest, plus a note column.
Output holds client codes and paths: keep it on the NAS, not in git.
"""
import argparse
import csv
import random
import sys
from collections import defaultdict


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("manifest"); ap.add_argument("--out", default="sample.csv")
    ap.add_argument("--per-client", type=int, default=12); ap.add_argument("--min-per-client", type=int, default=3)
    ap.add_argument("--seed", type=int, default=1); ap.add_argument("--clients", nargs="*")
    a = ap.parse_args()
    rows = list(csv.DictReader(open(a.manifest, encoding="utf-8-sig")))
    by = defaultdict(list)
    for r in rows:
        if a.clients and r["client"] not in a.clients:
            continue
        by[r["client"]].append(r)
    rng = random.Random(a.seed)
    out, report = [], []
    for client in sorted(by):
        rs = by[client]
        if len(rs) < a.min_per_client:
            report.append((client, len(rs), 0, "too few")); continue
        years = defaultdict(list)
        for r in rs:
            years[r.get("year", "")].append(r)
        for y in years:
            years[y].sort(key=lambda r: (0 if r.get("drawing_no") else 1, r["path"]))   # numbered drawings first, then by path: stable
        picked = []
        order = sorted(years, reverse=True)
        i = 0
        while len(picked) < a.per_client and any(years[y] for y in order):
            y = order[i % len(order)]
            if years[y]:
                picked.append(years[y].pop(rng.randrange(len(years[y])) if len(years[y]) > 1 else 0))
            i += 1
        out += picked
        report.append((client, len(rs), len(picked), f"years {sorted({p.get('year', '') for p in picked})}"))
    cols = list(rows[0].keys()) if rows else []
    with open(a.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(out)
    print(f"{len(out)} drawings from {sum(1 for r in report if r[2])} client(s) -> {a.out}", file=sys.stderr)
    for c, n, k, note in report:
        print(f"  {c:<14} {n:>5} available, {k:>3} picked  {note}", file=sys.stderr)


if __name__ == "__main__":
    main()
