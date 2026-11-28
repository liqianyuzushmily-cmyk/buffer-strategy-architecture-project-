"""Combine existing results only. Never invokes BookSim."""
import argparse,csv,json,hashlib,math,statistics
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from scipy.stats import t
ROOT=Path('/Users/qianli/Desktop/booksim2-master/result/architecture_project/baseline_fixed')
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--baseline',type=Path,default=ROOT/'baseline_curve_cli')
p.add_argument('--probe',type=Path,default=ROOT/'high_load_probe_seed1')
p.add_argument('--output',type=Path,default=ROOT/'combined_overview')
a=p.parse_args()
def read(p):
 with p.open() as f:return list(csv.DictReader(f))
def ci(v):
 m=statistics.mean(v)
 if len(v)<2:return m,None,None
 h=float(t.ppf(.975,len(v)-1))*statistics.stdev(v)/math.sqrt(len(v))
 return m,m-h,m+h
base=read(a.baseline/'per_seed.csv');high=read(a.probe/'summary.csv');parts=read(a.probe/'subwindows.csv')
lowplan=json.loads((a.baseline/'plan.json').read_text());hiplan=json.loads((a.probe/'plan.json').read_text())
assert lowplan['binary_sha256']==hiplan['binary_sha256']
assert lowplan['config_sha256']==hiplan['config_sha256']
assert lowplan['nodes']==16 and lowplan['policy']=='fixed'
assert lowplan['overrides']['k']==4 and lowplan['overrides']['n']==2
assert lowplan['overrides']['topology']=='mesh' and lowplan['overrides']['buf_size']==32 and lowplan['overrides']['num_vcs']==4
merged=[]
for load in sorted({float(r['target_load']) for r in base}):
 rs=[r for r in base if float(r['target_load'])==load]
 assert len({r['seed'] for r in rs})==len(rs)
 rx=ci([float(r['received_flits_per_node_cycle']) for r in rs])
 growth=ci([(float(r['unfinished_end'])-float(r['unfinished_start']))/(16*(int(r['generation_end'])-int(r['generation_start']))) for r in rs])
 merged.append(dict(target_load=load,data_group='multi_seed_baseline',n_seeds=len(rs),warmup_cycles=lowplan['warmup'],measurement_cycles=lowplan['measure'],offered_mean=statistics.mean(float(r['offered_flits_per_node_cycle']) for r in rs),received_mean=rx[0],received_ci95_low=rx[1],received_ci95_high=rx[2],backlog_growth_packets_per_node_cycle=growth[0],backlog_growth_ci95_low=growth[1],backlog_growth_ci95_high=growth[2],mean_packet_latency_cycles=statistics.mean(float(r['packet_latency_mean']) for r in rs),mean_seed_p99_cycles=statistics.mean(float(r['packet_latency_p99']) for r in rs),screen='see baseline stability_checks.csv'))
for r in high:
 assert r['simulation_status'] in ('completed','drain_limit_reached') and r.get('received') not in ('',None),'Invalid probe point; review before merging'
 duration=int(r['end'])-int(r['start'])
 merged.append(dict(target_load=float(r['target_load']),data_group='single_seed_probe',n_seeds=1,warmup_cycles=int(r['start']),measurement_cycles=duration,offered_mean=float(r['offered']),received_mean=float(r['received']),received_ci95_low=None,received_ci95_high=None,backlog_growth_packets_per_node_cycle=float(r['unfinished_growth'])/(16*duration),backlog_growth_ci95_low=None,backlog_growth_ci95_high=None,mean_packet_latency_cycles=None,mean_seed_p99_cycles=None,screen=r['screen']))
merged.sort(key=lambda r:r['target_load']);assert len({r['target_load'] for r in merged})==len(merged)
a.output.mkdir(parents=True,exist_ok=True)
with (a.output/'combined_data.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(merged[0]));w.writeheader();w.writerows(merged)
low=[r for r in merged if r['data_group']=='multi_seed_baseline'];hi=[r for r in merged if r['data_group']=='single_seed_probe']
plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False})
fig,ax=plt.subplots(1,2,figsize=(12,4.8))
for axes,key,label in [(ax[0],'received_mean','Received rate (flits/node/cycle)'),(ax[1],'backlog_growth_packets_per_node_cycle','Backlog growth (packets/node/cycle)')]:
 stem='received' if axes is ax[0] else 'backlog_growth'
 x=[r['target_load'] for r in low];y=[r[key] for r in low]
 err=[[r[key]-r[stem+'_ci95_low'] for r in low],[r[stem+'_ci95_high']-r[key] for r in low]]
 axes.errorbar(x,y,yerr=err,fmt='o-',color='#1764ab',capsize=3,label='Baseline: 5 seeds, 200k cycles, 95% CI')
 axes.plot([r['target_load'] for r in hi],[r[key] for r in hi],'s--',color='#c66b15',label='Probe: 1 seed, 50k cycles, no CI')
 axes.set_xlabel('Target offered load (flits/node/cycle)');axes.set_ylabel(label);axes.grid(alpha=.22);axes.legend(fontsize=8)
ax[0].plot([r['target_load'] for r in merged],[r['offered_mean'] for r in merged],':',color='gray',label='Measured generated rate');ax[0].legend(fontsize=8)
ax[0].set_title('Throughput across the tested load range')
ax[1].axhline(0,color='gray',lw=.7);ax[1].set_title('Positive growth means accumulating unfinished packets')
fig.suptitle('Fixed-buffer 4x4 XY mesh: combined baseline and high-load probe\nDifferent sample sizes and measurement durations are retained explicitly',fontsize=12)
fig.tight_layout()
for ext in ('png','pdf'):fig.savefig(a.output/f'combined_overview.{ext}',dpi=200,bbox_inches='tight',facecolor='white')
plt.close(fig)
fig,ax=plt.subplots(figsize=(8,5))
for load in sorted({float(r['target_load']) for r in parts}):
 rs=sorted((r for r in parts if float(r['target_load'])==load),key=lambda r:int(r['start']))
 x=[int(rs[0]['start'])]+[int(r['end']) for r in rs];y=[int(rs[0]['unfinished_start'])]+[int(r['unfinished_end']) for r in rs]
 ax.plot(x,y,'o-',label=f'Load {load:g}')
ax.set(xlabel='Simulation cycle',ylabel='Generated but unfinished packets',title='High-load backlog during measurement\nSingle seed; source waiting included; drain excluded')
ax.legend();ax.grid(alpha=.22);fig.tight_layout()
for ext in ('png','pdf'):fig.savefig(a.output/f'high_load_backlog.{ext}',dpi=200,bbox_inches='tight',facecolor='white')
plt.close(fig)
meta={'input_sha256':{str(path):hashlib.sha256(path.read_bytes()).hexdigest() for path in (a.baseline/'per_seed.csv',a.baseline/'plan.json',a.probe/'summary.csv',a.probe/'subwindows.csv',a.probe/'plan.json')},'notes':['No new simulation.','Baseline: 5 seeds with 200000 measurement cycles each; probe: single seed with 50000 measurement cycles.','95% Student-t CI only for multi-seed baseline.','Backlog growth normalized by nodes and measurement cycles for comparison.','Missing latency/CI values for probe are intentionally blank, not zero.','No precise saturation threshold estimated.','Baseline latency plot remains in baseline_curve_cli/figures/baseline_performance.png.']}
(a.output/'metadata.json').write_text(json.dumps(meta,indent=2)+'\n')
print('Saved figures and combined data to:',a.output)
