"""Check package structure and render translations with stand-ins for HA state functions.

This is not a full Home Assistant configuration/runtime test.
"""
from pathlib import Path
import unittest

import yaml
from jinja2 import Environment, StrictUndefined

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "homeassistant" / "localization_ru.yaml"
DASHBOARD = ROOT / "homeassistant" / "dashboard_ru.yaml"
PREFIX = "sensor.xs_fs05_"
OUTLOOK = {
    "Fair or improving": "Хорошая погода или её улучшение",
    "Mostly fair": "Преимущественно хорошая погода",
    "Variable, showers possible": "Переменчивая погода, возможны ливни",
    "Unsettled, precipitation possible": "Неустойчивая погода, возможны осадки",
    "Very unsettled": "Очень неустойчивая погода",
    "Unknown": "Недостаточно данных",
}
STATUS = {
    "Collecting": "Накопление данных",
    "Ready": "Готов",
    "Degraded": "Ограниченный прогноз",
    "Unavailable": "Нет данных датчика",
    "Unknown": "Неизвестно",
}
RISK = {
    "Low": "Низкий", "Medium": "Средний", "High": "Высокий",
    "Unknown": "Недостаточно данных",
}
EXPECTED = {
    "local_weather_outlook": OUTLOOK,
    "forecast_status": STATUS,
    "fog_risk": RISK,
    "frost_risk": RISK,
    "rain_risk": RISK,
}


class LocalizationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        config = yaml.safe_load(PACKAGE.read_text(encoding="utf-8"))
        cls.sensors = {
            sensor["default_entity_id"]: sensor
            for block in config["template"] for sensor in block["sensor"]
        }
        cls.env = Environment(undefined=StrictUndefined)

    def render(self, key, values, field):
        sensor = self.sensors[PREFIX + key + "_ru"]
        return self.env.from_string(sensor[field]).render(
            states=lambda entity: values.get(entity, "unknown"),
            has_value=lambda entity: values.get(entity, "unknown")
            not in ("unknown", "unavailable"),
        ).strip()

    def test_translations(self):
        for key, translations in EXPECTED.items():
            for source, expected in translations.items():
                with self.subTest(sensor=key, source=source):
                    values = {PREFIX + key: source}
                    self.assertEqual(self.render(key, values, "state"), expected)
                    self.assertEqual(self.render(key, values, "availability"), "True")

    def test_unavailable_unknown_and_absent(self):
        for key in EXPECTED:
            for values in ({}, {PREFIX + key: "unknown"}, {PREFIX + key: "unavailable"}):
                with self.subTest(sensor=key, values=values):
                    self.assertEqual(self.render(key, values, "availability"), "False")

    def test_unrecognized_firmware_state(self):
        for key in EXPECTED:
            values = {PREFIX + key: "Future new state"}
            self.assertEqual(self.render(key, values, "state"), "Неизвестное состояние")
            self.assertEqual(self.render(key, values, "availability"), "True")

    def test_entity_ids_and_dashboard(self):
        expected_ids = {PREFIX + key + "_ru" for key in EXPECTED}
        self.assertEqual(set(self.sensors), expected_ids)
        unique_ids = [sensor["unique_id"] for sensor in self.sensors.values()]
        self.assertEqual(len(unique_ids), len(set(unique_ids)))
        dashboard = yaml.safe_load(DASHBOARD.read_text(encoding="utf-8"))
        ids = [row["entity"] for card in dashboard["cards"] for row in card["entities"]]
        self.assertTrue(expected_ids <= set(ids))
        self.assertIn(PREFIX + "zambretti_code", ids)
        self.assertTrue(all(PREFIX + key not in ids for key in EXPECTED))
        self.assertEqual(len(ids), len(set(ids)))


if __name__ == "__main__":
    unittest.main()
