#!/usr/bin/env python
"""Aggregate mixed interference results into a combined summary + paired CI vs shared."""
import argparse
import csv
import math
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "results/v2/mixed_interference"
OUT = ROOT / "results/reruns/mixed_analysis"


def read_csv(p):
    with open(p, newline="") as f:
        return list(csv.DictReader(f))


def write_csv(p, rows):
    if not rows:
        return
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(p, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def t_ci(vals, conf=0.95):
    n = len(vals)
    if n < 2:
        return statistics.mean(vals) if n else float("nan"), None
    from scipy import stats
    m = statistics.mean(vals)
    h = stats.t.ppf((1 + conf) / 2, n - 1) * statistics.stdev(vals) / math.sqrt(n)
    return m, h


def main():
    global BASE, OUT
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", type=Path, default=BASE)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    BASE, OUT = args.base.resolve(), args.out.resolve()
    if any(OUT.is_relative_to(ROOT / "results" / v) for v in ("v1", "v2")):
        parser.error("Choose an output outside archived results")
    OUT.mkdir(parents=True, exist_ok=True)
    policies = {}
    for d in sorted(BASE.iterdir()):
        if not d.is_dir() or not (d / "per_seed.csv").is_file():
            continue
        name = d.name
        cap = int(name[3:]) if name.startswith("cap") and name[3:].isdigit() else None
        policies[name] = {"cap": cap, "rows": read_csv(d / "per_seed.csv")}

    combined = []
    for name, info in policies.items():
        fracs = [float(r["bg_slowdown_frac"]) for r in info["rows"] if r["bg_slowdown_frac"]]
        m, h = t_ci(fracs)
        combined.append({"policy": name, "cap": info["cap"], "n_seeds": len(fracs),
                         "bg_slowdown_frac_mean": m, "ci_half": h,
                         "ci_low": m - h, "ci_high": m + h})
    write_csv(OUT / "combined_summary.csv", combined)

    shared = {int(r["seed"]): float(r["bg_slowdown_frac"]) for r in policies["shared"]["rows"]}
    paired = []
    for name, info in policies.items():
        if name == "shared":
            continue
        diffs = [100 * (float(r["bg_slowdown_frac"]) - shared[int(r["seed"])])
                 for r in info["rows"]
                 if r["bg_slowdown_frac"] and int(r["seed"]) in shared]
        if len(diffs) >= 2:
            m, h = t_ci(diffs)
            paired.append({"policy": name, "cap": info["cap"], "ref": "shared",
                           "n_seeds": len(diffs), "diff_pp_mean": m, "ci_half": h,
                           "ci_low": m - h, "ci_high": m + h})
    write_csv(OUT / "paired_vs_shared.csv", paired)
    print("mixed analysis ->", OUT)


if __name__ == "__main__":
    main()
