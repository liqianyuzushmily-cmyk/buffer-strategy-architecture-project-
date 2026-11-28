"""Compare uniform ON/OFF with a specified fraction of all packets targeting one node."""
import argparse
import csv
import gzip
import hashlib
import json
import math
import random
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

import cli_core as core
from onoff_sweep import compress, plt, statistics, t, table


def read_json(path):
    return json.loads(path.read_text())


def rewrite_trace(original, target, node, fraction, seed, start, end):
    # Equal source rates; the hotspot's own packets must go to other nodes.
    probability = fraction * 16 / 15
    choose = random.Random(f"hotspot-choice:{seed}")
    replace = random.Random(f"hotspot-replacement:{seed}")
    count = hits = 0
    with gzip.open(original, "rt", newline="") as src, target.open("w", newline="") as dst:
        reader = csv.DictReader(src)
        writer = csv.DictWriter(dst, fieldnames=reader.fieldnames)
        writer.writeheader()
        for row in reader:
            source, destination = int(row["source"]), int(row["destination"])
            if source != node:
                if choose.random() < probability:
                    destination = node
                elif destination == node:
                    destination = replace.choice([i for i in range(16) if i not in (source, node)])
            assert source != destination
            row["destination"] = destination
            writer.writerow(row)
            if start <= int(row["generation_cycle"]) < end:
                count += 1
                hits += destination == node
    return hits / count


METRICS = {"packet_latency_mean": "Mean packet latency (cycles)", "packet_latency_p99": "P99 packet latency (cycles)",
           "source_wait_mean": "Mean source waiting (cycles)", "received_flits_per_node_cycle": "Delivered flits/node/cycle"}


