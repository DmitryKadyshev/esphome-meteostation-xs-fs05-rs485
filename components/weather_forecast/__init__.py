import esphome.codegen as cg
import esphome.config_validation as cv
from esphome.components import sensor, text_sensor
from esphome.const import CONF_ID

DEPENDENCIES = ["sensor"]
AUTO_LOAD = ["text_sensor"]
ns = cg.esphome_ns.namespace("weather_forecast")
Forecast = ns.class_("Forecast", cg.PollingComponent)
CONFIG_SCHEMA = cv.Schema({
    cv.GenerateID(): cv.declare_id(Forecast),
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
    for key in ("pressure", "temperature", "humidity"):
        cg.add(getattr(var, "set_" + key)(await cg.get_variable(config[key])))
    for key in ("altitude", "pressure_offset", "pressure_is_sea_level"):
        cg.add(getattr(var, "set_" + key)(config[key]))
    for key in ("trend", "sea_level_pressure", "dew_point"):
        cg.add(getattr(var, "set_" + key)(await sensor.new_sensor(config[key])))
    for key in ("outlook", "status"):
        cg.add(getattr(var, "set_" + key)(await text_sensor.new_text_sensor(config[key])))
