import csv,gzip,hashlib,json,math,os,random,shutil,statistics,subprocess,sys
from pathlib import Path
from collections import Counter,defaultdict
root=Path('/Users/qianli/Desktop/booksim2-master/result/architecture_project')
exe=root/'simulator/src/booksim';smoke=root/'baseline_fixed/smoke_test'
out=root/'baseline_fixed/bernoulli_uniform_5seeds_load050'
if out.exists():raise SystemExit('Directory already exists; refusing overwrite: '+str(out))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):
 with p.open() as f:return list(csv.DictReader(f))
def unique(rows,key):
 d={int(r[key]):r for r in rows};assert len(d)==len(rows);return d

def run(d,trace,seed):
 d.mkdir(parents=True)
 cfg=d/'config.cfg';cfg.write_bytes((smoke/'smoke.cfg').read_bytes())
 env={k:v for k,v in os.environ.items() if not k.startswith('PROJECT_')}
 for key,file in [('REPLAY_MAP','map.csv'),('PACKET_TRACE','packets.csv'),('GENERATION_TRACE','generated.csv'),('OCCUPANCY_TRACE','occupancy.csv'),('FLIT_AGGREGATE','flits.csv'),('ALLOCATION_AGGREGATE','allocations.csv')]:env['PROJECT_'+key]=str(d/file)
 env['PROJECT_REPLAY_TRACE']=str(trace);env['PROJECT_REPLAY_LIMIT']='2000000'
 cmd=[str(exe),str(cfg),f'seed={seed}','buffer_policy=private','buf_size=32','num_vcs=4','vc_buf_size=8','sw_alloc_delay=1','speculative=0','hold_switch_for_packet=0','input_speedup=1','output_speedup=1','internal_speedup=1.0','output_buffer_size=-1']
 (d/'run_manifest.json').write_text(json.dumps({'command':cmd,'project_environment':{k:v for k,v in env.items() if k.startswith('PROJECT_')},'binary_sha256':sha(exe),'trace_sha256':sha(trace),'config_sha256':sha(cfg)},indent=2)+'\n')
 with (d/'run.log').open('w') as f:res=subprocess.run(cmd,cwd=d,env=env,stdout=f,stderr=subprocess.STDOUT)
 text=(d/'run.log').read_text()
 if res.returncode not in (0,255) or 'REPLAY COMPLETE:' not in text or 'REPLAY ERROR' in text:raise RuntimeError('Incomplete replay; inspect '+str(d/'run.log'))
 print(next(x for x in text.splitlines() if x.startswith('REPLAY COMPLETE:')),flush=True)

