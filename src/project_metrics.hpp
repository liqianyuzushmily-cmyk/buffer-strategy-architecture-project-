#ifndef PROJECT_METRICS_HPP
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
