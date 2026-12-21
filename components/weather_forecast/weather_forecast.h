#pragma once
#include "esphome/core/component.h"
#include "esphome/core/hal.h"
#include "esphome/components/sensor/sensor.h"
#include "esphome/components/text_sensor/text_sensor.h"
#include "forecast_math.h"
#include <algorithm>
#include <cstdio>
#include "esphome/components/time/real_time_clock.h"
namespace esphome { namespace weather_forecast {
class Forecast : public PollingComponent {
 public:
  void set_temperature_trend(sensor::Sensor *s){temp_trend_=s;}
  void set_humidity_trend(sensor::Sensor *s){hum_trend_=s;}
  void set_pressure_trend_1h(sensor::Sensor *s){p1_=s;}
  void set_pressure_trend_12h(sensor::Sensor *s){p12_=s;}
  void set_fog_risk(text_sensor::TextSensor *s){fog_=s;}
  void set_frost_risk(text_sensor::TextSensor *s){frost_=s;}
  void set_rain_risk(text_sensor::TextSensor *s){rain_=s;}
  void set_coverage(sensor::Sensor *s){coverage_=s;}
  void set_observation(text_sensor::TextSensor *s){observation_=s;}
  void set_wind_speed(sensor::Sensor *s){ws_=s;}
  void set_wind_direction(sensor::Sensor *s){wd_=s;}
  void set_clock(time::RealTimeClock *s){clock_=s;}
  void set_southern_hemisphere(bool v){southern_=v;}
  void set_regional_profile(float pmin,float pmax,float rising,float falling,float wind,float season,
                            float rain_pressure,float rain_falling,float rain_humidity){
    profile_.pressure_min=pmin; profile_.pressure_max=pmax;
    profile_.rising_threshold=rising; profile_.falling_threshold=falling;
    profile_.wind_weight=wind; profile_.season_weight=season;
    profile_.rain_pressure=rain_pressure; profile_.rain_falling_threshold=rain_falling;
    profile_.rain_humidity=rain_humidity;
  }
  void set_code(text_sensor::TextSensor *s){code_=s;}
  void set_pressure(sensor::Sensor *s){p_=s;}
  void set_temperature(sensor::Sensor *s){t_=s;}
  void set_humidity(sensor::Sensor *s){h_=s;}
  void set_trend(sensor::Sensor *s){trend_=s;}
  void set_sea_level_pressure(sensor::Sensor *s){sea_=s;}
  void set_dew_point(sensor::Sensor *s){dew_=s;}
  void set_outlook(text_sensor::TextSensor *s){out_=s;}
  void set_status(text_sensor::TextSensor *s){status_=s;}
  void set_altitude(float v){alt_=v;}
  void set_pressure_offset(float v){offset_=v;}
  void set_pressure_is_sea_level(bool v){corrected_=v;}
  void setup() override {
    p_->add_on_state_callback([this](float v){ pt_=millis(); pv_=valid(v,300,1100); });
    t_->add_on_state_callback([this](float v){ tt_=millis(); tv_=valid(v,-60,60); });
    h_->add_on_state_callback([this](float v){ ht_=millis(); hv_=valid(v,0.1f,100); });
    ws_->add_on_state_callback([this](float v){ wt_=millis(); wv_=valid(v,0,100); });
    wd_->add_on_state_callback([this](float v){ dt_=millis(); dv_=valid(v,0,360); });
    status_->publish_state("Collecting");
    out_->publish_state("Unknown");
    code_->publish_state("?");
    set_interval("sample",1000,[this](){
      if(pv_ && millis()-pt_<=30000){ sum_+=p_->state; ++n_; }
      else { pv_=false; invalidate(); }
      if(wv_ && dv_ && millis()-wt_<=30000 && millis()-dt_<=30000) wind_.add(wd_->state,ws_->state);
      else { if(millis()-wt_>30000)wv_=false; if(millis()-dt_>30000)dv_=false; }
      if(tv_ && millis()-tt_<=30000){tsum_+=t_->state;++tn_;}
      if(hv_ && millis()-ht_<=30000){hsum_+=h_->state;++hn_;}
      if(millis()-tt_>30000) tv_=false;
      if(millis()-ht_>30000) hv_=false;
      if(!tv_ || !hv_){
        if(std::isfinite(dew_->state)) dew_->publish_state(NAN);
        if(fog_ && fog_->state!="Unknown") fog_->publish_state("Unknown");
        if(frost_ && frost_->state!="Unknown") frost_->publish_state("Unknown");
        if(rain_ && rain_->state!="Unknown") rain_->publish_state("Unknown");
        if(status_->state=="Ready") status_->publish_state("Degraded");
      }
    });
  }
  void update() override {
    uint32_t now=millis();
    float mean=n_ ? sum_/n_ : NAN;
    unsigned n=n_; sum_=0; n_=0;
    float tm=tn_>=240?tsum_/tn_:NAN, hm=hn_>=240?hsum_/hn_:NAN;
    tsum_=hsum_=0; tn_=hn_=0;
    if(coverage_) coverage_->publish_state(std::min(100.0f,n/3.0f));
    float direction=wind_.direction(); wind_=WindMean{};
    int month=0;
    if(clock_){auto stamp=clock_->now(); if(stamp.is_valid())month=stamp.month;}
    if(!pv_ || now-pt_>30000 || n<240){ invalidate(); return; }
    float p=mean+offset_; if(!corrected_) p=sea_pressure(p,alt_);
    if(!valid(p,850,1100)){ invalidate(); return; }
    history_.add(now,p,tm,hm);
    if(temp_trend_)temp_trend_->publish_state(history_.trend(now,1));
    if(hum_trend_)hum_trend_->publish_state(history_.trend(now,2));
    if(p1_)p1_->publish_state(history_.trend(now,0,3600000u));
    if(p12_)p12_->publish_state(history_.trend(now,0,43200000u));
    sea_->publish_state(p);
    float d=history_.trend(now); trend_->publish_state(d);
    float t=tv_ && now-tt_<=30000 ? t_->state:NAN;
    float rh=hv_ && now-ht_<=30000 ? h_->state:NAN;
    float ws=wv_ && now-wt_<=30000 ? ws_->state:NAN;
    float dp=dew(t,rh);
    dew_->publish_state(dp);
    if(fog_) fog_->publish_state(fog_risk(t,rh,ws));
    if(frost_) frost_->publish_state(frost_risk(t,dp));
    if(rain_) rain_->publish_state(rain_risk(p,d,hm,profile_));
    char c=zambretti(p,d,direction,month,southern_,profile_);
    if(observation_){
      char buf[160];
      std::snprintf(buf,sizeof(buf),"%lu,%.4f,%.4f,%.4f,%.4f,%d,%c,%s",
        static_cast<unsigned long>(now/1000),p,tm,hm,direction,month,c,rain_risk(p,d,hm,profile_));
      observation_->publish_state(buf);
    }
    code_->publish_state(std::string(1,c));
    out_->publish_state(outlook(c));
    status_->publish_state(!std::isfinite(d) ? "Collecting" : (tv_ && hv_ ? "Ready":"Degraded"));
  }
 protected:
  void invalidate(){
    if(status_->state=="Unavailable") return;
    status_->publish_state("Unavailable"); out_->publish_state("Unknown");
    code_->publish_state("?");
    if(observation_)observation_->publish_state("Unavailable");
    if(temp_trend_)temp_trend_->publish_state(NAN);
    if(hum_trend_)hum_trend_->publish_state(NAN);
    if(p1_)p1_->publish_state(NAN);
    if(p12_)p12_->publish_state(NAN);
    if(fog_) fog_->publish_state("Unknown");
    if(frost_) frost_->publish_state("Unknown");
    if(rain_) rain_->publish_state("Unknown");
    trend_->publish_state(NAN); sea_->publish_state(NAN); dew_->publish_state(NAN);
  }
  sensor::Sensor *p_{},*t_{},*h_{},*trend_{},*sea_{},*dew_{};
  text_sensor::TextSensor *out_{},*status_{};
  sensor::Sensor *ws_{},*wd_{};
  text_sensor::TextSensor *code_{};
  time::RealTimeClock *clock_{};
  WindMean wind_;
  uint32_t wt_=0,dt_=0;
  bool wv_=false,dv_=false,southern_=false;
  text_sensor::TextSensor *fog_{},*frost_{},*rain_{};
  sensor::Sensor *coverage_{};
  sensor::Sensor *temp_trend_{},*hum_trend_{},*p1_{},*p12_{};
  float tsum_=0,hsum_=0;
  unsigned tn_=0,hn_=0;
  text_sensor::TextSensor *observation_{};
  History history_;
  RegionalProfile profile_;
  uint32_t pt_=0,tt_=0,ht_=0;
  bool pv_=false,tv_=false,hv_=false,corrected_=false;
  float alt_=0,offset_=0,sum_=0;
  unsigned n_=0;
};
}}
