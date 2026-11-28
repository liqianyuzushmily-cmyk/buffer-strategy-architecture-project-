import argparse,csv,gzip,hashlib,importlib.util,json,math,os,random,re,shutil,statistics,subprocess,sys
from pathlib import Path
import cli_core as core
import traffic_gen as tg
ROOT=core.root
p=argparse.ArgumentParser(description='Configurable BookSim replay sweep. Currently uniform-no-self Bernoulli, fixed-size packets; mesh/torus dimension-order routing. All time windows aligned to 1000-cycle aggregate blocks.',formatter_class=argparse.ArgumentDefaultsHelpFormatter)
p.add_argument('--loads',nargs='+',type=float,default=[.05,.1,.2,.3,.4,.5],help='Target flits/node/cycle')
p.add_argument('--seeds',nargs='+',type=int,default=[1,2,3,4,5])
p.add_argument('--warmup',type=int,default=20000)
p.add_argument('--measure',type=int,default=200000)
p.add_argument('--segment',type=int,default=50000,help='Subwindow size, must divide measure')
p.add_argument('--cycle-limit',type=int,default=2000000,help='Total execution cap including drain')
p.add_argument('--k',type=int,default=4,help='Routers per dimension')
p.add_argument('--dimensions',type=int,default=2)
p.add_argument('--topology',choices=['mesh','torus'],default='mesh')
p.add_argument('--vcs',type=int,default=4)
p.add_argument('--buffer-slots',type=int,default=32,help='Total slots per input port')
p.add_argument('--policy',choices=['fixed','shared','capped'],default='fixed')
p.add_argument('--cap',type=int,help='Per-VC cap for capped sharing')
p.add_argument('--packet-size',type=int,default=12,help='Current compiled replay requires 12; other sizes fail preflight')
p.add_argument('--traffic',choices=['bernoulli','onoff','hotspot'],default='bernoulli',help='Traffic mode: Bernoulli uniform baseline, ON/OFF bursty uniform, or ON/OFF bursty hotspot')
p.add_argument('--ton',type=int,help='Mean ON duration (geometric) for onoff/hotspot traffic')
p.add_argument('--duty',type=float,default=0.5,help='ON duty-cycle fraction for onoff/hotspot traffic')
p.add_argument('--hotspot-node',type=int,default=5,help='Hotspot destination node for hotspot traffic')
p.add_argument('--hotspot-frac',type=float,default=0.20,help='Total fraction of generated packets destined to the hotspot node (0.20 means 20 percent)')
p.add_argument('--set',action='append',default=[],metavar='KEY=VALUE',help='Override supported router timing/arbitration parameters; see --list-overrides')
p.add_argument('--list-overrides',action='store_true')
p.add_argument('--simulator',type=Path,default=core.exe)
p.add_argument('--config',type=Path,default=core.smoke/'smoke.cfg',help='Scalar BookSim base config; managed replay settings override its values')
p.add_argument('--output',type=Path,default=ROOT/'results/reruns/v2/baseline_curve')
p.add_argument('--reuse-050',type=Path,default=ROOT/'results/v1/baseline_fixed/bernoulli_uniform_5seeds_load050',help='Auto-reuse only if current experiment exactly matches the validated 0.50 point')
p.add_argument('--no-reuse',action='store_true')
p.add_argument('--confidence',type=float,default=.95)
p.add_argument('--no-compress',action='store_true')
p.add_argument('--no-plots',action='store_true')
p.add_argument('--plot-only',action='store_true')
p.add_argument('--dry-run',action='store_true',help='Validate and display plan without writing files or simulating')
a=p.parse_args()
a.output=a.output.resolve()
if any(a.output.is_relative_to(ROOT / "results" / v) for v in ("v1","v2")):
 p.error("Historical results are read-only; choose results/reruns")
