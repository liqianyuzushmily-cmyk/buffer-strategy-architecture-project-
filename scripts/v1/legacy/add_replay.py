from pathlib import Path
import argparse, shutil
p=argparse.ArgumentParser()
p.add_argument('--apply',action='store_true')
p.add_argument('--root',default='/Users/qianli/Desktop/booksim2-master/result/architecture_project/simulator/src')
a=p.parse_args(); root=Path(a.root)
header=r'''#ifndef PROJECT_REPLAY_HPP
#define PROJECT_REPLAY_HPP
#include <fstream>
#include <sstream>
#include <vector>
#include <set>
#include <string>
#include <cstdlib>
#include <iostream>
namespace ProjectReplay {
struct Event { int id,source,destination,time,size; };
inline bool Enabled(){const char *p=std::getenv("PROJECT_REPLAY_TRACE");return p && *p;}
class Trace {
public:
 std::vector<std::vector<Event> > events;
 std::vector<size_t> cursor;
 const Event *active;
 std::ofstream mapping;
 size_t total,issued;
 Trace():active(0),total(0),issued(0){}
 void Load(int nodes) {
  events.resize(nodes);cursor.assign(nodes,0);
  std::ifstream f(std::getenv("PROJECT_REPLAY_TRACE"));
  const char *m=std::getenv("PROJECT_REPLAY_MAP");
  if(!f || !m || !*m)Fail("Trace missing or PROJECT_REPLAY_MAP unset");
  mapping.open(m);if(!mapping)Fail("Cannot open replay mapping");
  mapping<<"trace_id,packet_id\n";
  std::string line;std::getline(f,line);
  if(line.size() && line.back()=='\r')line.pop_back();
  if(line!="trace_id,source,destination,generation_cycle,packet_flits")Fail("Unexpected trace header");
  std::set<int> ids;
  while(std::getline(f,line)) {
   for(size_t i=0;i<line.size();++i)if(line[i]==',')line[i]=' ';
   std::istringstream s(line);Event e;std::string extra;
   if(!(s>>e.id>>e.source>>e.destination>>e.time>>e.size) || (s>>extra))Fail("Invalid trace row");
   if(e.id<0 || !ids.insert(e.id).second || e.source<0 || e.source>=nodes || e.destination<0 || e.destination>=nodes || e.destination==e.source || e.time<0 || e.size!=12)Fail("Invalid event (diagnostic requires 12-flit nonself packets)");
   std::vector<Event>& v=events[e.source];
   if(!v.empty() && e.time<=v.back().time)Fail("Source events must have strictly increasing times");
   v.push_back(e);++total;
  }
  if(!total)Fail("Empty trace");
 }
 static void Fail(const char *msg){std::cerr<<"REPLAY ERROR: "<<msg<<std::endl;std::exit(2);}
};
inline Trace& Get(){static Trace t;return t;}
}
#endif
'''
path=root/'trafficmanager.cpp'; original=path.read_text(); s=original
if 'PROJECT_REPLAY_V1' in s:
 print('Replay already installed.');raise SystemExit
s='#include "project_replay.hpp"\n'+s
anchor='    int packet_destination = _traffic_pattern[cl]->dest(source);'
assert s.count(anchor)==1
s=s.replace(anchor,'''    // PROJECT_REPLAY_V1
    int packet_destination;
    if(ProjectReplay::Enabled()) {
        const ProjectReplay::Event *e=ProjectReplay::Get().active;
        if(!e || e->source!=source || e->time!=time || size!=e->size)
            ProjectReplay::Trace::Fail("Packet creation does not match trace");
        packet_destination=e->destination;
        ProjectReplay::Get().mapping<<e->id<<','<<pid<<'\\n';
    } else packet_destination = _traffic_pattern[cl]->dest(source);''')
anchor='void TrafficManager::_Inject(){'
assert s.count(anchor)==1
s=s.replace(anchor,anchor+'''
    if(ProjectReplay::Enabled()) {
        ProjectReplay::Trace &t=ProjectReplay::Get();
        for(int source=0;source<_nodes;++source) {
            if(!_partial_packets[source][0].empty())continue;
            size_t &i=t.cursor[source];
            if(i<t.events[source].size() && t.events[source][i].time<=_time) {
                const ProjectReplay::Event &e=t.events[source][i];
                t.active=&e;
                ++_packet_seq_no[source];
                ++_requestsOutstanding[source];
                _GeneratePacket(source,1,0,e.time);
                t.active=0;++i;++t.issued;
            }
        }
        return;
    }
''')
anchor='bool TrafficManager::Run( )\n{'
assert s.count(anchor)==1
s=s.replace(anchor,anchor+'''
    if(ProjectReplay::Enabled()) {
        if(_classes!=1 || _subnets!=1 || _total_sims!=1 || _use_read_write[0] || !_include_queuing)
            ProjectReplay::Trace::Fail("Requires one class/subnet/run, no request/reply, include_queuing=1");
        ProjectReplay::Trace &t=ProjectReplay::Get();t.Load(_nodes);
        _time=0;_sim_state=running;_empty_network=false;
        _requestsOutstanding.assign(_nodes,0);_ClearStats();
        // Diagnostic only: all trace packets are recorded, no steady-state claim.
        const int limit=200000;
        while(true) {
            if(_time>=limit)ProjectReplay::Trace::Fail("200000-cycle diagnostic limit reached; incomplete replay");
            _Step();
            if(t.issued==t.total && _total_in_flight_flits[0].empty())break;
        }
        _empty_network=true;
        while(Credit::OutStanding()!=0) {
            if(_time>=limit)ProjectReplay::Trace::Fail("Credit drain limit reached");
            _Step();
        }
        std::cout<<"REPLAY COMPLETE: "<<t.total<<" packets materialized and all flits retired; cycles="<<_time<<std::endl;
        std::cout<<"Diagnostic replay: compute latency from packet CSV; no steady-state throughput reported."<<std::endl;
        return true;
    }
''')
h=root/'project_replay.hpp';backup=path.with_name('trafficmanager.cpp.before_replay_v1')
assert not h.exists() and not backup.exists(),'Existing replay files: inspect before applying'
if a.apply:
 shutil.copy2(path,backup);h.write_text(header);path.write_text(s)
 print('Applied replay patch. Rebuild required.')
else:print('Dry run passed; no simulator files modified.')
