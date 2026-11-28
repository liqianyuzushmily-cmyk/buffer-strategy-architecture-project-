import argparse,csv,gzip,hashlib,importlib.util,json,math,os,random,shutil,statistics,subprocess,sys
from pathlib import Path
import baseline_core as core
p=argparse.ArgumentParser();p.add_argument('--check',action='store_true');p.add_argument('--plot-only',action='store_true');a=p.parse_args()
base=core.root/'baseline_fixed';old=base/'bernoulli_uniform_5seeds_load050';out=base/'baseline_curve'
rates=[.05,.10,.20,.30,.40,.50];binary_hash=core.sha(core.exe);config_hash=core.sha(core.smoke/'smoke.cfg')
# Require the validated existing point and unchanged simulator/configuration.
for seed in range(1,6):
 m=json.loads((old/f'seed{seed}/run_manifest.json').read_text())
 assert m['binary_sha256']==binary_hash,'Simulator differs from validated load 0.50'
 assert m['config_sha256']==config_hash,'Base config changed; do not mix settings'
 assert (old/f'seed{seed}/window_results.json').is_file()
 assert (old/f'traffic_seed{seed}.csv.gz').is_file()
if a.check:
 print('PASS: existing 0.50 point, simulator and base config verified.')
 print('Plan: 25 new simulations; reuse 5 existing simulations. Output:',out)
 print('Matplotlib available:',importlib.util.find_spec('matplotlib') is not None)
 raise SystemExit
if importlib.util.find_spec('matplotlib') is None:raise SystemExit('Matplotlib missing. Install in the project virtual environment before running.')
out.mkdir(parents=True,exist_ok=True)
plan={'version':1,'rates':rates,'seeds':[1,2,3,4,5],'warmup':20000,'measurement':200000,'binary_sha256':binary_hash,'config_sha256':config_hash,'reuse_050':str(old)}
planfile=out/'plan.json'
if planfile.exists():assert json.loads(planfile.read_text())==plan,'Existing batch has different settings'
else:planfile.write_text(json.dumps(plan,indent=2)+'\n')
# Keep copies of the driver and analyzer used for this batch.
for name in ('batch_baseline.py','baseline_core.py','plot_baseline.py'):
 src=Path(__file__).with_name(name);dest=out/name
 if dest.exists():assert dest.read_bytes()==src.read_bytes(),'Batch script changed; inspect before resuming'
 else:shutil.copy2(src,dest)

def compress_file(path):
 if not path.exists():
  assert Path(str(path)+'.gz').exists();return
 target=Path(str(path)+'.gz');tmp=Path(str(target)+'.tmp')
 with path.open('rb') as src,gzip.open(tmp,'wb') as dst:shutil.copyfileobj(src,dst)
 os.replace(tmp,target);path.unlink()

