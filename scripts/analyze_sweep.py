#!/usr/bin/env python
"""Aggregate per-policy sweep results into cap-curve comparisons with paired CI.

Usage:
    python analyze_sweep.py --base <results_dir> --out <output_dir>

Scans every subdirectory of `base` that contains plan.json + per_seed.csv and
summary_ci.csv (i.e. completed baseline_cli runs) and writes:

  combined_summary.csv  one row per (policy, cap, traffic, ton, load, metric)
                        with the seed-level mean and 95% t-CI
  paired_vs_fixed.csv   per-seed paired difference (policy - fixed) and CI
  paired_vs_shared.csv  per-seed paired difference (policy - shared) and CI

The cap for a capped policy is read from plan.json overrides.max_held_slots;
fixed and shared carry cap=None (their effective caps are 8 and 32). Paired
comparisons are valid because every policy replays the identical trace for the
same (traffic, ton, load, seed); the generator is deterministic per seed and
independent of buffer policy.
"""
import argparse
import csv
import json
import math
import statistics
from pathlib import Path

METRICS = [
    "packet_latency_mean", "packet_latency_p95", "packet_latency_p99",
    "source_wait_mean", "network_latency_mean",
    "offered_flits_per_node_cycle", "injected_flits_per_node_cycle",
    "received_flits_per_node_cycle", "mean_port_occupancy",
]


def read_csv(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def t_ci(vals, conf=0.95):
    n = len(vals)
    if n < 2:
        return statistics.mean(vals) if n else float("nan"), None
    from scipy import stats
    mean = statistics.mean(vals)
    half = stats.t.ppf((1 + conf) / 2, n - 1) * statistics.stdev(vals) / math.sqrt(n)
    return mean, half


def write_csv(path, rows):
    if not rows:
        Path(path).write_text("")
        return
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)

    dirs = [d for d in sorted(a.base.iterdir()) if d.is_dir()
            and (d / "plan.json").is_file()
            and (d / "per_seed.csv").is_file()
            and (d / "summary_ci.csv").is_file()]

    combined = []
    # key -> {seed: {metric: value}}  (policy, cap, traffic, ton, load)
    per_seed = {}
    for d in dirs:
        plan = json.loads((d / "plan.json").read_text())
        policy = plan["policy"]
        traffic = plan.get("traffic", "bernoulli")
        ton = plan.get("ton")
        cap = plan["overrides"].get("max_held_slots") if policy == "capped" else None
        for r in read_csv(d / "summary_ci.csv"):
            combined.append({
                "policy": policy, "cap": cap, "traffic": traffic, "ton": ton,
                "load": r["target_load"], "metric": r["metric"],
                "mean": r["mean"], "ci_low": r["ci_low"], "ci_high": r["ci_high"],
                "n_seeds": r["n_seeds"],
            })
        for r in read_csv(d / "per_seed.csv"):
            key = (policy, cap, traffic, ton, float(r["target_load"]))
            per_seed.setdefault(key, {})[int(r["seed"])] = r

    write_csv(a.out / "combined_summary.csv", combined)

    # Paired comparisons against fixed and shared.
    for ref_policy, out_name in (("fixed", "paired_vs_fixed.csv"),
                                 ("shared", "paired_vs_shared.csv")):
        paired = []
        for (policy, cap, traffic, ton, load), seeds in per_seed.items():
            if policy == ref_policy:
                continue
            ref_key = (ref_policy, None, traffic, ton, load)
            if ref_key not in per_seed:
                continue
            ref_seeds = per_seed[ref_key]
            for metric in METRICS:
                diffs = []
                for seed, row in seeds.items():
                    if seed in ref_seeds:
                        try:
                            diffs.append(float(row[metric]) - float(ref_seeds[seed][metric]))
                        except (KeyError, ValueError):
                            pass
                if len(diffs) < 2:
                    continue
                mean, half = t_ci(diffs)
                paired.append({
                    "policy": policy, "cap": cap, "ref": ref_policy,
                    "traffic": traffic, "ton": ton, "load": load, "metric": metric,
                    "n_seeds": len(diffs), "diff_mean": mean,
                    "ci_half": half, "ci_low": mean - half, "ci_high": mean + half,
                })
        write_csv(a.out / out_name, paired)

    # Steady-state / stability flags per run (from baseline_cli stability_checks.csv).
    stability = []
    for d in dirs:
        sc = d / "stability_checks.csv"
        if not sc.is_file():
            continue
        plan = json.loads((d / "plan.json").read_text())
        policy = plan["policy"]
        cap = plan["overrides"].get("max_held_slots") if policy == "capped" else None
        for r in read_csv(sc):
            stability.append({
                "policy": policy, "cap": cap,
                "traffic": plan.get("traffic", "bernoulli"), "ton": plan.get("ton"),
                "load": r["target_load"], "seed": r["seed"],
                "review_flags": r["review_flags"],
            })
    write_csv(a.out / "stability_summary.csv", stability)

    print(f"analyzed {len(dirs)} policy dirs -> {a.out}")


if __name__ == "__main__":
    main()
