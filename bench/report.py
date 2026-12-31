#!/usr/bin/env python3
"""Turn a bench/run.sh log into the README table (stdout) and the chart.

usage: report.py RAW.log CHART.svg
"""
import re
import statistics
import sys

raw, chart = sys.argv[1:3]
runs = {}
loads, sync = [], []
for line in open(raw):
    if m := re.match(r"(board-core|msgboard) writers=(\d+) .*errors=(\d+) .*posts_per_s=(\d+)", line):
        runs.setdefault((m[1], int(m[2])), []).append(int(m[4]))
        runs.setdefault((m[1], "errors"), []).append(int(m[3]))
    elif m := re.match(r"(board-core|msgboard) read .*err=(\d+) .*avg_us=(\d+) max_us=(\d+)", line):
        runs.setdefault((m[1], "avg"), []).append(int(m[3]))
        runs.setdefault((m[1], "max"), []).append(int(m[4]))
        runs.setdefault((m[1], "errors"), []).append(int(m[2]))
    elif m := re.match(r"(board-core|msgboard) db_base.*bytes_per_message=([\d.]+)", line):
        runs.setdefault((m[1], "bytes"), []).append(float(m[2]))
    elif m := re.match(r"repeat=.* load=([\d.]+)", line):
        loads.append(float(m[1]))
    elif m := re.search(r"copied, ([\d.]+) s", line):
        sync.append(float(m[1]) * 1000 / 200)  # 200 writes of 4 KiB

SIDES = ("board-core", "msgboard")
WRITERS = sorted(k[1] for k in runs if k[0] == "msgboard" and isinstance(k[1], int))
REPEATS = len(loads)


def cell(side, key):
    v = runs[side, key]
    return f"{statistics.median(v):,} ({min(v):,}-{max(v):,})"


rows = [(f"Post throughput, {w} writer{'s' if w > 1 else ''}", w, " posts/s") for w in WRITERS]
rows += [("Read latency, avg", "avg", " µs"), ("Read latency, max", "max", " µs"),
         ("Database bytes per message", "bytes", " B")]
print("| Metric | blood-board | msgboard @ 5180cfe |\n|---|---|---|")
for name, key, unit in rows:
    print(f"| {name} | " + " | ".join(cell(s, key) + unit for s in SIDES) + " |")
print("| Errors in all runs | " + " | ".join(str(sum(runs[s, "errors"])) for s in SIDES) + " |")
host = f"load {min(loads):.0f}-{max(loads):.0f}, {min(sync):.0f}-{max(sync):.0f} ms per 4 KiB synced write"
print(f"\n{REPEATS} repeats; at repeat starts: {host}", file=sys.stderr)

INK, DIM, RULE, BASE, TOP = "#17202a", "#5b6b7b", "#dbe2ea", 330, 200
COLOUR = {"board-core": "#a61b29", "msgboard": "#3d7ea6"}
NAME = {"board-core": "blood-board", "msgboard": "msgboard"}
peak = max(max(runs[s, w]) for s in SIDES for w in WRITERS)
out = []


def text(x, y, s, size=13, fill=DIM, extra=""):
    out.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" {extra}>{s}</text>')


text(40, 42, "Posts per second, HTTP, every post synced to disk", 22, INK, 'font-weight="700"')
text(40, 66, f"2,000 posts of 256 bytes per bar, {REPEATS} alternating repeats. Bar: median. Line: lowest to highest.")
for i, w in enumerate(WRITERS):
    mid = 190 + i * 290
    for side, x in zip(SIDES, (mid - 74, mid + 6)):
        v = runs[side, w]
        med = statistics.median(v)
        y, lo, hi = (BASE - TOP * n / peak for n in (med, min(v), max(v)))
        out.append(f'<rect x="{x}" y="{y:.1f}" width="68" height="{BASE - y:.1f}" rx="3" fill="{COLOUR[side]}"/>')
        out.append(f'<line x1="{x + 58}" y1="{lo:.1f}" x2="{x + 58}" y2="{hi:.1f}" stroke="{INK}" stroke-width="1.5"/>')
        text(x + 28, f"{y - 7:.1f}", med, 14, INK, 'text-anchor="middle" font-weight="600"')
    text(mid, BASE + 24, f"{w} writer{'s' if w > 1 else ''}", 14, INK, 'text-anchor="middle"')
out.append(f'<line x1="40" y1="{BASE}" x2="920" y2="{BASE}" stroke="{RULE}"/>')
for side, x in zip(SIDES, (40, 160)):
    out.append(f'<rect x="{x}" y="382" width="14" height="14" rx="3" fill="{COLOUR[side]}"/>')
    text(x + 20, 394, NAME[side], 13, INK)
text(40, 424, f"AMD Ryzen 5 3600, shared and busy: {host}.")
with open(chart, "w") as f:
    f.write('<svg xmlns="http://www.w3.org/2000/svg" width="960" height="444" viewBox="0 0 960 444" '
            'font-family="system-ui,Segoe UI,sans-serif">\n<rect width="960" height="444" fill="#f6f7f9"/>\n'
            + "\n".join(out) + "\n</svg>\n")
