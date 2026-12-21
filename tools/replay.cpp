#include "../components/weather_forecast/forecast_math.h"
#include <iostream>
#include <sstream>
#include <string>
#include <vector>
#include <iomanip>
using namespace esphome::weather_forecast;
int main(int argc,char **argv){
  bool southern=argc==2 && std::string(argv[1])=="--southern";
  if(argc>2 || (argc==2&&!southern))return 2;
  History h; std::string line; uint64_t previous=0, origin=0; bool first=true;
  if(!std::getline(std::cin,line)||line!="epoch,pressure,temperature,humidity,wind_direction,month")return 2;
  std::cout<<"epoch,pressure,trend_3h,code,outlook,rain_risk\n";
  while(std::getline(std::cin,line)){
    std::istringstream in(line); std::vector<std::string> v; std::string field;
    while(std::getline(in,field,','))v.push_back(field);
    try{
      if(v.size()!=6)throw 1;
      auto epoch=std::stoull(v[0]);
      if(!first && (epoch<=previous || epoch-previous<240))throw 1;
      if(first){origin=epoch;first=false;}
      if(previous && epoch-previous>1800)h=History{};
      previous=epoch;
      auto num=[&](int i){return v[i].empty()?NAN:std::stof(v[i]);};
      float p=num(1),t=num(2),rh=num(3),w=num(4);
      int month=std::stoi(v[5]); if(month<0||month>12)throw 1;
      uint32_t now=uint32_t((epoch-origin)*1000);
      if(valid(p,850,1100))h.add(now,p,t,rh);
      float d=valid(p,850,1100)?h.trend(now):NAN;
      char c=zambretti(p,d,w,month,southern);
      std::cout<<epoch<<','<<p<<','<<d<<','<<c<<",\""<<outlook(c)<<"\","<<rain_risk(p,d,rh)<<'\n';
    }catch(...){std::cerr<<"Invalid observation: "<<line<<'\n';return 2;}
  }
}
