"""Plot the existing formal uniform Bernoulli results; no simulation is executed."""
import argparse,csv,json,hashlib,math,statistics
from pathlib import Path
from collections import defaultdict
import numpy as np
from scipy.stats import t
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path('/Users/qianli/Desktop/booksim2-master/result/architecture_project/baseline_fixed')
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--input',type=Path,default=ROOT/'baseline_curve_cli');p.add_argument('--output',type=Path,default=ROOT/'baseline_metric_report');a=p.parse_args()
def read(path):
 with path.open() as f:return list(csv.DictReader(f))
def write(path,rows):
 with path.open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
plan=json.loads((a.input/'plan.json').read_text())
policy_label=plan['policy'].capitalize()
if plan['policy']=='capped':
 policy_label+=f" (C={plan['overrides']['max_held_slots']})"
rs=read(a.input/'per_seed.csv');sub=read(a.input/'subwindows.csv');loads=sorted({float(r['target_load']) for r in rs});seeds=sorted({int(r['seed']) for r in rs})
assert len(seeds)>=5 and all(len([r for r in rs if float(r['target_load'])==x])==len(seeds) for x in loads)
assert all(int(r['generation_start'])==20000 and int(r['generation_end'])==220000 for r in rs)
a.output.mkdir(parents=True,exist_ok=True);figdir=a.output/'figures';figdir.mkdir(exist_ok=True)
plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False})
critical=float(t.ppf(.975,len(seeds)-1))
def value(r,k):return float(r.get(k) or 0)
def interval(values):
 mean=statistics.mean(values);half=critical*statistics.stdev(values)/math.sqrt(len(values));return mean,half
stats={}
keys=['packet_latency_mean','packet_latency_p95','packet_latency_p99','source_wait_mean','network_latency_mean','offered_flits_per_node_cycle','injected_flits_per_node_cycle','received_flits_per_node_cycle','mean_port_occupancy','switch_credit_policy_limit_fraction','switch_credit_full_fraction','switch_switch_arbitration_fraction','vc_vc_unavailable_fraction','vc_vc_arbitration_fraction']
for x in loads:
 for k in keys:stats[x,k]=interval([value(r,k) for r in rs if float(r['target_load'])==x])
def curve(ax,k,label,color,scale=1):
 y=[stats[x,k][0]*scale for x in loads];err=[stats[x,k][1]*scale for x in loads]
 ax.errorbar(loads,y,yerr=err,fmt='o-',capsize=3,label=label,color=color)
def style(ax,ylabel):
 ax.set_xlabel('Target offered load (flits/node/cycle)');ax.set_ylabel(ylabel);ax.set_xticks(loads);ax.grid(alpha=.2)
 if len(loads)>6:
  ax.set_xticklabels([f'{load:g}' for load in loads],rotation=55,ha='right',fontsize=8)
def save(fig,name,title):
 fig.suptitle(title+f'\n{policy_label} 4x4 XY mesh; uniform Bernoulli; '+str(len(seeds))+' seeds; 20k warmup + 200k measurement cycles',fontsize=11)
 fig.tight_layout(rect=(0,0,1,.92))
 for ext in ('png','pdf'):fig.savefig(figdir/f'{name}.{ext}',dpi=180,bbox_inches='tight',facecolor='white')
 plt.close(fig)
fig,ax=plt.subplots(figsize=(8,5))
for k,label,color in [('packet_latency_mean','Mean','#1764ab'),('packet_latency_p95','Mean of seed P95','#ca7800'),('packet_latency_p99','Mean of seed P99','#a33874')]:curve(ax,k,label,color)
style(ax,'Packet latency (cycles)');ax.legend();save(fig,'01_latency','Generation-window packet latency including drain — 95% confidence intervals')
fig,ax=plt.subplots(figsize=(8,5))
for k,label,color in [('packet_latency_mean','Total','#444444'),('source_wait_mean','Source waiting','#ca7800'),('network_latency_mean','Inside network','#1764ab')]:curve(ax,k,label,color)
style(ax,'Mean latency (cycles)');ax.legend();save(fig,'02_latency_components','Mean total = source waiting + network latency')
fig,axs=plt.subplots(1,2,figsize=(11,5))
for k,label,color in [('offered_flits_per_node_cycle','Generated','#777777'),('injected_flits_per_node_cycle','Injected','#ca7800'),('received_flits_per_node_cycle','Delivered','#14875e')]:curve(axs[0],k,label,color)
style(axs[0],'Rate (flits/node/cycle)');axs[0].legend();axs[0].set_title('Measured generation, injection and delivery')
for metric,label,color in [('injected_flits_per_node_cycle','Injected minus generated','#ca7800'),('received_flits_per_node_cycle','Delivered minus generated','#14875e')]:
 vals=[interval([value(r,metric)-value(r,'offered_flits_per_node_cycle') for r in rs if float(r['target_load'])==x]) for x in loads]
 axs[1].errorbar(loads,[v[0] for v in vals],yerr=[v[1] for v in vals],fmt='o-',capsize=3,label=label,color=color)
