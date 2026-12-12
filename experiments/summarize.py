#!/usr/bin/env python3
"""Summarize a stress-test CSV: per step, median/max coretemp_pkg and MHz.

Usage: python3 summarize.py stress-test-YYYYMMDD-HHMMSS.csv

Uses the last 20 s of each step (near steady state). The median ignores
single-sample turbo spikes.
"""
import csv
import statistics
import sys
from collections import OrderedDict


def main(path: str) -> int:
    rows = OrderedDict()
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            rows.setdefault(r["step"], []).append(r)
    if not rows:
        print("Empty CSV (no step ran).")
        return 1

    print("\n| Step (CPU,GPU) | Samples | pkg median (last 20 s) | pkg max | MHz median | Result |")
    print("|---|---|---|---|---|---|")
    for step, rs in rows.items():
        aborted = any(r["note"] == "ABORTED" for r in rs)
        data = [r for r in rs if r["note"] != "ABORTED"] or rs
        tmax = max(int(r["t"]) for r in data)
        tail = [r for r in data if int(r["t"]) > tmax - 20] or data
        med = statistics.median(int(r["pkg"]) for r in tail)
        peak = max(int(r["pkg"]) for r in data)
        mhz = [int(r["mhz"]) for r in tail if int(r["mhz"]) > 0]
        mhz_med = f"{statistics.median(mhz):.0f}" if mhz else "n/a"
        label = "automatic" if step == "0-0" else step.replace("-", ",")
        print(f"| {label} | {len(data)} | {med:.0f} C | {peak} C | {mhz_med} | "
              f"{'ABORTED' if aborted else 'ok'} |")
    print("\nReading: lower pkg with higher MHz = better cooling. MHz dropping at high pkg = throttling.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        raise SystemExit(2)
    raise SystemExit(main(sys.argv[1]))
