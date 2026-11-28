"""Compare capped sharing on the saved interference-pilot traces."""
import argparse
import csv
import gzip
import json
import math
import shutil
from pathlib import Path
from statistics import mean, stdev
from tempfile import TemporaryDirectory

from scipy.stats import t
import cli_core as core
from onoff_sweep import compress, table, plt


def read_json(path):
    return json.loads(path.read_text())


def groups(directory, design, policy, case):
    start = design["warmup"]
    end = start + design["measure"]
    hot = set(design["hotspot_sources"])
    packets = {"background": [], "hotspot": []}
    with (directory / "packets.csv").open() as f:
        for row in csv.DictReader(f):
            if start <= int(row["generation_cycle"]) < end:
                group = "hotspot" if int(row["source"]) in hot else "background"
                packets[group].append(row)
    rows = []
    for group in (["background"] if case == "alone" else ["background", "hotspot"]):
        selected = packets[group]
        lat = sorted(int(r["packet_latency"]) for r in selected)
        rows.append(dict(seed=design["seed"], policy=policy, case=case, group=group,
                         packets=len(lat), mean_latency=mean(lat), p95=lat[math.ceil(.95*len(lat))-1],
                         p99=lat[math.ceil(.99*len(lat))-1],
                         source_wait=mean(int(r["source_wait"]) for r in selected),
                         network_latency=mean(int(r["network_latency"]) for r in selected)))
    return rows


def interval(values):
    if len(values) < 2:
        return None
    return float(t.ppf(.975, len(values)-1)) * stdev(values) / math.sqrt(len(values))


def report(out, rows, seeds, policies):
    index = {(int(r["seed"]), r["policy"], r["case"]): float(r["mean_latency"])
             for r in rows if r["group"] == "background"}
    per_seed, summary = [], []
    for policy in policies:
        increases, differences = [], []
        for seed in seeds:
            alone, mixed = (index[seed, policy, c] for c in ("alone", "mixed"))
            increase = 100 * (mixed / alone - 1)
            shared = 100 * (index[seed,"shared","mixed"] / index[seed,"shared","alone"] - 1)
            increases.append(increase)
            differences.append(increase-shared)
            per_seed.append(dict(seed=seed, policy=policy, alone_cycles=alone, mixed_cycles=mixed,
                                 slowdown=mixed/alone, increase_pct=increase, minus_shared_pp=increase-shared))
        avg, diff = mean(increases), mean(differences)
        half, paired = interval(increases), interval(differences)
        summary.append(dict(policy=policy, seeds=len(seeds), increase_pct=avg,
                            ci95_low=None if half is None else avg-half,
                            ci95_high=None if half is None else avg+half, minus_shared_pp=diff,
                            paired_ci95_low=None if paired is None else diff-paired,
                            paired_ci95_high=None if paired is None else diff+paired))
        print(f"{policy:8} background latency increase: {avg:.3f}%")
    out.mkdir(parents=True, exist_ok=True)
    table(out/"by_group.csv", rows)
    table(out/"slowdown_per_seed.csv", per_seed)
    table(out/"summary.csv", summary)
    values = [r["increase_pct"] for r in summary]
    fig, ax = plt.subplots(figsize=(7,4), constrained_layout=True)
    ax.errorbar(policies, values, fmt="o", capsize=4,
                yerr=None if len(seeds)==1 else [r["ci95_high"]-r["increase_pct"] for r in summary])
    ax.set(ylabel="Increase in background mean latency (%)", xlabel="Buffer policy",
           title=f"Hotspot interference ({len(seeds)} seed"+(")" if len(seeds)==1 else "s, 95% CI)"))
    ax.set_ylim(bottom=0)
    fig.savefig(out/"slowdown.pdf")
    plt.close(fig)
    print("Report:", out)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path, default=core.root/"interference/pilot")
    p.add_argument("--output", type=Path, default=core.root/"interference/capped")
    p.add_argument("--seeds", nargs="+", type=int, required=True)
    p.add_argument("--caps", nargs="+", type=int, choices=(8,16,24,32), required=True)
    a = p.parse_args()
    caps, seeds = sorted(set(a.caps)), sorted(set(a.seeds))
    out = a.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    cfg = core.smoke/"smoke.cfg"
    hashes = core.sha(core.exe), core.sha(cfg)
    plans = {}
    for cap in caps:
        plan = read_json(core.root/f"baseline_capped/cap_{cap}/bernoulli_uniform_curve/plan.json")
        opts = plan["overrides"]
        assert hashes == (plan["binary_sha256"], plan["config_sha256"])
        assert (opts["buffer_policy"], opts["max_held_slots"], opts["buf_size"]) == ("limited",cap,32)
        plans[cap] = opts
    rows = []
    for seed in seeds:
        ref = a.input/f"seed_{seed}"
        design = read_json(ref/"design.json")
        assert design["seed"] == seed
        baseline = core.read(ref/"by_group.csv")
        rows.extend(baseline)
        counts = {(r["case"],r["group"]):int(r["packets"]) for r in baseline}
        for case in ("alone","mixed"):
            with TemporaryDirectory(dir=out) as tmp:
                work = Path(tmp)
                trace = work/(case+".csv")
                with gzip.open(ref/(case+".csv.gz"),"rb") as src, trace.open("wb") as dest:
                    shutil.copyfileobj(src,dest)
                digest = core.sha(trace)
                for policy in ("fixed","shared"):
                    m = read_json(ref/f"{policy}_{case}"/"run_manifest.json")
                    assert (m["binary_sha256"],m["config_sha256"],m["trace_sha256"]) == (*hashes,digest)
                shared_args = dict(arg.split("=",1) for arg in m["command"][2:])
                start, segment = design["warmup"], design["segment"]
                end = start + design["measure"]
                for cap in caps:
                    name=f"cap_{cap}"
                    dest=out/f"seed_{seed}"/name/case
                    overrides=dict(plans[cap],injection_rate=shared_args["injection_rate"])
                    expected=dict(shared_args, buffer_policy="limited", max_held_slots=str(cap))
                    assert dict(seed=str(seed), **{k:str(v) for k,v in overrides.items()}) == expected
                    signature=dict(seed=seed,case=case,cap=cap,trace=digest,hashes=list(hashes),args=overrides,
                                   start=start,end=end,segment=segment,hotspot_sources=design["hotspot_sources"])
                    if dest.exists():
                        if read_json(dest/"complete.json") != signature:
                            raise ValueError(f"Incompatible saved result: {dest}")
                        print("Reuse",dest,flush=True)
                    else:
                        print(f"Run seed={seed} {name} {case}",flush=True)
                        stage=work/name
                        core.run(stage,trace,seed,core.exe,cfg,overrides,end+2000000)
                        core.summarize(stage,trace,start,end,16,12,4,32,cap,segment)
                        result=groups(stage,design,name,case)
                        assert all(r["packets"]==counts[case,r["group"]] for r in result)
                        table(stage/"by_group.csv",result)
                        for f in stage.glob("*.csv"):
                            if f.name!="by_group.csv":
                                compress(f)
                        (stage/"complete.json").write_text(json.dumps(signature,indent=2))
                        dest.parent.mkdir(parents=True,exist_ok=True)
                        stage.rename(dest)
                    rows.extend(core.read(dest/"by_group.csv"))
    tag="caps_"+"-".join(map(str,caps))+"_seeds_"+"-".join(map(str,seeds))
    report(out/"reports"/tag,rows,seeds,["fixed","shared"]+[f"cap_{c}" for c in caps])


if __name__=="__main__":
    main()
