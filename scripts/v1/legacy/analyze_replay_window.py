import argparse, csv, hashlib, json, math
from pathlib import Path
p=argparse.ArgumentParser(description='Analyze a generation-window cohort and packet event rates.')
p.add_argument('--input-dir',type=Path,required=True)
p.add_argument('--trace',type=Path,required=True)
p.add_argument('--output-dir',type=Path,required=True)
p.add_argument('--start',type=int,default=2000)
p.add_argument('--end',type=int,default=12000)
p.add_argument('--nodes',type=int,default=16)
a=p.parse_args()
assert 0<=a.start<a.end and a.nodes>0

def read(path):
    with path.open() as f:
        return [{k:int(v) for k,v in r.items()} for r in csv.DictReader(f)]
def unique(rows,key):
    d={r[key]:r for r in rows}
    assert len(d)==len(rows),f'Duplicate {key}'
    return d

def stats(values):
    v=sorted(values)
    assert v
    return {'mean':sum(v)/len(v),'p95':v[math.ceil(.95*len(v))-1],
            'p99':v[math.ceil(.99*len(v))-1],'max':v[-1]}

T=unique(read(a.trace),'trace_id')
cohort={i for i,r in T.items() if a.start<=r['generation_cycle']<a.end}
assert cohort
width=a.end-a.start
den=width*a.nodes
rows=[];details={};hashes={str(a.trace):hashlib.sha256(a.trace.read_bytes()).hexdigest()}
for policy in ('fixed','shared'):
    paths={kind:a.input_dir/f'replay_{policy}_{kind}.csv' for kind in ('map','generated','packets')}
    M=unique(read(paths['map']),'trace_id')
    G=unique(read(paths['generated']),'packet_id')
    C=unique(read(paths['packets']),'packet_id')
    assert set(M)==set(T),'Trace events missing or extra'
    ids=[r['packet_id'] for r in M.values()]
    assert len(set(ids))==len(ids) and set(ids)==set(G)==set(C)
    for tid,t in T.items():
        pid=M[tid]['packet_id'];g=G[pid];c=C[pid]
        for k in ('source','destination','generation_cycle'):
            assert t[k]==g[k]==c[k],(policy,tid,k)
        assert t['packet_flits']==g['packet_flits']
        assert t['generation_cycle']<=g['materialization_cycle']<=c['head_injection_cycle']<=c['tail_arrival_cycle']
        assert c['packet_latency']==c['tail_arrival_cycle']-t['generation_cycle']
        assert c['source_wait']==c['head_injection_cycle']-t['generation_cycle']
        assert c['network_latency']==c['tail_arrival_cycle']-c['head_injection_cycle']
    selected=[C[M[i]['packet_id']] for i in sorted(cohort)]
    metrics={k:stats([r[k] for r in selected]) for k in ('packet_latency','source_wait','network_latency')}
    heads=sum(a.start<=r['head_injection_cycle']<a.end for r in C.values())
    tails=sum(a.start<=r['tail_arrival_cycle']<a.end for r in C.values())
    pending_start=sum(r['generation_cycle']<a.start and r['tail_arrival_cycle']>=a.start for r in C.values())
    pending_end=sum(r['generation_cycle']<a.end and r['tail_arrival_cycle']>=a.end for r in C.values())
    assert pending_end-pending_start==len(cohort)-tails
    row={'policy':policy,'cohort_packets':len(selected),
         'mean_total_cycles':metrics['packet_latency']['mean'],
         'mean_source_wait_cycles':metrics['source_wait']['mean'],
         'mean_network_cycles':metrics['network_latency']['mean'],
         'p95_total_cycles':metrics['packet_latency']['p95'],
         'p99_total_cycles':metrics['packet_latency']['p99'],
         'max_total_cycles':metrics['packet_latency']['max'],
         'offered_packets_per_node_cycle':len(cohort)/den,
         'head_injected_packets_per_node_cycle':heads/den,
         'tail_delivered_packets_per_node_cycle':tails/den,
         'unfinished_at_window_start':pending_start,
         'unfinished_at_window_end':pending_end,
         'cohort_completed_at_or_after_end':sum(r['tail_arrival_cycle']>=a.end for r in selected)}
    # Validate actual flit event records from the identical diagnostic replay.
    ep=a.input_dir/f'flitcheck_{policy}_events.csv'
    mp=a.input_dir/f'flitcheck_{policy}_map.csv'
    pp=a.input_dir/f'flitcheck_{policy}_packets.csv'
    FM=unique(read(mp),'trace_id')
    FC=unique(read(pp),'packet_id')
    assert FM==M and FC==C, 'Flit replay differs from original replay'
    injected={};received={}
    with ep.open() as f:
        for event in csv.DictReader(f):
            kind=event.pop('event')
            event={k:int(v) for k,v in event.items()}
            target={'inject':injected,'receive':received}[kind]
            fid=event['flit_id']
            assert fid not in target, 'Duplicate flit event'
            target[fid]=event
    assert injected.keys()==received.keys()
    assert len(injected)==sum(t['packet_flits'] for t in T.values())
    bypacket={}
    for fid,i in injected.items():
        r=received[fid]
        assert i['cycle']<=r['cycle']
        assert all(i[k]==r[k] for k in ('packet_id','head','tail'))
        pid=i['packet_id'];c=C[pid]
        assert i['node']==c['source'] and r['node']==c['destination']
        assert c['generation_cycle']<=i['cycle']
        if i['head']:assert i['cycle']==c['head_injection_cycle']
        if r['tail']:assert r['cycle']==c['tail_arrival_cycle']
        count=bypacket.setdefault(pid,[0,0,0])
        count[0]+=1;count[1]+=i['head'];count[2]+=i['tail']
    assert set(bypacket)==set(C)
    for pid,count in bypacket.items():assert count==[G[pid]['packet_flits'],1,1]
    ni=sum(a.start<=r['cycle']<a.end for r in injected.values())
    nr=sum(a.start<=r['cycle']<a.end for r in received.values())
    ns=sum(i['cycle']<a.start<=received[fid]['cycle'] for fid,i in injected.items())
    ne=sum(i['cycle']<a.end<=received[fid]['cycle'] for fid,i in injected.items())
    assert ni-nr==ne-ns, 'Flit conservation failed'
    row.update({
        'offered_flits_per_node_cycle':sum(T[i]['packet_flits'] for i in cohort)/den,
        'injected_flits_in_window':ni,'received_flits_in_window':nr,
        'injected_flits_per_node_cycle':ni/den,
        'received_flits_per_node_cycle':nr/den,
        'in_flight_flits_at_start':ns,'in_flight_flits_at_end':ne,
        'flit_conservation_residual':(ni-nr)-(ne-ns)})
    for path in (ep,mp,pp):hashes[str(path)]=hashlib.sha256(path.read_bytes()).hexdigest()
    ap=a.input_dir/f'alloccheck_{policy}_events.csv'
    am=a.input_dir/f'alloccheck_{policy}_map.csv'
    ac=a.input_dir/f'alloccheck_{policy}_packets.csv'
    assert unique(read(am),'trace_id')==M
    assert unique(read(ac),'packet_id')==C
    outcomes=('success','vc_unavailable','vc_arbitration','credit_full','credit_policy_limit','switch_arbitration')
    counts={(st,o):0 for st in ('vc','switch') for o in outcomes}
    seen=set()
    with ap.open() as f:
        for e in csv.DictReader(f):
            key=tuple(e[k] for k in ('cycle','router','input','vc','stage'))
            assert key not in seen,'Duplicate allocation event'
            seen.add(key)
            assert (e['stage'],e['outcome']) in counts,'Unknown allocation outcome'
            if a.start<=int(e['cycle'])<a.end:
                counts[e['stage'],e['outcome']]+=1
    for st in ('vc','switch'):
        total=sum(counts[st,o] for o in outcomes)
        row[f'{st}_allocation_attempts']=total
        for o in outcomes:
            row[f'{st}_{o}_attempts']=counts[st,o]
            row[f'{st}_{o}_fraction']=counts[st,o]/total if total else None
    for path in (ap,am,ac):hashes[str(path)]=hashlib.sha256(path.read_bytes()).hexdigest()
    op=a.input_dir/f'replay_{policy}_occupancy.csv'
    blocks={}
    for e in read(op):
        # Histogram blocks cannot be split exactly without per-cycle data.
        if e['last_cycle']<a.start or e['first_cycle']>=a.end:continue
        assert e['first_cycle']>=a.start and e['last_cycle']<a.end, 'Window cuts an occupancy block; use 1000-cycle boundaries'
        key=tuple(e[k] for k in ('router','input','vc','first_cycle','last_cycle'))
        blocks.setdefault(key,[]).append(e)
    assert blocks
    occupancies={}
    for key,es in blocks.items():
        e=es[0]
        assert all(all(x[k]==e[k] for k in ('samples','occupancy_sum','occupancy_max')) for x in es)
        assert len({x['occupancy'] for x in es})==len(es)
        assert sum(x['cycles_at_occupancy'] for x in es)==e['samples']
        assert sum(x['cycles_at_occupancy']*x['occupancy'] for x in es)==e['occupancy_sum']
        assert max(x['occupancy'] for x in es)==e['occupancy_max']
        assert e['samples']==e['last_cycle']-e['first_cycle']+1
        assert 0<=min(x['occupancy'] for x in es) and e['occupancy_max']<=32
        if policy=='fixed' and e['vc']>=0:assert e['occupancy_max']<=8
        if e['vc']==-1:
            assert e['occupancy_sum']==sum(blocks[(key[0],key[1],v,key[3],key[4])][0]['occupancy_sum'] for v in range(4))
        loc=key[:3]
        q=occupancies.setdefault(loc,{'samples':0,'sum':0,'max':0,'histogram':{},'blocks':[]})
        q['samples']+=e['samples'];q['sum']+=e['occupancy_sum'];q['max']=max(q['max'],e['occupancy_max'])
        q['blocks'].append((e['first_cycle'],e['last_cycle']))
        for x in es:q['histogram'][x['occupancy']]=q['histogram'].get(x['occupancy'],0)+x['cycles_at_occupancy']
    for q in occupancies.values():
        assert q['samples']==width
        intervals=sorted(q['blocks']);assert intervals[0][0]==a.start and intervals[-1][1]==a.end-1
        assert all(intervals[i][1]+1==intervals[i+1][0] for i in range(len(intervals)-1))
    for kind in ('port','vc'):
        qs=[q for loc,q in occupancies.items() if (loc[2]==-1)==(kind=='port')]
        row[f'mean_{kind}_occupancy_flits']=sum(q['sum'] for q in qs)/sum(q['samples'] for q in qs)
        row[f'max_{kind}_occupancy_flits']=max(q['max'] for q in qs)
    details[policy+'_occupancy']=[{'router':k[0],'input':k[1],'vc':k[2],
        'samples':q['samples'],'mean':q['sum']/q['samples'],'max':q['max'],
        'histogram':q['histogram']} for k,q in sorted(occupancies.items())]
    hashes[str(op)]=hashlib.sha256(op.read_bytes()).hexdigest()
    rows.append(row);details[policy]=metrics
    for path in paths.values():hashes[str(path)]=hashlib.sha256(path.read_bytes()).hexdigest()
