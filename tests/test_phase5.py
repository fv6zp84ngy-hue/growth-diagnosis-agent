import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from growth_diagnosis.diagnosis import _weighted_score
from growth_diagnosis.experiment_templates import templates_for_constraint
from growth_diagnosis.experiments import rank_experiments
from growth_diagnosis.interpretation import validate_interpretation
from growth_diagnosis.rule_definitions import evaluate_rules
from growth_diagnosis.scenarios import scenario_payload

ROOT = Path(__file__).resolve().parents[1]


class Phase5Tests(unittest.TestCase):
    def test_primary_score_is_recomputable(self):
        self.assertEqual(_weighted_score({"business_outcome_impact": 80, "causal_leverage": 70, "evidence_strength": 60, "controllability": 50, "stage_urgency": 40}), 65.0)

    def test_llm_unknown_evidence_and_high_confidence_rejected(self):
        context = {"evidence_items": [{"evidence_id": "EV-1"}]}
        result = validate_interpretation(context=context, interpretation={"hypothesis_drafts": [{"hypothesis_id": "H-1", "confidence": "high", "llm_generated": True, "evidence_ids": ["EV-404"], "statement": "立即提高预算", "mechanism": "", "disconfirmation_condition": ""}]})
        self.assertFalse(result["valid"])
        self.assertGreaterEqual(len(result["errors"]), 3)

    def test_experiment_ranking_is_stable_and_requires_completeness(self):
        base = {"experiment_id": "EXP-002", "experiment_type": "diagnostic", "constraint_id": "CC-1", "hypothesis_id": "H-1", "owner": "x", "action": "x", "design": "x", "budget_cap": "x", "duration_days": 7, "primary_metric": "cm3", "guardrails": ["cm3"], "minimum_sample": 20, "stop_conditions": ["x"], "scenario": {"status": "not_monetized"}, "risk": "low", "reversibility": 90, "cm3_impact": 50, "evidence_confidence": 80, "speed_to_signal": 80, "cost_efficiency": 80, "learning_value": 80}
        result = rank_experiments(candidates=[base, {**base, "experiment_id": "EXP-001", "owner": ""}], diagnosis_status="provisional", cm3_available=True, reconciliation_confidence=80)
        self.assertEqual(result["recommended_top3"], ["EXP-002"])
        self.assertEqual(result["experiments"][0]["approval"]["status"], "pending_review")

    def test_scenario_missing_variables_is_not_monetized(self):
        self.assertEqual(scenario_payload(eligible_volume=None, expected_change=None, unit_contribution=None, incremental_cost=None)["status"], "not_monetized")

    def test_no_constraint_templates_are_generic_and_not_fixture_named(self):
        templates = templates_for_constraint(None)
        self.assertEqual([item["experiment_id"] for item in templates], ["EXP-001", "EXP-002", "EXP-003"])
        self.assertTrue(all(item["experiment_type"] == "information_acquisition" for item in templates))
        self.assertNotIn("stable_ranking", json.dumps(templates, ensure_ascii=False))

    def test_g06_no_stable_primary(self):
        case = ROOT / "fixtures/golden/G06_small_sample"
        with tempfile.TemporaryDirectory() as directory:
            env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
            n = Path(directory) / "n"; a = Path(directory) / "a"
            self.assertEqual(subprocess.run([sys.executable, "-m", "growth_diagnosis.cli", "normalize", "--ads", str(case / "ads.csv"), "--web", str(case / "web_funnel.csv"), "--orders", str(case / "orders.csv"), "--config", str(case / "diagnosis_config.json"), "--out", str(n)], cwd=ROOT, env=env, capture_output=True).returncode, 0)
            self.assertEqual(subprocess.run([sys.executable, "-m", "growth_diagnosis.cli", "analyze", "--canonical", str(n / "canonical-facts.ndjson"), "--quality", str(n / "data-quality-report.json"), "--config", str(case / "diagnosis_config.json"), "--out", str(a)], cwd=ROOT, env=env, capture_output=True).returncode, 0)
            diagnosis = json.loads((a / "diagnosis.json").read_text())
            self.assertNotEqual(diagnosis["status"], "stable")

    def test_optional_frequency_unknown_does_not_trigger_data_rule(self):
        results = evaluate_rules({"unknowns": ["frequency"], "optional_unknowns": ["frequency"], "critical_unknowns": [], "decision_limited_unknowns": [], "quality_blocked": False})
        data_rule = next(item for item in results if item["rule_id"] == "R-DATA")
        self.assertFalse(data_rule["matched"])

    def test_decision_constraints_are_not_funnel_stages(self):
        results = evaluate_rules({"attribution_conflict": True, "currency_boundary": True, "economics_input_boundary": True, "tracking_boundary": True, "quality_blocked": False})
        for rule_id in ("R-ATTRIBUTION", "R-CURRENCY-RECONCILIATION", "R-ECONOMICS-INPUT-GAP", "R-TRACKING-QUALITY"):
            rule = next(item for item in results if item["rule_id"] == rule_id)
            self.assertIsNone(rule["funnel_stage"])

    def test_budget_scale_is_ineligible_below_reconciliation_threshold(self):
        candidate = {"experiment_id": "EXP-SCALE", "experiment_type": "campaign_budget_scale", "constraint_id": "CC-1", "hypothesis_id": "H-1", "owner": "x", "action": "x", "design": "x", "budget_cap": {"mode": "fixed", "amount": "500.00", "currency": "USD", "source": "test", "requires_human_approval": True}, "duration_days": 7, "primary_metric": "cm3", "guardrails": ["cm3"], "minimum_sample": 20, "stop_conditions": ["x"], "scenario": {"status": "not_monetized"}, "risk": "low", "reversibility": 90, "cm3_impact": 50, "evidence_confidence": 80, "speed_to_signal": 80, "cost_efficiency": 80, "learning_value": 80}
        result = rank_experiments(candidates=[candidate], diagnosis_status="provisional", cm3_available=True, reconciliation_confidence=40)
        self.assertEqual(result["recommended_top3"], [])
        self.assertFalse(result["experiments"][0]["budget_scale_eligible"])
        self.assertFalse(result["experiments"][0]["execution_allowed"])


if __name__ == "__main__":
    unittest.main()
