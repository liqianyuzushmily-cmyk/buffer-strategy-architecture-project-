import csv,gzip,hashlib,json,math,os,random,re,shutil,statistics,subprocess,sys
from pathlib import Path
from collections import Counter,defaultdict
# Also resolve correctly when scripts are archived inside a results directory.
root=next(parent for parent in Path(__file__).resolve().parents
          if (parent/'src/project_replay.hpp').is_file())
exe=root/"src/booksim"
smoke=root/"configs"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def read(p):
 with p.open() as f:return list(csv.DictReader(f))

def unique(rows,key):
 d={int(r[key]):r for r in rows};assert len(d)==len(rows);return d

def run(d,trace,seed,exe,config,overrides,limit):
 d.mkdir(parents=True)
 cfg=d/'config.cfg';cfg.write_bytes(config.read_bytes())
 env={k:v for k,v in os.environ.items() if not k.startswith('PROJECT_')}
 for key,file in [('REPLAY_MAP','map.csv'),('PACKET_TRACE','packets.csv'),('GENERATION_TRACE','generated.csv'),('OCCUPANCY_TRACE','occupancy.csv'),('FLIT_AGGREGATE','flits.csv'),('ALLOCATION_AGGREGATE','allocations.csv')]:env['PROJECT_'+key]=str(d/file)
 env['PROJECT_REPLAY_TRACE']=str(trace);env['PROJECT_REPLAY_LIMIT']=str(limit)
 cmd=[str(exe),str(cfg),f'seed={seed}']+[f'{k}={v}' for k,v in sorted(overrides.items())]
 (d/'run_manifest.json').write_text(json.dumps({'command':cmd,'project_environment':{k:v for k,v in env.items() if k.startswith('PROJECT_')},'binary_sha256':sha(exe),'trace_sha256':sha(trace),'config_sha256':sha(cfg)},indent=2)+'\n')
 with (d/'run.log').open('w') as f:res=subprocess.run(cmd,cwd=d,env=env,stdout=f,stderr=subprocess.STDOUT)
 text=(d/'run.log').read_text()
 if res.returncode not in (0,255) or 'REPLAY COMPLETE:' not in text or 'REPLAY ERROR' in text:raise RuntimeError('Incomplete replay; inspect '+str(d/'run.log'))
 print(next(x for x in text.splitlines() if x.startswith('REPLAY COMPLETE:')),flush=True)

