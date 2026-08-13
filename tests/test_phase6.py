import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from growth_diagnosis.approval import apply_approval
from growth_diagnosis.contracts import load_json, validate_document
from growth_diagnosis.report import render_html
from growth_diagnosis.report_assembly import assemble_report, validate_report
from growth_diagnosis.summary import render_summary

ROOT = Path(__file__).resolve().parents[1]


class Phase6Tests(unittest.TestCase):
    def test_report_assembly_has_ten_modules_and_schema_validates(self):
        case = ROOT / "fixtures/golden/G01_post_click_collapse"
        with tempfile.TemporaryDirectory() as directory:
            env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
            result = subprocess.run([sys.executable, "-m", "growth_diagnosis.cli", "--ads", str(case / "ads.csv"), "--web", str(case / "web_funnel.csv"), "--orders", str(case / "orders.csv"), "--config", str(case / "diagnosis_config.json"), "--out", directory], cwd=ROOT, env=env, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr.decode() if isinstance(result.stderr, bytes) else result.stderr)
            report = json.loads((Path(directory) / "growth-diagnosis-report.json").read_text())
            self.assertEqual(validate_report(report), [])
            self.assertEqual(validate_document(report, load_json(ROOT / "src/growth_diagnosis/resources/schemas/growth-diagnosis-report.schema.json")), [])
            self.assertEqual(sum(key in report for key in ("executive_diagnosis", "metric_reconciliation", "funnel_decomposition", "primary_growth_constraint", "evidence_and_confidence", "ranked_hypotheses", "recommended_experiments", "budget_margin_impact", "what_not_to_do", "human_approval_checkpoint")), 10)

    def test_html_escapes_injection_and_shows_simulated(self):
        report = {"analysis_id": "<x>", "data_disclosure": {"classification": "simulated", "reporting_currency": "USD"}, "diagnosis_status": "insufficient_evidence", "hard_boundaries": [], "executive_diagnosis": {"summary": "<script>alert(1)</script>", "status": "insufficient_evidence", "first_action": "补数据"}, "metric_reconciliation": {}, "funnel_decomposition": [], "primary_growth_constraint": None, "evidence_and_confidence": {}, "ranked_hypotheses": [], "recommended_experiments": [], "budget_margin_impact": {}, "what_not_to_do": ["<img src=x>"], "human_approval_checkpoint": {"status": "pending_review", "experiments": []}, "unknowns": ["cogs"], "deterministic_fingerprint": "a" * 64}
        html = render_html(report)
        self.assertNotIn("<script>alert", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("simulated", html)
        self.assertIn("Unknowns / blockers", html)

    def test_approval_is_local_and_changes_state(self):
        report = {"analysis_id": "demo", "deterministic_fingerprint": "a" * 64, "human_approval_checkpoint": {"status": "pending_review", "report_fingerprint": "a" * 64, "experiments": [{"experiment_id": "EXP-1", "status": "pending_review"}]}}
        updated = apply_approval(report, experiment_id="EXP-1", decision="approved", reviewer="User", note="reviewed")
        self.assertEqual(updated["human_approval_checkpoint"]["experiments"][0]["status"], "approved")
        self.assertEqual(updated["human_approval_checkpoint"]["status"], "approved")

    def test_expired_approval_is_persistable_and_audited(self):
        report = {"analysis_id": "demo", "deterministic_fingerprint": "b" * 64, "audit_log": [], "human_approval_checkpoint": {"status": "approved", "report_fingerprint": "a" * 64, "experiments": [{"experiment_id": "EXP-1", "status": "approved"}]}}
        updated = apply_approval(report, experiment_id="EXP-1", decision="approved", reviewer="User", note="stale report")
        self.assertEqual(updated["human_approval_checkpoint"]["status"], "expired")
        self.assertEqual(updated["human_approval_checkpoint"]["last_review"]["status"], "expired")
        self.assertEqual(updated["audit_log"][-1]["event"], "approval_expired")

    def test_limited_ads_only_report_returns_zero(self):
        case = ROOT / "fixtures/golden/G01_post_click_collapse"
        with tempfile.TemporaryDirectory() as directory:
            env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
            result = subprocess.run([sys.executable, "-m", "growth_diagnosis.cli", "--ads", str(case / "ads.csv"), "--config", str(case / "diagnosis_config.json"), "--out", directory], cwd=ROOT, env=env, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr.decode() if isinstance(result.stderr, bytes) else result.stderr)
            report = json.loads((Path(directory) / "growth-diagnosis-report.json").read_text())
            self.assertEqual(json.loads((Path(directory) / "run-manifest.json").read_text())["status"], "limited")
            self.assertIn("unknowns", report)


if __name__ == "__main__":
    unittest.main()
