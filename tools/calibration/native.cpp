// Stable C ABI for the host-only calibration tool; use the actual firmware math.
#include "../../components/weather_forecast/forecast_math.h"
#include <cstddef>
using namespace esphome::weather_forecast;
extern "C" void predict_batch(const float *features, std::size_t count,
                             const float *params, int southern,
                             char *codes, char *risks) {
  RegionalProfile p;
  p.pressure_min=params[0]; p.pressure_max=params[1];
  p.rising_threshold=params[2]; p.falling_threshold=params[3];
  p.wind_weight=params[4]; p.season_weight=params[5];
  p.rain_pressure=params[6]; p.rain_falling_threshold=params[7]; p.rain_humidity=params[8];
  for(std::size_t i=0;i<count;++i){
    const float *x=features+5*i; // pressure, 3h trend, humidity, wind, month
    codes[i]=zambretti(x[0],x[1],x[3],int(x[4]),southern!=0,p);
    const char *risk=rain_risk(x[0],x[1],x[2],p);
    risks[i]=risk[0]; // U, L, M, H
  }
}
