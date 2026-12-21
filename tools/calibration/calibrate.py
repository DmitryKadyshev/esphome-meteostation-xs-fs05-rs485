#!/usr/bin/env python3
"""Generate an ESPHome regional profile and a chronological holdout report."""
import argparse
from dataclasses import asdict
import datetime as dt
import hashlib
import json
from pathlib import Path
import tempfile

from download_era5 import download, save_json
from prepare_dataset import prepare, split
from optimize import Native, Profile, Replay, fit, metrics, report


def iso_utc(epoch):
    return dt.datetime.fromtimestamp(epoch, dt.timezone.utc).isoformat()


def sufficient(samples, name):
    wet = sum(s.wet for s in samples)
    # Minimum smoke-test coverage, not a guarantee of meteorological skill.
    if len(samples) < 720 or min(wet, len(samples)-wet) < 30:
        raise ValueError(f"{name}: need >=720 usable hours and >=30 wet and dry labels; extend date range")


def generate_profile(path, profile, southern, timezone, digest):
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Experimental regional ERA5 calibration; inspect the accompanying report first.",
        "# Dataset SHA256: " + digest,
        "# Month correction: " + (f"requires an ESPHome clock using {timezone}" if timezone else "disabled (no clock)"),
        "weather_forecast:",
        f"  southern_hemisphere: {'true' if southern else 'false'}",
        "  regional_profile:",
    ]
    lines.extend(f"    {key}: {value}" for key, value in asdict(profile).items())
    path.write_text("\n".join(lines)+"\n", encoding="utf-8")


def calibrate(dataset_path, output, horizon, threshold, timezone, validation_start):
    raw = dataset_path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    dataset = json.loads(raw)
    samples, stats = prepare(dataset, horizon, threshold, timezone)
    if not samples:
        raise ValueError("no usable hourly samples")
    if validation_start:
        cutoff = int(dt.datetime.combine(dt.date.fromisoformat(validation_start), dt.time(),
                                         dt.timezone.utc).timestamp())
    else:
        # Last 20% of elapsed time; not the last 20% of valid rows.
        cutoff = (samples[0].epoch + int(0.8*(samples[-1].epoch-samples[0].epoch)))//3600*3600
    train, test = split(samples, cutoff, horizon)
    sufficient(train, "training")
    sufficient(test, "holdout")
    southern = dataset["requested_latitude"] < 0
    with tempfile.TemporaryDirectory(prefix="era5-native-") as directory:
        native = Native(directory)
        training = Replay(native, train, southern)
        baseline = Profile()
        profile = fit(training, [s.pressure for s in train], bool(timezone))
        holdout = Replay(native, test, southern)
        results = {
            "training": {"baseline": report(training, baseline),
                         "calibrated": report(training, profile)},
            "holdout": {"baseline": report(holdout, baseline),
                        "calibrated": report(holdout, profile)},
        }
        for name, replay in (("training", training), ("holdout", holdout)):
            results[name]["always_dry"] = metrics(bytes(replay.n), replay.targets)
            results[name]["persistence"] = metrics(replay.persistence, replay.targets)

    improvements = {}
    for indicator in ("zambretti", "rain_risk"):
        delta = (results["holdout"]["calibrated"][indicator]["balanced_accuracy"] -
                 results["holdout"]["baseline"][indicator]["balanced_accuracy"])
        improvements[indicator] = delta
    metadata = dict(
        schema=1, algorithm="Zambretti/ERA5 experimental",
        source=dataset["attribution"], input_sha256=digest, model=dataset["model"],
        requested_latitude=dataset["requested_latitude"],
        requested_longitude=dataset["requested_longitude"], period=[dataset["start"],dataset["end"]],
        southern_hemisphere=southern, timezone=timezone,
        horizon_hours=horizon, precipitation_threshold_mm=threshold,
        target="total precipitation (including snow water equivalent), (t,t+h]",
        validation_start_utc=iso_utc(cutoff),
        training_hours=len(train), holdout_hours=len(test),
        training_period=[iso_utc(train[0].epoch),iso_utc(train[-1].epoch)],
        holdout_period=[iso_utc(test[0].epoch),iso_utc(test[-1].epoch)],
        purged_hours=len(samples)-len(train)-len(test), coverage=stats,
        profile=asdict(profile), results=results, holdout_skill_change=improvements,
        warning="Reanalysis proxy, not station ground truth; adjacent forecast windows overlap. "
                "Do not deploy automatically or treat code frequencies as calibrated station probabilities.")
    generate_profile(output, profile, southern, timezone, digest)
    report_path = output.with_suffix(".report.json")
    save_json(report_path, metadata)
    print(f"Profile: {output}\nReport:  {report_path}")
    print("Holdout balanced accuracy (baseline -> calibrated):")
    for indicator in ("zambretti", "rain_risk"):
        before = results["holdout"]["baseline"][indicator]["balanced_accuracy"]
        after = results["holdout"]["calibrated"][indicator]["balanced_accuracy"]
        print(f"  {indicator}: {before:.3f} -> {after:.3f} ({after-before:+.3f})")
    if any(v <= 0 for v in improvements.values()):
        print("WARNING: at least one indicator did not improve on holdout; review before use.")
    return metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--latitude", type=float)
    parser.add_argument("--longitude", type=float)
    parser.add_argument("--years", type=int, default=10, help="complete calendar years before current year")
    parser.add_argument("--start", help="explicit YYYY-MM-DD (requires --end)")
    parser.add_argument("--end", help="explicit YYYY-MM-DD (requires --start)")
    parser.add_argument("--input", type=Path, help="existing downloaded ERA5 JSON; completely offline")
    parser.add_argument("--dataset-output", type=Path, default=Path("calibration-data/era5.json"))
    parser.add_argument("--timezone", help="IANA timezone matching configured ESPHome clock; omit to disable season")
    parser.add_argument("--validation-start", help="YYYY-MM-DD UTC; default last 20%% of time span")
    parser.add_argument("--hours", type=int, choices=(6,12), default=6)
    parser.add_argument("--threshold", type=float, default=0.1)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.suffix not in (".yaml", ".yml"):
        parser.error("--output must be a YAML path")
    path = args.input
    if path:
        if any(v is not None for v in (args.latitude,args.longitude,args.start,args.end)):
            parser.error("--input already specifies location and period; do not combine with location/date flags")
    else:
        if args.latitude is None or args.longitude is None:
            parser.error("--latitude and --longitude required without --input")
        if bool(args.start) != bool(args.end):
            parser.error("--start and --end must be supplied together")
        if not 1 <= args.years <= 50:
            parser.error("--years must be between 1 and 50")
        year = dt.datetime.now(dt.timezone.utc).year
        start = args.start or f"{year-args.years:04d}-01-01"
        end = args.end or f"{year-1:04d}-12-31"
        path = args.dataset_output
        if path.exists():
            parser.error(f"{path} exists; use --input to reuse or specify a new --dataset-output")
        save_json(path, download(args.latitude,args.longitude,start,end))
    if args.output.resolve() == path.resolve() or args.output.with_suffix(".report.json").resolve() == path.resolve():
        parser.error("output must not overwrite input")
    calibrate(path,args.output,args.hours,args.threshold,args.timezone,args.validation_start)


if __name__ == "__main__":
    main()