allowed={'vc_allocator':str,'sw_allocator':str,'alloc_iters':int,'routing_delay':int,'vc_alloc_delay':int,'st_prepare_delay':int,'st_final_delay':int,'credit_delay':int,'wait_for_tail_credit':int,'vc_busy_when_full':int,'vc_prioritize_empty':int,'vc_priority_donation':int,'vc_shuffle_requests':int}
if a.list_overrides:
 print('\n'.join(sorted(allowed)));raise SystemExit

def require(ok,message):
 if not ok:p.error(message)
require(a.loads and len(set(a.loads))==len(a.loads) and all(math.isfinite(x) and 0<x<=1 for x in a.loads),'loads must be unique finite values in (0,1]')
require(len(set(a.seeds))==len(a.seeds) and all(0<=x<2147483647 for x in a.seeds),'seeds must be unique nonnegative 32-bit integers')
require(a.warmup>=0 and a.measure>0 and a.segment>0 and all(x%1000==0 for x in (a.warmup,a.measure,a.segment)) and a.measure%a.segment==0,'warmup/measure/segment must align to 1000 cycles; segment must divide measure')
require(a.warmup+a.measure<a.cycle_limit<=100000000,'cycle-limit must exceed warmup+measure and be <=100000000')
require(a.k>=2 and a.dimensions>=1 and a.k**a.dimensions>=2,'invalid mesh/torus size')
require(a.vcs>0 and a.buffer_slots>0,'vcs and buffer-slots must be positive')
require(a.policy!='fixed' or a.buffer_slots%a.vcs==0,'fixed buffer budget must divide evenly among VCs')
require(a.topology!='torus' or a.vcs>=2,'torus dimension-order routing needs at least two VCs')
require(a.packet_size==12,'this replay binary was validated for 12-flit packets only; changing packet size requires a replay-reader patch and validation')
require((a.policy=='capped' and a.cap is not None and 0<a.cap<=a.buffer_slots) or (a.policy!='capped' and a.cap is None),'use --cap only with --policy capped, with 0 < cap <= buffer-slots')
require(a.traffic=='bernoulli' or (a.ton is not None and a.ton>=1),'--ton is required and must be >=1 for onoff/hotspot traffic')
require(a.traffic=='bernoulli' or 0<a.duty<1,'--duty must be in (0,1) for onoff/hotspot traffic')
require(a.traffic!='hotspot' or (0<=a.hotspot_node<a.k**a.dimensions and 0<a.hotspot_frac<1),'hotspot-node must be a valid node and hotspot-frac in (0,1)')
require(0<a.confidence<1,'confidence must be between 0 and 1')
require(a.simulator.is_file() and os.access(a.simulator,os.X_OK),'simulator must exist and be executable')
require(a.config.is_file(),'config does not exist')
# Parse scalar config to reject settings that invalidate this analysis.
text=re.sub(r'/\*.*?\*/','',a.config.read_text(),flags=re.S);text=re.sub(r'//[^\n]*','',text)
config={}
for statement in text.split(';'):
 if not statement.strip():continue
 m=re.fullmatch(r'\s*(\w+)\s*=\s*([^;{}]+?)\s*',statement)
 require(m is not None,'only scalar KEY=VALUE; base config entries supported')
 config[m[1]]=m[2].strip().strip('"')
