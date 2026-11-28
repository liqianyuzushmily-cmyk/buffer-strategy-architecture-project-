"""Paired cap sensitivity for the two ON=128 workloads. Uses the archived cap-16 manifest."""
from pathlib import Path
import concurrent.futures as futures
import csv, gzip, hashlib, json, math, os, re, shutil, statistics, subprocess, tempfile

OUT = Path(__file__).resolve().parent
ROOT = Path.home() / 'Desktop/booksim2-master/result/architecture_project'
CASES = {'uniform':'bursty_uniform/load_060', 'hotspot':'bursty_hotspot/load_025'}
METRICS = ('packet_latency_mean','packet_latency_p95','packet_latency_p99','source_wait_mean','network_latency_mean','received_flits_per_node_cycle')
def read(p):
    return json.loads(p.read_text())
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def write_rows(path, rows):
    with path.open('w', newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def simulate(case, seed, cap, trace, expected_hash, count):
    interference = case in ('alone','mixed')
    if interference:
        reference=ROOT/'interference/capped'/f'seed_{seed}'/'cap_16'/case
        hot_sources=set(read(ROOT/'interference/pilot'/f'seed_{seed}'/'design.json')['hotspot_sources'])
    else:
        reference=ROOT/(CASES[case]+'_capped')/'on_128'/f'seed_{seed}'/'cap_16' 
    manifest=read(reference/'run_manifest.json')
    exe=Path(manifest['command'][0]); config=reference/'config.cfg'
    assert (sha(exe),sha(config),expected_hash)==tuple(manifest[k] for k in ('binary_sha256','config_sha256','trace_sha256'))
    assert 'max_held_slots=16' in manifest['command']
    command=[str(exe),str(config)]+[f'max_held_slots={cap}' if v=='max_held_slots=16' else v for v in manifest['command'][2:]]
    dest=OUT/'runs'/case/f'seed_{seed}'/f'cap_{cap}'
    dest.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        w=Path(tmp)
        env={k:v for k,v in os.environ.items() if not k.startswith('PROJECT_')}
        env.update(PROJECT_REPLAY_TRACE=str(trace),PROJECT_REPLAY_LIMIT=manifest['project_environment']['PROJECT_REPLAY_LIMIT'],PROJECT_PACKET_TRACE=str(w/'packets.csv'),PROJECT_FLIT_AGGREGATE=str(w/'flits.csv'),PROJECT_REPLAY_MAP=str(w/'map.csv'))
        with (dest/'run.log').open('w') as log:
            ret=subprocess.run(command,cwd=w,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
        assert ret in (0,255) and f'REPLAY COMPLETE: {count} packets materialized and all flits retired' in (dest/'run.log').read_text(),dest
        latency=[]; wait=network=total=0
        bg_latency=bg_packets=0
        with (w/'packets.csv').open() as f:
            for row in csv.DictReader(f):
                total+=1
                if 20000<=int(row['generation_cycle'])<220000:
                    v=int(row['packet_latency']);s=int(row['source_wait']);n=int(row['network_latency'])
                    assert s+n==v
                    latency.append(v);wait+=s;network+=n
                    if interference and int(row['source']) not in hot_sources:
                        bg_latency+=v;bg_packets+=1
        assert total==count
        with (w/'flits.csv').open() as f:
            received=sum(int(r['count']) for r in csv.DictReader(f) if r['event']=='receive' and 20000<=int(r['block_start'])<220000)
        latency.sort();size=len(latency)
        row=dict(case=case,seed=seed,cap=cap,trace_sha256=expected_hash,packets=size,packet_latency_mean=sum(latency)/size,packet_latency_p95=latency[math.ceil(.95*size)-1],packet_latency_p99=latency[math.ceil(.99*size)-1],source_wait_mean=wait/size,network_latency_mean=network/size,received_flits_per_node_cycle=received/(16*200000))
        if interference:
            row.update(background_packets=bg_packets,background_mean=bg_latency/bg_packets)
        if cap==16:
            orig=read(reference/'window_results.json')[0]
            assert all(abs(row[k]-orig[k])<1e-9 for k in ('packets',*METRICS))
        (dest/'metrics.json').write_text(json.dumps(row,indent=2))
        return row
def main():
    jobs=[]
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        for case,folder in CASES.items():
            for seed in range(1,6):
                src=ROOT/folder/'on_128'/f'seed_{seed}'/'traffic.csv.gz'; dest=Path(tmp)/f'{case}_{seed}.csv'
                with gzip.open(src,'rb') as f,dest.open('wb') as g:shutil.copyfileobj(f,g)
                with dest.open() as f:count=sum(1 for _ in f)-1
                h=sha(dest)
                if seed==1:
                    simulate(case,seed,16,dest,h,count)
                    print('Validated existing cap 16:',case,flush=True)
                jobs.extend((case,seed,c,dest,h,count) for c in range(9,16))
        with futures.ThreadPoolExecutor(max_workers=5) as pool:
            running=[pool.submit(simulate,*job) for job in jobs]
            rows=[]
            for f in futures.as_completed(running):
                rows.append(f.result())
                if len(rows)%5==0:print(len(rows),'of',len(jobs),'complete',flush=True)
    for case,path in CASES.items():
        for seed in range(1,6):
            for pol in ['fixed','cap_8','cap_16','cap_24','cap_32','shared']:
                rdir=ROOT/(path+('_capped' if 'cap_' in pol else ''))/'on_128'/f'seed_{seed}'/pol
                r=read(rdir/'window_results.json')[0]
                rows.append(dict(case=case,seed=seed,cap=pol.replace('cap_',''),trace_sha256=read(rdir/'run_manifest.json')['trace_sha256'],packets=r['packets'],**{k:r[k] for k in METRICS}))
    for case in CASES:
        for seed in range(1,6):
            group=[r for r in rows if r['case']==case and r['seed']==seed]
            assert len(group)==13 and len({(r['packets'],r['trace_sha256']) for r in group})==1
    write_rows(OUT/'per_seed.csv',rows)
    summary=[]
    for case in CASES:
        for cap in ['fixed',*map(str,range(8,17)),'24','32','shared']:
            group=[r for r in rows if r['case']==case and str(r['cap'])==cap]
            assert len(group)==5
            summary.append(dict(case=case,cap=cap,**{k:statistics.mean(r[k] for r in group) for k in METRICS}))
    write_rows(OUT/'summary.csv',summary)
if __name__=='__main__':main()