def summarize(d,trace,start=20000,end=220000,nodes=16,packet_size=12,vcs=4,buffer_size=32,vc_cap=8,segment=50000):
 T=unique(read(trace),'trace_id');M=unique(read(d/'map.csv'),'trace_id');G=unique(read(d/'generated.csv'),'packet_id');C=unique(read(d/'packets.csv'),'packet_id')
 assert set(T)==set(M) and len(set(int(r['packet_id']) for r in M.values()))==len(M)
 assert {int(r['packet_id']) for r in M.values()}==set(G)==set(C)
 for tid,t in T.items():
  pid=int(M[tid]['packet_id']);g=G[pid];c=C[pid]
  for k in ('source','destination','generation_cycle'):assert int(t[k])==int(g[k])==int(c[k])
  assert int(t['packet_flits'])==int(g['packet_flits'])==packet_size
  assert int(t['generation_cycle'])<=int(g['materialization_cycle'])<=int(c['head_injection_cycle'])<=int(c['tail_arrival_cycle'])
  assert int(c['packet_latency'])==int(c['source_wait'])+int(c['network_latency'])==int(c['tail_arrival_cycle'])-int(c['generation_cycle'])
 flits=read(d/'flits.csv');alloc=read(d/'allocations.csv')
 total=Counter()
 for r in flits:total[r['event']]+=int(r['count'])
 assert total['inject']==total['receive']==len(T)*packet_size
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
  result.update(offered_flits_per_node_cycle=len(selected)*packet_size/((hi-lo)*nodes),injected_flits_per_node_cycle=count['inject']/((hi-lo)*nodes),received_flits_per_node_cycle=count['receive']/((hi-lo)*nodes),inflight_start=ns,inflight_end=ne)
  for label,b in [('unfinished_start',lo),('unfinished_end',hi)]:result[label]=sum(int(r['generation_cycle'])<b<=int(r['tail_arrival_cycle']) for r in C.values())
  for st in ('vc','switch'):
   counts=Counter()
   for r in alloc:
    if lo<=int(r['block_start'])<hi and r['stage']==st:counts[r['outcome']]+=int(r['count'])
   assert counts and not counts['other']
   result[st+'_attempts']=sum(counts.values())
   for k,v in counts.items():result[st+'_'+k+'_fraction']=v/sum(counts.values())
  return result
 windows=[window(start,end)]+[window(lo,lo+segment) for lo in range(start,end,segment)]
 # Preserve each location's measured occupancy histogram; each summary repeats per bin.
 hist=defaultdict(Counter);block_counts=Counter();block_sum=Counter();expect={}
 with (d/'occupancy.csv').open() as f:
  for r in csv.DictReader(f):
   r={k:int(v) for k,v in r.items()}
   if not start<=r['first_cycle']<end:continue
   assert r['last_cycle']<end
   loc=(r['router'],r['input'],r['vc']);key=loc+(r['first_cycle'],r['last_cycle'])
   assert r['occupancy']<= (buffer_size if r['vc']==-1 else vc_cap)
   hist[loc][r['occupancy']]+=r['cycles_at_occupancy'];block_counts[key]+=r['cycles_at_occupancy'];block_sum[key]+=r['occupancy']*r['cycles_at_occupancy']
   value=(r['samples'],r['occupancy_sum']);assert key not in expect or expect[key]==value;expect[key]=value
 for k,v in expect.items():assert v==(block_counts[k],block_sum[k])
 # A finite trace can drain before the requested window ends. The remaining
 # cycles have exactly zero physical occupancy, not missing packet observations.
 log=(d/'run.log').read_text()
 matches=re.findall(r'REPLAY COMPLETE: (\d+) packets materialized and all flits retired; cycles=(\d+)',log)
 assert len(matches)==1 and int(matches[0][0])==len(T), 'Replay completion not verified'
 finished=int(matches[0][1]);observed_end=min(end,finished)
 assert observed_end>start and hist, 'No measured occupancy interval'
 idle_tail=max(0,end-finished)
 if idle_tail:
  assert max(int(r['generation_cycle']) for r in T.values())<finished
  assert max(int(r['tail_arrival_cycle']) for r in C.values())<finished
 for loc,h in hist.items():
  intervals=sorted((k[3],k[4]) for k in expect if k[:3]==loc)
  assert intervals[0][0]==start and intervals[-1][1]==observed_end-1, 'Missing occupancy interval'
  assert all(x[1]+1==y[0] for x,y in zip(intervals,intervals[1:])), 'Internal occupancy gap/overlap'
  assert sum(h.values())==observed_end-start, 'Occupancy samples missing before completion'
  if idle_tail:h[0]+=idle_tail
  assert sum(h.values())==end-start
 windows[0]['verified_idle_tail_cycles']=idle_tail
 for k in expect:
  if k[2]==-1:assert block_sum[k]==sum(block_sum[(k[0],k[1],vc,k[3],k[4])] for vc in range(vcs))
 occ=[{'router':loc[0],'input':loc[1],'vc':loc[2],'mean':sum(n*v for n,v in h.items())/(end-start),'max':max(h),'histogram':dict(h)} for loc,h in sorted(hist.items())]
 (d/'occupancy_summary.json').write_text(json.dumps(occ,indent=2)+'\n')
 windows[0]['mean_port_occupancy']=statistics.mean(r['mean'] for r in occ if r['vc']==-1)
 (d/'window_results.json').write_text(json.dumps(windows,indent=2)+'\n')
 return windows[0]

def completed_raw_run(d,trace,exe,config,seed,overrides,limit):
 """Reuse a finished simulator run only when all raw inputs and parameters match."""
 names=('run.log','run_manifest.json','map.csv','packets.csv','generated.csv','flits.csv','allocations.csv','occupancy.csv')
 if not trace.is_file() or not all((d/n).is_file() for n in names):return False
 m=json.loads((d/'run_manifest.json').read_text())
 expected=[str(exe),str(d/'config.cfg'),f'seed={seed}']+[f'{k}={v}' for k,v in sorted(overrides.items())]
 if m['command']!=expected or m['binary_sha256']!=sha(exe) or m['config_sha256']!=sha(config) or m['trace_sha256']!=sha(trace):return False
 if m['project_environment'].get('PROJECT_REPLAY_LIMIT')!=str(limit):return False
 log=(d/'run.log').read_text()
 return bool(re.search(r'REPLAY COMPLETE: \d+ packets materialized and all flits retired; cycles=\d+',log)) and 'REPLAY ERROR' not in log
