import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class MetricAdsTests(unittest.TestCase):
    def test_g01_core_ads_metrics_have_expected_formula_and_values(self) -> None:
        case = ROOT / "fixtures/golden/G01_post_click_collapse"
        with tempfile.TemporaryDirectory() as directory:
            normalize = subprocess.run([sys.executable, "-m", "growth_diagnosis.cli", "normalize", "--ads", str(case / "ads.csv"), "--web", str(case / "web_funnel.csv"), "--orders", str(case / "orders.csv"), "--config", str(case / "diagnosis_config.json"), "--out", str(Path(directory) / "n")], cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT / "src")}, capture_output=True, text=True)
            self.assertEqual(normalize.returncode, 0, normalize.stderr)
            calculate = subprocess.run([sys.executable, "-m", "growth_diagnosis.cli", "calculate", "--canonical", str(Path(directory) / "n/canonical-facts.ndjson"), "--quality", str(Path(directory) / "n/data-quality-report.json"), "--config", str(case / "diagnosis_config.json"), "--out", str(Path(directory) / "c")], cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT / "src")}, capture_output=True, text=True)
            self.assertEqual(calculate.returncode, 0, calculate.stderr)
            observations = json.loads((Path(directory) / "c/metric-observations.json").read_text(encoding="utf-8"))["observations"]
            current = {item["metric_id"]: item for item in observations if item["period"] == "current"}
            self.assertEqual(current["spend"]["value"], "770.00")
            self.assertEqual(current["cpm"]["value"], "11.000")
            self.assertEqual(current["cpm"]["formula_version"], "0.1")
            self.assertEqual(current["platform_roas"]["value"], "5")
            self.assertEqual(current["platform_conversions"]["value"], "56")

    def test_zero_denominator_is_null_with_reason(self) -> None:
        from growth_diagnosis.aggregation import ratio
        value, reason = ratio(__import__("decimal").Decimal("10"), __import__("decimal").Decimal("0"))
        self.assertIsNone(value)
        self.assertEqual(reason, "zero_denominator")


if __name__ == "__main__":
    unittest.main()
