"""Optimize the firmware's actual C++ formulas on a historical training period."""
import ctypes
from dataclasses import dataclass, fields, replace
from pathlib import Path
import subprocess


@dataclass(frozen=True)
class Profile:
    pressure_min: float = 950
    pressure_max: float = 1050
    rising_threshold: float = 1.5
    falling_threshold: float = 1.5
    wind_weight: float = 1
    season_weight: float = 1
    rain_pressure: float = 1005
    rain_falling_threshold: float = 1.5
    rain_humidity: float = 80


class Native:
    def __init__(self, build_dir):
        # Build every invocation: no risk of testing a stale firmware algorithm.
        source = Path(__file__).with_name("native.cpp")
        output = Path(build_dir) / "forecast-native.so"
        subprocess.run(["g++", "-std=c++11", "-O2", "-Wall", "-Wextra", "-Werror",
                        "-shared", "-fPIC", str(source), "-o", str(output)], check=True)
        self.library = ctypes.CDLL(str(output.resolve()))
        self.predict_batch = self.library.predict_batch
        floatp = ctypes.POINTER(ctypes.c_float)
        self.predict_batch.argtypes = [floatp, ctypes.c_size_t, floatp, ctypes.c_int,
                                       ctypes.POINTER(ctypes.c_char), ctypes.POINTER(ctypes.c_char)]
        self.predict_batch.restype = None


class Replay:
    def __init__(self, native, samples, southern):
        self.native = native
        self.n = len(samples)
        self.southern = southern
        self.data = (ctypes.c_float * (self.n*5))(
            *(v for s in samples for v in (s.pressure, s.trend, s.humidity, s.wind, s.month)))
        self.targets = bytes(s.wet for s in samples)
        self.persistence = bytes(s.persistent_wet for s in samples)
        self.codes = ctypes.create_string_buffer(self.n)
        self.risks = ctypes.create_string_buffer(self.n)

    def predict(self, profile):
        params = (ctypes.c_float * len(fields(profile)))(*(getattr(profile, f.name) for f in fields(profile)))
        self.native.predict_batch(self.data, self.n, params, self.southern, self.codes, self.risks)
        return self.codes.raw, self.risks.raw


def metrics(predicted, actual):
    if len(predicted) != len(actual):
        raise ValueError("prediction/label size mismatch")
    tp = sum(p and a for p, a in zip(predicted, actual))
    fp = sum(p and not a for p, a in zip(predicted, actual))
    positives = sum(actual)
    fn, tn = positives - tp, len(actual) - positives - fp
    ratio = lambda n, d: n/d if d else None
    tpr, tnr = ratio(tp, tp+fn), ratio(tn, tn+fp)
    return dict(tp=tp, fp=fp, tn=tn, fn=fn, evaluated=len(actual),
                balanced_accuracy=(tpr+tnr)/2 if tpr is not None and tnr is not None else None,
                accuracy=ratio(tp+tn, len(actual)), precision=ratio(tp,tp+fp),
                recall=tpr, false_alarm_rate=ratio(fp,fp+tn))


# Zambretti N–Z: unsettled or very unsettled; binarization is not a rain probability.
CODE_LOOKUP = bytes(int(ord("N") <= i <= ord("Z")) for i in range(256))
RISK_LOOKUP = bytes(int(i in (ord("M"),ord("H"))) for i in range(256))


def predictions(replay, profile):
    codes, risks = replay.predict(profile)
    if b"?" in codes or b"U" in risks:
        raise ValueError("unexpected unknown prediction from valid features")
    return codes, codes.translate(CODE_LOOKUP), risks.translate(RISK_LOOKUP)


def fit(replay, pressures, use_season):
    """Bounded deterministic coordinate search, training data only."""
    base = Profile(season_weight=1 if use_season else 0)
    candidates = {
        "pressure_min": [920,930,940,950,960,970,980],
        "pressure_max": [1020,1030,1040,1050,1060,1070,1080],
        "rising_threshold": [0.5,1,1.5,2,2.5,3],
        "falling_threshold": [0.5,1,1.5,2,2.5,3],
        "wind_weight": [0,0.5,1,1.5],
        "season_weight": [0,0.5,1,1.5] if use_season else [0],
    }
    # Add broad distribution-derived candidates without mapping extremes blindly.
    ordered = sorted(pressures)
    low, high = ordered[int(0.01*(len(ordered)-1))], ordered[int(0.99*(len(ordered)-1))]
    candidates["pressure_min"] += [max(850, min(990, round(low-10,1)))]
    candidates["pressure_max"] += [min(1100, max(1010, round(high+10,1)))]
    rain_candidates = {
        "rain_pressure": [990,995,1000,1005,1010,1015,1020],
        "rain_falling_threshold": [0.5,1,1.5,2,2.5,3],
        "rain_humidity": [60,65,70,75,80,85,90],
    }
    def search(profile, grid, index):
        cache = {}
        def score(candidate):
            if candidate not in cache:
                labels = predictions(replay, candidate)[index]
                cache[candidate] = metrics(labels, replay.targets)["balanced_accuracy"]
            return cache[candidate]
        best = score(profile)
        for _ in range(2):
            for key, values in grid.items():
                current = profile
                for value in values:
                    candidate = replace(current, **{key: value})
                    value_score = score(candidate)
                    # Preserve existing coefficients on ties.
                    if value_score > best + 1e-12:
                        profile, best = candidate, value_score
        return profile
    profile = search(base, candidates, 1)
    return search(profile, rain_candidates, 2)


def report(replay, profile):
    codes, binary, risk = predictions(replay, profile)
    frequency = {}
    for value, wet in zip(codes, replay.targets):
        entry = frequency.setdefault(chr(value), {"samples": 0, "wet": 0})
        entry["samples"] += 1
        entry["wet"] += wet
    for entry in frequency.values():
        entry["frequency"] = entry["wet"]/entry["samples"]
    return dict(zambretti=metrics(binary,replay.targets), rain_risk=metrics(risk,replay.targets),
                precipitation_by_code=frequency)