def report(folder, rows, lengths, node, fraction, exp):
    table(folder / "per_seed.csv", rows)
    fig, axes = plt.subplots(2, 2, figsize=(11, 7), constrained_layout=True)
    summary = []
    for ax, (metric, label) in zip(axes.flat, METRICS.items()):
        for pattern, style in (("uniform", "--"), ("hotspot", "-")):
            for policy, color in (("fixed", "tab:blue"), ("shared", "tab:orange")):
                means, errors = [], []
                for length in lengths:
                    values = [float(row[metric]) for row in rows if (row["pattern"], row["policy"], row["mean_on"]) == (pattern, policy, length)]
                    mean = statistics.mean(values)
                    n = len(values)
                    half = t.ppf(.975,n-1)*statistics.stdev(values)/math.sqrt(n) if n>1 else None
                    means.append(mean)
                    errors.append(half)
                    summary.append(dict(metric=metric, pattern=pattern,policy=policy,mean_on=length,seeds=n,mean=mean,
                                        ci95_low=mean-half if half is not None else "",ci95_high=mean+half if half is not None else ""))
                ax.errorbar(lengths, means, yerr=errors if errors[0] is not None else None, label=f"{pattern}, {policy}",
                            color=color, linestyle=style, marker="o", capsize=3)
        ax.set(xlabel="Mean ON duration (cycles)", ylabel=label, xticks=lengths)
        ax.grid(alpha=.2)
    axes[0,0].legend(fontsize=8)
    fig.suptitle(f"Uniform and {fraction:.0%} hotspot (node {node}) | ON/OFF load {exp['load']:g}, duty {exp['duty']:g}")
    for ext in ["png","pdf"]:
        fig.savefig(folder / f"hotspot_comparison.{ext}", dpi=180)
    plt.close(fig)
    table(folder / "summary_ci.csv", summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--hotspot-node", type=int, default=5)
    parser.add_argument("--hotspot-fraction", type=float, default=.2)
    parser.add_argument("--mean-on", nargs="+", type=int, default=[8,32,128])
    parser.add_argument("--seeds", nargs="+", type=int, default=[1,2,3,4,5])
    a = parser.parse_args()
    src, out = a.input.resolve(), a.output.resolve()
    exp = read_json(src / "experiment.json")
    if not 0 <= a.hotspot_node < 16 or not 0 < a.hotspot_fraction <= 15/16:
        parser.error("invalid hotspot node or fraction")
    lengths, seeds = sorted(set(a.mean_on)), sorted(set(a.seeds))
    if not set(lengths)<=set(exp["mean_on"]) or not set(seeds)<=set(exp["seeds"]):
        parser.error("selected durations or seeds missing from uniform experiment")
    plans = {"fixed":core.root/"baseline_fixed/formal_high_load/plan.json","shared":core.root/"baseline_shared/bernoulli_uniform_curve/plan.json"}
    cfg = core.smoke/"smoke.cfg"
    for policy, p in plans.items():
        plan = read_json(p)
        if (core.sha(p),core.sha(cfg),core.sha(core.exe),core.sha(Path(core.__file__))) != (exp["plans"][policy],plan["config_sha256"],plan["binary_sha256"],exp["analysis"]):
            raise ValueError("baseline configuration or analysis changed")
    spec = dict(source=str(src), reference=core.sha(src/"experiment.json"), node=a.hotspot_node, fraction=a.hotspot_fraction,
                script=core.sha(Path(__file__)))
    out.mkdir(parents=True, exist_ok=True)
    manifest = out/"experiment.json"
    if manifest.exists() and read_json(manifest)!=spec:
        parser.error("output already belongs to a different experiment")
    manifest.write_text(json.dumps(spec,indent=2))
    start = exp["warmup"]
    end = start+exp["measure"]
    rows, segments = [], []
    for length in lengths:
        for seed in seeds:
            case = Path(f"on_{length}")/f"seed_{seed}"
            ref = src/case
            with gzip.open(ref/"traffic.csv.gz","rb") as f:
                original_sha = hashlib.sha256(f.read()).hexdigest()
            if original_sha != read_json(ref/"traffic.json")["trace_sha256"]:
                raise ValueError(f"reference trace changed: {ref}")
            with TemporaryDirectory(dir=out) as work:
                trace = Path(work)/"traffic.csv"
                share = rewrite_trace(ref/"traffic.csv.gz",trace,a.hotspot_node,a.hotspot_fraction,seed,start,end)
                digest = core.sha(trace)
                dest = out/case
                dest.mkdir(parents=True,exist_ok=True)
                for policy,p in plans.items():
                    if read_json(ref/policy/"run_manifest.json")["trace_sha256"] != original_sha:
                        raise ValueError("reference run used different traffic")
                    folder = dest/policy
                    if not folder.exists():
                        stage = Path(work)/policy
                        print(f"Run hotspot ON={length} seed={seed} {policy}",flush=True)
                        core.run(stage,trace,seed,core.exe,cfg,dict(read_json(p)["overrides"],injection_rate=exp["load"]),2000000)
                        core.summarize(stage,trace,start,end,16,12,4,32,8 if policy=="fixed" else 32,exp["segment"])
                        for path in stage.glob("*.csv"):
                            compress(path)
                        stage.rename(folder)
                    if read_json(folder/"run_manifest.json")["trace_sha256"] != digest:
                        raise ValueError("hotspot trace mismatch")
                    for pattern, run in (("hotspot",folder),("uniform",ref/policy)):
                        full,*parts = read_json(run/"window_results.json")
                        info = dict(pattern=pattern,policy=policy,mean_on=length,seed=seed,
                                    trace_sha256=digest if pattern=="hotspot" else original_sha)
                        rows.append(dict(full,**info,measured_hotspot_fraction=share if pattern=="hotspot" else "",
                                         backlog_grows_every_segment=all(w["unfinished_end"]>w["unfinished_start"] for w in parts)))
                        segments.extend(dict(w,**info) for w in parts)
                if not (dest/"traffic.csv.gz").exists():
                    compress(trace)
                    shutil.move(str(trace)+".gz",dest/"traffic.csv.gz")
                print(f"ON={length} seed={seed}: measured hotspot share {share:.2%}", flush=True)
    report_dir=out/"reports"/("on_"+"-".join(map(str,lengths))+"_seeds_"+"-".join(map(str,seeds)))
    report_dir.mkdir(parents=True,exist_ok=True)
    report(report_dir,rows,lengths,a.hotspot_node,a.hotspot_fraction,exp)
    table(report_dir/"subwindows.csv",segments)
    print("Report:",report_dir)


if __name__ == "__main__":
    main()
