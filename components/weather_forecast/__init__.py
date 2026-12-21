import esphome.codegen as cg
import esphome.config_validation as cv
from esphome.components import sensor, text_sensor, time
from esphome.const import CONF_ID

DEPENDENCIES = ["sensor"]
AUTO_LOAD = ["text_sensor", "time"]
ns = cg.esphome_ns.namespace("weather_forecast")
Forecast = ns.class_("Forecast", cg.PollingComponent)
def _invalid_interval():
    raise cv.Invalid("weather_forecast requires a 5min update_interval")

# Regional profile is optional. Defaults reproduce the original model.
PROFILE_FIELDS = {
    "pressure_min": (950, 850, 1090),
    "pressure_max": (1050, 860, 1100),
    "rising_threshold": (1.5, 0.1, 10),
    "falling_threshold": (1.5, 0.1, 10),
    "wind_weight": (1, 0, 2),
    "season_weight": (1, 0, 2),
    "rain_pressure": (1005, 850, 1100),
    "rain_falling_threshold": (1.5, 0.1, 3),
    "rain_humidity": (80, 0.1, 100),
}

def validate_profile(config):
    if config["pressure_max"] - config["pressure_min"] < 10:
        raise cv.Invalid("regional_profile pressure_max must exceed pressure_min by at least 10 hPa")
    return config

PROFILE_SCHEMA = cv.All(cv.Schema({
    cv.Optional(key, default=default): cv.float_range(min=lo, max=hi)
    for key, (default, lo, hi) in PROFILE_FIELDS.items()
}), validate_profile)

CONFIG_SCHEMA = cv.Schema({
    cv.GenerateID(): cv.declare_id(Forecast),
    cv.Required("wind_speed"): cv.use_id(sensor.Sensor),
    cv.Required("wind_direction"): cv.use_id(sensor.Sensor),
    cv.Optional("clock"): cv.use_id(time.RealTimeClock),
    cv.Optional("southern_hemisphere", default=False): cv.boolean,
    cv.Optional("regional_profile"): PROFILE_SCHEMA,
    cv.Optional("fog_risk"): text_sensor.text_sensor_schema(),
    cv.Optional("frost_risk"): text_sensor.text_sensor_schema(),
    cv.Optional("rain_risk"): text_sensor.text_sensor_schema(),
    cv.Optional("coverage"): sensor.sensor_schema(unit_of_measurement="%", accuracy_decimals=0),
    cv.Optional("temperature_trend"): sensor.sensor_schema(unit_of_measurement="°C", accuracy_decimals=1),
    cv.Optional("humidity_trend"): sensor.sensor_schema(unit_of_measurement="%", accuracy_decimals=1),
    cv.Optional("pressure_trend_1h"): sensor.sensor_schema(unit_of_measurement="hPa", accuracy_decimals=1),
    cv.Optional("pressure_trend_12h"): sensor.sensor_schema(unit_of_measurement="hPa", accuracy_decimals=1),
    cv.Optional("observation"): text_sensor.text_sensor_schema(),
    cv.Required("code"): text_sensor.text_sensor_schema(),
    cv.Required("pressure"): cv.use_id(sensor.Sensor),
    cv.Required("temperature"): cv.use_id(sensor.Sensor),
    cv.Required("humidity"): cv.use_id(sensor.Sensor),
    cv.Optional("altitude", default=0): cv.float_range(min=-500, max=4000),
    cv.Optional("pressure_offset", default=0): cv.float_range(min=-50, max=50),
    cv.Optional("pressure_is_sea_level", default=False): cv.boolean,
    cv.Required("trend"): sensor.sensor_schema(unit_of_measurement="hPa", accuracy_decimals=1),
    cv.Required("sea_level_pressure"): sensor.sensor_schema(unit_of_measurement="hPa", accuracy_decimals=1),
    cv.Required("dew_point"): sensor.sensor_schema(unit_of_measurement="°C", accuracy_decimals=1),
    cv.Required("outlook"): text_sensor.text_sensor_schema(),
    cv.Required("status"): text_sensor.text_sensor_schema(),
}).extend(cv.polling_component_schema("5min")).extend({cv.Optional("update_interval", default="5min"): cv.All(cv.positive_time_period_milliseconds, lambda v: v if v.total_milliseconds == 300000 else _invalid_interval())})

async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
    if "regional_profile" in config:
        cg.add(var.set_regional_profile(*(config["regional_profile"][key] for key in PROFILE_FIELDS)))
    for key in ("pressure", "temperature", "humidity", "wind_speed", "wind_direction"):
        cg.add(getattr(var, "set_" + key)(await cg.get_variable(config[key])))
    for key in ("altitude", "pressure_offset", "pressure_is_sea_level", "southern_hemisphere"):
        cg.add(getattr(var, "set_" + key)(config[key]))
    for key in ("trend", "sea_level_pressure", "dew_point"):
        cg.add(getattr(var, "set_" + key)(await sensor.new_sensor(config[key])))
    for key in ("temperature_trend", "humidity_trend", "pressure_trend_1h", "pressure_trend_12h"):
        if key in config:
            cg.add(getattr(var, "set_" + key)(await sensor.new_sensor(config[key])))
    if "coverage" in config:
        cg.add(var.set_coverage(await sensor.new_sensor(config["coverage"])))
    for key in ("fog_risk", "frost_risk", "rain_risk"):
        if key in config:
            cg.add(getattr(var, "set_" + key)(await text_sensor.new_text_sensor(config[key])))
    if "observation" in config:
        cg.add(var.set_observation(await text_sensor.new_text_sensor(config["observation"])))
    if "clock" in config:
        cg.add(var.set_clock(await cg.get_variable(config["clock"])))
    for key in ("outlook", "status", "code"):
        cg.add(getattr(var, "set_" + key)(await text_sensor.new_text_sensor(config[key])))
