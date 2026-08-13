import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from growth_diagnosis.decomposition import cpa_decomposition, cm3_waterfall
from growth_diagnosis.funnel import build_periods
from growth_diagnosis.intervals import mad, robust_z, wilson_interval
from growth_diagnosis.thresholds import load_threshold_profile


ROOT = Path(__file__).resolve().parents[1]


class Phase4UnitTests(unittest.TestCase):
    def test_periods_do_not_cross_and_align_weekdays(self):
        from growth_diagnosis.config import load_config
        config = load_config(ROOT / "fixtures/golden/G01_post_click_collapse/diagnosis_config.json")
        periods = build_periods(config)
        self.assertTrue(set(periods["current"]["dates"]).isdisjoint(periods["comparison"]["dates"]))
        self.assertTrue(set(periods["current"]["dates"]).isdisjoint(periods["baseline"]["dates"]))
        self.assertEqual(periods["baseline"]["end"], "2026-07-01")

    def test_threshold_and_robust_boundaries(self):
        profile = load_threshold_profile("mvp_default")
        self.assertEqual(profile.minimum_numerator, 10)
        self.assertEqual(mad([2, 2, 2]), 0)
        self.assertEqual(robust_z(2, [2, 2, 2]), 0)
        self.assertIsNone(robust_z(3, [2, 2, 2]))

    def test_wilson_extremes_and_invalid_input(self):
        self.assertLess(wilson_interval(0, 20)[0], wilson_interval(0, 20)[1])
        self.assertLess(wilson_interval(20, 20)[0], 1)
        with self.assertRaises(ValueError):
            wilson_interval(21, 20)

    def test_cpa_log_bridge_reconciles(self):
        def row(metric, period, value):
            return {"metric_id": metric, "period": period, "value": str(value)}
        observations = [row("platform_cpa", "comparison", 10000), row("platform_cpa", "current", 80000), row("cpm", "comparison", 10), row("cpm", "current", 20), row("link_ctr", "comparison", .01), row("link_ctr", "current", .005), row("session_purchase_cvr", "comparison", .1), row("session_purchase_cvr", "current", .05)]
        result = cpa_decomposition(observations)
        self.assertEqual(result["method"], "log_change")
        self.assertAlmostEqual(float(result["reconciliation_delta"]), 0, places=12)

    def test_g06_has_no_strong_anomaly(self):
        case = ROOT / "fixtures/golden/G06_small_sample"
        with tempfile.TemporaryDirectory() as directory:
            env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
            n = Path(directory) / "n"; a = Path(directory) / "a"
            normalize = subprocess.run([sys.executable, "-m", "growth_diagnosis.cli", "normalize", "--ads", str(case / "ads.csv"), "--web", str(case / "web_funnel.csv"), "--orders", str(case / "orders.csv"), "--config", str(case / "diagnosis_config.json"), "--out", str(n)], cwd=ROOT, env=env, capture_output=True)
            self.assertEqual(normalize.returncode, 0)
            analyze = subprocess.run([sys.executable, "-m", "growth_diagnosis.cli", "analyze", "--canonical", str(n / "canonical-facts.ndjson"), "--quality", str(n / "data-quality-report.json"), "--config", str(case / "diagnosis_config.json"), "--out", str(a)], cwd=ROOT, env=env, capture_output=True)
            self.assertEqual(analyze.returncode, 0)
            anomalies = json.loads((a / "anomalies.json").read_text())
            self.assertEqual(sum(item["status"] == "anomaly" for item in anomalies["anomalies"]), 0)


if __name__ == "__main__":
    unittest.main()
