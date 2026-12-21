#include "../components/weather_forecast/forecast_math.h"
#include <cassert>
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
}
