import csv,sys,json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
p=Path(sys.argv[1]);figdir=p/'figures';figdir.mkdir(exist_ok=True)
plan=json.loads((p/'plan.json').read_text());count=len(plan['seeds']);confidence=plan['confidence']
with (p/'summary_ci.csv').open() as f:rows=list(csv.DictReader(f))
x=sorted({float(r['target_load']) for r in rows})
d={(float(r['target_load']),r['metric']):tuple(float(r[k]) if r[k] else float('nan') for k in ('mean','ci_low','ci_high')) for r in rows}
plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'savefig.dpi':200})
def curve(ax,key,label,color):
 vals=[d[t,key] for t in x];y=[v[0] for v in vals]
 err=[[v[0]-v[1] for v in vals],[v[2]-v[0] for v in vals]]
 if count>1:ax.errorbar(x,y,yerr=err,marker='o',capsize=3,lw=1.6,label=label,color=color)
 else:ax.plot(x,y,marker='o',lw=1.6,label=label,color=color)
def style(ax,ylabel,title):
 ax.set_xlabel('Target offered load (flits/node/cycle)');ax.set_ylabel(ylabel);ax.set_title(title);ax.grid(alpha=.22);ax.set_xticks(x)
def save(fig,name):
 fig.tight_layout(rect=(0,0,1,.94))
 for suffix in ('png','pdf'):fig.savefig(figdir/f'{name}.{suffix}',bbox_inches='tight',facecolor='white')
 plt.close(fig)
fig,axs=plt.subplots(2,2,figsize=(11.5,8.5))
traffic_label={"bernoulli":"uniform Bernoulli","onoff":"uniform ON/OFF","hotspot":"hotspot ON/OFF"}[plan.get("traffic","bernoulli")]
if plan.get("traffic") in ("onoff","hotspot"): traffic_label += f"; mean ON={plan['ton']}"
title=f"{plan['policy']} buffer; {plan['overrides']['k']}-ary {plan['overrides']['n']}D {plan['overrides']['topology']}; {traffic_label}"
ci=f"{count} seeds; {confidence:.0%} Student-t confidence intervals" if count>1 else 'One seed; no confidence intervals'
fig.suptitle(title+'\n'+ci,fontsize=13)
curve(axs[0,0],'packet_latency_mean','Mean','#1764ab');style(axs[0,0],'Latency (cycles)','Mean total packet latency')
curve(axs[0,1],'packet_latency_p95','P95','#d17a00');curve(axs[0,1],'packet_latency_p99','P99','#a43a76');style(axs[0,1],'Latency (cycles)','Mean of per-seed tail percentiles');axs[0,1].legend()
curve(axs[1,0],'offered_flits_per_node_cycle','Generated','#777777');curve(axs[1,0],'received_flits_per_node_cycle','Received','#14875e');axs[1,0].plot(x,x,':',color='black',alpha=.45,label='Target');style(axs[1,0],'Rate (flits/node/cycle)','Measured input and throughput');axs[1,0].legend()
curve(axs[1,1],'source_wait_mean','Source waiting','#d17a00');curve(axs[1,1],'network_latency_mean','Network','#1764ab');style(axs[1,1],'Latency (cycles)','Mean latency components');axs[1,1].legend()
save(fig,'baseline_performance')
fig,axs=plt.subplots(1,2,figsize=(11.5,4.7))
fig.suptitle('Buffer use and switch-allocation outcomes\n'+ci,fontsize=13)
curve(axs[0],'mean_port_occupancy','Occupancy','#1764ab');style(axs[0],'Occupied flits/input port','Physical input-buffer occupancy')
for key,label,color in [('switch_credit_policy_limit_fraction','VC credit/policy limit','#d17a00'),('switch_credit_full_fraction','Total credit full','#a43a76'),('switch_switch_arbitration_fraction','Switch arbitration','#14875e')]:curve(axs[1],key,label,color)
style(axs[1],'Fraction of switch allocation attempts','Allocation failure fractions');axs[1].legend(fontsize=8)
save(fig,'baseline_buffers_blocking')
print('Saved PNG/PDF figures:',figdir)
