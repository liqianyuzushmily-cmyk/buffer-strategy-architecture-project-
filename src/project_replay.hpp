#ifndef PROJECT_REPLAY_HPP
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