meta={'purpose':'single-seed fixed-window diagnostic; not proof of steady state',
      'window_start_inclusive':a.start,'window_end_exclusive':a.end,'nodes':a.nodes,
      'cohort_definition':'nominal generation time in window; complete through drain',
      'rate_definition':'packet and flit events counted separately in window, divided by nodes and window cycles; offered flits from generation cohort sizes',
      'allocation_definition':'completed allocation attempts within window, fraction denominator is attempts in the same stage; not eligible-flit-cycle fractions', 'occupancy_definition':'physical input buffers, sampled each cycle at WriteOutputs; includes all modeled ports including boundary ports; per-location histograms retained', 'percentile_definition':'nearest rank', 'latency_details':details,'input_sha256':hashes}
a.output_dir.mkdir(parents=True,exist_ok=True)
with (a.output_dir/'window_summary.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
(a.output_dir/'window_metadata.json').write_text(json.dumps(meta,indent=2)+'\n')
lines=[f'Generation window: [{a.start}, {a.end}); duration={width} cycles',
       'Single-seed diagnostic. Rate units are explicitly named in each field.']
for r in rows:
    lines.append('\n'+r['policy'])
    lines.extend(f'  {k}: {v}' for k,v in r.items() if k!='policy')
text='\n'.join(lines)+'\n'
(a.output_dir/'summary.txt').write_text(text)
print(text)
print('Saved to:',a.output_dir)