managed={'topology':a.topology,'k':a.k,'n':a.dimensions,'router':'iq','routing_function':'dim_order','num_vcs':a.vcs,'buf_size':a.buffer_slots,'vc_buf_size':a.buffer_slots//a.vcs if a.policy=='fixed' else a.buffer_slots,'buffer_policy':{'fixed':'private','shared':'shared','capped':'limited'}[a.policy],'private_buf_size':0,'max_held_slots':a.cap if a.cap else a.buffer_slots,'packet_size':a.packet_size,'classes':1,'subnets':1,'sim_count':1,'sim_type':'latency','include_queuing':1,'use_read_write':0,'measure_stats':1,'traffic':'uniform','injection_process':'bernoulli','injection_rate_uses_flits':1,'speculative':0,'hold_switch_for_packet':0,'sw_alloc_delay':1,'input_speedup':1,'output_speedup':1,'internal_speedup':'1.0','output_buffer_size':-1,'noq':0}
extra={}
for entry in a.set:
 require('=' in entry,'--set requires KEY=VALUE');key,value=entry.split('=',1)
 require(key in allowed,'unsupported --set key '+key+'; use --list-overrides')
 require(key not in extra,'duplicate override '+key)
 try:parsed=allowed[key](value)
 except ValueError:p.error('invalid value for '+key)
 require(bool(re.fullmatch(r'[A-Za-z0-9_]+',value)) if allowed[key] is str else parsed>=0,'invalid override value')
 if key in ('vc_alloc_delay','alloc_iters'):require(parsed>=1,key+' must be at least 1')
 if key in ('wait_for_tail_credit','vc_busy_when_full','vc_prioritize_empty','vc_priority_donation','vc_shuffle_requests'):require(parsed in (0,1),key+' must be 0 or 1')
 extra[key]=parsed
managed.update(extra)
# Do not silently accept unsupported non-default instrumentation settings from config.
for key,wanted in {'speculative':0,'hold_switch_for_packet':0,'sw_alloc_delay':1,'input_speedup':1,'output_speedup':1,'internal_speedup':1.0,'output_buffer_size':-1,'classes':1,'subnets':1,'sim_count':1,'use_read_write':0,'noq':0}.items():
 if key in config:require(float(config[key])==wanted,f'base config {key}={config[key]} unsupported by current instrumentation')
require('packet_size_rate' not in config,'variable packet size rates unsupported')
# Registered field types verified against local simulator source, including managed options.
source=a.simulator.parent/'booksim_config.cpp'
require(source.is_file(),'simulator source booksim_config.cpp needed for option validation')
registry=source.read_text()
known=set(re.findall(r'_\w+_map\["([^"]+)"\]',registry))|set(re.findall(r'AddStrField\(\s*"([^"]+)"',registry))
require(not (set(managed)|set(config))-known,'unknown config fields: '+str((set(managed)|set(config))-known))
nodes=a.k**a.dimensions;bh=core.sha(a.simulator);ch=core.sha(a.config);reuse={}
if not a.no_reuse and .5 in a.loads and a.reuse_050.is_dir():
 matching=(a.k==4 and a.dimensions==2 and a.topology=='mesh' and a.vcs==4 and a.buffer_slots==32 and a.policy=='fixed' and a.warmup==20000 and a.measure==200000 and a.segment==50000 and not extra and a.traffic=='bernoulli')
 if matching:
  for seed in a.seeds:
   d=a.reuse_050/f'seed{seed}';mp=d/'run_manifest.json'
   if not mp.is_file():continue
   m=json.loads(mp.read_text())
   if m['binary_sha256']==bh and m['config_sha256']==ch and (d/'window_results.json').is_file() and (a.reuse_050/f'traffic_seed{seed}.csv.gz').is_file():reuse[seed]=str(d)
plan={'version':1,'loads':a.loads,'seeds':a.seeds,'warmup':a.warmup,'measure':a.measure,'segment':a.segment,'cycle_limit':a.cycle_limit,'nodes':nodes,'packet_size':a.packet_size,'policy':a.policy,'overrides':managed,'base_config':config,'binary_sha256':bh,'config_sha256':ch,'reuse_050':{str(k):v for k,v in reuse.items()},'confidence':a.confidence,'compress':not a.no_compress,'plots':not a.no_plots,'traffic':a.traffic,'ton':a.ton,'duty':a.duty,'hotspot_node':a.hotspot_node,'hotspot_frac':a.hotspot_frac}
print(json.dumps(plan,indent=2))
print('New simulations:',len(a.loads)*len(a.seeds)-len(reuse),'Reused:',len(reuse),'Output:',a.output,flush=True)
if a.dry_run:raise SystemExit
if len(a.seeds)>1 and importlib.util.find_spec('scipy') is None:raise SystemExit('Install scipy in the analysis venv for confidence intervals with arbitrary seed count.')
if not a.no_plots and importlib.util.find_spec('matplotlib') is None:raise SystemExit('Install matplotlib in the analysis venv.')
a.output.mkdir(parents=True,exist_ok=True);pf=a.output/'plan.json'
if pf.exists():require(json.loads(pf.read_text())==plan,'existing output has a different plan; choose a new --output')
else:pf.write_text(json.dumps(plan,indent=2)+'\n')
for name in ('baseline_cli.py','cli_core.py','plot_cli.py','traffic_gen.py'):
 src=Path(__file__).with_name(name);dst=a.output/name
 if dst.exists() and dst.read_bytes()!=src.read_bytes():
  # Explicit migration for the verified idle-tail fix; retain old snapshots.
  previous={'cli_core.py': 'f5be4dff0d3d023e7f7d269425a7df1d7316d37c4b5fabbc395028599c16f3bf', 'baseline_cli.py': 'e3268db3a4c056a5d02ae10c1399dbfdcb7fcff8a913db41b3d84d92396ed61c'}
  require(name in previous and core.sha(dst)==previous[name],'unrecognized script change; inspect before resuming')
  archive=a.output/'script_history';archive.mkdir(exist_ok=True)
  saved=archive/(name+'.'+core.sha(dst)[:12]);shutil.copy2(dst,saved)
  shutil.copy2(src,dst)
 elif not dst.exists():shutil.copy2(src,dst)

def compress_file(path):
 if not path.exists():return
 tmp=Path(str(path)+'.gz.tmp');dest=Path(str(path)+'.gz')
 with path.open('rb') as src,gzip.open(tmp,'wb') as dst:shutil.copyfileobj(src,dst)
 os.replace(tmp,dest);path.unlink()

def csvwrite(path,rows):
 keys=list(dict.fromkeys(k for r in rows for k in r))
 with path.open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)

