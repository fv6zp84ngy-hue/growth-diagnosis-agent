import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class Phase2BoundaryTests(unittest.TestCase):
    def run_normalize(self, ads: Path, config: Path, output: Path, *extra: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, "-m", "growth_diagnosis.cli", "normalize", "--ads", str(ads), "--config", str(config), "--out", str(output), *extra], cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT / "src")}, capture_output=True, text=True, check=False)

    def test_all_schema_fixtures_emit_a_typed_issue_without_execution(self) -> None:
        case = ROOT / "fixtures/golden/G01_post_click_collapse"
        for schema_case in sorted((ROOT / "fixtures/schema").iterdir()):
            with tempfile.TemporaryDirectory() as directory:
                result = self.run_normalize(schema_case / "input.csv", case / "diagnosis_config.json", Path(directory), "--mapping", str(ROOT / "src/growth_diagnosis/resources/mappings/meta-v1.json"))
                self.assertIn(result.returncode, (0, 3), schema_case.name)
                quality = json.loads((Path(directory) / "data-quality-report.json").read_text(encoding="utf-8"))
                self.assertGreater(len(quality["issues"]), 0, schema_case.name)
                self.assertNotIn("alert(", result.stdout + result.stderr, schema_case.name)

    def test_explicit_mapping_overrides_builtin_alias(self) -> None:
        case = ROOT / "fixtures/golden/G01_post_click_collapse"
        with tempfile.TemporaryDirectory() as directory:
            mapping = Path(directory) / "explicit.json"
            mapping.write_text(json.dumps({"mapping_version": "explicit-v1", "platform": "meta", "aliases": {"date": ["date"], "account_id": ["account_id"], "campaign_id": ["campaign_id"], "currency": ["currency"], "spend": ["spend"], "impressions": ["impressions"], "link_clicks": ["link_clicks"], "attribution_setting": ["attribution_setting"]}, "required_canonical_fields": [], "forbidden_ambiguous_aliases": [], "unit_hints": {}, "notes": []}), encoding="utf-8")
            result = self.run_normalize(case / "ads.csv", case / "diagnosis_config.json", Path(directory) / "out", "--mapping", str(mapping))
            self.assertEqual(result.returncode, 0)
            report = json.loads((Path(directory) / "out/mapping-report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["datasets"][0]["mapping_version"], "explicit-v1")

    def test_conflicting_duplicate_is_blocked_and_mixed_grain_is_blocked(self) -> None:
        case = ROOT / "fixtures/golden/G01_post_click_collapse"
        with tempfile.TemporaryDirectory() as directory:
            ads = Path(directory) / "ads.csv"
            ads.write_text("date,platform,account_id,campaign_id,currency,spend,impressions,link_clicks,attribution_setting,grain\n2026-07-01,meta,acct,cmp,USD,10,100,5,7d_click_1d_view,campaign\n2026-07-01,meta,acct,cmp,USD,11,100,5,7d_click_1d_view,campaign\n2026-07-01,meta,acct,cmp,USD,10,100,5,7d_click_1d_view,ad\n", encoding="utf-8")
            result = self.run_normalize(ads, case / "diagnosis_config.json", Path(directory) / "out")
            self.assertEqual(result.returncode, 3)
            quality = json.loads((Path(directory) / "out/data-quality-report.json").read_text(encoding="utf-8"))
            rules = {item["rule_id"] for item in quality["issues"]}
            self.assertIn("DQ-KEY-001", rules)
            self.assertIn("DQ-GRAIN-001", rules)


if __name__ == "__main__":
    unittest.main()
