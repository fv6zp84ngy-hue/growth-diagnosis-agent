import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class ReconciliationTests(unittest.TestCase):
    def test_g05_keeps_dual_ledger_and_degrades_confidence(self) -> None:
        case = ROOT / "fixtures/golden/G05_attribution_conflict"
        with tempfile.TemporaryDirectory() as directory:
            env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
            n = Path(directory) / "n"
            c = Path(directory) / "c"
            normalize = subprocess.run([sys.executable, "-m", "growth_diagnosis.cli", "normalize", "--ads", str(case / "ads.csv"), "--web", str(case / "web_funnel.csv"), "--orders", str(case / "orders.csv"), "--config", str(case / "diagnosis_config.json"), "--out", str(n)], cwd=ROOT, env=env, capture_output=True, text=True)
            self.assertEqual(normalize.returncode, 0, normalize.stderr)
            calculate = subprocess.run([sys.executable, "-m", "growth_diagnosis.cli", "calculate", "--canonical", str(n / "canonical-facts.ndjson"), "--quality", str(n / "data-quality-report.json"), "--config", str(case / "diagnosis_config.json"), "--out", str(c)], cwd=ROOT, env=env, capture_output=True, text=True)
            self.assertEqual(calculate.returncode, 0, calculate.stderr)
            reconciliation = json.loads((c / "metric-reconciliation.json").read_text(encoding="utf-8"))
            current = reconciliation["periods"]["current"]
            self.assertTrue(reconciliation["dual_ledger"])
            self.assertEqual(current["platform_scope"]["platform_conversions"], "189")
            self.assertEqual(current["business_scope"]["realized_orders"], "105")
            self.assertLess(float(current["reconciliation_confidence"]["total"]), 85)
            self.assertIn("conversion_variance", current["comparable_subset"])
            confidence = current["reconciliation_confidence"]
            expected = round(0.30 * float(confidence["data_completeness"]) + 0.25 * float(confidence["join_coverage"]) + 0.20 * float(confidence["attribution_compatibility"]) + 0.15 * float(confidence["time_currency_alignment"]) + 0.10 * float(confidence["data_freshness"]), 2)
            self.assertEqual(float(confidence["total"]), expected)


if __name__ == "__main__":
    unittest.main()
