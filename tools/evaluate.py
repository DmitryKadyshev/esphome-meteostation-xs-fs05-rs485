#!/usr/bin/env python3
"""Evaluate rain-risk forecasts against independently observed future rain."""
import argparse
import csv
import json

def evaluate(predictions, observations, horizon=6, threshold=0.1):
    # Observations: complete hourly precipitation totals, timestamp at END of hour.
    obs = {}
    for row in observations:
        epoch = int(row["epoch"])
        if epoch in obs:
            raise ValueError("duplicate observation timestamp")
        value = float(row["rain_mm"])
        if not 0 <= value < float("inf"):
            raise ValueError("invalid precipitation")
        obs[epoch] = value
    counts = dict(tp=0, fp=0, tn=0, fn=0, unknown=0, missing=0)
    seen = set()
    for row in predictions:
        epoch = int(row["epoch"])
        if epoch in seen:
            raise ValueError("duplicate prediction timestamp")
        seen.add(epoch)
        risk = row["rain_risk"]
        if risk not in ("Low", "Medium", "High"):
            counts["unknown"] += 1
            continue
        # Only evaluate forecasts issued on the hour; avoid partial-hour leakage.
        if epoch % 3600:
            continue
        future = [epoch + i * 3600 for i in range(1, horizon + 1)]
        if any(t not in obs for t in future):
            counts["missing"] += 1
            continue
        actual = sum(obs[t] for t in future) >= threshold
        predicted = risk in ("Medium", "High")
        counts["tp" if predicted and actual else "fp" if predicted else "fn" if actual else "tn"] += 1
    tp, fp, tn, fn = (counts[k] for k in ("tp","fp","tn","fn"))
    n = tp + fp + tn + fn
    ratio = lambda a,b: a/b if b else None
    return dict(counts, evaluated=n, accuracy=ratio(tp+tn,n),
                precision=ratio(tp,tp+fp), recall=ratio(tp,tp+fn),
                false_alarm_rate=ratio(fp,fp+tn),
                always_dry_accuracy=ratio(tn+fp,n),
                horizon_hours=horizon, rain_threshold_mm=threshold)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("predictions")
    p.add_argument("observations")
    p.add_argument("--hours", type=int, choices=(6,12), default=6)
    p.add_argument("--threshold", type=float, default=0.1)
    a = p.parse_args()
    if not 0 < a.threshold < float("inf"):
        p.error("threshold must be positive and finite")
    with open(a.predictions, newline="") as f, open(a.observations, newline="") as o:
        print(json.dumps(evaluate(csv.DictReader(f), csv.DictReader(o), a.hours, a.threshold), indent=2))

if __name__ == "__main__":
    main()