style(axs[1],'Rate difference (flits/node/cycle)');axs[1].axhline(0,color='gray',lw=.6);axs[1].legend(fontsize=8)
save(fig,'03_throughput','Actual generation, injection and delivery — fixed-window event counts')
# Preserve per-seed per-location occupancy, plus histograms and cross-seed estimates.
locations=[];hist=[];groups=defaultdict(list)
for r in rs:
 x=float(r['target_load']);seed=int(r['seed']);path=Path(r['result_directory'])/'occupancy_summary.json'
 for o in json.loads(path.read_text()):
  key=(x,int(o['router']),int(o['input']),int(o['vc']));groups[key].append(float(o['mean']))
  locations.append(dict(target_load=x,seed=seed,router=o['router'],input=o['input'],vc=o['vc'],mean_occupied_flits=o['mean'],maximum_occupied_flits=o['max']))
  for occupied,cycles in o['histogram'].items():hist.append(dict(target_load=x,seed=seed,router=o['router'],input=o['input'],vc=o['vc'],occupied_flits=int(occupied),cycles=cycles))
write(a.output/'occupancy_per_seed_location.csv',locations);write(a.output/'occupancy_histograms.csv',hist)
locstats=[]
for (x,router,input_,vc),vals in sorted(groups.items()):
 assert len(vals)==len(seeds);mean,half=interval(vals)
 locstats.append(dict(target_load=x,router=router,input=input_,vc=vc,mean=mean,ci95_low=mean-half,ci95_high=mean+half))
write(a.output/'occupancy_location_ci95.csv',locstats)
for mode,num,name in [('port',5,'04a_buffer_per_port'),('vc',20,'04b_buffer_per_vc')]:
 nrows=math.ceil(len(loads)/3)
 fig,axs=plt.subplots(nrows,3,figsize=(14,4.5*nrows),squeeze=False,layout='constrained')
 for ax in list(axs.flat)[len(loads):]:ax.set_visible(False)
 matrices=[]
 for x in loads:
  matrix=np.zeros((16,num))
  for r in locstats:
   if r['target_load']!=x:continue
   if mode=='port' and r['vc']==-1:matrix[r['router'],r['input']]=r['mean']
   if mode=='vc' and r['vc']>=0:matrix[r['router'],r['input']*4+r['vc']]=r['mean']
  matrices.append(matrix)
 vmax=max(float(m.max()) for m in matrices)
 for ax,x,m in zip(axs.flat,loads,matrices):
  im=ax.imshow(m,aspect='auto',vmin=0,vmax=vmax,cmap='viridis');ax.set_title(f'Load {x:g}');ax.set_yticks(range(0,16,3));ax.set_ylabel('Router ID')
  if mode=='port':ax.set_xticks(range(5));ax.set_xlabel('Input-port index')
  else:
   ax.set_xticks(range(20));ax.set_xticklabels([f'{i}/{v}' for i in range(5) for v in range(4)],rotation=90,fontsize=7);ax.set_xlabel('Input-port index / VC index')
 fig.colorbar(im,ax=list(axs.flat),label='Mean occupied flits (across 5 seeds)',shrink=.85)
 fig.suptitle(('Physical occupancy of every modeled input port' if mode=='port' else 'Physical occupancy of every VC at every modeled input port')+f'\n{policy_label} buffer, {len(loads)} loads; boundary ports included; 20k warmup + 200k measurement cycles',fontsize=12)
 for ext in ('png','pdf'):fig.savefig(figdir/f'{name}.{ext}',dpi=180,bbox_inches='tight',facecolor='white')
 plt.close(fig)