def summarize(d,trace,start=20000,end=220000):
 T=unique(read(trace),'trace_id');M=unique(read(d/'map.csv'),'trace_id');G=unique(read(d/'generated.csv'),'packet_id');C=unique(read(d/'packets.csv'),'packet_id')
 assert set(T)==set(M) and len(set(int(r['packet_id']) for r in M.values()))==len(M)
 assert {int(r['packet_id']) for r in M.values()}==set(G)==set(C)
 for tid,t in T.items():
  pid=int(M[tid]['packet_id']);g=G[pid];c=C[pid]
  for k in ('source','destination','generation_cycle'):assert int(t[k])==int(g[k])==int(c[k])
  assert int(t['packet_flits'])==int(g['packet_flits'])==12
  assert int(t['generation_cycle'])<=int(g['materialization_cycle'])<=int(c['head_injection_cycle'])<=int(c['tail_arrival_cycle'])
  assert int(c['packet_latency'])==int(c['source_wait'])+int(c['network_latency'])==int(c['tail_arrival_cycle'])-int(c['generation_cycle'])
 flits=read(d/'flits.csv');alloc=read(d/'allocations.csv')
 total=Counter()
 for r in flits:total[r['event']]+=int(r['count'])
 assert total['inject']==total['receive']==len(T)*12
 def window(lo,hi):
  selected=[r for r in C.values() if lo<=int(r['generation_cycle'])<hi];assert selected
  result={'generation_start':lo,'generation_end':hi,'packets':len(selected)}
  for k in ('packet_latency','source_wait','network_latency'):
   v=sorted(int(r[k]) for r in selected)
   result[k+'_mean']=statistics.mean(v)
   result[k+'_p95']=v[math.ceil(.95*len(v))-1];result[k+'_p99']=v[math.ceil(.99*len(v))-1];result[k+'_max']=v[-1]
  count=Counter();before=Counter();after=Counter()
  for r in flits:
   b=int(r['block_start']);n=int(r['count']);event=r['event']
   if lo<=b<hi:count[event]+=n
   if b<lo:before[event]+=n
   if b<hi:after[event]+=n
  ns=before['inject']-before['receive'];ne=after['inject']-after['receive']
  assert ns>=0 and ne>=0 and ne-ns==count['inject']-count['receive']
  result.update(offered_flits_per_node_cycle=len(selected)*12/((hi-lo)*16),injected_flits_per_node_cycle=count['inject']/((hi-lo)*16),received_flits_per_node_cycle=count['receive']/((hi-lo)*16),inflight_start=ns,inflight_end=ne)
  for label,b in [('unfinished_start',lo),('unfinished_end',hi)]:result[label]=sum(int(r['generation_cycle'])<b<=int(r['tail_arrival_cycle']) for r in C.values())
  for st in ('vc','switch'):
   counts=Counter()
   for r in alloc:
    if lo<=int(r['block_start'])<hi and r['stage']==st:counts[r['outcome']]+=int(r['count'])
   assert counts and not counts['other']
   result[st+'_attempts']=sum(counts.values())
   for k,v in counts.items():result[st+'_'+k+'_fraction']=v/sum(counts.values())
  return result
 windows=[window(start,end)]+[window(lo,lo+50000) for lo in range(start,end,50000)]
 # Preserve each location's measured occupancy histogram; each summary repeats per bin.
 hist=defaultdict(Counter);block_counts=Counter();block_sum=Counter();expect={}
 with (d/'occupancy.csv').open() as f:
  for r in csv.DictReader(f):
   r={k:int(v) for k,v in r.items()}
   if not start<=r['first_cycle']<end:continue
   assert r['last_cycle']<end
   loc=(r['router'],r['input'],r['vc']);key=loc+(r['first_cycle'],r['last_cycle'])
   assert r['occupancy']<= (32 if r['vc']==-1 else 8)
   hist[loc][r['occupancy']]+=r['cycles_at_occupancy'];block_counts[key]+=r['cycles_at_occupancy'];block_sum[key]+=r['occupancy']*r['cycles_at_occupancy']
   value=(r['samples'],r['occupancy_sum']);assert key not in expect or expect[key]==value;expect[key]=value
 for k,v in expect.items():assert v==(block_counts[k],block_sum[k])
 for loc,h in hist.items():assert sum(h.values())==end-start
 for k in expect:
  if k[2]==-1:assert block_sum[k]==sum(block_sum[(k[0],k[1],vc,k[3],k[4])] for vc in range(4))
 occ=[{'router':loc[0],'input':loc[1],'vc':loc[2],'mean':sum(n*v for n,v in h.items())/(end-start),'max':max(h),'histogram':dict(h)} for loc,h in sorted(hist.items())]
 (d/'occupancy_summary.json').write_text(json.dumps(occ,indent=2)+'\n')
 windows[0]['mean_port_occupancy']=statistics.mean(r['mean'] for r in occ if r['vc']==-1)
 (d/'window_results.json').write_text(json.dumps(windows,indent=2)+'\n')
 return windows[0]