results=[];subs=[];checks=[]
for load in a.loads:
 label='load_'+repr(load).replace('.','p')
 for seed in a.seeds:
  if load==.5 and seed in reuse:
   d=Path(reuse[seed]);windows=json.loads((d/'window_results.json').read_text());result=windows[0]
   print('Reusing',load,seed,flush=True)
  else:
   parent=a.output/label;d=parent/f'seed{seed}';trace=parent/f'traffic_seed{seed}.csv';done=d/'complete.json'
   if done.exists():
    result=json.loads(done.read_text());windows=json.loads((d/'window_results.json').read_text());print('Resume: skip',load,seed,flush=True)
   else:
    require(not a.plot_only,f'missing result for load {load}, seed {seed}')
    parent.mkdir(parents=True,exist_ok=True)
    overrides=dict(managed,injection_rate=repr(load))
    if core.completed_raw_run(d,trace,a.simulator,a.config,seed,overrides,a.cycle_limit):
     print('Resume: analyze completed run without rerunning',load,seed,flush=True)
    else:
     if d.exists():
      j=1
      while d.with_name(d.name+f'_incomplete{j}').exists():j+=1
      d.rename(d.with_name(d.name+f'_incomplete{j}'))
     gen_kwargs=dict(nodes=nodes,load=load,packet_size=a.packet_size,warmup=a.warmup,measure=a.measure,seed=seed)
     if a.traffic=='onoff':
      gen_kwargs.update(ton=a.ton,duty=a.duty)
     elif a.traffic=='hotspot':
      gen_kwargs.update(ton=a.ton,duty=a.duty,hotspot_node=a.hotspot_node,hot_prob=a.hotspot_frac)
     count=tg.generate(a.traffic,trace,**gen_kwargs)
     require(count>0,'empty trace; increase duration or load')
     print('Running',load,'seed',seed,'packets',count,flush=True)
     core.run(d,trace,seed,a.simulator,a.config,overrides,a.cycle_limit)
    cap=a.buffer_slots//a.vcs if a.policy=='fixed' else (a.cap if a.policy=='capped' else a.buffer_slots)
    result=core.summarize(d,trace,a.warmup,a.warmup+a.measure,nodes,a.packet_size,a.vcs,a.buffer_slots,cap,a.segment)
    windows=json.loads((d/'window_results.json').read_text())
    if not a.no_compress:
     for file in [trace]+list(d.glob('*.csv')):compress_file(file)
    done.write_text(json.dumps(result,indent=2)+'\n')
  results.append(dict(result,target_load=load,seed=seed,result_directory=str(d)))
  for w in windows[1:]:subs.append(dict(w,target_load=load,seed=seed))
  chunks=windows[1:];lat=[w['packet_latency_mean'] for w in chunks];back=[chunks[0]['unfinished_start']]+[w['unfinished_end'] for w in chunks]
  flags=[]
  if len(chunks)>=2 and all(y>x for x,y in zip(back,back[1:])):flags.append('backlog_increases_each_boundary')
  if len(chunks)>=2 and lat[-1]>1.2*lat[0]:flags.append('last_segment_latency_over_120pct_first')
  if result['received_flits_per_node_cycle']<.98*result['offered_flits_per_node_cycle']:flags.append('receive_below_98pct_offer')
  checks.append({'target_load':load,'seed':seed,'review_flags':';'.join(flags) or 'none','segment_mean_latency':json.dumps(lat),'unfinished_boundaries':json.dumps(back)})
  csvwrite(a.output/'per_seed.csv',results)
