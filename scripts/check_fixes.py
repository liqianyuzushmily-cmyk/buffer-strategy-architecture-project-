import csv
import os
import traffic_gen as tg
from mixed_cli import filter_trace

from pathlib import Path
OUT = str(Path(__file__).resolve().parent.parent / "results/reruns/fixcheck")
os.makedirs(OUT, exist_ok=True)

# hotspot: total fraction should be ~0.20, no self-traffic.
tg.generate("hotspot", f"{OUT}/hotspot.csv", nodes=16, load=0.6, packet_size=12,
            warmup=20000, measure=200000, seed=1, ton=128, hotspot_node=5,
            hot_prob=0.20, duty=0.5)
rows = list(csv.DictReader(open(f"{OUT}/hotspot.csv")))
hot = sum(1 for r in rows if int(r["destination"]) == 5)
self_t = sum(1 for r in rows if int(r["source"]) == int(r["destination"]))
print(f"hotspot total fraction = {hot/len(rows):.5f} (expect ~0.20), self={self_t}")
assert abs(hot / len(rows) - 0.20) < 0.01
assert self_t == 0

# mixed pairing: alone (filtered) must equal the mixed background rows exactly.
tg.generate("mixed", f"{OUT}/mixed.csv", nodes=16, packet_size=12,
            warmup=20000, measure=200000, seed=1, ton=128,
            hotspot_sources=[0, 3, 12, 15], hotspot_dest=5,
            hot_rate=0.15, bg_rate=0.20, duty=0.5)
mrows = list(csv.DictReader(open(f"{OUT}/mixed.csv")))
hs = {0, 3, 12, 15}
bg = [r for r in mrows if int(r["source"]) not in hs]
filter_trace(f"{OUT}/mixed.csv", f"{OUT}/alone.csv", set(range(16)) - hs)
arows = list(csv.DictReader(open(f"{OUT}/alone.csv")))
print(f"mixed bg = {len(bg)}, alone = {len(arows)}, identical = {bg == arows}")
assert bg == arows

print("ALL FIX CHECKS PASSED")
