import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from growth_diagnosis.contracts import load_json, validate_document
from growth_diagnosis.report import render_html
from growth_diagnosis.report_assembly import input_fingerprint


ROOT = Path(__file__).resolve().parents[1]


class R4ReportAuditTests(unittest.TestCase):
    def test_three_fingerprints_and_manifest_are_auditable(self):
        case = ROOT / "fixtures/golden/G01_post_click_collapse"
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
            result = subprocess.run([
                sys.executable, "-m", "growth_diagnosis.cli", "--ads", str(case / "ads.csv"), "--web", str(case / "web_funnel.csv"),
                "--orders", str(case / "orders.csv"), "--config", str(case / "diagnosis_config.json"), "--out", str(output)
            ], cwd=ROOT, env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads((output / "growth-diagnosis-report.json").read_text(encoding="utf-8"))
            manifest = json.loads((output / "run-manifest.json").read_text(encoding="utf-8"))
            for key in ("input_fingerprint", "analysis_fingerprint", "deterministic_fingerprint", "interpretation_fingerprint"):
                self.assertRegex(report[key], r"^[0-9a-f]{64}$")
            self.assertEqual(report["analysis_fingerprint"], report["deterministic_fingerprint"])
            self.assertEqual(manifest["analysis_fingerprint"], report["analysis_fingerprint"])
            self.assertEqual(manifest["deterministic_fingerprint"], report["deterministic_fingerprint"])
            self.assertEqual(manifest["exit_code"], 0)
            self.assertIn("sha256", manifest["input_files"][0])
            self.assertNotIn(str(case.parent.resolve()), json.dumps(manifest))

    def test_schema_tightens_primary_constraint_and_html_is_static(self):
        case = ROOT / "fixtures/golden/G01_post_click_collapse"
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
            result = subprocess.run([
                sys.executable, "-m", "growth_diagnosis.cli", "--ads", str(case / "ads.csv"), "--web", str(case / "web_funnel.csv"),
                "--orders", str(case / "orders.csv"), "--config", str(case / "diagnosis_config.json"), "--out", str(output)
            ], cwd=ROOT, env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads((output / "growth-diagnosis-report.json").read_text(encoding="utf-8"))
            schema = load_json(ROOT / "src/growth_diagnosis/resources/schemas/growth-diagnosis-report.schema.json")
            invalid = json.loads(json.dumps(report))
            invalid["primary_growth_constraint"]["unexpected"] = True
            self.assertTrue(validate_document(invalid, schema))
            html = render_html(report)
            self.assertNotRegex(html, re.compile(r"<script|javascript:|https?://|<iframe", re.I))
            self.assertIn("CM3 waterfall", html)

    def test_input_fingerprint_changes_with_file_hash(self):
        first = input_fingerprint(input_hashes={"ads.csv": "a"}, config_hash="c", mapping_versions=["m1"])
        second = input_fingerprint(input_hashes={"ads.csv": "b"}, config_hash="c", mapping_versions=["m1"])
        self.assertNotEqual(first, second)

    def test_input_fingerprint_keeps_same_named_datasets_distinct(self):
        first = input_fingerprint(input_hashes={"ads-a": "a", "ads-b": "b"}, config_hash="c", mapping_versions=["m1"])
        second = input_fingerprint(input_hashes={"ads-a": "a", "ads-b": "c"}, config_hash="c", mapping_versions=["m1"])
        self.assertNotEqual(first, second)

    def test_html_contains_no_raw_injection(self):
        html = render_html({
            "analysis_id": "<img src=x>",
            "report_status": "limited",
            "data_disclosure": {"classification": "simulated", "reporting_currency": "USD"},
            "executive_diagnosis": {"summary": "<script>alert(1)</script>", "status": "insufficient_evidence", "first_action": "补数据"},
            "metric_reconciliation": {}, "funnel_decomposition": [], "cm3_waterfall": {}, "primary_growth_constraint": None,
            "evidence_and_confidence": {}, "ranked_hypotheses": [], "recommended_experiments": [], "budget_margin_impact": {},
            "what_not_to_do": ["<img src=x>"], "human_approval_checkpoint": {"status": "pending_review", "experiments": []}, "unknowns": ["cogs"],
        })
        self.assertNotIn("<script>alert", html)
        self.assertNotIn("<img src=x>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_audit_does_not_contain_raw_order_or_pii_values(self):
        case = ROOT / "fixtures/golden/G01_post_click_collapse"
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
            result = subprocess.run([sys.executable, "-m", "growth_diagnosis.cli", "--ads", str(case / "ads.csv"), "--web", str(case / "web_funnel.csv"), "--orders", str(case / "orders.csv"), "--config", str(case / "diagnosis_config.json"), "--out", str(output)], cwd=ROOT, env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            audit = (output / "audit-log.ndjson").read_text(encoding="utf-8")
            raw_order = (case / "orders.csv").read_text(encoding="utf-8").splitlines()[1].split(",")[-1]
            self.assertNotIn(raw_order, audit)
            self.assertNotIn("@", audit)


if __name__ == "__main__":
    unittest.main()
