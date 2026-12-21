import esphome.codegen as cg
import esphome.config_validation as cv
from esphome.components import sensor, text_sensor, time
from esphome.const import CONF_ID

DEPENDENCIES = ["sensor"]
AUTO_LOAD = ["text_sensor", "time"]
ns = cg.esphome_ns.namespace("weather_forecast")
Forecast = ns.class_("Forecast", cg.PollingComponent)
CONFIG_SCHEMA = cv.Schema({
    cv.GenerateID(): cv.declare_id(Forecast),
    cv.Required("wind_speed"): cv.use_id(sensor.Sensor),
    cv.Required("wind_direction"): cv.use_id(sensor.Sensor),
    cv.Optional("clock"): cv.use_id(time.RealTimeClock),
    cv.Optional("southern_hemisphere", default=False): cv.boolean,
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
}).extend(cv.polling_component_schema("5min"))

async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
    for key in ("pressure", "temperature", "humidity", "wind_speed", "wind_direction"):
        cg.add(getattr(var, "set_" + key)(await cg.get_variable(config[key])))
    for key in ("altitude", "pressure_offset", "pressure_is_sea_level", "southern_hemisphere"):
        cg.add(getattr(var, "set_" + key)(config[key]))
    for key in ("trend", "sea_level_pressure", "dew_point"):
        cg.add(getattr(var, "set_" + key)(await sensor.new_sensor(config[key])))
    if "clock" in config:
        cg.add(var.set_clock(await cg.get_variable(config["clock"])))
    for key in ("outlook", "status", "code"):
        cg.add(getattr(var, "set_" + key)(await text_sensor.new_text_sensor(config[key])))
