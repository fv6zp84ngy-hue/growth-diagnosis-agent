import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from growth_diagnosis.quality import check_facts


ROOT = Path(__file__).resolve().parents[1]


class QualityTests(unittest.TestCase):
    def run_case(self, case_id: str) -> tuple[int, Path]:
        import os
        case = ROOT / "fixtures/golden" / case_id
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        output = Path(directory.name)
        result = subprocess.run([sys.executable, "-m", "growth_diagnosis.cli", "normalize", "--ads", str(case / "ads.csv"), "--web", str(case / "web_funnel.csv"), "--orders", str(case / "orders.csv"), "--config", str(case / "diagnosis_config.json"), "--out", str(output)], cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT / "src")}, capture_output=True, text=True, check=False)
        return result.returncode, output

    def test_golden_cases_produce_canonical_facts(self) -> None:
        for case_id in ("G01_post_click_collapse", "G02_cpa_decomposition", "G03_roas_up_cm3_down", "G04_refund_fulfillment_erosion", "G06_small_sample", "G09_tracking_change", "G10_stable_ranking"):
            code, output = self.run_case(case_id)
            self.assertEqual(code, 0, case_id)
            self.assertGreater(len((output / "canonical-facts.ndjson").read_text(encoding="utf-8").splitlines()), 0)

    def test_g07_missing_cogs_is_not_zero_filled(self) -> None:
        code, output = self.run_case("G07_missing_cogs")
        self.assertEqual(code, 0)
        quality = json.loads((output / "data-quality-report.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(quality["issue_counts"]["error"], 1)
        self.assertTrue(any(item["rule_id"] == "DQ-COST-001" and item["field"] == "cogs" for item in quality["issues"]))

    def test_g08_multi_currency_is_blocked(self) -> None:
        code, output = self.run_case("G08_multi_currency_no_fx")
        self.assertEqual(code, 3)
        quality = json.loads((output / "data-quality-report.json").read_text(encoding="utf-8"))
        self.assertEqual(quality["analysis_status"], "blocked")
        self.assertEqual((output / "canonical-facts.ndjson").read_text(encoding="utf-8"), "")

    def test_multiple_currencies_in_one_dataset_are_blocked(self) -> None:
        facts = [
            {"dataset_id": "orders-1", "fact_type": "order_economics_daily", "date": "2026-07-01", "grain": "daily", "currency": currency, "dimensions": {"channel_key": "shop", "campaign_key": "cmp", "store_id": "store"}, "measures": {"cogs": "1", "payment_fees": "1", "fulfillment_cost": "1"}}
            for currency in ("USD", "EUR")
        ]
        quality = check_facts(facts, source_datasets=[{"dataset_id": "orders-1", "dataset_type": "orders", "source_timezone": "UTC"}], analysis_period=("2026-07-01", "2026-07-01"), configured_timezone="UTC")
        self.assertEqual(quality["analysis_status"], "blocked")
        self.assertTrue(any(item["rule_id"] == "DQ-CURRENCY-001" and item["dataset_id"] == "orders-1" for item in quality["issues"]))

    def test_missing_ads_mapping_is_blocked(self) -> None:
        import os
        case = ROOT / "fixtures/golden/G01_post_click_collapse"
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            mapping = Path(directory) / "incomplete-mapping.json"
            mapping.write_text(json.dumps({"mapping_version": "test-v1", "platform": "tiktok", "aliases": {"date": ["date"], "spend": ["spend"]}, "required_canonical_fields": ["date", "spend"], "forbidden_ambiguous_aliases": [], "unit_hints": {}, "notes": []}), encoding="utf-8")
            result = subprocess.run([sys.executable, "-m", "growth_diagnosis.cli", "normalize", "--ads", str(case / "ads.csv"), "--config", str(case / "diagnosis_config.json"), "--mapping", str(mapping), "--out", str(output)], cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT / "src")}, capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 3)
            quality = json.loads((output / "data-quality-report.json").read_text(encoding="utf-8"))
            self.assertEqual(quality["analysis_status"], "blocked")

    def test_quality_issues_include_lineage_field(self) -> None:
        code, output = self.run_case("G07_missing_cogs")
        self.assertEqual(code, 0)
        quality = json.loads((output / "data-quality-report.json").read_text(encoding="utf-8"))
        cost_issue = next(item for item in quality["issues"] if item["rule_id"] == "DQ-COST-001")
        self.assertIn("lineage", cost_issue)

    def test_missing_web_or_orders_is_limited_not_complete_pass(self) -> None:
        case = ROOT / "fixtures/golden/G01_post_click_collapse"
        import os
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            result = subprocess.run([sys.executable, "-m", "growth_diagnosis.cli", "normalize", "--ads", str(case / "ads.csv"), "--config", str(case / "diagnosis_config.json"), "--out", str(output)], cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT / "src")}, capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0)
            quality = json.loads((output / "data-quality-report.json").read_text(encoding="utf-8"))
            self.assertEqual(quality["analysis_status"], "pass_with_warnings")
            self.assertTrue(any(item["rule_id"] == "DQ-JOIN-001" for item in quality["issues"]))

    def test_g07_cost_issue_lineage_points_to_orders_source(self) -> None:
        code, output = self.run_case("G07_missing_cogs")
        self.assertEqual(code, 0)
        quality = json.loads((output / "data-quality-report.json").read_text(encoding="utf-8"))
        issue = next(item for item in quality["issues"] if item["rule_id"] == "DQ-COST-001" and item["field"] == "cogs")
        self.assertTrue(issue["lineage"])
        self.assertEqual(issue["lineage"][0]["source_column"], "cogs")


if __name__ == "__main__":
    unittest.main()
