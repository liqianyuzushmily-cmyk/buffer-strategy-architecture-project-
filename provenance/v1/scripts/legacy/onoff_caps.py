"""Replay saved uniform ON/OFF traces with capped sharing; compare to the paired baselines."""
import argparse
import csv
import gzip
import json
from pathlib import Path
import shutil
import tempfile

import cli_core as core
from onoff_sweep import compress, summarize, table


def read_json(path):
    return json.loads(path.read_text())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--caps", nargs="+", type=int, choices=[8, 16, 24, 32], required=True)
    parser.add_argument("--mean-on", nargs="+", type=int, required=True)
    parser.add_argument("--seeds", nargs="+", type=int, required=True)
    args = parser.parse_args()
    source = args.input.resolve()
    out = args.output.resolve()
    experiment = read_json(source / "experiment.json")
    config = core.smoke / "smoke.cfg"
    with (source / "per_seed.csv").open() as f:
        reference = {(int(r["mean_on"]), int(r["seed"]), r["policy"]): r for r in csv.DictReader(f)}
    plans = {cap: read_json(core.root / f"baseline_capped/cap_{cap}/bernoulli_uniform_curve/plan.json")
             for cap in sorted(set(args.caps))}
    if core.sha(Path(core.__file__)) != experiment["analysis"]:
        parser.error("analysis code differs from reference")
    for cap, plan in plans.items():
        opts = plan["overrides"]
        if (opts["buffer_policy"], opts["max_held_slots"], opts["buf_size"]) != ("limited", cap, 32):
            parser.error(f"unexpected buffer settings for cap {cap}")
        if core.sha(core.exe) != plan["binary_sha256"] or core.sha(config) != plan["config_sha256"]:
            parser.error("simulator or config differs from baseline")
    metrics = dict(packet_latency_mean="Mean latency (cycles)", packet_latency_p99="Packet P99 (cycles)",
                   source_wait_mean="Mean source waiting (cycles)", received_flits_per_node_cycle="Delivered flits/node/cycle")
    rows, segments = [], []
    out.mkdir(parents=True, exist_ok=True)
    for length in sorted(set(args.mean_on)):
        for seed in sorted(set(args.seeds)):
            case = source / f"on_{length}/seed_{seed}"
            meta = read_json(case / "traffic.json")
            with tempfile.TemporaryDirectory(dir=out) as work:
                trace = Path(work) / "traffic.csv"
                with gzip.open(case / "traffic.csv.gz", "rb") as src, trace.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
                digest = core.sha(trace)
                if digest != meta["trace_sha256"]:
                    raise ValueError(f"Trace checksum mismatch: {case}")
                for policy in ("fixed", "shared"):
                    r = reference[length, seed, policy]
                    if r["trace_sha256"] != digest:
                        raise ValueError(f"Unpaired reference: {case}/{policy}")
                    rows.append(dict(r, mean_on=length, target_load=experiment["load"], duty=experiment["duty"],
                                     **{k: float(r[k]) for k in metrics}))
                for cap, plan in plans.items():
                    name = f"cap_{cap}"
                    dest = out / f"on_{length}/seed_{seed}/{name}"
                    start = experiment["warmup"]
                    end = start + experiment["measure"]
                    overrides = dict(plan["overrides"], injection_rate=experiment["load"])
                    signature = dict(trace_sha256=digest, seed=seed, overrides=overrides, start=start, end=end,
                                     segment=experiment["segment"], binary=plan["binary_sha256"],
                                     config=plan["config_sha256"], analysis=experiment["analysis"], cycle_limit=plan["cycle_limit"])
                    if dest.exists():
                        if read_json(dest / "complete.json") != signature:
                            raise ValueError(f"Incompatible saved result: {dest}")
                        print(f"Reuse ON={length}, seed={seed}, {name}", flush=True)
                    else:
                        print(f"Run ON={length}, seed={seed}, {name}", flush=True)
                        staging = Path(work) / name
                        core.run(staging, trace, seed, core.exe, config, overrides, plan["cycle_limit"])
                        core.summarize(staging, trace, start, end, 16, 12, 4, 32, cap, experiment["segment"])
                        for raw in staging.glob("*.csv"):
                            compress(raw)
                        (staging / "complete.json").write_text(json.dumps(signature, indent=2))
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        staging.rename(dest)
                    windows = read_json(dest / "window_results.json")
                    info = dict(policy=name, mean_on=length, seed=seed, target_load=experiment["load"], duty=experiment["duty"], **meta)
                    rows.append(dict(**windows[0], **info, backlog_grows_every_segment=all(
                        w["unfinished_end"] > w["unfinished_start"] for w in windows[1:])))
                    segments.extend(dict(**w, **info) for w in windows[1:])
    tag = "_".join("-".join(map(str,sorted(set(group)))) for group in (args.caps,args.mean_on,args.seeds))
    report = out / "reports" / tag
    report.mkdir(parents=True, exist_ok=True)
    table(report / "per_seed.csv", rows)
    table(report / "capped_subwindows.csv", segments)
    summarize(report, rows, metrics)
    print("Report:", report)


if __name__ == "__main__":
    main()
