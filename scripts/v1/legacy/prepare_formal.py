import argparse,shutil
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--apply',action='store_true');p.add_argument('--root',default='/Users/qianli/Desktop/booksim2-master/result/architecture_project/simulator/src');a=p.parse_args();r=Path(a.root)
h=r'''#ifndef PROJECT_AGGREGATE_HPP
#define PROJECT_AGGREGATE_HPP
#include <map>
#include <string>
#include <fstream>
#include <sstream>
#include <cstdlib>
#include <iostream>
namespace ProjectAggregate {
class Counter {
 std::ofstream file;int block;std::map<std::string,long long> counts;
 void Flush(){if(!file.is_open())return;for(auto const &x:counts)file<<block*1000<<','<<x.first<<','<<x.second<<'\n';counts.clear();}
public:
 Counter(const char *env,const char *columns):block(-1){const char *p=std::getenv(env);if(p && *p){file.open(p);if(!file){std::cerr<<"Cannot open aggregate file"<<std::endl;std::exit(2);}file<<"block_start,"<<columns<<",count\n";}}
 ~Counter(){Flush();}
 void Add(int cycle,const std::string &key){if(!file.is_open())return;int b=cycle/1000;if(b!=block){Flush();block=b;}++counts[key];}
};
inline void Flit(int cycle,const char *event,int node,bool head,bool tail){
 static Counter c("PROJECT_FLIT_AGGREGATE","event,node,head,tail");
 if(!std::getenv("PROJECT_FLIT_AGGREGATE"))return;
 std::ostringstream k;k<<event<<','<<node<<','<<int(head)<<','<<int(tail);c.Add(cycle,k.str());
}
inline void Allocation(int cycle,int router,int input,int vc,const char *stage,const char *outcome){
 static Counter c("PROJECT_ALLOCATION_AGGREGATE","router,input,vc,stage,outcome");
 if(!std::getenv("PROJECT_ALLOCATION_AGGREGATE"))return;
 std::ostringstream k;k<<router<<','<<input<<','<<vc<<','<<stage<<','<<outcome;c.Add(cycle,k.str());
}
}
#endif
'''
changes={}
for name,anchor,addition in [
 ('project_flit_events.hpp',' static const char *path=', ' ProjectAggregate::Flit(cycle,event,node,head,tail);\n'),
 ('project_allocation_events.hpp',' static const char *path=', ' ProjectAggregate::Allocation(cycle,router,input,vc,stage,outcome);\n')]:
 s=(r/name).read_text();assert s.count(anchor)==1
 changes[name]='#include "project_aggregate.hpp"\n'+s.replace(anchor,addition+anchor)
s=(r/'routers/iq_router.cpp').read_text();anchor='if(std::getenv("PROJECT_ALLOCATION_TRACE"))';assert s.count(anchor)==2
changes['routers/iq_router.cpp']=s.replace(anchor,'if(std::getenv("PROJECT_ALLOCATION_TRACE") || std::getenv("PROJECT_ALLOCATION_AGGREGATE"))')
s=(r/'trafficmanager.cpp').read_text();anchor='        const int limit=200000;';assert s.count(anchor)==1
changes['trafficmanager.cpp']=s.replace(anchor,'''        // PROJECT_FORMAL_LIMIT_V1
        int limit=200000;
        const char *limit_env=std::getenv("PROJECT_REPLAY_LIMIT");
        if(limit_env) {
            char *end=0;long value=std::strtol(limit_env,&end,10);
            if(!*limit_env || *end || value<=0 || value>100000000)
                ProjectReplay::Trace::Fail("Invalid PROJECT_REPLAY_LIMIT");
            limit=int(value);
        }''').replace('200000-cycle diagnostic limit reached; incomplete replay','Configured cycle limit reached; incomplete replay')
assert not (r/'project_aggregate.hpp').exists(),'Formal patch already present; do not reapply'
for name in changes:assert not (r/(name+'.before_formal')).exists()
if a.apply:
 for name,s in changes.items():
  f=r/name;shutil.copy2(f,str(f)+'.before_formal');f.write_text(s)
 (r/'project_aggregate.hpp').write_text(h)
 print('Applied aggregate logging and configurable replay limit. Rebuild required.')
else:print('Dry run passed; project unchanged.')
