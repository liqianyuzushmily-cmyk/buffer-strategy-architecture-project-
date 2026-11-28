#ifndef PROJECT_AGGREGATE_HPP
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
