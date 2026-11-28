"""Deterministic replay traffic trace generators.

Every generator writes a CSV with columns:
    trace_id, source, destination, generation_cycle, packet_flits

A given (mode, seed, parameters) always produces the identical trace because all
randomness flows through one per-seed `random.Random` instance and the iteration
order is fixed (cycle-major, then source-minor, matching baseline_cli.py).

Loads are expressed as target flits/node/cycle (rho). For a Bernoulli process
with fixed packet size L, the per-source per-cycle generation probability is
rho/L. For ON/OFF traffic with duty cycle d and on-probability r_on, the average
load is r_on * d * L, hence r_on = rho / (d * L). With duty=0.5 the OFF mean
equals the ON mean (Ton == Toff).
"""
import csv
import math
import random


def _geometric(rng, mean):
    """Geometric duration with integer mean, support {1, 2, ...}."""
    if mean <= 1:
        return 1
    p = 1.0 / mean
    return 1 + int(math.floor(math.log(1.0 - rng.random()) / math.log(1.0 - p)))


def _uniform_no_self(rng, source, nodes, exclude=()):
    choices = [d for d in range(nodes) if d != source and d not in exclude]
    return rng.choice(choices)


def _open(path):
    fh = open(path, "w", newline="")
    w = csv.writer(fh)
    w.writerow(["trace_id", "source", "destination", "generation_cycle", "packet_flits"])
    return fh, w


def _check_prob(p, name):
    if not 0.0 < p <= 1.0:
        raise ValueError(f"{name}={p:.6g} is not in (0,1]")


def bernoulli_uniform(path, nodes, load, packet_size, warmup, measure, seed):
    rng = random.Random(seed)
    p = load / packet_size
    _check_prob(p, "generation probability")
    fh, w = _open(path)
    count = 0
    try:
        for cycle in range(warmup + measure):
            for source in range(nodes):
                if rng.random() < p:
                    dest = rng.randrange(nodes - 1)
                    dest += dest >= source
                    w.writerow([count, source, dest, cycle, packet_size])
                    count += 1
    finally:
        fh.close()
    return count


def _onoff_state_machine(rng, nodes, duty, ton, toff):
    states = []
    for _ in range(nodes):
        on = rng.random() < duty
        states.append([on, _geometric(rng, ton if on else toff)])
    return states


def onoff_uniform(path, nodes, load, packet_size, warmup, measure, seed, ton, duty=0.5):
    rng = random.Random(seed)
    toff = max(1, int(round(ton * (1.0 - duty) / duty)))
    r_on = load / (duty * packet_size)
    _check_prob(r_on, "on-probability r_on")
    states = _onoff_state_machine(rng, nodes, duty, ton, toff)
    fh, w = _open(path)
    count = 0
    try:
        for cycle in range(warmup + measure):
            for source in range(nodes):
                on, rem = states[source]
                if on and rng.random() < r_on:
                    dest = _uniform_no_self(rng, source, nodes)
                    w.writerow([count, source, dest, cycle, packet_size])
                    count += 1
                rem -= 1
                if rem == 0:
                    on = not on
                    rem = _geometric(rng, ton if on else toff)
                states[source] = [on, rem]
    finally:
        fh.close()
    return count