allrows=[];subrows=[];status=[]
for rate in rates:
 for seed in range(1,6):
  label=f'load{round(rate*100):03d}'
  if rate==.50:
   d=old/f'seed{seed}';windows=json.loads((d/'window_results.json').read_text());result=windows[0]
   print(f'Reuse 0.50 seed {seed}',flush=True)
  else:
   parent=out/label;d=parent/f'seed{seed}';trace=parent/f'traffic_seed{seed}.csv';done=d/'complete.json'
   if done.exists():
    result=json.loads(done.read_text());windows=json.loads((d/'window_results.json').read_text());print('Reuse completed',label,seed,flush=True)
   else:
    if a.plot_only:raise SystemExit(f'Missing {label} seed {seed}; run batch first')
    parent.mkdir(parents=True,exist_ok=True)
    # Incomplete folders contain diagnostic evidence: preserve them, rerun only this seed.
    if d.exists():
     n=1
     while d.with_name(d.name+f'_incomplete{n}').exists():n+=1
     d.rename(d.with_name(d.name+f'_incomplete{n}'))
    rng=random.Random(seed);count=0
    with trace.open('w',newline='') as f:
     w=csv.writer(f);w.writerow(['trace_id','source','destination','generation_cycle','packet_flits'])
     for cycle in range(220000):
      for source in range(16):
       if rng.random()<rate/12:
        dest=rng.randrange(15);dest+=dest>=source;w.writerow([count,source,dest,cycle,12]);count+=1
    print(f'Running {label} seed {seed}/5 ({count} packets)',flush=True)
    core.run(d,trace,seed)
    result=core.summarize(d,trace);windows=json.loads((d/'window_results.json').read_text())
    for f in [trace]+list(d.glob('*.csv')):compress_file(f)
    done.write_text(json.dumps(result,indent=2)+'\n')
    print('  PASS; mean latency',round(result['packet_latency_mean'],3),'P99',result['packet_latency_p99'],flush=True)
  allrows.append(dict(result,target_load=rate,seed=seed,result_directory=str(d)))
  for w in windows[1:]:subrows.append(dict(w,target_load=rate,seed=seed))
  chunks=windows[1:];lat=[w['packet_latency_mean'] for w in chunks];backlog=[chunks[0]['unfinished_start']]+[w['unfinished_end'] for w in chunks]
  flags=[]
  if all(y>x for x,y in zip(backlog,backlog[1:])):flags.append('backlog_increases_at_every_boundary')
  if lat[-1]>1.2*lat[0]:flags.append('last_segment_latency_over_120pct_first')
  if result['received_flits_per_node_cycle']<.98*result['offered_flits_per_node_cycle']:flags.append('receive_below_98pct_offer')
  status.append({'target_load':rate,'seed':seed,'heuristic_flags':';'.join(flags) or 'none','segment_mean_latency':json.dumps(lat),'unfinished_boundaries':json.dumps(backlog)})
 # Checkpoint combined results after every completed load.
 (out/'all_seed_results.json').write_text(json.dumps(allrows,indent=2)+'\n')

def csvwrite(path,rows):
 keys=list(dict.fromkeys(k for r in rows for k in r))
 with path.open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)
csvwrite(out/'per_seed.csv',allrows);csvwrite(out/'subwindows.csv',subrows);csvwrite(out/'stability_checks.csv',status)
metrics=['packet_latency_mean','packet_latency_p95','packet_latency_p99','packet_latency_max','source_wait_mean','network_latency_mean','offered_flits_per_node_cycle','injected_flits_per_node_cycle','received_flits_per_node_cycle','mean_port_occupancy','switch_credit_full_fraction','switch_credit_policy_limit_fraction','switch_switch_arbitration_fraction','vc_vc_unavailable_fraction','vc_vc_arbitration_fraction']
summ=[]
for rate in rates:
 rs=[r for r in allrows if r['target_load']==rate];assert len(rs)==5
 for metric in metrics:
  v=[r.get(metric,0) for r in rs];mean=statistics.mean(v);half=2.776445105*statistics.stdev(v)/math.sqrt(5)
  summ.append({'target_load':rate,'metric':metric,'n_seeds':5,'mean':mean,'ci95_low':mean-half,'ci95_high':mean+half})
csvwrite(out/'summary_ci95.csv',summ)
(out/'README.txt').write_text('Fixed XY 4x4 mesh, 4 VCs x 8 slots/input, 12-flit packets. Uniform excluding self; Bernoulli; load units flits/node/cycle. Each run 20000 warmup + 200000 generation-window measurement, full cohort drained. 0.50 reused from prior validated runs. CIs: Student t df4 across seed-level metrics, not packet independence. P95/P99 curves show mean of five seed percentiles. Each source trace preserved as gzip for paired policy replay. Raw records losslessly compressed. Occupancy is physical input buffers, includes all modeled ports, including unused boundary ports. Allocation fractions use completed attempts; switch interpretation is front flit eligible in switch-allocation stage BEFORE credit check, under unit speedups and 1-cycle switch allocation, no speculation/hold. Excludes routing/VC waiting. Stability flags are screening heuristics, not proof of stationarity; inspect subwindows.csv. No saturation estimate: only loads 0.05..0.50 tested.\n')
subprocess.run([sys.executable,str(Path(__file__).with_name('plot_baseline.py')),str(out)],check=True)
print('COMPLETE: 25 new runs + 5 reused; figures and tables saved to',out,flush=True)
print('Runs flagged for review:',sum(r['heuristic_flags']!='none' for r in status),flush=True)
