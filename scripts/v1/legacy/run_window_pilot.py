import csv,hashlib,json,os,random,subprocess,sys
from pathlib import Path
root=Path('/Users/qianli/Desktop/booksim2-master/result/architecture_project')
exe=root/'simulator/src/booksim'
smoke=root/'baseline_fixed/smoke_test/smoke.cfg'
out=root/'baseline_fixed/pilot_window20k_seed1'
if out.exists():raise SystemExit('Output already exists; stop to avoid overwriting: '+str(out))
assert exe.is_file() and smoke.is_file()
out.mkdir(parents=True)
config=out/'pilot.cfg';config.write_bytes(smoke.read_bytes())
trace=out/'traffic.csv';rng=random.Random(1);count=0
with trace.open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['trace_id','source','destination','generation_cycle','packet_flits'])
 for cycle in range(40000):
  for source in range(16):
   if rng.random()<0.5/12:
    dest=rng.randrange(15);dest+=dest>=source
    w.writerow([count,source,dest,cycle,12]);count+=1
manifest={'purpose':'one-seed longer-window diagnostic, not formal multi-seed baseline',
 'warmup_cycles':20000,'measurement_cycles':20000,'nodes':16,'seed':1,
 'target_flits_per_node_cycle':0.5,'packets':count,
 'trace_sha256':hashlib.sha256(trace.read_bytes()).hexdigest(),
 'binary_sha256':hashlib.sha256(exe.read_bytes()).hexdigest(),
 'config_sha256':hashlib.sha256(config.read_bytes()).hexdigest(),
 'eligibility_definition':'front flit entered switch-allocation stage before credit test; excludes route/VC-allocation waits',
 'eligibility_assumptions':{'sw_alloc_delay':1,'speculative':0,'hold_switch_for_packet':0,'input_speedup':1,'output_speedup':1,'internal_speedup':1.0,'output_buffer_size':-1}}
(out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
print('Output:',out,flush=True);print('Trace packets:',count,flush=True)
for policy in ('fixed','shared'):
 env=os.environ.copy()
 for k in list(env):
  if k.startswith('PROJECT_'):del env[k]
 env.update({'PROJECT_REPLAY_TRACE':str(trace),'PROJECT_REPLAY_MAP':str(out/f'replay_{policy}_map.csv'),
 'PROJECT_PACKET_TRACE':str(out/f'replay_{policy}_packets.csv'),
 'PROJECT_GENERATION_TRACE':str(out/f'replay_{policy}_generated.csv'),
 'PROJECT_OCCUPANCY_TRACE':str(out/f'replay_{policy}_occupancy.csv'),
 'PROJECT_FLIT_TRACE':str(out/f'flitcheck_{policy}_events.csv'),
 'PROJECT_ALLOCATION_TRACE':str(out/f'alloccheck_{policy}_events.csv')})
 cmd=[str(exe),str(config),'seed=1','buf_size=32','sw_alloc_delay=1','speculative=0',
 'hold_switch_for_packet=0','input_speedup=1','output_speedup=1','internal_speedup=1.0','output_buffer_size=-1',
 'buffer_policy='+('private' if policy=='fixed' else 'shared')]
 if policy=='shared':cmd.append('private_buf_size=0')
 log=out/f'{policy}.log'
 print('Running',policy,'(all metrics in one run)...',flush=True)
 with log.open('w') as f:
  result=subprocess.run(cmd,cwd=out,env=env,stdout=f,stderr=subprocess.STDOUT)
 text=log.read_text()
 expected=f'REPLAY COMPLETE: {count} packets materialized and all flits retired;'
 if result.returncode not in (0,255) or expected not in text or 'REPLAY ERROR' in text:
  raise SystemExit(f'{policy} failed/incomplete: inspect {log}; exit={result.returncode}')
 # Compatibility aliases for analyzer; one physical copy of each file.
 for prefix in ('flitcheck','alloccheck'):
  for kind in ('map','packets'):
   os.link(out/f'replay_{policy}_{kind}.csv',out/f'{prefix}_{policy}_{kind}.csv')
 print(next(line for line in text.splitlines() if line.startswith('REPLAY COMPLETE:')),flush=True)
analysis=Path(__file__).with_name('analyze_replay_window.py')
for start,end,label in [(20000,40000,'window20k'),(20000,30000,'measurement_first_half'),(30000,40000,'measurement_second_half')]:
 print('Analyzing',label,flush=True)
 with (out/f'{label}_analysis.log').open('w') as f:
  subprocess.run([sys.executable,str(analysis),'--input-dir',str(out),'--trace',str(trace),
   '--output-dir',str(out/label),'--start',str(start),'--end',str(end)],stdout=f,stderr=subprocess.STDOUT,check=True)
 with (out/label/'window_summary.csv').open() as f:
  for row in csv.DictReader(f):
   print(label,row['policy'],'mean latency=',row['mean_total_cycles'],'P99=',row['p99_total_cycles'],
         'offered=',row['offered_flits_per_node_cycle'],'received=',row['received_flits_per_node_cycle'],
         'unfinished start/end=',row['unfinished_at_window_start'],row['unfinished_at_window_end'],flush=True)
print('PASS: both runs and all three window analyses completed. Review half-window consistency before scaling.',flush=True)
