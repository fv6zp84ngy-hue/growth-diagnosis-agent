import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class FunnelMetricTests(unittest.TestCase):
    def test_funnel_metrics_are_aggregate_ratios_and_payment_is_not_faked(self) -> None:
        case = ROOT / "fixtures/golden/G01_post_click_collapse"
        with tempfile.TemporaryDirectory() as directory:
            env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
            n = Path(directory) / "n"
            c = Path(directory) / "c"
            self.assertEqual(subprocess.run([sys.executable, "-m", "growth_diagnosis.cli", "normalize", "--ads", str(case / "ads.csv"), "--web", str(case / "web_funnel.csv"), "--orders", str(case / "orders.csv"), "--config", str(case / "diagnosis_config.json"), "--out", str(n)], cwd=ROOT, env=env, capture_output=True).returncode, 0)
            self.assertEqual(subprocess.run([sys.executable, "-m", "growth_diagnosis.cli", "calculate", "--canonical", str(n / "canonical-facts.ndjson"), "--quality", str(n / "data-quality-report.json"), "--config", str(case / "diagnosis_config.json"), "--out", str(c)], cwd=ROOT, env=env, capture_output=True).returncode, 0)
            observations = json.loads((c / "metric-observations.json").read_text(encoding="utf-8"))["observations"]
            current = {item["metric_id"]: item for item in observations if item["period"] == "current"}
            self.assertEqual(current["add_to_cart_rate"]["numerator"], "56")
            self.assertEqual(current["add_to_cart_rate"]["denominator"], "490")
            self.assertIsNotNone(current["payment_success_rate"]["value"])


if __name__ == "__main__":
    unittest.main()
