import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class EconomicsTests(unittest.TestCase):
    def run_case(self, case_id: str) -> tuple[int, Path]:
        case = ROOT / "fixtures/golden" / case_id
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        n = root / "n"
        c = root / "c"
        env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
        normalize = subprocess.run([sys.executable, "-m", "growth_diagnosis.cli", "normalize", "--ads", str(case / "ads.csv"), "--web", str(case / "web_funnel.csv"), "--orders", str(case / "orders.csv"), "--config", str(case / "diagnosis_config.json"), "--out", str(n)], cwd=ROOT, env=env, capture_output=True, text=True)
        calculate = subprocess.run([sys.executable, "-m", "growth_diagnosis.cli", "calculate", "--canonical", str(n / "canonical-facts.ndjson"), "--quality", str(n / "data-quality-report.json"), "--config", str(case / "diagnosis_config.json"), "--out", str(c)], cwd=ROOT, env=env, capture_output=True, text=True)
        return calculate.returncode, c

    def test_g07_cm3_is_null_not_zero(self) -> None:
        code, output = self.run_case("G07_missing_cogs")
        self.assertEqual(code, 0)
        observations = json.loads((output / "metric-observations.json").read_text(encoding="utf-8"))["observations"]
        current = {item["metric_id"]: item for item in observations if item["period"] == "current"}
        self.assertIsNone(current["gross_profit"]["value"])
        self.assertEqual(current["gross_profit"]["reason_code"], "missing_required_field")
        self.assertIsNone(current["cm3"]["value"])

    def test_g08_blended_economics_are_blocked(self) -> None:
        code, output = self.run_case("G08_multi_currency_no_fx")
        self.assertEqual(code, 3)
        observations = json.loads((output / "metric-observations.json").read_text(encoding="utf-8"))["observations"]
        current = {item["metric_id"]: item for item in observations if item["period"] == "current"}
        self.assertEqual(current["cm3"]["status"], "blocked")
        self.assertEqual(current["cm3"]["reason_code"], "quality_gate_blocked")


if __name__ == "__main__":
    unittest.main()
