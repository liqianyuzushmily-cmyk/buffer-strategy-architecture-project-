"""Fixed-buffer high-load diagnostic. No steady-state latency is claimed."""
import argparse,csv,gzip,hashlib,json,math,os,random,re,shutil,subprocess,sys
from collections import Counter
from pathlib import Path
ROOT=Path('/Users/qianli/Desktop/booksim2-master/result/architecture_project')

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def writecsv(path,rows):
 keys=list(dict.fromkeys(k for r in rows for k in r))
 with path.open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)
def rows(path):
 opener=gzip.open if path.suffix=='.gz' else open
 with opener(path,'rt',newline='') as f:yield from csv.DictReader(f)
def existing(path):return path if path.exists() else Path(str(path)+'.gz')

def analyze(trace,events,warmup,measure,segment,nodes=16,packet_size=12):
 end=warmup+measure;arrivals=Counter();trace_count=0
 for r in rows(trace):
  t=int(r['generation_cycle']);assert 0<=t<end
  assert int(r['packet_flits'])==packet_size
  arrivals[t//1000*1000]+=1;trace_count+=1
 flits=Counter();tails=Counter();seen=set()
 for r in rows(events):
  b=int(r['block_start']);n=int(r['count']);key=(b,r['event'],int(r['node']),int(r['head']),int(r['tail']))
  assert key not in seen;seen.add(key)
  assert b%1000==0 and n>0 and r['event'] in ('inject','receive') and 0<=int(r['node'])<nodes
  flits[b,r['event']]+=n
  if int(r['tail']):tails[b,r['event']]+=n
 def totals(before,kind):return sum(n for (b,k),n in flits.items() if b<before and k==kind)
 def done(before):return sum(n for (b,k),n in tails.items() if b<before and k=='receive')
 def born(before):return sum(n for b,n in arrivals.items() if b<before)
 def window(lo,hi):
  ni=totals(hi,'inject')-totals(lo,'inject');nr=totals(hi,'receive')-totals(lo,'receive')
  ns=totals(lo,'inject')-totals(lo,'receive');ne=totals(hi,'inject')-totals(hi,'receive')
  bs=born(lo)-done(lo);be=born(hi)-done(hi)
  assert min(ni,nr,ns,ne,bs,be)>=0 and ne-ns==ni-nr
  offered=(born(hi)-born(lo))*packet_size/((hi-lo)*nodes)
  return dict(start=lo,end=hi,offered=offered,injected=ni/((hi-lo)*nodes),received=nr/((hi-lo)*nodes),unfinished_start=bs,unfinished_end=be,unfinished_growth=be-bs,inflight_start=ns,inflight_end=ne)
 full=window(warmup,end);parts=[window(t,t+segment) for t in range(warmup,end,segment)]
 # These flags are deliberately diagnostics, not proofs of convergence/saturation.
 last=parts[-min(3,len(parts)):]
 deficit=1-full['received']/full['offered'] if full['offered'] else 0
 persistent=len(last)>=3 and all(r['unfinished_growth']>0 for r in last)
 full['receive_deficit_fraction']=deficit
 full['persistent_backlog_growth_last3']=persistent
 full['screen']='overload_evidence' if deficit>.02 and persistent else ('review_needed' if deficit>.01 or persistent else 'no_clear_overload_in_this_run')
 full['trace_packets']=trace_count
 return full,parts

def plot(out,summary,segments):
 import matplotlib
 matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 valid=[r for r in summary if 'received' in r]
 if not valid:return
 fig,ax=plt.subplots(1,2,figsize=(11,4.5))
 x=[r['target_load'] for r in valid]
 ax[0].plot(x,[r['offered'] for r in valid],'o--',label='Generated')
 ax[0].plot(x,[r['received'] for r in valid],'s-',label='Received')
 ax[0].set(xlabel='Target load (flits/node/cycle)',ylabel='Measured rate (flits/node/cycle)',title='Fixed-window throughput')
 for target in x:
  parts=[r for r in segments if r['target_load']==target]
  ax[1].plot([parts[0]['start']]+[r['end'] for r in parts],[parts[0]['unfinished_start']]+[r['unfinished_end'] for r in parts],marker='o',label=f'{target:g}')
 ax[1].set(xlabel='Cycle (measurement window)',ylabel='Generated but unfinished packets',title='Backlog includes source waiting')
 for a in ax:a.grid(alpha=.2);a.legend(fontsize=8)
 fig.suptitle('Fixed buffer, 4x4 mesh, uniform Bernoulli — single-seed high-load probe')
 fig.tight_layout()
 for ext in ('png','pdf'):fig.savefig(out/f'high_load_probe.{ext}',dpi=180,bbox_inches='tight')
 plt.close(fig)

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--loads',nargs='+',type=float,default=[.55,.60,.70,.80,.90,1.0])
 p.add_argument('--seed',type=int,default=1)
 p.add_argument('--warmup',type=int,default=20000)
 p.add_argument('--measure',type=int,default=50000)
 p.add_argument('--segment',type=int,default=10000)
 p.add_argument('--drain-limit',type=int,default=50000,help='Additional cycles allowed after generation stops')
 p.add_argument('--timeout',type=int,default=600,help='Wall-time cap per simulator run, seconds')
 p.add_argument('--output',type=Path,default=ROOT/'baseline_fixed/high_load_probe_seed1')
 p.add_argument('--dry-run',action='store_true')
 a=p.parse_args()
 if len(set(a.loads))!=len(a.loads) or not all(math.isfinite(x) and 0<x<=1 for x in a.loads):p.error('loads must be unique finite values in (0,1]')
 if a.warmup<0 or min(a.measure,a.segment,a.drain_limit,a.timeout)<=0 or any(x%1000 for x in (a.warmup,a.measure,a.segment,a.drain_limit)) or a.measure%a.segment:p.error('time windows must align to 1000 cycles; segment must divide measure')
 if a.measure//a.segment<3:p.error('need at least 3 measurement segments')
 if not 0<=a.seed<2147483647:p.error('seed out of range')
 exe=ROOT/'simulator/src/booksim';config=ROOT/'baseline_fixed/smoke_test/smoke.cfg'
 end=a.warmup+a.measure;limit=end+a.drain_limit
 if limit>100000000:p.error('total cycle limit exceeds supported range')
 plan=dict(loads=a.loads,seed=a.seed,warmup=a.warmup,measure=a.measure,segment=a.segment,drain_limit=a.drain_limit,timeout=a.timeout,binary_sha256=sha(exe),config_sha256=sha(config))
 print(json.dumps(plan,indent=2));print('Output:',a.output,flush=True)
 if a.dry_run:return
 import matplotlib
 a.output.mkdir(parents=True,exist_ok=True);pf=a.output/'plan.json'
 if pf.exists() and json.loads(pf.read_text())!=plan:p.error('output contains a different plan; use another --output')
 pf.write_text(json.dumps(plan,indent=2)+'\n')
 snapshot=a.output/'high_load_probe.py'
 if snapshot.exists() and snapshot.read_bytes()!=Path(__file__).read_bytes():p.error('probe script changed; use another output directory')
 if not snapshot.exists():shutil.copy2(__file__,snapshot)
 summary=[];segments=[]
 for load in a.loads:
  d=a.output/('load_'+repr(load).replace('.','p'));checkpoint=d/'result.json'
  if checkpoint.exists():
   result=json.loads(checkpoint.read_text());part=json.loads((d/'segments.json').read_text());print('Resume: skip',load,flush=True)
  else:
   if d.exists():
    i=1
    while d.with_name(d.name+f'_interrupted{i}').exists():i+=1
    d.rename(d.with_name(d.name+f'_interrupted{i}'))
   d.mkdir();trace=d/'traffic.csv';rng=random.Random(a.seed);count=0
   with trace.open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['trace_id','source','destination','generation_cycle','packet_flits'])
    for cycle in range(end):
     for source in range(16):
      if rng.random()<load/12:
       dest=rng.randrange(15);dest+=dest>=source;w.writerow([count,source,dest,cycle,12]);count+=1
   cfg=d/'config.cfg';cfg.write_bytes(config.read_bytes())
   env={k:v for k,v in os.environ.items() if not k.startswith('PROJECT_')}
   env.update(PROJECT_REPLAY_TRACE=str(trace),PROJECT_REPLAY_MAP=str(d/'map.csv'),PROJECT_FLIT_AGGREGATE=str(d/'flits.csv'),PROJECT_REPLAY_LIMIT=str(limit))
   cmd=[str(exe),str(cfg),f'seed={a.seed}',f'injection_rate={load}','buffer_policy=private','buf_size=32','num_vcs=4','vc_buf_size=8','sw_alloc_delay=1','speculative=0','hold_switch_for_packet=0','input_speedup=1','output_speedup=1','internal_speedup=1.0','output_buffer_size=-1']
   (d/'manifest.json').write_text(json.dumps({'command':cmd,'trace_sha256':sha(trace),'project_environment':{k:v for k,v in env.items() if k.startswith('PROJECT_')},'plan':plan},indent=2)+'\n')
   result={'target_load':load,'seed':a.seed};part=[]
   print('Running load',load,'packets',count,flush=True)
   try:
    with (d/'run.log').open('w') as f:run=subprocess.run(cmd,cwd=d,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=a.timeout)
    text=(d/'run.log').read_text();result['exit_code']=run.returncode
    complete=re.search(r'REPLAY COMPLETE: (\d+) packets materialized and all flits retired; cycles=(\d+)',text)
    capped='Configured cycle limit reached; incomplete replay' in text or 'Credit drain limit reached' in text
    valid_complete=bool(complete) and run.returncode in (0,255) and int(complete[1])==count and 'REPLAY ERROR' not in text
    valid_limit=capped and run.returncode==2
    if valid_complete or valid_limit:
     result['simulation_status']='completed' if valid_complete else 'drain_limit_reached'
     result['cycles_executed']=int(complete[2]) if valid_complete else limit
     # Both paths cover the measurement window; early full completion means known idle remainder.
     full,part=analyze(trace,d/'flits.csv',a.warmup,a.measure,a.segment)
     result.update(full)
     if valid_complete:
      total=Counter()
      for r in rows(d/'flits.csv'):total[r['event']]+=int(r['count'])
      assert total['inject']==total['receive']==count*12
     for r in part:r.update(target_load=load,seed=a.seed)
    else:result.update(simulation_status='simulator_error',screen='invalid_no_performance_claim')
   except subprocess.TimeoutExpired:result.update(simulation_status='wall_timeout',screen='invalid_no_performance_claim')
   except Exception as error:
    result={'target_load':load,'seed':a.seed,'simulation_status':'analysis_error','screen':'invalid_no_performance_claim','error':str(error)};part=[]
   (d/'segments.json').write_text(json.dumps(part,indent=2)+'\n')
   checkpoint.write_text(json.dumps(result,indent=2)+'\n')
   # Retain exact compressed inputs/counters even for a cycle-limited run.
   for file in d.glob('*.csv'):
    temp=Path(str(file)+'.gz.tmp');dest=Path(str(file)+'.gz')
    with file.open('rb') as src,gzip.open(temp,'wb') as dst:shutil.copyfileobj(src,dst)
    os.replace(temp,dest);file.unlink()
  summary.append(result);segments.extend(part)
  writecsv(a.output/'summary.csv',summary)
  if segments:writecsv(a.output/'subwindows.csv',segments)
  print('  status=',result['simulation_status'],'screen=',result['screen'],'received=',result.get('received'),'backlog growth=',result.get('unfinished_growth'),flush=True)
 plot(a.output,summary,segments)
 (a.output/'README.txt').write_text('Single-seed coarse high-load probe, not final saturation estimate. Fixed 4x4 XY mesh, 4 VCs x 8 slots/input, 12-flit packets. Uniform excludes self; Bernoulli arrivals generated independent of backpressure. Throughput uses only the fixed measurement window. Backlog = nominally generated packets minus received tail events, including packets not yet materialized at the source. Drain after window is excluded from all reported rates. Cycle-limited runs are analyzed only when configured limit beyond measurement window is reached with expected exit; wall timeouts and errors have no performance claim. Screen overload_evidence requires >2% receive deficit plus backlog growth in each of last 3 subwindows; this is a heuristic, not a convergence proof. No steady-state latency reported for potentially overloaded cases. Resume skips already recorded points, including errors; change output to retry with a different plan.\n')
 print('Probe finished; inspect summary.csv and subwindows.csv:',a.output,flush=True)
if __name__=='__main__':main()
