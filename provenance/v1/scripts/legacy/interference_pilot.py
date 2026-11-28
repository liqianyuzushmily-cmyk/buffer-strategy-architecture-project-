"""Paired replay of identical background traffic, alone and with hotspot sources."""
import argparse
import csv
import hashlib
import json
import math
import random
from pathlib import Path
from statistics import mean

import cli_core as core
from onoff_sweep import compress, table

HOT = {0, 3, 12, 15}
SIZE = 12


def traces(out, a):
    bg = random.Random(f"background:{a.seed}")
    hot = random.Random(f"hotspot:{a.seed}")
    state = {s: hot.random() < .5 for s in sorted(HOT)}
    with (out/'alone.csv').open('w', newline='') as f, (out/'mixed.csv').open('w', newline='') as g:
        writers = [csv.writer(f), csv.writer(g)]
        counts = [0, 0]
        for w in writers:
            w.writerow(['trace_id','source','destination','generation_cycle','packet_flits'])
        for cycle in range(a.warmup+a.measure):
            for s in range(16):
                if s in HOT:
                    send = state[s] and hot.random() < a.hot_rate/(.5*SIZE)
                    if hot.random() < 1/a.mean_on:
                        state[s] = not state[s]
                    if not send:
                        continue
                    dest, cases = 5, (1,)
                else:
                    if bg.random() >= a.bg_rate/SIZE:
                        continue
                    dest = bg.randrange(15)
                    dest += dest >= s
                    cases = (0,1)
                for i in cases:
                    writers[i].writerow((counts[i],s,dest,cycle,SIZE))
                    counts[i] += 1
    def bg_signature(path):
        h = hashlib.sha256()
        n = 0
        with path.open() as f:
            for r in csv.DictReader(f):
                if int(r['source']) not in HOT:
                    h.update((','.join(r[k] for k in ('generation_cycle','source','destination','packet_flits'))+'\n').encode())
                    n += 1
        return n, h.hexdigest()
    sig = bg_signature(out/'alone.csv')
    assert counts[1] > counts[0] > 0 and sig == bg_signature(out/'mixed.csv')
    return dict(background_packets=sig[0], background_sha256=sig[1], hotspot_packets=counts[1]-counts[0])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    for key, default in [('seed',1),('warmup',20000),('measure',200000),('segment',50000),('mean-on',128)]:
        p.add_argument('--'+key,type=int,default=default)
    p.add_argument('--bg-rate',type=float,default=.20)
    p.add_argument('--hot-rate',type=float,default=.15)
    a=p.parse_args()
    if (a.measure<=0 or a.segment<=0 or a.warmup<0 or a.measure%a.segment or
        a.segment%1000 or a.warmup%1000 or a.mean_on<1 or not 0<a.bg_rate<=SIZE or not 0<a.hot_rate<=SIZE*.5):
        p.error('Check the rates and window sizes; use aligned 1000-cycle bins.')
    out=a.output.resolve()
    if (out/'slowdown.csv').is_file():
        saved=json.loads((out/'design.json').read_text())
        if any(saved[k]!=v for k,v in vars(a).items() if k!='output'):
            p.error('Output contains results for different settings; choose a new output directory.')
        print('Existing completed result:',out/'slowdown.csv')
        print((out/'slowdown.csv').read_text());return
    out.mkdir(parents=True,exist_ok=False)
    plans={'fixed':core.root/'baseline_fixed/formal_high_load/plan.json','shared':core.root/'baseline_shared/bernoulli_uniform_curve/plan.json'}
    cfg=core.smoke/'smoke.cfg'
    spec=dict(vars(a),output=str(out),hotspot_sources=sorted(HOT),hotspot_destination=5,duty=.5,packet_flits=SIZE)
    spec.update(traces(out,a))
    (out/'design.json').write_text(json.dumps(spec,indent=2))
    rows=[]; ratios=[]
    for policy,path in plans.items():
        plan=json.loads(path.read_text())
        assert (core.sha(cfg),core.sha(core.exe))==(plan['config_sha256'],plan['binary_sha256'])
        means={}
        for case in ('alone','mixed'):
            d=out/(policy+'_'+case); trace=out/(case+'.csv')
            load=(12*a.bg_rate + (4*a.hot_rate if case=='mixed' else 0))/16
            print(policy,case,flush=True)
            core.run(d,trace,a.seed,core.exe,cfg,dict(plan['overrides'],injection_rate=load),a.warmup+a.measure+2000000)
            core.summarize(d,trace,a.warmup,a.warmup+a.measure,16,SIZE,4,32,8 if policy=='fixed' else 32,a.segment)
            with (d/'packets.csv').open() as f:
                packets=[r for r in csv.DictReader(f) if a.warmup<=int(r['generation_cycle'])<a.warmup+a.measure]
            for group in (('background','hotspot') if case=='mixed' else ('background',)):
                v=[r for r in packets if (int(r['source']) in HOT)==(group=='hotspot')]
                L=sorted(int(r['packet_latency']) for r in v)
                row=dict(seed=a.seed,policy=policy,case=case,group=group,packets=len(v),mean_latency=mean(L),
                         p95=L[math.ceil(.95*len(L))-1],p99=L[math.ceil(.99*len(L))-1],
                         source_wait=mean(int(r['source_wait']) for r in v),network_latency=mean(int(r['network_latency']) for r in v))
                rows.append(row)
                if group=='background':means[case]=(len(v),row['mean_latency'])
            for f in d.glob('*.csv'):compress(f)
        assert means['alone'][0]==means['mixed'][0]
        ratio=means['mixed'][1]/means['alone'][1]
        ratios.append(dict(seed=a.seed,policy=policy,background_packets=means['alone'][0],
                           alone_cycles=means['alone'][1],mixed_cycles=means['mixed'][1],slowdown=ratio))
        print(f'{policy}: background slowdown = {ratio:.4f}x',flush=True)
    for f in (out/'alone.csv',out/'mixed.csv'):compress(f)
    table(out/'by_group.csv',rows)
    table(out/'slowdown.csv',ratios)
    print('Saved:',out/'slowdown.csv')

if __name__=='__main__':main()
