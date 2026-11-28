"""Self-check for traffic_gen.py generators. Run inside WSL (venv Python)."""
import csv
import gzip
import random
import statistics
from pathlib import Path

import traffic_gen as tg

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results/reruns/validation_generators/gen"
OUT.mkdir(parents=True, exist_ok=True)
NODES = 16
L = 12


def read_rows(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def achieved_load(path, warmup, measure):
    rows = read_rows(path)
    return len(rows), len(rows) * L / ((warmup + measure) * NODES)


# 1. Bernoulli backward-compatibility: byte-identical to the verified smoke trace.
smoke = ROOT / "results/v1/baseline_fixed/baseline_curve_cli/load_0p05/traffic_seed1.csv.gz"
if smoke.is_file():
    ref_bytes = gzip.decompress(smoke.read_bytes())
else:
    raise FileNotFoundError("Bundled reference trace missing; cannot validate Bernoulli compatibility")
b = OUT / "bernoulli.csv"
tg.generate("bernoulli", b, nodes=NODES, load=0.05, packet_size=L, warmup=20000, measure=200000, seed=1)
if ref_bytes is not None:
    assert b.read_bytes() == ref_bytes, "bernoulli generator differs from verified smoke trace"
    print("bernoulli byte-identical to smoke reference: OK")

# 2. onoff: achieved average load should match the target.
o = OUT / "onoff.csv"
tg.generate("onoff", o, nodes=NODES, load=0.6, packet_size=L, warmup=20000, measure=200000, seed=1, ton=128, duty=0.5)
n_o, load_o = achieved_load(o, 20000, 200000)
print(f"onoff packets={n_o} achieved_load={load_o:.5f} (target 0.60)")
assert abs(load_o - 0.60) < 0.01, "onoff achieved load too far from target"

# 3. hotspot: measured hotspot fraction and no self-traffic.
h = OUT / "hotspot.csv"
tg.generate("hotspot", h, nodes=NODES, load=0.6, packet_size=L, warmup=20000, measure=200000, seed=1, ton=128, hotspot_node=5, hot_prob=0.20, duty=0.5)
rows_h = read_rows(h)
hot = sum(1 for r in rows_h if int(r["destination"]) == 5)
self_traffic = sum(1 for r in rows_h if int(r["source"]) == int(r["destination"]))
print(f"hotspot packets={len(rows_h)} to_node5={hot} fraction={hot/len(rows_h):.5f} (expect ~0.20) self_traffic={self_traffic}")
assert self_traffic == 0, "hotspot trace has self-traffic"
assert abs(hot / len(rows_h) - 0.20) < 0.01, "hotspot fraction too far from ~0.20"

# 4. geometric + duty unit checks.
rng = random.Random(42)
samples = [tg._geometric(rng, 128) for _ in range(20000)]
print(f"_geometric mean={statistics.mean(samples):.2f} (target 128)")
assert abs(statistics.mean(samples) - 128) < 4, "geometric mean off"
rng2 = random.Random(7)
toff = 128
on, rem = tg._onoff_state_machine(rng2, 1, 0.5, 128, toff)[0]
on_frac = 0
for _ in range(1000000):
    on_frac += 1 if on else 0
    rem -= 1
    if rem == 0:
        on = not on
        rem = tg._geometric(rng2, 128 if on else toff)
print(f"ON fraction={on_frac/1000000:.4f} (target 0.50)")
assert abs(on_frac / 1000000 - 0.5) < 0.01, "duty fraction off"

# 5. mixed: both groups present.
m = OUT / "mixed.csv"
tg.generate("mixed", m, nodes=NODES, packet_size=L, warmup=20000, measure=200000, seed=1, ton=128,
            hotspot_sources=[0, 3, 12, 15], hotspot_dest=5, hot_rate=0.15, bg_rate=0.20, duty=0.5)
rows_m = read_rows(m)
hs = {0, 3, 12, 15}
hot_src = sum(1 for r in rows_m if int(r["source"]) in hs)
bg_src = len(rows_m) - hot_src
print(f"mixed packets={len(rows_m)} hotspot_src={hot_src} bg_src={bg_src}")
assert hot_src > 0 and bg_src > 0, "mixed groups empty"

# 6. background-alone must be byte-identical to mixed with hotspot sources filtered out.
from mixed_cli import filter_trace
a = OUT / "alone_from_mixed.csv"
filter_trace(m, a, set(range(NODES)) - hs)
bg_rows = [r for r in rows_m if int(r["source"]) not in hs]
alone_rows = read_rows(a)
assert alone_rows == bg_rows, "filtered mixed background differs from mixed background rows"
print("background filtering consistency: OK")

print("ALL GENERATOR CHECKS PASSED")