csvwrite(a.output/'subwindows.csv',subs);csvwrite(a.output/'stability_checks.csv',checks)
metrics=['packet_latency_mean','packet_latency_p95','packet_latency_p99','packet_latency_max','source_wait_mean','network_latency_mean','offered_flits_per_node_cycle','injected_flits_per_node_cycle','received_flits_per_node_cycle','mean_port_occupancy','switch_credit_full_fraction','switch_credit_policy_limit_fraction','switch_switch_arbitration_fraction','vc_vc_unavailable_fraction','vc_vc_arbitration_fraction']
summary=[]
if len(a.seeds)>1:
 from scipy.stats import t
 critical=float(t.ppf((1+a.confidence)/2,len(a.seeds)-1))
for load in a.loads:
 rs=[r for r in results if r['target_load']==load]
 for metric in metrics:
  vals=[r.get(metric,0) for r in rs];mean=statistics.mean(vals)
  half=critical*statistics.stdev(vals)/math.sqrt(len(vals)) if len(vals)>1 else None
  summary.append({'target_load':load,'metric':metric,'n_seeds':len(vals),'confidence':a.confidence if half is not None else '', 'mean':mean,'ci_low':mean-half if half is not None else '', 'ci_high':mean+half if half is not None else ''})
csvwrite(a.output/'summary_ci.csv',summary)
(a.output/'README.txt').write_text('Configuration and assumptions: plan.json. Input is externally generated by traffic_gen.py (mode and params in plan.json: bernoulli=uniform-no-self, onoff=ON/OFF bursty uniform, hotspot=ON/OFF bursty hotspot), one fixed-size class. Latency cohort uses nominal generation in [warmup,warmup+measure), includes full drain. Packet/flit rates use the fixed window, not drain. Percentiles nearest rank; CI across seed-level statistics; single seed has NO CI. Histogram occupancy includes all modeled ports. Switch denominator is completed attempts = eligible front-flit cycles in switch-allocation stage BEFORE credit check for configured 1-cycle non-speculative unit-speed pipeline; excludes route/VC allocation waits. Subwindow flags are heuristics, not proof of steady state. Topology/VC/buffer variants need their own pilot validation. No saturation claim.\n')
if not a.no_plots:subprocess.run([sys.executable,str(Path(__file__).with_name('plot_cli.py')),str(a.output)],check=True)
print('COMPLETE:',a.output,'Review flags:',sum(r['review_flags']!='none' for r in checks),flush=True)
