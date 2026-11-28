"""Check per-VC sends, credit returns and drain on a finite many-to-one trace."""
import csv
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

import cli_core as core

src = core.exe.parent
out = core.root/'bursty_hotspot/load_030/credit_validation'
out.mkdir(parents=True,exist_ok=True)
source = (src/'buffer_state.cpp').read_text()


def insert_once(anchor, addition):
    global source
    assert source.count(anchor)==1, anchor
    source = source.replace(anchor,anchor+addition)


insert_once('#include "globals.hpp"', '''
#include <array>
#include <map>
static std::map<const BufferState*, std::array<long long, 4> > sent_slots, returned_slots;
''')
insert_once('BufferState::~BufferState()\n{','''
  for(int vc=0;vc<4;++vc) {
    std::cout << "CREDIT_AUDIT " << sent_slots[this][vc] << " " << returned_slots[this][vc]
              << " " << OccupancyFor(vc) << " " << IsAvailableFor(vc) << std::endl;
  }
  sent_slots.erase(this);
  returned_slots.erase(this);
''')
insert_once('    --_vc_occupancy[vc];','\n    ++returned_slots[this].at(vc);')
insert_once('  ++_vc_occupancy[vc];','\n  ++sent_slots[this].at(vc);')
with TemporaryDirectory() as wd:
    work = Path(wd)
    probe = work/'buffer_state.cpp'
    probe.write_text(source)
    flags = ['-I'+str(src/s) for s in ['.','arbiters','allocators','routers','networks','power']]
    subprocess.run(['c++','-std=c++11','-O3',*flags,'-c',str(probe),'-o',str(work/'buffer_state.o')],check=True)
    objects = sorted([*src.glob('*.o'),*src.glob('*/*.o')])
    subprocess.run(['c++',str(work/'buffer_state.o'),*[str(p) for p in objects if p.name!='buffer_state.o'],'-o',str(work/'check')],check=True)
    trace = out/'many_to_one.csv'
    with trace.open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['trace_id','source','destination','generation_cycle','packet_flits'])
        for i in range(240):
            writer.writerow([i,[0,3,12,15][i%4],5,i//4,12])
    env={k:v for k,v in os.environ.items() if not k.startswith('PROJECT_')}
    env.update(PROJECT_REPLAY_TRACE=str(trace),PROJECT_REPLAY_MAP=str(work/'map.csv'),PROJECT_REPLAY_LIMIT='100000')
    rows=[]
    for name in ['fixed','shared','cap_8','cap_16','cap_24','cap_32']:
        folder = {'fixed':'baseline_fixed/formal_high_load','shared':'baseline_shared/bernoulli_uniform_curve'}.get(name,f'baseline_capped/{name}/bernoulli_uniform_curve')
        plan=json.loads((core.root/folder/'plan.json').read_text())
        opts=plan['overrides']
        assert core.sha(core.smoke/'smoke.cfg')==plan['config_sha256'] and core.sha(core.exe)==plan['binary_sha256']
        cmd=[str(work/'check'),str(core.smoke/'smoke.cfg'),'seed=1',*[f'{k}={v}' for k,v in sorted(opts.items())]]
        res=subprocess.run(cmd,cwd=work,env=env,capture_output=True,text=True)
        log=res.stdout+res.stderr
        (out/f'{name}.log').write_text(log)
        audits=[tuple(map(int,a)) for a in re.findall(r'^CREDIT_AUDIT (\d+) (\d+) (\d+) ([01])$',log,re.M)]
        assert res.returncode in (0,255) and 'REPLAY COMPLETE: 240 packets materialized and all flits retired' in log, name
        assert len(audits)==(16*5+16)*4 and all(s==r and o==0 and free==1 for s,r,o,free in audits),name
        moved=sum(v[0] for v in audits)
        assert moved>=240*12
        rows.append([name,len(audits),moved,sum(v[1] for v in audits),sum(v[2] for v in audits)])
    with (out/'summary.csv').open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['policy','buffer_state_vcs_checked','sent_slots','returned_credits','outstanding_after_drain'])
        w.writerows(rows)
    print(rows)
