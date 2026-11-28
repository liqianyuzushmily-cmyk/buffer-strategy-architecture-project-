"""Independently recompute archived summary means/t intervals; do not mutate input tables."""
import argparse,csv,json,math,statistics
from pathlib import Path
from scipy.stats import t
ROOT=Path(__file__).resolve().parent.parent
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,default=ROOT/'validation/table_audit.json');a=p.parse_args()
def read(f):
 with f.open() as h:return list(csv.DictReader(h))
def eq(x,y):
 try:return math.isclose(float(x),float(y),rel_tol=1e-9,abs_tol=1e-9)
 except (ValueError,TypeError):return x==y
def ci(xs,conf=.95):
 m=statistics.mean(xs);h=float(t.ppf((1+conf)/2,len(xs)-1))*statistics.stdev(xs)/math.sqrt(len(xs)) if len(xs)>1 else 0
 return m,m-h,m+h
checks=[];skipped=[];issues=[]
for version in ('v1','v2'):
 for f in sorted((ROOT/'results'/version).rglob('summary_ci.csv')):
  per=f.with_name('per_seed.csv')
  if not per.is_file():skipped.append({'path':str(f.relative_to(ROOT)),'reason':'No adjacent per_seed.csv'});continue
  data=read(per)
  for i,r in enumerate(read(f)):
   groups=[k for k in ('target_load','pattern','policy','mean_on') if k in r and data and k in data[0]]
   selected=[x for x in data if all(eq(x[k],r[k]) for k in groups)]
   metric=r['metric']
   if not selected or any(metric not in x for x in selected):
    skipped.append({'path':str(f.relative_to(ROOT)),'row':i,'reason':'No matching numeric metric rows','metric':metric});continue
   try:xs=[float(x[metric]) if x[metric] else 0.0 for x in selected]
   except ValueError:skipped.append({'path':str(f.relative_to(ROOT)),'row':i,'reason':'Non-numeric metric'});continue
   # Baseline aggregate code treats absent stall counters as zero.
   m,lo,hi=ci(xs,float(r.get('confidence') or .95))
   diffs={k:{'stored':r[k],'recomputed':v} for k,v in [('mean',m),('ci_low' if 'ci_low' in r else 'ci95_low',lo),('ci_high' if 'ci_high' in r else 'ci95_high',hi)] if k in r and r[k] and not eq(r[k],v)}
   nkey='n_seeds' if 'n_seeds' in r else 'seeds'
   if nkey in r and r[nkey] and not eq(r[nkey],len(xs)):diffs[nkey]={'stored':r[nkey],'recomputed':len(xs)}
   item={'path':str(f.relative_to(ROOT)),'row':i,'metric':metric,'status':'mismatch' if diffs else 'pass'}
   if diffs:item['differences']=diffs;issues.append(item)
   checks.append(item)
 # Mixed v2 json summary
 for f in sorted((ROOT/'results'/version).rglob('summary.json')):
  r=json.loads(f.read_text());per=f.with_name('per_seed.csv')
  if 'bg_slowdown_frac_mean' not in r or not per.is_file():continue
  data=read(per);xs=[float(x['bg_slowdown_frac']) for x in data]
  for x in data:
   assert eq(x['bg_slowdown_frac'],float(x['mixed_bg_mean'])/float(x['alone_bg_mean'])-1)
  m,lo,hi=ci(xs);diffs={k:{'stored':r[k],'recomputed':v} for k,v in [('bg_slowdown_frac_mean',m),('ci_low',lo),('ci_high',hi),('n_seeds',len(xs))] if k in r and not eq(r[k],v)}
  item={'path':str(f.relative_to(ROOT)),'status':'mismatch' if diffs else 'pass'}
  if diffs:item['differences']=diffs;issues.append(item)
  checks.append(item)
out={'checks':len(checks),'passed':sum(x['status']=='pass' for x in checks),'mismatches':issues,'skipped':skipped,'scope':'Summary arithmetic from supplied per-seed data; not raw-data simulation validation','tolerance':{'relative':1e-9,'absolute':1e-9}}
a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(out,indent=2)+'\n');print(json.dumps({k:v for k,v in out.items() if k not in ('mismatches','skipped')},indent=2));print('mismatches',len(issues),'skipped',len(skipped))