out.mkdir(parents=True)
(out/'README.txt').write_text('Fixed baseline: 4x4 mesh, XY, 4 private VCs x 8 slots, 12-flit packets. Uniform excludes self. Independent Bernoulli packet arrivals. Seeds 1..5. Generation 0..219999; cohort 20000..219999; all cohort packets drained. 1000-cycle flit/allocation exact event counts. Four 50000-cycle subwindows retained; review stationarity, no automatic claim of convergence. Percentiles nearest rank. CI across independent seed-level metrics, not pooled packets. Switch eligible denominator means front-flit-cycle in switch-allocation stage before credit check; excludes VC/routing waiting. All modeled input ports included in mean occupancy.\n')
# Gate: reproduce an already verified short run and compare every aggregated bin.
print('Validation gate: same 7988-packet trace; no long runs until checks pass.',flush=True)
trace=root/'traffic/uniform_bernoulli_load050_seed1.csv';gate=out/'validation'
run(gate,trace,1)
assert read(gate/'packets.csv')==read(smoke/'replay_fixed_packets.csv')
assert read(gate/'map.csv')==read(smoke/'replay_fixed_map.csv')
for raw,agg,cols in [('flitcheck_fixed_events.csv','flits.csv',('event','node','head','tail')),('alloccheck_fixed_events.csv','allocations.csv',('router','input','vc','stage','outcome'))]:
 expected=Counter()
 with (smoke/raw).open() as f:
  for r in csv.DictReader(f):expected[(int(r['cycle'])//1000*1000,)+tuple(r[c] for c in cols)]+=1
 actual=Counter()
 for r in read(gate/agg):actual[(int(r['block_start']),)+tuple(r[c] for c in cols)]+=int(r['count'])
 assert actual==expected,'Aggregate validation failed: '+agg
print('PASS: every aggregate bin matches previous raw records; latency unchanged.',flush=True)
results=[]
for seed in range(1,6):
 trace=out/f'traffic_seed{seed}.csv';rng=random.Random(seed);pid=0
 with trace.open('w',newline='') as f:
  w=csv.writer(f);w.writerow(['trace_id','source','destination','generation_cycle','packet_flits'])
  for cycle in range(220000):
   for source in range(16):
    if rng.random()<0.5/12:
     dest=rng.randrange(15);dest+=dest>=source;w.writerow([pid,source,dest,cycle,12]);pid+=1
 print(f'Seed {seed}/5: {pid} packets',flush=True)
 d=out/f'seed{seed}';run(d,trace,seed)
 result=summarize(d,trace);result['seed']=seed;results.append(result)
 print('  mean latency=',result['packet_latency_mean'],'P99=',result['packet_latency_p99'],'accepted=',result['received_flits_per_node_cycle'],'unfinished=',result['unfinished_start'],result['unfinished_end'],flush=True)
 # Compress losslessly after validation; leave compact result files directly readable.
 for f in [trace]+list(d.glob('*.csv')):
  with f.open('rb') as src,gzip.open(str(f)+'.gz','wb') as dst:shutil.copyfileobj(src,dst)
  f.unlink()
 (out/'seed_results.json').write_text(json.dumps(results,indent=2)+'\n')
keys=['packet_latency_mean','packet_latency_p95','packet_latency_p99','source_wait_mean','network_latency_mean','offered_flits_per_node_cycle','received_flits_per_node_cycle','mean_port_occupancy']
summary={}
for k in keys:
 v=[r[k] for r in results];mean=statistics.mean(v);half=2.776445105*statistics.stdev(v)/math.sqrt(5)
 summary[k]={'mean_across_seeds':mean,'ci95_low':mean-half,'ci95_high':mean+half}
(out/'summary_ci95.json').write_text(json.dumps(summary,indent=2)+'\n')
print('Five seeds complete. Student-t 95% CIs (df=4); review subwindows before treating results as steady state.',flush=True)
print(json.dumps(summary,indent=2),flush=True)
print('Saved:',out,flush=True)
