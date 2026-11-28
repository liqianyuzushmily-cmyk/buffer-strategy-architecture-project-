#!/usr/bin/env python
"""Local occupancy breakdown for hotspot congestion: fixed vs shared.

Reads occupancy_summary.json (per router/input/vc) for a given hotspot config,
averages port-level and per-VC occupancy over the 5 seeds, and reports which
routers/ports/VCs carry the congestion and how fixed vs shared differ.
"""
import argparse
import json
import statistics
from pathlib import Path
from collections import defaultdict

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "results/v2/hotspot_cap"


def load_occ(pol_ld, sub_ld, ton, policy):
    port = defaultdict(list)
    vc = defaultdict(list)
    for seed in range(1, 6):
        d = BASE / f"load{pol_ld}_ton{ton}_{policy}" / \
            f"load_{sub_ld}" / f"seed{seed}" / "occupancy_summary.json"
        for rec in json.loads(d.read_text()):
            key = (rec["router"], rec["input"])
            if rec["vc"] == -1:
                port[key].append(rec["mean"])
            else:
                vc[key + (rec["vc"],)].append(rec["mean"])
    return ({k: statistics.mean(v) for k, v in port.items()},
            {k: statistics.mean(v) for k, v in vc.items()})


def router_total(port):
    tot = defaultdict(float)
    for (r, i), m in port.items():
        tot[r] += m
    return tot


def main(load=0.30, ton=128):
    pol_ld = {0.25: "0p25", 0.275: "0p275", 0.30: "0p30"}[load]
    sub_ld = {0.25: "0p25", 0.275: "0p275", 0.30: "0p3"}[load]
    fixed_port, fixed_vc = load_occ(pol_ld, sub_ld, ton, "fixed")
    shared_port, shared_vc = load_occ(pol_ld, sub_ld, ton, "shared")

    tot_f = router_total(fixed_port)
    tot_s = router_total(shared_port)
    print(f"=== hotspot rho={load} Ton={ton}: port occupancy by router (fixed -> shared) ===")
    for r in sorted(tot_f, key=lambda x: -tot_f[x]):
        print(f"  router {r:2d}: fixed={tot_f[r]:7.3f}  shared={tot_s.get(r,0):7.3f}  "
              f"diff={tot_s.get(r,0)-tot_f[r]:+7.3f}")
    # top-3 hot routers: per-input and per-VC detail
    top = sorted(tot_f, key=lambda x: -tot_f[x])[:3]
    for r in top:
        print(f"\n--- router {r} detail (input: fixed -> shared) ---")
        for i in range(5):
            f = fixed_port.get((r, i), 0.0)
            s = shared_port.get((r, i), 0.0)
            print(f"    input {i}: port {f:6.3f} -> {s:6.3f} (diff {s-f:+6.3f})")
        print(f"    per-VC (vc: fixed -> shared):")
        for vc in range(4):
            fv = sum(fixed_vc.get((r, i, vc), 0.0) for i in range(5))
            sv = sum(shared_vc.get((r, i, vc), 0.0) for i in range(5))
            print(f"      vc{vc}: {fv:6.3f} -> {sv:6.3f} (diff {sv-fv:+6.3f})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", type=Path, default=BASE)
    parser.add_argument("--load", type=float, default=0.30)
    parser.add_argument("--ton", type=int, default=128)
    args = parser.parse_args()
    BASE = args.base.resolve()
    if not list(BASE.glob("*/load_*/seed*/occupancy_summary.json")):
        parser.error("Per-run occupancy_summary.json absent from v2 ZIP; supply the full run tree")
    main(args.load, args.ton)
