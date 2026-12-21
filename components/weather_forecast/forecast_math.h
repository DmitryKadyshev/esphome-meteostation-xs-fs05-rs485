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
  struct Sample { uint32_t time; float p,t,rh; };
  Sample data[288]{};
  unsigned next=0, count=0;
  void add(uint32_t now,float p,float t=NAN,float rh=NAN,uint32_t max_gap=1800000u) {
    if(!valid(p,850,1100)) return;
    if(count && now-data[(next+287)%288].time>max_gap) { next=0; count=0; }
    data[next]={now,p,t,rh}; next=(next+1)%288; if(count<288) ++count;
  }
  float trend(uint32_t now, unsigned field=0, uint32_t window=10800000u, uint32_t step=300000u) const {
    // Regression over the last three hours; require full span and 80% coverage.
    double sx=0,sy=0,sxx=0,sxy=0; unsigned n=0; uint32_t oldest=0;
    for(unsigned i=0;i<count;++i) {
      auto s=data[i]; uint32_t age=now-s.time;
      if(age>window+(step==300000u?300000u:0u)) continue;
      float value=field==1?s.t:field==2?s.rh:s.p;
      if(!std::isfinite(value)) continue;
      if(age>oldest) oldest=age;
      double x=-double(age)/3600000.0, y=value-(field==0?1000.0:0.0);
      sx+=x; sy+=y; sxx+=x*x; sxy+=x*y; ++n;
    }
    double d=n*sxx-sx*sx;
    if(n<(window/step+1)*0.8f || oldest+15000u<window || d<=0) return NAN;
    return float((window/3600000.0)*(n*sxy-sx*sy)/d);
  }
};
// Zambretti-style pressure equations, 16-sector wind correction.
// Unknown wind and season are neutral. Southern hemisphere rotates wind.
struct WindMean {
  float x=0,y=0; unsigned n=0;
  void add(float degrees,float speed) {
    if(!valid(degrees,0,360)||!valid(speed,0.5f,100)) return;
    float a=degrees*0.01745329252f; x+=std::cos(a); y+=std::sin(a); ++n;
  }
  float direction() const {
    if(n<30 || std::sqrt(x*x+y*y)<0.3f*n) return NAN;
    float a=std::atan2(y,x)*57.2957795f; return a<0?a+360:a;
  }
};
// All defaults preserve the 1.1.0-rc1 math. Pressure bounds refer to
// regional mean sea level pressure, not sensor validity bounds.
struct RegionalProfile {
  float pressure_min=950, pressure_max=1050;
  float rising_threshold=1.5f, falling_threshold=1.5f;
  float wind_weight=1, season_weight=1;
  float rain_pressure=1005, rain_falling_threshold=1.5f, rain_humidity=80;
};
inline char zambretti(float p,float delta,float wind=NAN,int month=0,bool southern=false,
                     const RegionalProfile &profile=RegionalProfile{}) {
  if(!valid(p,850,1100)||!std::isfinite(delta)||
     !valid(profile.pressure_min,850,1090)||!valid(profile.pressure_max,860,1100)||
     profile.pressure_max-profile.pressure_min<10) return '?';
  if(profile.pressure_min!=950 || profile.pressure_max!=1050)
    p=950+100*(p-profile.pressure_min)/(profile.pressure_max-profile.pressure_min);
  if(valid(wind,0,360)){
    const float offsets[]={5.2f,4.2f,3.2f,1.05f,-1.05f,-2.1f,-3.15f,-4.2f,-5.2f,-4.2f,-3.15f,-2.1f,-1.05f,1.05f,2.1f,4.2f};
    unsigned sector=unsigned(wind/22.5f+0.5f)%16;
    p+=profile.wind_weight*offsets[(sector+(southern?8:0))%16];
  }
  bool warm=month>=1 && month<=12 && ((month>=4 && month<=9)!=southern);
  const char *table; float z; int max;
  if(delta>=profile.rising_threshold){ if(warm)p+=3.2f*profile.season_weight; z=0.1740f*(1031.40f-p); table="ABBCFGIJLMMQTY"; max=13; }
  else if(delta<=-profile.falling_threshold){ if(warm)p-=3.2f*profile.season_weight; z=0.1553f*(1029.95f-p); table="BDHORUVXXZ"; max=9; }
  else { z=0.2314f*(1030.81f-p); table="ABBBEKNNPPSWWXXXZ"; max=16; }
  int i=int(std::round(z)); if(i<0)i=0; if(i>max)i=max;
  return table[i];
}
// Qualitative local indicators, not calibrated probabilities.
inline const char *fog_risk(float t,float rh,float wind){
  float dp=dew(t,rh);
  if(!std::isfinite(dp)||!valid(wind,0,100))return "Unknown";
  if(t-dp<=1 && wind<=2)return "High";
  if(t-dp<=3 && wind<=4)return "Medium";
  return "Low";
}
inline const char *frost_risk(float t,float dp){
  if(!valid(t,-60,60)||!valid(dp,-100,60))return "Unknown";
  if(t<=0)return "High";
  if(t<=3 && dp<=1)return "Medium";
  return "Low";
}
inline const char *rain_risk(float p,float delta,float rh,const RegionalProfile &profile=RegionalProfile{}){
  if(!valid(p,850,1100)||!std::isfinite(delta)||!valid(rh,0.1f,100))return "Unknown";
  if(delta<=-3 && rh>=85)return "High";
  if(delta<=-profile.rain_falling_threshold || (p<profile.rain_pressure && rh>=profile.rain_humidity))return "Medium";
  return "Low";
}
inline const char *outlook(char code){
  if(code=='?')return "Unknown";
  if(code<='C')return "Fair or improving";
  if(code<='G')return "Mostly fair";
  if(code<='M')return "Variable, showers possible";
  if(code<='S')return "Unsettled, precipitation possible";
  return "Very unsettled";
}
}}
