"""Replay the load-0.25 ON=128 hotspot traces with per-VC caps of 8/16/24/32."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import fcntl
import gzip
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from hotspot_formal_030 import core, compress, plt, read, statistics, t, table

REF = core.root/'bursty_hotspot/load_025'
OUT = core.root/'bursty_hotspot/load_025_capped'
CAPS = (8,16,24,32)
POLICIES = ['fixed','cap_8','cap_16','cap_24','cap_32','shared']


def replay(seed):
    src = REF/f'on_128/seed_{seed}'
    u = read(Path(read(REF/'experiment.json')['source'])/'experiment.json')
    assert (u['load'],u['duty'],u['warmup'],u['measure'],u['segment']) == (.25,.5,20000,200000,50000)
    assert u['analysis']==core.sha(Path(core.__file__))
    rows, parts = [], []
    with TemporaryDirectory(dir=OUT) as work:
        temp = Path(work)
        trace = temp/'traffic.csv'
        with gzip.open(src/'traffic.csv.gz','rb') as f, trace.open('wb') as dest:
            shutil.copyfileobj(f,dest)
        digest = core.sha(trace)
        for policy in POLICIES:
            if policy in ('fixed','shared'):
                d = src/policy
            else:
                cap = int(policy.split('_')[1])
                plan = read(core.root/f'baseline_capped/{policy}/bernoulli_uniform_curve/plan.json')
                opts = dict(plan['overrides'],injection_rate=.25)
                assert (opts['max_held_slots'],opts['buffer_policy'],opts['buf_size'])==(cap,'limited',32)
                d = OUT/f'on_128/seed_{seed}'/policy
                if not d.exists():
                    stage = temp/policy
                    core.run(stage,trace,seed,core.exe,core.smoke/'smoke.cfg',opts,plan['cycle_limit'])
                    core.summarize(stage,trace,20000,220000,16,12,4,32,cap,50000)
                    for file in stage.glob('*.csv'):
                        compress(file)
                    d.parent.mkdir(parents=True,exist_ok=True)
                    stage.rename(d)
                assert read(d/'run_manifest.json')['command'][2:]==[f'seed={seed}']+[f'{k}={v}' for k,v in sorted(opts.items())]
            manifest = read(d/'run_manifest.json')
            assert manifest['trace_sha256']==digest and manifest['binary_sha256']==core.sha(core.exe)
            assert manifest['config_sha256']==core.sha(core.smoke/'smoke.cfg')
            assert 'all flits retired' in (d/'run.log').read_text()
            full,*segments = read(d/'window_results.json')
            assert (full['generation_start'],full['generation_end'],len(segments))==(20000,220000,4)
            occ = read(d/'occupancy_summary.json')
            info = dict(seed=seed,policy=policy,trace_sha256=digest,run_dir=str(d))
            rows.append(dict(full, **info, max_physical_vc=max(v['max'] for v in occ if v['vc']>=0)))
            parts.extend(dict(w,**info) for w in segments)
    print(f'Finished paired hotspot seed {seed}',flush=True)
    return rows,parts


def report(results):
    rows = [r for full,_ in results for r in full]
    parts = [w for _,segments in results for w in segments]
    folder = OUT/'reports/on_128_seeds_1-2-3-4-5'
    folder.mkdir(parents=True,exist_ok=True)
    table(folder/'per_seed.csv',rows)
    table(folder/'subwindows.csv',parts)
    metrics = [('packet_latency_mean','Mean latency (cycles)'),('packet_latency_p99','P99 (cycles)'),
               ('source_wait_mean','Source waiting (cycles)'),('received_flits_per_node_cycle','Delivered flits/node/cycle')]
    fig,axes = plt.subplots(2,2,figsize=(9,6),constrained_layout=True)
    summary = []
    shared = {r['seed']:r for r in rows if r['policy']=='shared'}
    for ax,(key,label) in zip(axes.flat,metrics):
        for policy in POLICIES:
            selected = [r for r in rows if r['policy']==policy]
            values = [r[key] for r in selected]
            diff = [r[key]-shared[r['seed']][key] for r in selected]
            avg,delta = statistics.mean(values),statistics.mean(diff)
            scale = t.ppf(.975,4)/5**.5
            half,dh = scale*statistics.stdev(values), scale*statistics.stdev(diff)
            summary.append(dict(policy=policy,metric=key,mean=avg,ci95_low=avg-half,ci95_high=avg+half,
                                minus_shared=delta,paired_ci95_low=delta-dh,paired_ci95_high=delta+dh))
            ax.errorbar(policy,avg,yerr=half,fmt='o',color='tab:blue',capsize=3)
        ax.set_ylabel(label)
        ax.grid(axis='y',alpha=.2)
    fig.suptitle('20% hotspot, load 0.25, mean ON 128 cycles, duty 0.5\nFive paired seeds, 95% CI')
    table(folder/'summary_ci.csv',summary)
    for ext in ('pdf','png'):
        fig.savefig(folder/f'hotspot_caps.{ext}',dpi=180)
    plt.close(fig)
    print(folder)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--jobs',type=int,default=2)
    args=p.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    with (OUT/'.batch.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with ProcessPoolExecutor(max_workers=args.jobs) as pool:
            report(list(pool.map(replay,range(1,6))))
