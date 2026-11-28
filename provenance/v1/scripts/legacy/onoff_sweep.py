"""Replay paired geometric ON/OFF traces using the validated baseline router settings."""
import argparse
import csv
import gzip
import json
import math
import os
from pathlib import Path
import random
import shutil
import statistics

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.stats import t
import cli_core as core


def table(path, rows):
    temp = path.with_suffix(".tmp")
    with temp.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(dict.fromkeys(key for row in rows for key in row)))
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(path)


def generate(path, seed, mean_on, duty, load, warmup, measure):
    nodes, size = 16, 12
    on_probability = load / (size * duty)
    leave_on = 1 / mean_on
    leave_off = duty / ((1 - duty) * mean_on)
    states = random.Random(f"states:{seed}")
    arrivals = random.Random(f"arrivals:{seed}")
    destinations = random.Random(f"destinations:{seed}")
    active = [states.random() < duty for _ in range(nodes)]
    on_cycles = count = measured = 0
    with path.with_suffix(".tmp").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["trace_id", "source", "destination", "generation_cycle", "packet_flits"])
        for cycle in range(warmup + measure):
            for source, on in enumerate(active):
                if on and cycle >= warmup:
                    on_cycles += 1
                if on and arrivals.random() < on_probability:
                    destination = destinations.randrange(nodes - 1)
                    writer.writerow([count, source, destination + (destination >= source), cycle, size])
                    count += 1
                    measured += int(cycle >= warmup)
                if states.random() < (leave_on if on else leave_off):
                    active[source] = not on
    path.with_suffix(".tmp").replace(path)
    return {"trace_sha256": core.sha(path), "realized_duty": on_cycles / (nodes * measure),
            "realized_load": measured * size / (nodes * measure), "trace_packets": count}


def compress(path):
    temp = path.with_suffix(".gz.tmp")
    with path.open("rb") as src, gzip.open(temp, "wb", compresslevel=1) as dst:
        shutil.copyfileobj(src, dst)
    temp.replace(str(path) + ".gz")
    path.unlink()


