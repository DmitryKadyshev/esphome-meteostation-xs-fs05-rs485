"""Convert hourly ERA5 into causal forecast features and future precipitation labels."""
import datetime as dt
import math
from ctypes import c_float
from dataclasses import dataclass
from zoneinfo import ZoneInfo
from download_era5 import bounds, validate_part


@dataclass(frozen=True)
class Sample:
    epoch: int
    pressure: float
    trend: float
    humidity: float
    wind: float
    month: int
    wet: bool
    persistent_wet: bool


def prepare(dataset, horizon=6, threshold=0.1, timezone=None):
    if horizon not in (6, 12) or not math.isfinite(threshold) or threshold <= 0:
        raise ValueError("invalid target horizon/precipitation threshold")
    if dataset.get("schema") != 1 or dataset.get("model") != "era5" or dataset.get("provider") != "open-meteo":
        raise ValueError("unsupported dataset (expected fixed ERA5 model via Open-Meteo)")
    latitude, longitude = dataset["requested_latitude"], dataset["requested_longitude"]
    start, end = bounds(latitude, longitude, dataset["start"], dataset["end"])
    zone = ZoneInfo(timezone) if timezone else None
    hours = []
    current = start
    grid = None
    for part in dataset["parts"]:
        first, last = dt.date.fromisoformat(part["start"]), dt.date.fromisoformat(part["end"])
        if first != current or last < first or last > end:
            raise ValueError("non-contiguous dataset chunks")
        data = part["response"]
        validate_part(data, first, last)
        coords = (data["latitude"], data["longitude"])
        if grid is not None and grid != coords:
            raise ValueError("ERA5 grid coordinates changed between chunks")
        grid = coords
        hourly = data["hourly"]
        for i, stamp in enumerate(hourly["time"]):
            timestamp = dt.datetime.fromisoformat(stamp).replace(tzinfo=dt.timezone.utc)
            hours.append((int(timestamp.timestamp()), hourly["pressure_msl"][i],
                          hourly["relative_humidity_2m"][i], hourly["wind_speed_10m"][i],
                          hourly["wind_direction_10m"][i], hourly["precipitation"][i],
                          timestamp.astimezone(zone).month if zone else 0))
        current = last + dt.timedelta(days=1)
    if current != end + dt.timedelta(days=1):
        raise ValueError("incomplete dataset date range")
    def valid(value, lo, hi):
        return value is not None and lo <= value <= hi

    samples = []
    rejected = 0
    # Four *real* consecutive hourly points, OLS slope times 3 h.
    # No interpolation and no use of future features.
    for i in range(max(3, horizon - 1), len(hours) - horizon):
        epoch, p, rh, speed, direction, _, month = hours[i]
        ps = [hour[1] for hour in hours[i-3:i+1]]
        # ERA5 hourly total ends at its timestamp. Target (t, t+h], never at t.
        future = [hour[5] for hour in hours[i+1:i+horizon+1]]
        past = [hour[5] for hour in hours[i-horizon+1:i+1]]
        if (not all(valid(x, 850, 1100) for x in ps) or
                not valid(rh, 0.1, 100) or
                not all(valid(x, 0, float("inf")) for x in future + past)):
            rejected += 1
            continue
        # Firmware History stores pressure as float32; preserve its rounding.
        ps = [c_float(x).value for x in ps]
        trend = 0.6 * (-1.5*ps[0] - 0.5*ps[1] + 0.5*ps[2] + 1.5*ps[3])
        wind = direction if valid(speed, 0.5, 100) and valid(direction, 0, 360) else math.nan
        samples.append(Sample(epoch, p, trend, rh, wind, month,
                              math.fsum(future) >= threshold, math.fsum(past) >= threshold))
    return samples, dict(grid_latitude=grid[0], grid_longitude=grid[1],
                         total_hours=len(hours), rejected_hours=rejected,
                         feature_and_label_hours=len(samples))


def split(samples, validation_start, horizon):
    """Chronological holdout; purge training labels crossing the cutoff."""
    train = [s for s in samples if s.epoch + horizon*3600 < validation_start]
    test = [s for s in samples if s.epoch >= validation_start]
    return train, test
