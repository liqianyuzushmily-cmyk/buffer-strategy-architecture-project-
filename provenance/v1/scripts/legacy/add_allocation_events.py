from pathlib import Path
import argparse,shutil
p=argparse.ArgumentParser();p.add_argument('--apply',action='store_true');p.add_argument('--root',default='/Users/qianli/Desktop/booksim2-master/result/architecture_project/simulator/src');a=p.parse_args();r=Path(a.root)
h=r'''#ifndef PROJECT_ALLOCATION_EVENTS_HPP
#define PROJECT_ALLOCATION_EVENTS_HPP
#include <cstdlib>
#include <fstream>
#include <iostream>
namespace ProjectAllocationEvents {
inline void Log(int cycle,int router,int input,int vc,int flit,int packet,const char *stage,const char *outcome) {
 static const char *path=std::getenv("PROJECT_ALLOCATION_TRACE");
 static std::ofstream f;
 if(!path || !*path)return;
 if(!f.is_open()) {
  f.open(path);if(!f){std::cerr<<"Cannot open allocation trace"<<std::endl;std::exit(2);}
  f<<"cycle,router,input,vc,flit_id,packet_id,stage,outcome\n";
 }
 f<<cycle<<','<<router<<','<<input<<','<<vc<<','<<flit<<','<<packet<<','<<stage<<','<<outcome<<'\n';
}
}
#endif
'''
f=r/'routers/iq_router.cpp';s=f.read_text();header=r/'project_allocation_events.hpp'
if 'PROJECT_ALLOCATION_EVENTS_V1' in s:
 assert header.read_text()==h
 print('Already installed');raise SystemExit
for stage,method,variable in [('vc','_VCAllocUpdate','output_and_vc'),('switch','_SWAllocUpdate','expanded_output')]:
 start=s.index('void IQRouter::'+method+'( )');end=s.index('\nvoid IQRouter::',start+1)
 part=s[start:end];anchor='    int const '+variable+' = item.second.second;';assert part.count(anchor)==1
 addition='''
    // PROJECT_ALLOCATION_EVENTS_V1: completed allocation attempts, not all waiting cycles.
    if(std::getenv("PROJECT_ALLOCATION_TRACE")) {
      if(_speculative || _hold_switch_for_packet || _input_speedup!=1 || _output_speedup!=1 || _output_buffer_size!=-1) {
        std::cerr<<"Allocation diagnostic requires non-speculative, no hold, unit speedups, unlimited output buffer"<<std::endl;
        std::exit(2);
      }
      const char *outcome = RESULT>=0 ? "success" :
        RESULT==STALL_BUFFER_BUSY ? "vc_unavailable" :
        RESULT==STALL_BUFFER_CONFLICT ? "vc_arbitration" :
        RESULT==STALL_BUFFER_FULL ? "credit_full" :
        RESULT==STALL_BUFFER_RESERVED ? "credit_policy_limit" :
        RESULT==STALL_CROSSBAR_CONFLICT ? "switch_arbitration" : "other";
      ProjectAllocationEvents::Log(GetSimTime(),GetID(),input,vc,f->id,f->pid,"STAGE",outcome);
    }
'''.replace('RESULT',variable).replace('STAGE',stage)
 part=part.replace(anchor,anchor+addition);s=s[:start]+part+s[end:]
s='#include "project_allocation_events.hpp"\n'+s
backup=f.with_name('iq_router.cpp.before_allocation_events_v1')
assert not header.exists() and not backup.exists()
if a.apply:
 shutil.copy2(f,backup);header.write_text(h);f.write_text(s);print('Applied allocation event logging. Rebuild required.')
else:print('Dry run passed; project unchanged.')
