#!/usr/bin/env python
"""Mixed workload interference experiment: background-alone vs mixed.

For each seed and buffer policy this:
  - generates a background-alone trace (background sources only) and a mixed
    trace (background Bernoulli + ON/OFF hotspot sources);
  - replays both through the same BookSim binary;
  - reports per-group mean latency in the measurement cohort and the background
    slowdown (mixed background mean / alone background mean).

All outputs stay under --output. Paired across seeds: the alone trace is derived
by filtering hotspot-source events out of the mixed trace, so the background
event sequence is byte-identical between alone and mixed (the hotspot sources
are simply silenced, not re-generated).
"""
import argparse
import csv
import json
import math
import statistics
from pathlib import Path

import cli_core as core
import traffic_gen as tg

NODES = 16
PACKET_SIZE = 12


def read_csv(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def filter_trace(src, dst, keep_sources):
    """Write `dst` with only rows whose source is in keep_sources (header kept)."""
    with open(src, newline="") as fin, open(dst, "w", newline="") as fout:
        r = csv.reader(fin)
        w = csv.writer(fout)
        header = next(r)
        w.writerow(header)
        sidx = header.index("source")
        for row in r:
            if int(row[sidx]) in keep_sources:
                w.writerow(row)


def policy_overrides(policy, cap):
    vc_buf = 8 if policy == "fixed" else 32
    bp = {"fixed": "private", "shared": "shared", "capped": "limited"}[policy]
    return {
        "topology": "mesh", "k": 4, "n": 2, "router": "iq",
        "routing_function": "dim_order", "num_vcs": 4, "buf_size": 32,
        "vc_buf_size": vc_buf, "buffer_policy": bp, "private_buf_size": 0,
        "max_held_slots": cap if cap else 32, "packet_size": PACKET_SIZE,
        "classes": 1, "subnets": 1, "sim_count": 1, "sim_type": "latency",
        "include_queuing": 1, "use_read_write": 0, "measure_stats": 1,
        "traffic": "uniform", "injection_process": "bernoulli",
        "injection_rate_uses_flits": 1, "speculative": 0,
        "hold_switch_for_packet": 0, "sw_alloc_delay": 1, "input_speedup": 1,
        "output_speedup": 1, "internal_speedup": "1.0",
        "output_buffer_size": -1, "noq": 0,
    }


def write_csv(path, rows):
    if not rows:
        return
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def main():
    p = argparse.ArgumentParser(description="Mixed interference experiment.")
    p.add_argument("--policy", choices=["fixed", "shared", "capped"], default="fixed")
    p.add_argument("--cap", type=int, help="Per-VC cap for capped policy")
    p.add_argument("--seeds", nargs="+", type=int, default=[1, 2, 3, 4, 5])
    p.add_argument("--ton", type=int, default=128)
    p.add_argument("--duty", type=float, default=0.5)
    p.add_argument("--hotspot-sources", nargs="+", type=int, default=[0, 3, 12, 15])
    p.add_argument("--hotspot-dest", type=int, default=5)
    p.add_argument("--hot-rate", type=float, default=0.15)
    p.add_argument("--bg-rate", type=float, default=0.20)
    p.add_argument("--warmup", type=int, default=20000)
    p.add_argument("--measure", type=int, default=200000)
    p.add_argument("--cycle-limit", type=int, default=2000000)
    p.add_argument("--simulator", type=Path, default=core.exe)
    p.add_argument("--config", type=Path, default=core.smoke / "smoke.cfg")
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()

    a.output = a.output.resolve()
    if any(a.output.is_relative_to(core.root / "results" / v) for v in ("v1","v2")):
        p.error("Historical results are read-only; choose results/reruns")
    if a.output.exists() and any(a.output.iterdir()):
        p.error("Output is not empty; choose a new directory")
    a.simulator = a.simulator.resolve()
    a.config = a.config.resolve()
    assert (a.policy == "capped" and a.cap) or (a.policy != "capped" and not a.cap), \
        "use --cap only with --policy capped"
    hs = set(a.hotspot_sources)
    bg_count = NODES - len(hs)
    eff_load = (bg_count * a.bg_rate + len(hs) * a.hot_rate) / NODES
    overrides = policy_overrides(a.policy, a.cap)
    overrides["injection_rate"] = repr(eff_load)

    a.output.mkdir(parents=True, exist_ok=True)
    (a.output / "design.json").write_text(json.dumps({
        "policy": a.policy, "cap": a.cap, "ton": a.ton, "duty": a.duty,
        "hotspot_sources": a.hotspot_sources, "hotspot_dest": a.hotspot_dest,
        "hot_rate": a.hot_rate, "bg_rate": a.bg_rate, "effective_load": eff_load,
        "warmup": a.warmup, "measure": a.measure,
    }, indent=2) + "\n")

    def group_latency(directory, lo, hi):
        packets = read_csv(directory / "packets.csv")
        bg, hot = [], []
        for r in packets:
            g = int(r["generation_cycle"])
            if not (lo <= g < hi):
                continue
            lat = int(r["packet_latency"])
            (hot if int(r["source"]) in hs else bg).append(lat)
        return (statistics.mean(bg) if bg else None,
                statistics.mean(hot) if hot else None)

    rows = []
    for seed in a.seeds:
        d = a.output / f"seed{seed}"
        d.mkdir(parents=True, exist_ok=True)
        alone_dir, mixed_dir = d / "alone", d / "mixed"
        alone_trace, mixed_trace = d / "alone_trace.csv", d / "mixed_trace.csv"
        tg.generate("mixed", mixed_trace, nodes=NODES, packet_size=PACKET_SIZE,
                    warmup=a.warmup, measure=a.measure, seed=seed, ton=a.ton,
                    hotspot_sources=a.hotspot_sources, hotspot_dest=a.hotspot_dest,
                    hot_rate=a.hot_rate, bg_rate=a.bg_rate, duty=a.duty)
        filter_trace(mixed_trace, alone_trace, set(range(NODES)) - hs)
        core.run(alone_dir, alone_trace, seed, a.simulator, a.config, overrides, a.cycle_limit)
        core.run(mixed_dir, mixed_trace, seed, a.simulator, a.config, overrides, a.cycle_limit)
        alone_bg, _ = group_latency(alone_dir, a.warmup, a.warmup + a.measure)
        mixed_bg, mixed_hot = group_latency(mixed_dir, a.warmup, a.warmup + a.measure)
        rows.append({
            "seed": seed, "policy": a.policy, "cap": a.cap,
            "alone_bg_mean": alone_bg, "mixed_bg_mean": mixed_bg,
            "mixed_hot_mean": mixed_hot,
            "bg_slowdown_frac": (mixed_bg / alone_bg - 1.0) if alone_bg else None,
        })
    write_csv(a.output / "per_seed.csv", rows)

    slow = [r["bg_slowdown_frac"] for r in rows if r["bg_slowdown_frac"] is not None]
    summary = {"policy": a.policy, "cap": a.cap, "n_seeds": len(slow),
               "bg_slowdown_frac_mean": statistics.mean(slow) if slow else None}
    if len(slow) > 1:
        from scipy import stats
        half = stats.t.ppf(0.975, len(slow) - 1) * statistics.stdev(slow) / math.sqrt(len(slow))
        summary["ci_half"] = half
        summary["ci_low"] = summary["bg_slowdown_frac_mean"] - half
        summary["ci_high"] = summary["bg_slowdown_frac_mean"] + half
    (a.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print("COMPLETE:", a.output, json.dumps(summary))


if __name__ == "__main__":
    main()
