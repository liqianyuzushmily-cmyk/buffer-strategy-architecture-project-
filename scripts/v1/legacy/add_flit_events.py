from pathlib import Path
import argparse, shutil
p=argparse.ArgumentParser()
p.add_argument('--apply',action='store_true')
p.add_argument('--root',default='/Users/qianli/Desktop/booksim2-master/result/architecture_project/simulator/src')
a=p.parse_args();r=Path(a.root)
h=r'''#ifndef PROJECT_FLIT_EVENTS_HPP
#define PROJECT_FLIT_EVENTS_HPP
#include <fstream>
#include <iostream>
#include <cstdlib>
namespace ProjectFlitEvents {
inline void Log(const char *event,int cycle,int node,int id,int pid,bool head,bool tail) {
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
'''
f=r/'trafficmanager.cpp';s=f.read_text();header=r/'project_flit_events.hpp'
if 'PROJECT_FLIT_EVENTS_V1' in s:
 assert header.read_text()==h
 print('Flit event logging already installed.');raise SystemExit
for anchor in ('                _net[subnet]->WriteFlit(f, n);','                f->atime = _time;'):
 assert s.count(anchor)==1,anchor
s=s.replace('                _net[subnet]->WriteFlit(f, n);','                ProjectFlitEvents::Log("inject",_time,n,f->id,f->pid,f->head,f->tail);\n                _net[subnet]->WriteFlit(f, n);')
s=s.replace('                f->atime = _time;','                f->atime = _time;\n                ProjectFlitEvents::Log("receive",_time,n,f->id,f->pid,f->head,f->tail);')
s='#include "project_flit_events.hpp" // PROJECT_FLIT_EVENTS_V1\n'+s
backup=r/'trafficmanager.cpp.before_flit_events_v1'
assert not backup.exists() and not header.exists()
if a.apply:
 shutil.copy2(f,backup);header.write_text(h);f.write_text(s)
 print('Applied flit event logging; rebuild required.')
else:print('Dry run passed; no simulator files modified.')
