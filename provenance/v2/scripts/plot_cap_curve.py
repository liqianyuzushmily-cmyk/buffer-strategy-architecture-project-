#!/usr/bin/env python
"""Plot latency vs per-VC cap from analyze_sweep.py's combined_summary.csv.

Maps each policy to an effective cap on the x axis (fixed -> 8, shared -> 32,
cap_N -> N) and plots packet_latency_mean and packet_latency_p99 versus cap for
each load, faceted by (traffic, Ton) so different burst durations are never
mixed into one line. 95% CI error bars are shown when available.
"""
import argparse
import csv
from pathlib import Path


def read_csv(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def cap_of(policy, cap):
    if policy == "fixed":
        return 8
    if policy == "shared":
        return 32
    if policy == "capped":
        return int(cap)
    raise ValueError(f"unknown policy {policy}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--combined", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = read_csv(a.combined)
    # Group by (traffic, ton, metric, load) -> sorted (cap, mean, ci)
    groups = {}
    for r in rows:
        if r["metric"] not in ("packet_latency_mean", "packet_latency_p99"):
            continue
        cap = cap_of(r["policy"], r.get("cap"))
        load = float(r["load"])
        traffic = r.get("traffic", "bernoulli")
        ton = r.get("ton", "")
        key = (traffic, ton, r["metric"], load)
        mean = float(r["mean"])
        ci = None
        if r.get("ci_low") not in ("", None) and r.get("ci_high") not in ("", None):
            ci = (float(r["ci_low"]), float(r["ci_high"]))
        groups.setdefault(key, []).append((cap, mean, ci))

    a.out.mkdir(parents=True, exist_ok=True)
    all_caps = sorted({p[0] for pts in groups.values() for p in pts})
    facets = sorted({(k[0], k[1]) for k in groups})
    for traffic, ton in facets:
        for metric, title in (("packet_latency_mean", "Mean latency vs cap"),
                              ("packet_latency_p99", "P99 latency vs cap")):
            loads = sorted({k[3] for k in groups
                            if k[0] == traffic and k[1] == ton and k[2] == metric})
            if not loads:
                continue
            fig, ax = plt.subplots(figsize=(7, 5))
            for load in loads:
                pts = sorted(groups[(traffic, ton, metric, load)])
                caps = [p[0] for p in pts]
                means = [p[1] for p in pts]
                yerr = None
                if any(p[2] for p in pts):
                    yerr = [[m - (p[2][0] if p[2] else m) for m, p in zip(means, pts)],
                            [(p[2][1] if p[2] else m) - m for m, p in zip(means, pts)]]
                ax.errorbar(caps, means, yerr=yerr, marker="o", label=f"load={load:g}")
            ax.set_xlabel("Effective per-VC cap (slots)")
            ax.set_ylabel("Latency (cycles)")
            ton_suffix = f" (Ton={ton})" if ton not in ("", None) else ""
            ax.set_title(f"{title} — {traffic}{ton_suffix}")
            ax.set_xticks(all_caps)
            ax.legend()
            ax.grid(alpha=0.3)
            fig.tight_layout()
            parts = [traffic]
            if ton not in ("", None):
                parts.append(f"ton{ton}")
            parts.append(metric)
            fig.savefig(a.out / ("_".join(parts) + ".png"), dpi=150)
            plt.close(fig)
    print("saved plots to", a.out)


if __name__ == "__main__":
    main()
