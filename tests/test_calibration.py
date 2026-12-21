import datetime as dt
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import io
from urllib.parse import urlparse, parse_qs

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"/"calibration"))
from calibrate import calibrate
from download_era5 import VARIABLES, validate_part, download
from prepare_dataset import prepare, split
from optimize import Native, Profile, Replay, metrics


def fixture(days=180):
    # Synthetic weather ONLY, for plumbing and separation tests.
    start = dt.datetime(2025,1,1,tzinfo=dt.timezone.utc)
    times = [start+dt.timedelta(hours=i) for i in range(days*24)]
    values = {key: [] for key in VARIABLES}
    for i, t in enumerate(times):
        phase = i * 2 * math.pi/72
        for key,value in dict(pressure_msl=1012+12*math.cos(phase),
                              temperature_2m=12,relative_humidity_2m=75+18*math.sin(phase),
                              wind_speed_10m=2,wind_direction_10m=190,
                              precipitation=0.4 if i%72 in range(24,36) else 0,
                              cloud_cover=60).items():
            values[key].append(value)
    part = dict(latitude=42.75, longitude=23.25,utc_offset_seconds=0,
                hourly_units=VARIABLES.copy(),
                hourly={"time":[t.strftime("%Y-%m-%dT%H:%M") for t in times],**values})
    first,last = str(times[0].date()),str(times[-1].date())
    return dict(schema=1,model="era5",provider="open-meteo",attribution="SYNTHETIC TEST",
                requested_latitude=42.7,requested_longitude=23.3,
                start=first,end=last,parts=[dict(start=first,end=last,response=part)])


class CalibrationTests(unittest.TestCase):
    def test_feature_label_and_split(self):
        data = fixture(2)
        hourly = data["parts"][0]["response"]["hourly"]
        hourly["pressure_msl"] = [1000+i for i in range(48)]
        hourly["precipitation"] = [0]*48
        hourly["precipitation"][6] = 1.0
        samples,_ = prepare(data,6,0.1)
        first = samples[0] # t = 05:00, target at 06:00, past entirely dry.
        self.assertAlmostEqual(first.trend,3.0)
        self.assertTrue(first.wet)
        self.assertFalse(first.persistent_wet)
        self.assertFalse(samples[1].wet) # t = 06:00 is excluded from future
        self.assertTrue(samples[1].persistent_wet)
        self.assertEqual(first.month,0)
        train,test=split(samples,samples[20].epoch,6)
        self.assertLess(train[-1].epoch+6*3600,test[0].epoch)

    def test_invalid_units_and_missing_values(self):
        data=fixture(2)
        part=data["parts"][0]["response"]
        part["hourly_units"]["pressure_msl"]="Pa"
        with self.assertRaises(ValueError):
            validate_part(part,dt.date(2025,1,1),dt.date(2025,1,2))
        part["hourly_units"]["pressure_msl"]="hPa"
        part["hourly"]["pressure_msl"][7]=None
        samples,stats=prepare(data)
        invalid_epoch=int(dt.datetime(2025,1,1,7,tzinfo=dt.timezone.utc).timestamp())
        self.assertFalse(any(invalid_epoch <= s.epoch <= invalid_epoch+3*3600 for s in samples))
        self.assertGreater(stats["rejected_hours"],0)
        part["hourly"]["time"][10]=part["hourly"]["time"][9]
        with self.assertRaises(ValueError):
            prepare(data)

    def test_offline_end_to_end_and_replay_parity(self):
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)
            data=fixture()
            dataset=folder/"data.json"
            dataset.write_text(json.dumps(data))
            out=folder/"local.yaml"
            result=calibrate(dataset,out,6,0.1,None,"2025-05-01")
            self.assertTrue(out.exists())
            self.assertTrue(out.with_suffix(".report.json").exists())
            self.assertGreater(result["holdout_hours"],720)
            self.assertEqual(result["profile"]["season_weight"],0)
            self.assertGreater(result["purged_hours"],0)
            self.assertIn("regional_profile:",out.read_text())
            self.assertIn("southern_hemisphere: false",out.read_text())

            # Hourly replay matches native batch on the same features.
            samples,_=prepare(data)
            native=Native(folder)
            batch=Replay(native,samples[:50],False)
            codes,risks=batch.predict(Profile())
            replay=folder/"replay"
            subprocess.run(["g++","-std=c++11","-Wall","-Wextra","-Werror",
                            str(ROOT/"tools/replay.cpp"),"-o",str(replay)],check=True)
            rows=["epoch,pressure,temperature,humidity,wind_direction,month"]
            part=data["parts"][0]["response"]["hourly"]
            for i,t in enumerate(part["time"][:60]):
                epoch=int(dt.datetime.fromisoformat(t).replace(tzinfo=dt.timezone.utc).timestamp())
                rows.append(f'{epoch},{part["pressure_msl"][i]},12,{part["relative_humidity_2m"][i]},190,0')
            response=subprocess.check_output([str(replay),"--hourly"],input="\n".join(rows)+"\n",text=True)
            import csv
            records={int(r["epoch"]):r for r in csv.DictReader(response.splitlines())}
            for i,s in enumerate(samples[:50]):
                self.assertEqual(records[s.epoch]["code"],chr(codes[i]))
                self.assertEqual(records[s.epoch]["rain_risk"][0],chr(risks[i]))
            # A gap must invalidate the hourly regression, not be interpolated.
            response=subprocess.check_output([str(replay),"--hourly"],input="\n".join(rows[:5]+rows[6:])+"\n",text=True)
            records=list(csv.DictReader(response.splitlines()))
            self.assertEqual(records[4]["code"],"?")

    def test_downloader_contract(self):
        data=fixture(2)
        payload=data["parts"][0]["response"]
        with patch("download_era5.urllib.request.urlopen",
                   return_value=io.BytesIO(json.dumps(payload).encode())) as mocked:
            result=download(42.7,23.3,data["start"],data["end"])
        query=parse_qs(urlparse(mocked.call_args.args[0].full_url).query)
        self.assertEqual(query["models"],["era5"])
        self.assertEqual(query["timezone"],["GMT"])
        self.assertEqual(query["cell_selection"],["nearest"])
        self.assertEqual(query["elevation"],["nan"])
        self.assertEqual(result["parts"][0]["response"],payload)

    def test_metrics(self):
        m=metrics(bytes([1,1,0,0]),bytes([1,0,0,0]))
        self.assertEqual(m["tp"],1)
        self.assertEqual(m["fp"],1)
        self.assertAlmostEqual(m["balanced_accuracy"],(1+2/3)/2)
        self.assertEqual(metrics(bytes([0,0]),bytes([0,0]))["balanced_accuracy"],None)


if __name__=="__main__":
    unittest.main()
