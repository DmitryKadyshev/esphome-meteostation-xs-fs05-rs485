#pragma once
#include <cmath>
#include <cstdint>
namespace esphome { namespace weather_forecast {
inline bool valid(float v, float lo, float hi) { return std::isfinite(v) && v >= lo && v <= hi; }
inline float sea_pressure(float p, float altitude) {
  return p / std::pow(1.0f - altitude / 44330.0f, 5.255f);
}
inline float dew(float t, float rh) {
  if (!valid(t,-60,60) || !valid(rh,0.1f,100)) return NAN;
  float g = std::log(rh/100) + 17.62f*t/(243.12f+t);
  return 243.12f*g/(17.62f-g);
}
struct History {
  struct Sample { uint32_t time; float p; };
  Sample data[288]{};
  unsigned next=0, count=0;
  void add(uint32_t now,float p) {
    data[next]={now,p}; next=(next+1)%288; if(count<288) ++count;
  }
  float trend(uint32_t now) const {
    // Regression over the last three hours; require full span and 80% coverage.
    double sx=0,sy=0,sxx=0,sxy=0; unsigned n=0; uint32_t oldest=0;
    for(unsigned i=0;i<count;++i) {
      auto s=data[i]; uint32_t age=now-s.time;
      if(age>11100000u) continue;
      if(age>oldest) oldest=age;
      double x=-double(age)/3600000.0, y=s.p-1000.0;
      sx+=x; sy+=y; sxx+=x*x; sxy+=x*y; ++n;
    }
    double d=n*sxx-sx*sx;
    if(n<29 || oldest<10800000u || d<=0) return NAN;
    return float(3*(n*sxy-sx*sy)/d);
  }
};
// Conservative pressure-only heuristic, not the full seasonal Zambretti model.
inline const char *outlook(float p,float delta) {
  if(!std::isfinite(delta)) return "Unknown";
  if(delta<=-4 || (p<1000 && delta<-1.5f)) return "Unsettled, deterioration likely";
  if(delta<-1.5f) return "Deteriorating";
  if(delta>1.5f) return "Improving";
  if(p>=1020) return "Generally settled";
  if(p<1005) return "Unsettled";
  return "Little change";
}
}}
