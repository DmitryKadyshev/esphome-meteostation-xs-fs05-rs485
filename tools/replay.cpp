#include "../components/weather_forecast/forecast_math.h"
#include <iostream>
#include <sstream>
#include <string>
#include <vector>
#include <iomanip>
using namespace esphome::weather_forecast;
int main(int argc,char **argv){
  bool southern=false, hourly=false;
  for(int i=1;i<argc;++i){
    std::string arg=argv[i];
    if(arg=="--southern") southern=true;
    else if(arg=="--hourly") hourly=true;
    else return 2;
  }
  History h; std::string line; uint64_t previous=0, origin=0; bool first=true;
  if(!std::getline(std::cin,line)||line!="epoch,pressure,temperature,humidity,wind_direction,month")return 2;
  std::cout<<"epoch,pressure,trend_3h,code,outlook,rain_risk\n";
  while(std::getline(std::cin,line)){
    std::istringstream in(line); std::vector<std::string> v; std::string field;
    while(std::getline(in,field,','))v.push_back(field);
    try{
      if(v.size()!=6)throw 1;
      auto epoch=std::stoull(v[0]);
      if((hourly && epoch%3600) || (!first && (epoch<=previous || epoch-previous<(hourly?3600u:240u))))throw 1;
      if(first){origin=epoch;first=false;}
      if(previous && epoch-previous>(hourly?3600u:1800u))h=History{};
      previous=epoch;
      auto num=[&](int i){return v[i].empty()?NAN:std::stof(v[i]);};
      float p=num(1),t=num(2),rh=num(3),w=num(4);
      int month=std::stoi(v[5]); if(month<0||month>12)throw 1;
      uint32_t now=uint32_t((epoch-origin)*1000);
      if(valid(p,850,1100))h.add(now,p,t,rh,hourly?3600000u:1800000u);
      float d=valid(p,850,1100)?h.trend(now,0,10800000u,hourly?3600000u:300000u):NAN;
      char c=zambretti(p,d,w,month,southern);
      std::cout<<epoch<<','<<p<<','<<d<<','<<c<<",\""<<outlook(c)<<"\","<<rain_risk(p,d,rh)<<'\n';
    }catch(...){std::cerr<<"Invalid observation: "<<line<<'\n';return 2;}
  }
}
