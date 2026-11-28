"""Reproduce a saved v2 plan/design in a new directory (print-only unless --run)."""
import argparse,csv,json,shlex,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--experiment',required=True,help='Path below results/v2, e.g. bursty_uniform_cap/ton128_fixed')
p.add_argument('--output',type=Path,required=True)
p.add_argument('--seeds',type=int,nargs='+',help='Optional subset of archived seeds')
p.add_argument('--run',action='store_true')
a=p.parse_args();d=(ROOT/'results/v2'/a.experiment).resolve();out=a.output.resolve()
if not d.is_relative_to(ROOT/'results/v2'):p.error('Experiment must be inside results/v2')
if any(out.is_relative_to(ROOT/'results'/v) for v in ('v1','v2')):p.error('Cannot write into archived results')
if out.exists() and any(out.iterdir()):p.error('Output must be new or empty')
if not (d/'per_seed.csv').is_file():p.error('Archived per_seed.csv missing')
with (d/'per_seed.csv').open() as f:rows=list(csv.DictReader(f))
seeds=sorted({int(r['seed']) for r in rows}); chosen=a.seeds or seeds
if not set(chosen)<=set(seeds):p.error('Requested seed not present in archive')
args=[]
def add(k,v):
 if isinstance(v,list):args.extend(['--'+k,*map(str,v)])
 elif v is not None:args.extend(['--'+k,str(v)])
if (d/'plan.json').is_file():
 m=json.loads((d/'plan.json').read_text());o=m['overrides']
 script='baseline_cli.py'
 for k in ('loads','warmup','measure','segment','cycle_limit','policy','confidence','traffic','ton','duty','hotspot_node','hotspot_frac'):
  if k in m:add(k.replace('_','-'),m[k])
 for k,v in [('k',o['k']),('dimensions',o['n']),('topology',o['topology']),('vcs',o['num_vcs']),('buffer-slots',o['buf_size']),('packet-size',m['packet_size'])]:add(k,v)
 if m['policy']=='capped':add('cap',o['max_held_slots'])
 # Reconstruct the exact archived scalar base config, including timing parameters.
 cfg=out.parent/(out.name+'_base.cfg')
 cfgtext='\n'.join(f'{k} = {v};' for k,v in m['base_config'].items())+'\n'
 if a.run:
  cfg.parent.mkdir(parents=True,exist_ok=True)
  if cfg.exists() and cfg.read_text()!=cfgtext:p.error('Conflicting generated base config')
  cfg.write_text(cfgtext)
 add('config',cfg)
 allowed={'vc_allocator','sw_allocator','alloc_iters','routing_delay','vc_alloc_delay','st_prepare_delay','st_final_delay','credit_delay','wait_for_tail_credit','vc_busy_when_full','vc_prioritize_empty','vc_priority_donation','vc_shuffle_requests'}
 for k in sorted(allowed&o.keys()):add('set',f'{k}={o[k]}')
 args.extend(['--no-reuse','--no-plots'])
elif (d/'design.json').is_file():
 m=json.loads((d/'design.json').read_text());script='mixed_cli.py'
 for k in ('policy','cap','ton','duty','hotspot_sources','hotspot_dest','hot_rate','bg_rate','warmup','measure'):
  if k in m:add(k.replace('_','-'),m[k])
else:p.error('No plan.json or design.json')
add('seeds',chosen);add('output',out)
cmd=[sys.executable,str(ROOT/'scripts'/script),*args]
print(shlex.join(cmd),flush=True)
if not a.run:print('Dry run. Add --run to execute. The base config will then be reconstructed from plan.json.')
else:subprocess.run(cmd,check=True)
