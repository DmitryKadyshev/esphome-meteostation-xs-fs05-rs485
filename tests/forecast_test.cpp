#include "../components/weather_forecast/forecast_math.h"
#include <cassert>
#include <string>
using namespace esphome::weather_forecast;
int main(){
  assert(std::abs(sea_pressure(1000,0)-1000)<0.01);
  assert(sea_pressure(950,500)>950);
  assert(std::abs(dew(20,100)-20)<0.01);
  assert(std::isnan(dew(20,0)));
  History h;
  assert(std::isnan(h.trend(0)));
  for(unsigned i=0;i<=36;++i) h.add(i*300000u,1000+i/12.0f);
  assert(std::abs(h.trend(10800000)-3)<0.01);
  History wrap;
  uint32_t start=0xfff00000u;
  for(unsigned i=0;i<=36;++i) wrap.add(start+i*300000u,1020-i/12.0f);
  assert(std::abs(wrap.trend(start+10800000u)+3)<0.01);
  History sparse; sparse.add(0,1000); sparse.add(10800000,1003);
  assert(std::isnan(sparse.trend(10800000)));
  assert(zambretti(1035,0)=='A');
  assert(zambretti(1006,-3)=='R');
  assert(zambretti(1006,-3,45,7)=='R');
  assert(zambretti(1030,3)=='A');
  assert(zambretti(950,-3)=='Z');
  assert(zambretti(NAN,0)=='?');
  assert(zambretti(1010,0,0,0,false)==zambretti(1010,0,180,0,true));
  RegionalProfile region;
  assert(zambretti(1006,-3,45,7,false,region)==zambretti(1006,-3,45,7,false));
  region.pressure_min=980; region.pressure_max=1040;
  region.wind_weight=0; region.season_weight=0;
  assert(zambretti(1010,0,180,7,false,region)==zambretti(1000,0));
  region.rain_pressure=1015; region.rain_humidity=70;
  assert(std::string(rain_risk(1010,0,75,region))=="Medium");
  assert(std::string(rain_risk(1010,0,75))=="Low");
  History hourly;
  for(unsigned i=0;i<4;++i)hourly.add(i*3600000u,1000+i,NAN,NAN,3600000u);
  assert(std::abs(hourly.trend(10800000u,0,10800000u,3600000u)-3)<0.01);
  hourly.add(5*3600000u,1005,NAN,NAN,3600000u);
  assert(std::isnan(hourly.trend(5*3600000u,0,10800000u,3600000u)));
  WindMean w;
  for(int i=0;i<30;++i){w.add(359,2);w.add(1,2);}
  assert(w.direction()<2 || w.direction()>358);
  WindMean calm; for(int i=0;i<60;++i)calm.add(180,0);
  assert(std::isnan(calm.direction()));
  History full;
  for(unsigned i=0;i<600;++i)full.add(i*300000u,1000+i/12.0f);
  assert(full.count==288);
  assert(std::abs(full.trend(599*300000u)-3)<0.01);
  assert(std::string(fog_risk(10,100,1))=="High");
  assert(std::string(fog_risk(10,100,NAN))=="Unknown");
  assert(std::string(frost_risk(-1,-2))=="High");
  assert(std::string(rain_risk(1000,-4,90))=="High");
  assert(std::string(rain_risk(1000,NAN,90))=="Unknown");
  full.add(600*300000u+3600000u,1010);
  assert(full.count==1);
  assert(std::isnan(full.trend(600*300000u+3600000u)));
  History multi;
  for(unsigned i=0;i<=144;++i)multi.add(i*300000u,1000+i/12.0f,10+i/12.0f,80-i/12.0f);
  assert(std::abs(multi.trend(43200000u,1)-3)<0.01);
  assert(std::abs(multi.trend(43200000u,2)+3)<0.01);
  assert(std::abs(multi.trend(43200000u,0,3600000u)-1)<0.01);
  assert(std::abs(multi.trend(43200000u,0,43200000u)-12)<0.01);
  assert(std::isnan(h.trend(10800000u,1)));
}
