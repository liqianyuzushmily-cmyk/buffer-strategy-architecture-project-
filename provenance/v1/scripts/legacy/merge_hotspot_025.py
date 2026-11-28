"""Merge the two five-seed hotspot sweeps at load 0.25."""
import argparse
import csv
from itertools import product
from pathlib import Path

from hotspot_onoff import report
from onoff_sweep import table

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("root", type=Path, help="bursty_hotspot directory")
parser.add_argument("--output", type=Path)
args = parser.parse_args()
seeds = range(1, 6)
lengths = [8, 32, 128]
inputs = [args.root / "load_025_on8_32/reports/on_8-32_seeds_1-2-3-4-5",
          args.root / "load_025/reports/on_128_seeds_1-2-3-4-5"]
out = args.output or args.root / "load_025/reports/on_8-32-128_seeds_1-2-3-4-5"


def load_rows(name):
    rows = []
    for folder in inputs:
        with (folder / name).open() as stream:
            for row in csv.DictReader(stream):
                row["mean_on"] = int(row["mean_on"])
                row["seed"] = int(row["seed"])
                rows.append(row)
    return rows


def key(row):
    return row["mean_on"], row["seed"], row["pattern"], row["policy"]


rows = load_rows("per_seed.csv")
windows = load_rows("subwindows.csv")
expected = set(product(lengths, seeds, ("uniform", "hotspot"), ("fixed", "shared")))
if len(rows) != len(expected) or {key(r) for r in rows} != expected:
    raise ValueError("Per-seed records missing or duplicated")
times = range(20000, 220000, 50000)
if (len(windows) != len(expected)*len(times) or
    {(key(r),int(r["generation_start"]),int(r["generation_end"])) for r in windows}
        != {(k, t, t+50000) for k in expected for t in times}):
    raise ValueError("Measurement subwindows missing or duplicated")
out.mkdir(parents=True, exist_ok=True)
report(out, rows, lengths, 5, .20, {"load":.25, "duty":.5})
table(out / "subwindows.csv", windows)
print("Saved:", out / "hotspot_comparison.pdf")
