#pragma once
#include "esphome/core/component.h"
#include "esphome/core/hal.h"
#include "esphome/components/sensor/sensor.h"
#include "esphome/components/text_sensor/text_sensor.h"
#include "forecast_math.h"
namespace esphome { namespace weather_forecast {
class Forecast : public PollingComponent {
 public:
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
    status_->publish_state("Collecting");
    set_interval("sample",1000,[this](){
      if(pv_ && millis()-pt_<=30000){ sum_+=p_->state; ++n_; }
      else { pv_=false; invalidate(); }
      if(millis()-tt_>30000) tv_=false;
      if(millis()-ht_>30000) hv_=false;
    });
  }
  void update() override {
    uint32_t now=millis();
    float mean=n_ ? sum_/n_ : NAN;
    unsigned n=n_; sum_=0; n_=0;
    if(!pv_ || now-pt_>30000 || n<240){ invalidate(); return; }
    float p=mean+offset_; if(!corrected_) p=sea_pressure(p,alt_);
    if(!valid(p,850,1100)){ invalidate(); return; }
    history_.add(now,p); sea_->publish_state(p);
    float d=history_.trend(now); trend_->publish_state(d);
    dew_->publish_state(tv_ && hv_ && now-tt_<=30000 && now-ht_<=30000 ? dew(t_->state,h_->state):NAN);
    out_->publish_state(outlook(p,d));
    status_->publish_state(!std::isfinite(d) ? "Collecting" : (tv_ && hv_ ? "Ready":"Degraded"));
  }
 protected:
  void invalidate(){
    if(status_->state=="Unavailable") return;
    status_->publish_state("Unavailable"); out_->publish_state("Unknown");
    trend_->publish_state(NAN); sea_->publish_state(NAN); dew_->publish_state(NAN);
  }
  sensor::Sensor *p_{},*t_{},*h_{},*trend_{},*sea_{},*dew_{};
  text_sensor::TextSensor *out_{},*status_{};
  History history_;
  uint32_t pt_=0,tt_=0,ht_=0;
  bool pv_=false,tv_=false,hv_=false,corrected_=false;
  float alt_=0,offset_=0,sum_=0;
  unsigned n_=0;
};
}}
