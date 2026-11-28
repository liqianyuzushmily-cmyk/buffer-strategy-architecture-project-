"""Replay an archived run with its recorded configuration and a verified input trace."""
import argparse
import gzip
import json
import shutil
import re
import tempfile
from pathlib import Path
import cli_core as core

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--run", type=Path, required=True, help="Archived directory containing run_manifest.json and config.cfg")
p.add_argument("--trace", type=Path, required=True, help="Original CSV or CSV.gz input trace")
p.add_argument("--output", type=Path, required=True, help="New output directory")
p.add_argument("--warmup", type=int, default=20000)
p.add_argument("--measure", type=int, default=200000)
p.add_argument("--segment", type=int, default=50000)
a = p.parse_args()
a.output = a.output.resolve()
if a.output.is_relative_to(core.project / "results/v1") or a.output.is_relative_to(core.project / "results/v2"):
    p.error("Historical results are read-only; choose results/reruns")
if a.output.exists():
    p.error("Output already exists; choose a new directory")
if a.warmup < 0 or a.measure <= 0 or a.segment <= 0 or any(v % 1000 for v in (a.warmup,a.measure,a.segment)) or a.measure % a.segment:
    p.error("Use nonnegative warmup, positive measurement and aligned 1000-cycle windows; segment must divide measure")
m = json.loads((a.run / "run_manifest.json").read_text())
cfg = a.run / "config.cfg"
if core.sha(cfg) != m["config_sha256"]:
    p.error("Archived configuration checksum differs")
options = dict(arg.split("=",1) for arg in m["command"][2:])
seed = int(options.pop("seed"))
limit = int(m["project_environment"]["PROJECT_REPLAY_LIMIT"])
if limit <= a.warmup + a.measure:
    p.error("Archived cycle limit is shorter than requested window")
print("Original binary:", m["binary_sha256"])
print("Current binary: ", core.sha(core.exe))
with tempfile.TemporaryDirectory() as tmp:
    trace = Path(tmp) / "traffic.csv"
    opener = gzip.open if a.trace.suffix == ".gz" else open
    with opener(a.trace,"rb") as src, trace.open("wb") as dst:
        shutil.copyfileobj(src,dst)
    if core.sha(trace) != m["trace_sha256"]:
        p.error("Trace does not match archived run")
    core.run(a.output.resolve(), trace, seed, core.exe, cfg.resolve(), options, limit)
    # Preserve the replay input so the new manifest remains auditable.
    saved_trace = a.output.resolve() / "traffic.csv"
    shutil.copy2(trace, saved_trace)
    run_manifest = a.output / "run_manifest.json"
    new = json.loads(run_manifest.read_text())
    new["project_environment"]["PROJECT_REPLAY_TRACE"] = str(saved_trace)
    new["archived_run"] = str(a.run.resolve())
    new["archived_binary_sha256"] = m["binary_sha256"]
    new["analysis_window"] = dict(warmup=a.warmup,measure=a.measure,segment=a.segment)
    run_manifest.write_text(json.dumps(new,indent=2)+"\n")
    settings = dict(re.findall(r"(\w+)\s*=\s*([^;]+);", cfg.read_text()))
    settings.update(options)
    vcs = int(settings.get("num_vcs",4))
    budget = int(settings.get("buf_size",32))
    policy = settings.get("buffer_policy","private").strip()
    cap = int(settings["vc_buf_size"]) if policy == "private" else int(settings.get("max_held_slots",budget))
    core.summarize(a.output.resolve(),saved_trace,a.warmup,a.warmup+a.measure,
                   nodes=int(settings.get("k",4))**int(settings.get("n",2)),
                   packet_size=int(settings.get("packet_size",12)),vcs=vcs,
                   buffer_size=budget,vc_cap=cap,segment=a.segment)
print("Replay and window analysis complete:", a.output)
