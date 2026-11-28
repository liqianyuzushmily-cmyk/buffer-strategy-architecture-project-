from pathlib import Path
import shutil
import argparse
p=argparse.ArgumentParser();p.add_argument('--apply',action='store_true');args=p.parse_args()
r=Path('/Users/qianli/Desktop/booksim2-master/result/architecture_project/simulator/src')
header=r'''#ifndef PROJECT_METRICS_HPP
#define PROJECT_METRICS_HPP
#include <fstream>
#include <cstdlib>
#include <iostream>
#include <map>
#include <tuple>
#include <vector>
namespace ProjectMetrics {
inline void Open(std::ofstream &f,const char *path) {
 f.open(path); if(!f) { std::cerr<<"Cannot open "<<path<<std::endl; std::exit(EXIT_FAILURE); }
}
inline void Generated(int pid,int cl,int src,int dst,int nominal,int materialized,int size,bool record) {
 static const char *path=std::getenv("PROJECT_GENERATION_TRACE");
 static std::ofstream f;
 if(!path || !path[0])return;
 if(!f.is_open()) {Open(f,path);f<<"packet_id,class,source,destination,generation_cycle,materialization_cycle,packet_flits,record_flag\n";}
 f<<pid<<','<<cl<<','<<src<<','<<dst<<','<<nominal<<','<<materialized<<','<<size<<','<<int(record)<<'\n';
}
struct Cell {
 int first,last; long long samples,sum; int peak;
 std::map<int,long long> histogram;
 Cell():first(0),last(0),samples(0),sum(0),peak(0){}
};
class OccupancyLog {
 std::ofstream file;
 typedef std::tuple<int,int,int> Key;
 std::map<Key,Cell> cells;
 bool enabled;
 void Emit(const Key &k,const Cell &c) {
  if(!c.samples)return;
  for(std::map<int,long long>::const_iterator it=c.histogram.begin();it!=c.histogram.end();++it)
   file<<std::get<0>(k)<<','<<std::get<1>(k)<<','<<std::get<2>(k)<<','<<c.first<<','<<c.last<<','<<c.samples<<','<<c.sum<<','<<c.peak<<','<<it->first<<','<<it->second<<'\n';
 }
public:
 OccupancyLog():enabled(false) {
  const char *p=std::getenv("PROJECT_OCCUPANCY_TRACE");
  if(p && p[0]) {Open(file,p);enabled=true;file<<"router,input,vc,first_cycle,last_cycle,samples,occupancy_sum,occupancy_max,occupancy,cycles_at_occupancy\n";}
 }
 ~OccupancyLog() {
  if(enabled) for(std::map<Key,Cell>::const_iterator it=cells.begin();it!=cells.end();++it)Emit(it->first,it->second);
 }
 void Sample(int router,int input,int vc,int time,int occupancy) {
  if(!enabled)return;
  Key key(router,input,vc);Cell &c=cells[key];
  if(c.samples && time<=c.last) {std::cerr<<"Nonmonotonic occupancy samples; use sim_count=1"<<std::endl;std::exit(EXIT_FAILURE);}
  if(!c.samples)c.first=time;
  c.last=time;++c.samples;c.sum+=occupancy;if(occupancy>c.peak)c.peak=occupancy;++c.histogram[occupancy];
  if(time%1000==999) {Emit(key,c);c=Cell();}
 }
};
inline void Occupancy(int router,int input,int vc,int time,int occupancy) {
 static OccupancyLog log;log.Sample(router,input,vc,time,occupancy);
}
}
#endif
'''
changes=[]
for filename,marker,anchor,addition in [
 ('trafficmanager.cpp','PROJECT_GENERATION_V1','    int subnetwork = ((packet_type == Flit::ANY_TYPE) ?', '''    // PROJECT_GENERATION_V1
    ProjectMetrics::Generated(pid, cl, source, packet_destination, time, _time, size, record);

'''),
 ('routers/iq_router.cpp','PROJECT_OCCUPANCY_V1','void IQRouter::WriteOutputs( )\n{', '''
  // PROJECT_OCCUPANCY_V1: cycle-end physical input buffers, not outstanding credits.
  for(int input=0;input<_inputs;++input) {
    ProjectMetrics::Occupancy(GetID(),input,-1,GetSimTime(),_buf[input]->GetOccupancy());
    for(int vc=0;vc<_vcs;++vc)
      ProjectMetrics::Occupancy(GetID(),input,vc,GetSimTime(),_buf[input]->GetOccupancy(vc));
  }
''')]:
 path=r/filename;s=path.read_text()
 if marker in s:print('Already installed:',filename);continue
 assert s.count(anchor)==1, 'Unexpected source: '+filename
 if filename.startswith('routers'):s=s.replace(anchor,anchor+addition)
 else:s=s.replace(anchor,addition+anchor)
 s='#include "project_metrics.hpp"\n'+s
 changes.append((path,s))
h=r/'project_metrics.hpp'
if h.exists():assert h.read_text()==header,'Different metrics header already exists'
for path,_ in changes:
 assert not path.with_name(path.name+'.before_metrics_v2').exists(),'Backup exists; inspect before retrying'
if args.apply:
 h.write_text(header)
 for path,s in changes:
  shutil.copy2(path,path.with_name(path.name+'.before_metrics_v2'));path.write_text(s)
 print('Applied',len(changes),'source edits; rebuild required.')
else:print('DRY RUN passed:',len(changes),'source edits ready. No simulator files modified.')
