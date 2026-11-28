"""Recompute v2 paired t intervals from supplied seed tables (no simulation claims)."""
import argparse,csv,json,math,statistics
from pathlib import Path
from scipy.stats import t
ROOT=Path(__file__).resolve().parent.parent
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,default=ROOT/'validation/paired_audit.json');a=p.parse_args()
def read(f):
 with f.open() as h:return list(csv.DictReader(h))
def near(x,y):return math.isclose(float(x),float(y),rel_tol=1e-9,abs_tol=1e-9)
def norm(x):return None if x in (None,'','None') else float(x)
checks=[]
def verify(path,row,xs):
 m=statistics.mean(xs);h=float(t.ppf(.975,len(xs)-1))*statistics.stdev(xs)/math.sqrt(len(xs))
 expected={'diff_mean':m,'diff_pp_mean':m,'ci_half':h,'ci_low':m-h,'ci_high':m+h,'n_seeds':len(xs)}
 wrong={k:{'stored':row[k],'recomputed':v} for k,v in expected.items() if k in row and not near(row[k],v)}
 checks.append({'path':str(path.relative_to(ROOT)),'policy':row.get('policy'),'metric':row.get('metric'),'status':'mismatch' if wrong else 'pass','differences':wrong})
for family in ('cap_sweep_uniform','bursty_uniform_cap','hotspot_cap'):
 base=ROOT/'results/v2'/family;index={}
 for plan in base.glob('*/plan.json'):
  m=json.loads(plan.read_text());cap=m['overrides']['max_held_slots'] if m['policy']=='capped' else None
  for r in read(plan.with_name('per_seed.csv')):
   key=(m['policy'],norm(cap),m.get('traffic','bernoulli'),norm(m.get('ton')),float(r['target_load']))
   index.setdefault(key,{})[int(r['seed'])]=r
 for f in (base/'_analysis').glob('paired_vs_*.csv'):
  for r in read(f):
   key=(r['policy'],norm(r['cap']),r['traffic'],norm(r['ton']),float(r['load']))
   ref=(r['ref'],None,*key[2:]);metric=r['metric']
   xs=[float(x[metric])-float(index[ref][seed][metric]) for seed,x in index[key].items() if seed in index[ref] and x.get(metric) and index[ref][seed].get(metric)]
   verify(f,r,xs)
base=ROOT/'results/v2/mixed_interference';index={}
for f in base.glob('*/per_seed.csv'):index[f.parent.name]={int(r['seed']):r for r in read(f)}
f=base/'_analysis/paired_vs_shared.csv'
for r in read(f):
 metric='bg_slowdown_frac';xs=[100*(float(x[metric])-float(index['shared'][seed][metric])) for seed,x in index[r['policy']].items()];verify(f,r,xs)
tails=read(base/'_analysis/grouped_tail_per_seed.csv');index={}
for r in tails:index.setdefault(r['policy'],{})[int(r['seed'])]=r
f=base/'_analysis/paired_tail_vs_fixed.csv'
for r in read(f):
 metric=r['metric']+'_slowdown';xs=[float(x[metric])-float(index['fixed'][seed][metric]) for seed,x in index[r['policy']].items()];verify(f,r,xs)
out={'checks':len(checks),'passed':sum(x['status']=='pass' for x in checks),'mismatches':[x for x in checks if x['status']!='pass'],'scope':'Within-version pairing only; does not establish matching traces between versions'}
a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
