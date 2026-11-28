#!/usr/bin/env python
"""Grouped tail latency (P95/P99) for mixed interference.

Computes per-seed grouped latency and, crucially, the per-seed tail slowdown
(mixed P99 / alone P99 - 1), then averages those per-seed slowdowns (matching
the mean-slowdown convention in mixed_cli.py). Also produces a paired tail
slowdown vs fixed with a 95% t-CI, and saves the per-seed values.
"""
import argparse
import csv
import math
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "results/v2/mixed_interference"
OUT = ROOT / "results/reruns/mixed_tail"
HS = {0, 3, 12, 15}
LO, HI = 20000, 220000


def read_csv(p):
    with open(p, newline="") as f:
        return list(csv.DictReader(f))


def pct(vals, p):
    if not vals:
        return None
    s = sorted(vals)
    return s[math.ceil(p / 100.0 * len(s)) - 1]


def t_ci(vals, conf=0.95):
    n = len(vals)
    if n < 2:
        return statistics.mean(vals) if n else float("nan"), None
    from scipy import stats
    m = statistics.mean(vals)
    h = stats.t.ppf((1 + conf) / 2, n - 1) * statistics.stdev(vals) / math.sqrt(n)
    return m, h


def write_csv(path, rows, keys):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def main():
    global BASE, OUT
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", type=Path, default=BASE, help="Run tree containing uncompressed packets.csv")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    BASE, OUT = args.base.resolve(), args.out.resolve()
    if any(OUT.is_relative_to(ROOT / "results" / v) for v in ("v1", "v2")):
        parser.error("Choose an output outside archived results")
    if not list(BASE.glob("*/seed*/alone/packets.csv")):
        parser.error("Raw packets.csv are absent; restore original v2 logs or rerun mixed experiments first")
    OUT.mkdir(parents=True, exist_ok=True)
    policies = [d.name for d in sorted(BASE.iterdir())
                if d.is_dir() and (d / "per_seed.csv").is_file()]
    per_policy = {}
    for policy in policies:
        seed_stats = []
        for seed in range(1, 6):
            sd = BASE / policy / f"seed{seed}"
            alone = read_csv(sd / "alone" / "packets.csv")
            mixed = read_csv(sd / "mixed" / "packets.csv")

            def lat(pkts, hot=None):
                out = []
                for r in pkts:
                    if not (LO <= int(r["generation_cycle"]) < HI):
                        continue
                    if hot is not None and (int(r["source"]) in HS) != hot:
                        continue
                    out.append(int(r["packet_latency"]))
                return out

            ab = lat(alone)
            mb = lat(mixed, hot=False)
            mh = lat(mixed, hot=True)
            seed_stats.append({
                "seed": seed,
                "alone_bg_p95": pct(ab, 95), "alone_bg_p99": pct(ab, 99),
                "mixed_bg_p95": pct(mb, 95), "mixed_bg_p99": pct(mb, 99),
                "mixed_hot_p95": pct(mh, 95), "mixed_hot_p99": pct(mh, 99),
                "p95_slowdown": pct(mb, 95) / pct(ab, 95) - 1,
                "p99_slowdown": pct(mb, 99) / pct(ab, 99) - 1,
            })
        per_policy[policy] = seed_stats

    # per-seed file
    per_seed_keys = ["policy"] + list(per_policy[policies[0]][0].keys())
    per_seed_rows = []
    for policy, ss in per_policy.items():
        for s in ss:
            r = {"policy": policy}
            r.update(s)
            per_seed_rows.append(r)
    write_csv(OUT / "grouped_tail_per_seed.csv", per_seed_rows, per_seed_keys)

    # aggregated (mean of per-seed slowdowns)
    agg_keys = ["policy", "alone_bg_p95", "alone_bg_p99", "mixed_bg_p95", "mixed_bg_p99",
                "mixed_hot_p95", "mixed_hot_p99",
                "p95_slowdown_mean", "p95_slowdown_ci_low", "p95_slowdown_ci_high",
                "p99_slowdown_mean", "p99_slowdown_ci_low", "p99_slowdown_ci_high"]
    agg_rows = []
    for policy, ss in per_policy.items():
        row = {"policy": policy}
        for k in ("alone_bg_p95", "alone_bg_p99", "mixed_bg_p95", "mixed_bg_p99",
                  "mixed_hot_p95", "mixed_hot_p99"):
            row[k] = statistics.mean(s[k] for s in ss)
        for k in ("p95_slowdown", "p99_slowdown"):
            m, h = t_ci([s[k] for s in ss])
            row[k + "_mean"] = m
            row[k + "_ci_low"] = m - h if h is not None else ""
            row[k + "_ci_high"] = m + h if h is not None else ""
        agg_rows.append(row)
    write_csv(OUT / "grouped_tail.csv", agg_rows, agg_keys)

    # paired vs fixed (per-seed difference + CI)
    fixed = per_policy["fixed"]
    paired_rows = []
    for policy, ss in per_policy.items():
        if policy == "fixed":
            continue
        for k, name in (("p95_slowdown", "p95"), ("p99_slowdown", "p99")):
            diffs = [s[k] - f[k] for s, f in zip(ss, fixed)]
            m, h = t_ci(diffs)
            paired_rows.append({"policy": policy, "metric": name, "n_seeds": len(diffs),
                                "diff_mean": m, "ci_low": m - h, "ci_high": m + h})
    write_csv(OUT / "paired_tail_vs_fixed.csv", paired_rows,
              ["policy", "metric", "n_seeds", "diff_mean", "ci_low", "ci_high"])
    print("grouped tail + paired CI ->", OUT)


if __name__ == "__main__":
    main()
