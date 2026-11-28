from run import OUT, ROOT, simulate, sha, read, write_rows
from concurrent.futures import ThreadPoolExecutor
from statistics import mean
from pathlib import Path
import gzip, shutil, csv, tempfile

def main():
    results={}
    with tempfile.TemporaryDirectory(dir=OUT) as tmp, ThreadPoolExecutor(max_workers=4) as pool:
        jobs=[]
        for seed in range(1,6):
            ref=ROOT/'interference/pilot'/f'seed_{seed}'
            for condition in ('alone','mixed'):
                path=Path(tmp)/f'{seed}_{condition}.csv'
                with gzip.open(ref/(condition+'.csv.gz'),'rb') as f,path.open('wb') as g:shutil.copyfileobj(f,g)
                digest=sha(path)
                with path.open() as f:count=sum(1 for _ in f)-1
                if seed==1:
                    check=simulate(condition,seed,16,path,digest,count)
                    with (ROOT/'interference/capped/seed_1/cap_16'/condition/'by_group.csv').open() as f:
                        bg=next(r for r in csv.DictReader(f) if r['group']=='background')
                    assert abs(check['background_mean']-float(bg['mean_latency']))<1e-9
                jobs.extend(pool.submit(simulate,condition,seed,cap,path,digest,count) for cap in range(9,16))
        for f in jobs:
            r=f.result();results[r['seed'],r['case'],r['cap']]=r
    rows=[]
    for seed in range(1,6):
        for cap in range(9,16):
            a,b=[results[seed,cond,cap] for cond in ('alone','mixed')]
            assert a['background_packets']==b['background_packets']
            rows.append(dict(seed=seed,cap=cap,background_packets=a['background_packets'],alone=a['background_mean'],mixed=b['background_mean'],increase_pct=100*(b['background_mean']/a['background_mean']-1)))
    write_rows(OUT/'interference_per_seed.csv',rows)
    write_rows(OUT/'interference_summary.csv',[dict(cap=c,increase_pct=mean(r['increase_pct'] for r in rows if r['cap']==c)) for c in range(9,16)])
    print('Completed paired background interference replays.',flush=True)
if __name__=='__main__':main()