fig,axs=plt.subplots(1,2,figsize=(11,5))
for k,label,color in [('switch_credit_policy_limit_fraction','VC credit/policy limit','#ca7800'),('switch_credit_full_fraction','Total credit exhausted','#a33874'),('switch_switch_arbitration_fraction','Switch arbitration','#14875e')]:curve(axs[0],k,label,color,100)
style(axs[0],'Failed switch attempts (%)');axs[0].legend(fontsize=8);axs[0].set_title('Switch-stage eligible front-flit cycles')
for k,label,color in [('vc_vc_unavailable_fraction','No available downstream VC','#ca7800'),('vc_vc_arbitration_fraction','VC arbitration','#1764ab')]:curve(axs[1],k,label,color,100)
style(axs[1],'Failed VC-allocation attempts (%)');axs[1].legend(fontsize=8);axs[1].set_title('VC-allocation stage (separate denominator)')
save(fig,'05_blocking','Blocking causes — stage-specific denominators, not all waiting cycles')
fig,axs=plt.subplots(1,3,figsize=(15,5))
for k,label,color in [('packet_latency_mean','Mean latency','#1764ab'),('received_flits_per_node_cycle','Delivered throughput','#14875e')]:
 axs[0].plot(loads,[100*stats[x,k][1]/stats[x,k][0] for x in loads],'o-',label=label,color=color)
style(axs[0],'95% CI half-width / mean (%)');axs[0].set_title('Uncertainty of across-seed mean');axs[0].legend(fontsize=8)
for seed in seeds:
 sr=sorted((r for r in rs if int(r['seed'])==seed),key=lambda r:float(r['target_load']))
 axs[1].plot([float(r['target_load']) for r in sr],[float(r['packet_latency_p99']) for r in sr],'o-',label=f'Seed {seed}')
 sr=sorted((r for r in sub if int(r['seed'])==seed and float(r['target_load'])==max(loads)),key=lambda r:int(r['generation_start']))
 axs[2].plot([(int(r['generation_start'])+int(r['generation_end']))/2000 for r in sr],[float(r['packet_latency_p99']) for r in sr],'o-',label=f'Seed {seed}')
style(axs[1],'P99 packet latency (cycles)');axs[1].set_title('Per-seed tail estimates');axs[1].legend(fontsize=8)
axs[2].set(xlabel='Subwindow midpoint (thousands of cycles)',ylabel='P99 packet latency (cycles)',title=f'Tail stability by subwindow, load {max(loads):g}');axs[2].set_xticks([45,95,145,195]);axs[2].grid(alpha=.2);axs[2].legend(fontsize=8)
save(fig,'06_reliability','Seed-level uncertainty and tail-estimate variation (not a convergence proof)')
# Include the existing full tables alongside figures, avoiding hidden data dependencies.
for name in ('per_seed.csv','subwindows.csv','summary_ci.csv','stability_checks.csv','plan.json'):(a.output/name).write_bytes((a.input/name).read_bytes())
(a.output/'STATUS.txt').write_text(f'Scope: formal {policy_label} + uniform Bernoulli, loads {loads}, {len(seeds)} seeds, 20k warmup + 200k measurement. High-load probe excluded.\nFigures 01 latency, 02 components, 03 three actual rates, 04a per-port occupancy, 04b per-VC occupancy, 05 allocation failure causes, 06 seed uncertainty/tail stability.\nOccupancy histograms and every location retained in CSV. Modeled unused mesh boundary ports included.\nBlocking denominator: switch-stage eligible front-flit cycles under 1-cycle switch allocation, no speculation/holding, unit speedups; excludes route and VC-allocation waiting. VC attempt statistics reported separately.\nINTERFERENCE: NOT RUN. No background-alone versus mixed-workload pair, no slowdown data, no interference figure. Ordinary source waiting is not slowdown.\nLatency describes the finite generation cohort. Check subwindows.csv and stability_checks.csv for sustained backlog growth before interpreting latency as steady state.\n')
print('Saved 7 PNG/PDF figures plus data tables:',a.output)
print('Interference: no experiment/data; explicitly marked NOT RUN.')
