#!/usr/bin/env python3
"""Download fixed-model hourly ERA5 via Open-Meteo (non-commercial API)."""
import argparse
import datetime as dt
import json
import math
from pathlib import Path
import urllib.parse
import urllib.request

API = "https://archive-api.open-meteo.com/v1/archive"
VARIABLES = {
    "pressure_msl": "hPa", "temperature_2m": "°C",
    "relative_humidity_2m": "%", "wind_speed_10m": "m/s",
    "wind_direction_10m": "°", "precipitation": "mm",
    "cloud_cover": "%",
}
# Explicitly prefer the grid point and disable elevation downscaling.
ATTRIBUTION = "ERA5, Copernicus Climate Change Service / ECMWF; via Open-Meteo (CC BY 4.0)"


def bounds(latitude, longitude, start, end):
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ValueError("invalid latitude/longitude")
    start, end = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    if start < dt.date(1940, 1, 1) or end < start:
        raise ValueError("invalid ERA5 date range")
    if end >= dt.datetime.now(dt.timezone.utc).date():
        raise ValueError("end must be in the past (ERA5 has publication lag)")
    return start, end


def validate_part(part, start, end):
    """Reject malformed/partial API responses; null individual values are allowed."""
    if part.get("utc_offset_seconds") != 0:
        raise ValueError("ERA5 response must have UTC timestamps")
    hourly = part["hourly"]
    units = part["hourly_units"]
    for key, unit in VARIABLES.items():
        if units.get(key) != unit:
            raise ValueError(f"{key}: expected {unit}, got {units.get(key)}")
    expected = ((end - start).days + 1) * 24
    times = hourly["time"]
    begin = dt.datetime.combine(start, dt.time(), dt.timezone.utc)
    if len(times) != expected:
        raise ValueError("missing hours in response")
    for idx, stamp in enumerate(times):
        expected_stamp = (begin + dt.timedelta(hours=idx)).strftime("%Y-%m-%dT%H:%M")
        if stamp != expected_stamp:
            raise ValueError(f"unexpected hour: {stamp}, expected {expected_stamp}")
    for key in VARIABLES:
        values = hourly[key]
        if len(values) != expected:
            raise ValueError(f"{key}: wrong number of hourly values")
        if any(v is not None and (isinstance(v, bool) or
               not isinstance(v, (int, float)) or not math.isfinite(v)) for v in values):
            raise ValueError(f"{key}: invalid numeric value")
    for key, limit in (("latitude", 90), ("longitude", 180)):
        value = part[key]
        if not isinstance(value, (int, float)) or not -limit <= value <= limit:
            raise ValueError(f"invalid grid {key}")


def download(latitude, longitude, start, end):
    start, end = bounds(latitude, longitude, start, end)
    parts = []
    current = start
    while current <= end:
        last = min(end, dt.date(current.year, 12, 31))
        query = dict(latitude=latitude, longitude=longitude,
                     start_date=current.isoformat(), end_date=last.isoformat(),
                     models="era5", timezone="GMT", wind_speed_unit="ms",
                     temperature_unit="celsius", precipitation_unit="mm",
                     cell_selection="nearest", elevation="nan", hourly=",".join(VARIABLES))
        req = urllib.request.Request(API + "?" + urllib.parse.urlencode(query),
                                     headers={"User-Agent": "xs-fs05-era5-calibration/1"})
        # Fail explicitly on API errors; no fallback to a different weather model.
        with urllib.request.urlopen(req, timeout=120) as response:
            part = json.load(response)
        validate_part(part, current, last)
        parts.append({"start": str(current), "end": str(last), "response": part})
        print(f"Downloaded ERA5 {current} – {last}", flush=True)
        current = last + dt.timedelta(days=1)
    return dict(schema=1, model="era5", provider="open-meteo", attribution=ATTRIBUTION,
                requested_latitude=latitude, requested_longitude=longitude,
                start=str(start), end=str(end), parts=parts)


def save_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
                   encoding="utf-8")
    tmp.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--latitude", type=float, required=True)
    parser.add_argument("--longitude", type=float, required=True)
    parser.add_argument("--start", required=True, help="YYYY-MM-DD")
    parser.add_argument("--end", required=True, help="YYYY-MM-DD (ERA5 publication lag applies)")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    save_json(args.output, download(args.latitude, args.longitude, args.start, args.end))


if __name__ == "__main__":
    main()