def summarize(folder, rows, names):
    groups = sorted({(r["policy"], r["mean_on"]) for r in rows})
    summary = []
    for policy, mean_on in groups:
        selected = [r for r in rows if (r["policy"], r["mean_on"]) == (policy, mean_on)]
        for metric in names:
            values = [r[metric] for r in selected]
            avg = statistics.mean(values)
            n = len(values)
            half = t.ppf(.975, n - 1) * statistics.stdev(values) / math.sqrt(n) if n > 1 else None
            summary.append(dict(policy=policy, mean_on=mean_on, metric=metric, seeds=n, mean=avg,
                                ci95_low=avg-half if half is not None else "", ci95_high=avg+half if half is not None else ""))
    table(folder / "summary_ci.csv", summary)
    fig, axes = plt.subplots(2, 2, figsize=(10, 7), constrained_layout=True)
    for ax, (metric, label) in zip(axes.flat, names.items()):
        for policy in sorted({r["policy"] for r in rows}):
            points = [r for r in summary if r["policy"] == policy and r["metric"] == metric]
            ax.errorbar([r["mean_on"] for r in points], [r["mean"] for r in points],
                        yerr=[r["ci95_high"]-r["mean"] for r in points] if points[0]["seeds"] > 1 else None,
                        marker="o", capsize=3, label=policy)
        ax.set(xlabel="Mean ON duration (cycles)", ylabel=label, xticks=sorted({r["mean_on"] for r in rows}))
        ax.grid(alpha=.2)
        ax.legend()
    fig.suptitle(f"Uniform ON/OFF traffic, target load {rows[0]['target_load']:g}, duty {rows[0]['duty']:g}")
    for ext in ("png", "pdf"):
        fig.savefig(folder / f"onoff_comparison.{ext}", dpi=180)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--load", type=float, default=.60)
    parser.add_argument("--mean-on", nargs="+", type=int, default=[8, 32, 128])
    parser.add_argument("--duty", type=float, default=.5)
    parser.add_argument("--seeds", nargs="+", type=int, default=[1,2,3,4,5])
    parser.add_argument("--warmup", type=int, default=20000)
    parser.add_argument("--measure", type=int, default=200000)
    parser.add_argument("--segment", type=int, default=50000)
    parser.add_argument("--output", type=Path, required=True)
    a = parser.parse_args()
    if not (0 < a.duty < 1 and 0 < a.load <= min(1, 12*a.duty)) or any(
            n < 1 or n*(1-a.duty) < a.duty for n in a.mean_on):
        parser.error("invalid load, duty or geometric state durations")
    if a.warmup < 0 or min(a.measure,a.segment)<=0 or any(v%1000 for v in (a.warmup,a.measure,a.segment)) or a.measure%a.segment:
        parser.error("use 1000-cycle-aligned windows; segment must divide measure")
    if len(set(a.seeds)) != len(a.seeds) or len(set(a.mean_on)) != len(a.mean_on):
        parser.error("duplicate seeds or durations")
    folder = a.output.resolve()
    folder.mkdir(parents=True, exist_ok=True)
    plans = dict(fixed=core.root/"baseline_fixed/formal_high_load/plan.json",
                 shared=core.root/"baseline_shared/bernoulli_uniform_curve/plan.json")
    settings = {key: json.loads(path.read_text()) for key,path in plans.items()}
    cfg = core.smoke/"smoke.cfg"
    for plan in settings.values():
        if plan["binary_sha256"] != core.sha(core.exe) or plan["config_sha256"] != core.sha(cfg):
            parser.error("baseline and current simulator or base config differ")
    spec = dict(vars(a),output=str(folder),plans={k:core.sha(v) for k,v in plans.items()},
                generator=core.sha(Path(__file__)),analysis=core.sha(Path(core.__file__)))
    manifest = folder/"experiment.json"
    if manifest.exists() and json.loads(manifest.read_text()) != spec:
        parser.error("output directory already contains a different experiment")
    manifest.write_text(json.dumps(spec,indent=2))
    results, segments = [], []
    for length in a.mean_on:
        for seed in a.seeds:
            case = folder/f"on_{length}"/f"seed_{seed}"
            case.mkdir(parents=True,exist_ok=True)
            trace = case/"traffic.csv"
            meta = generate(trace, seed, length, a.duty, a.load, a.warmup, a.measure)
            (case/"traffic.json").write_text(json.dumps(meta, indent=2))
            for policy,plan in settings.items():
                d = case/policy
                done = d/"complete.json"
                if not done.exists():
                    if d.exists():
                        d.rename(case/f"{policy}_interrupted_{os.stat(d).st_mtime_ns}")
                    print(f"Running ON={length}, seed={seed}, {policy}", flush=True)
                    core.run(d, trace, seed, core.exe, cfg, dict(plan["overrides"],injection_rate=a.load), 2000000)
                    core.summarize(d,trace,a.warmup,a.warmup+a.measure,16,12,4,32,8 if policy=="fixed" else 32,a.segment)
                    for path in d.glob("*.csv"):
                        compress(path)
                    done.write_text(json.dumps(meta))
                if json.loads((d/"run_manifest.json").read_text())["trace_sha256"] != meta["trace_sha256"]:
                    raise ValueError(f"Trace mismatch at {d}")
                windows = json.loads((d/"window_results.json").read_text())
                info = dict(policy=policy, mean_on=length, seed=seed, target_load=a.load,duty=a.duty,**meta)
                parts = windows[1:]
                persistent = len(parts)>=2 and all(w["unfinished_end"]>w["unfinished_start"] for w in parts)
                results.append(dict(**windows[0], **info, backlog_grows_every_segment=persistent))
                segments.extend(dict(**w,**info) for w in parts)
                table(folder/"per_seed.csv",results)
                table(folder/"subwindows.csv",segments)
            compress(trace)
    summarize(folder,results,dict(packet_latency_mean="Mean latency (cycles)",packet_latency_p99="Packet P99 (cycles)",
                                  source_wait_mean="Mean source waiting (cycles)",received_flits_per_node_cycle="Delivered flits/node/cycle"))
    print("COMPLETE:",folder)


if __name__ == "__main__":
    main()
