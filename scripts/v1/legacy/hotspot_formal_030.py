"""Complete the fixed/shared, load-0.30 hotspot sweep using the original pilot design."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import fcntl
import gzip
import hashlib
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

import cli_core as core
from hotspot_onoff import rewrite_trace
from onoff_sweep import compress, generate, plt, statistics, t, table

PILOT = core.root / 'bursty_hotspot/load_030_pilot'
UNIFORM = core.root / 'bursty_uniform/load_030_pilot'
OUT = core.root / 'bursty_hotspot/load_030'
HELPERS = Path(__file__).resolve().parent
START, END, SEGMENT = 20000, 220000, 50000
PLANS = {'fixed': core.root / 'baseline_fixed/formal_high_load/plan.json',
         'shared': core.root / 'baseline_shared/bernoulli_uniform_curve/plan.json'}
POLICIES = tuple(PLANS)


def read(path):
    return json.loads(path.read_text())


def trace_hash(path):
    with gzip.open(path, 'rb') as stream:
        return hashlib.sha256(stream.read()).hexdigest()


def settings(policy):
    return dict(read(PLANS[policy])['overrides'], injection_rate=0.30)


def validate(folder, seed, policy, digest):
    m = read(folder / 'run_manifest.json')
    cfg = core.smoke / 'smoke.cfg'
    args = [f'seed={seed}'] + [f'{k}={v}' for k, v in sorted(settings(policy).items())]
    assert m['command'][2:] == args and m['binary_sha256'] == core.sha(core.exe)
    assert m['config_sha256'] == core.sha(cfg) == core.sha(folder / 'config.cfg')
    assert m['trace_sha256'] == digest
    assert 'all flits retired' in (folder / 'run.log').read_text()
    windows = read(folder / 'window_results.json')
    assert [(w['generation_start'], w['generation_end']) for w in windows] == (
        [(START, END)] + [(s, s+SEGMENT) for s in range(START, END, SEGMENT)])
    return windows


def check_design():
    h, u = read(PILOT/'experiment.json'), read(UNIFORM/'experiment.json')
    assert (h['node'], h['fraction'], h['reference']) == (5, .2, core.sha(UNIFORM/'experiment.json'))
    assert (u['load'], u['duty'], u['warmup'], u['measure'], u['segment']) == (.30,.5,START,END-START,SEGMENT)
    for path, digest in [('hotspot_onoff.py',h['script']), ('onoff_sweep.py',u['generator']), ('cli_core.py',u['analysis'])]:
        assert core.sha(HELPERS/path) == digest, path
    for policy, path in PLANS.items():
        assert u['plans'][policy] == core.sha(path)


def run_case(case):
    length, seed = case
    rel = Path(f'on_{length}/seed_{seed}')
    reused = case == (128, 1)
    folder = (PILOT if reused else OUT) / rel
    rows, segments = [], []
    with TemporaryDirectory(dir=OUT) as scratch:
        temp = Path(scratch)
        ref = temp/'uniform.csv'
        generate(ref, seed, length, .5, .30, START, END-START)
        compress(ref)
        trace = temp/'traffic.csv'
        share = rewrite_trace(temp/'uniform.csv.gz', trace, 5, .2, seed, START, END)
        digest = core.sha(trace)
        folder.mkdir(parents=True, exist_ok=True)
        stored = folder/'traffic.csv.gz'
        if stored.exists():
            assert trace_hash(stored) == digest
        else:
            assert not reused
            with trace.open('rb') as src, gzip.open(temp/'trace.gz','wb',compresslevel=1) as dst:
                shutil.copyfileobj(src, dst)
            (temp/'trace.gz').replace(stored)
        for policy in POLICIES:
            dest = folder/policy
            if not dest.exists():
                assert not reused
                stage = temp/policy
                core.run(stage, trace, seed, core.exe, core.smoke/'smoke.cfg', settings(policy), 2000000)
                core.summarize(stage,trace,START,END,16,12,4,32,8 if policy=='fixed' else 32,SEGMENT)
                for path in stage.glob('*.csv'):
                    compress(path)
                stage.rename(dest)
            full, *parts = validate(dest, seed, policy, digest)
            info = dict(mean_on=length, seed=seed, policy=policy, trace_sha256=digest,
                        measured_hotspot_share=share, run_dir=str(dest))
            rows.append(dict(full, **info, backlog_growth=full['unfinished_end']-full['unfinished_start'],
                             grows_all_segments=all(w['unfinished_end']>w['unfinished_start'] for w in parts)))
            segments.extend(dict(w, **info) for w in parts)
        print(f'ON={length} seed={seed}  fixed/shared complete  hotspot share={share:.2%}', flush=True)
    return rows, segments


def report(results):
    rows = [r for full, _ in results for r in full]
    segments = [w for _, parts in results for w in parts]
    assert len(rows)==30 and len(segments)==120
    folder = OUT/'reports/on_8-32-128_seeds_1-2-3-4-5'
    folder.mkdir(parents=True, exist_ok=True)
    for r in rows:
        if r['grows_all_segments']:
            r['window_status'] = 'overloaded_persistent_backlog_growth'
        elif r['backlog_growth'] > 0:
            r['window_status'] = 'net_backlog_growth_steady_state_unconfirmed'
        else:
            r['window_status'] = 'review_subwindows'
    table(folder/'per_seed.csv',rows)
    table(folder/'subwindows.csv',segments)
    metrics = [('received_flits_per_node_cycle','Delivered flits/node/cycle'),
               ('backlog_growth','Net growth in unfinished packets'),
               ('packet_latency_mean','Finite-window mean latency (cycles)'),
               ('packet_latency_p99','Finite-window P99 latency (cycles)')]
    summary = []
    fig, axes = plt.subplots(2,2,figsize=(10,7), constrained_layout=True)
    for ax,(key,label) in zip(axes.flat,metrics):
        for policy in POLICIES:
            means, errors = [], []
            for length in (8,32,128):
                values = [r[key] for r in rows if (r['mean_on'],r['policy'])==(length,policy)]
                avg = statistics.mean(values)
                margin = t.ppf(.975,4)*statistics.stdev(values)/5**.5
                means.append(avg)
                errors.append(margin)
                summary.append(dict(policy=policy,mean_on=length,metric=key,seeds=5,mean=avg,ci95_low=avg-margin,ci95_high=avg+margin))
            ax.errorbar([8,32,128],means,yerr=errors,marker='o',capsize=3,label=policy)
        ax.set(xlabel='Mean ON duration (cycles)',ylabel=label,xticks=[8,32,128])
        ax.grid(alpha=.2)
    axes.flat[0].legend()
    fig.suptitle('20% hotspot at node 5, offered load 0.30, duty 0.5\n200,000-cycle measurement window, 5 seeds, 95% CI')
    table(folder/'summary_ci.csv',summary)
    for ext in ('png','pdf'):
        fig.savefig(folder/f'hotspot_030.{ext}',dpi=180)
    plt.close(fig)
    print(folder,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jobs', type=int, default=2)
    args=parser.parse_args()
    check_design()
    OUT.mkdir(parents=True,exist_ok=True)
    with (OUT/'.batch.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        pilot=run_case((128,1))
        cases=[(length,seed) for length in (8,32,128) for seed in range(1,6) if (length,seed)!=(128,1)]
        with ProcessPoolExecutor(max_workers=args.jobs) as pool:
            report([pilot,*pool.map(run_case,cases)])
