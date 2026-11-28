#include "project_aggregate.hpp"
#ifndef PROJECT_ALLOCATION_EVENTS_HPP
#define PROJECT_ALLOCATION_EVENTS_HPP
#include <cstdlib>
#include <fstream>
#include <iostream>
namespace ProjectAllocationEvents {
inline void Log(int cycle,int router,int input,int vc,int flit,int packet,const char *stage,const char *outcome) {
 ProjectAggregate::Allocation(cycle,router,input,vc,stage,outcome);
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