def onoff_hotspot(path, nodes, load, packet_size, warmup, measure, seed, ton,
                  hotspot_node, hot_prob=0.20, duty=0.5):
    """ON/OFF temporal process with a fixed total fraction destined to one node.

    `hot_prob` is the TOTAL fraction of generated packets destined to the
    hotspot node. A non-hotspot source sends to the hotspot with probability
    hot_prob * nodes / (nodes - 1), so summing over the nodes-1 non-hotspot
    sources yields a total hotspot share of exactly hot_prob. The hotspot source
    never sends to itself and distributes uniformly over the other nodes.
    Non-hotspot traffic is uniform over non-self, non-hotspot nodes.
    """
    rng = random.Random(seed)
    toff = max(1, int(round(ton * (1.0 - duty) / duty)))
    r_on = load / (duty * packet_size)
    _check_prob(r_on, "on-probability r_on")
    p_hot = hot_prob * nodes / (nodes - 1.0)
    _check_prob(p_hot, "per-source hotspot probability p_hot")
    states = _onoff_state_machine(rng, nodes, duty, ton, toff)
    fh, w = _open(path)
    count = 0
    try:
        for cycle in range(warmup + measure):
            for source in range(nodes):
                on, rem = states[source]
                if on and rng.random() < r_on:
                    if source != hotspot_node and rng.random() < p_hot:
                        dest = hotspot_node
                    else:
                        dest = _uniform_no_self(rng, source, nodes, exclude=(hotspot_node,))
                    w.writerow([count, source, dest, cycle, packet_size])
                    count += 1
                rem -= 1
                if rem == 0:
                    on = not on
                    rem = _geometric(rng, ton if on else toff)
                states[source] = [on, rem]
    finally:
        fh.close()
    return count


def mixed(path, nodes, packet_size, warmup, measure, seed, ton,
          hotspot_sources, hotspot_dest, hot_rate, bg_rate, duty=0.5):
    """Interference workload.

    `hotspot_sources` send ON/OFF bursts (mean Ton) to a fixed `hotspot_dest` at
    per-source flit rate `hot_rate`. All other nodes are background sources
    sending Bernoulli uniform-no-self traffic (over all non-self nodes, including
    the hotspot destination) at per-source flit rate `bg_rate`. The single trace
    is replayed by every policy; source-group analysis happens afterwards.
    """
    rng = random.Random(seed)
    toff = max(1, int(round(ton * (1.0 - duty) / duty)))
    r_on = hot_rate / (duty * packet_size)
    p_bg = bg_rate / packet_size
    _check_prob(r_on, "hotspot on-probability r_on")
    _check_prob(p_bg, "background generation probability p_bg")
    hs = set(hotspot_sources)
    states = {}
    for s in sorted(hs):
        on = rng.random() < duty
        states[s] = [on, _geometric(rng, ton if on else toff)]
    fh, w = _open(path)
    count = 0
    try:
        for cycle in range(warmup + measure):
            for source in range(nodes):
                if source in hs:
                    on, rem = states[source]
                    if on and rng.random() < r_on:
                        w.writerow([count, source, hotspot_dest, cycle, packet_size])
                        count += 1
                    rem -= 1
                    if rem == 0:
                        on = not on
                        rem = _geometric(rng, ton if on else toff)
                    states[source] = [on, rem]
                else:
                    if rng.random() < p_bg:
                        dest = _uniform_no_self(rng, source, nodes)
                        w.writerow([count, source, dest, cycle, packet_size])
                        count += 1
    finally:
        fh.close()
    return count


def background_alone(path, nodes, packet_size, warmup, measure, seed, silent_sources, bg_rate):
    """Background-only workload for the interference comparison.

    Only non-`silent_sources` generate, each with Bernoulli uniform-no-self
    traffic at per-source flit rate `bg_rate`. This is the "background-alone"
    reference against which the mixed workload's background latency is compared.
    """
    rng = random.Random(seed)
    p_bg = bg_rate / packet_size
    _check_prob(p_bg, "background generation probability p_bg")
    ss = set(silent_sources)
    fh, w = _open(path)
    count = 0
    try:
        for cycle in range(warmup + measure):
            for source in range(nodes):
                if source in ss:
                    continue
                if rng.random() < p_bg:
                    dest = _uniform_no_self(rng, source, nodes)
                    w.writerow([count, source, dest, cycle, packet_size])
                    count += 1
    finally:
        fh.close()
    return count


GENERATORS = {
    "bernoulli": bernoulli_uniform,
    "onoff": onoff_uniform,
    "hotspot": onoff_hotspot,
    "mixed": mixed,
    "background_alone": background_alone,
}


def generate(mode, path, **kwargs):
    """Generate a trace file. Returns the number of packets written."""
    return GENERATORS[mode](path, **kwargs)
