#include "project_aggregate.hpp"
#ifndef PROJECT_FLIT_EVENTS_HPP
#define PROJECT_FLIT_EVENTS_HPP
#include <fstream>
#include <iostream>
#include <cstdlib>
namespace ProjectFlitEvents {
inline void Log(const char *event,int cycle,int node,int id,int pid,bool head,bool tail) {
 ProjectAggregate::Flit(cycle,event,node,head,tail);
 static const char *path=std::getenv("PROJECT_FLIT_TRACE");
 static std::ofstream file;
 if(!path || !*path)return;
 if(!file.is_open()) {
  file.open(path);
  if(!file){std::cerr<<"Cannot open flit trace "<<path<<std::endl;std::exit(2);}
  file<<"event,cycle,node,flit_id,packet_id,head,tail\n";
 }
 file<<event<<','<<cycle<<','<<node<<','<<id<<','<<pid<<','<<int(head)<<','<<int(tail)<<'\n';
}
}
#endif
