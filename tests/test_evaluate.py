import unittest
from tools.evaluate import evaluate

class EvaluationTest(unittest.TestCase):
    def test_future_only_and_missing(self):
        obs = [{"epoch": str(i*3600), "rain_mm": str(1 if i==0 else 0)} for i in range(7)]
        pred = [{"epoch":"0","rain_risk":"High"},{"epoch":"3600","rain_risk":"Low"}]
        result = evaluate(pred,obs)
        self.assertEqual(result["fp"],1)
        self.assertEqual(result["missing"],1)
        self.assertEqual(result["always_dry_accuracy"],1)
    def test_wet(self):
        obs = [{"epoch":str(i*3600),"rain_mm":"0.2"} for i in range(1,7)]
        self.assertEqual(evaluate([{"epoch":"0","rain_risk":"Medium"}],obs)["tp"],1)
    def test_unknown(self):
        self.assertIsNone(evaluate([{"epoch":"0","rain_risk":"Unknown"}],[])["accuracy"])
if __name__ == "__main__":
    unittest.main()
