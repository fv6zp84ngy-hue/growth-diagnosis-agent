import unittest

from growth_diagnosis.golden_assertions import evaluate_report_assertions


class GoldenAssertionTests(unittest.TestCase):
    def _expected(self):
        return {
            "allowed_diagnosis_status": ["provisional"],
            "expected_constraint_domain": "growth_funnel",
            "expected_constraint_code_any_of": ["landing_to_purchase_intent"],
            "expected_primary_stage_any_of": ["commerce"],
            "expected_hard_boundaries": [],
            "expected_disabled_capabilities": [],
            "required_claims": ["required phrase"],
            "forbidden_claims": ["forbidden phrase"],
            "expected_experiment_order": ["EXP-001"],
        }

    def test_v02_assertions_read_structured_fields_and_claims(self):
        report = {
            "diagnosis_status": "provisional",
            "primary_growth_constraint": {"constraint_domain": "growth_funnel", "constraint_code": "landing_to_purchase_intent", "funnel_stage": "commerce"},
            "hard_boundaries": [],
            "recommended_experiments": [{"experiment_id": "EXP-001"}],
            "executive_diagnosis": {"summary": "required phrase"},
        }
        results = evaluate_report_assertions(report, self._expected())
        self.assertTrue(all(item["passed"] for item in results))

    def test_non_funnel_constraint_must_not_claim_a_funnel_stage(self):
        report = {
            "diagnosis_status": "insufficient_evidence",
            "primary_growth_constraint": {"constraint_domain": "economics_input", "constraint_code": "missing_cogs", "funnel_stage": None},
            "hard_boundaries": [{"constraint_domain": "economics_input"}],
            "data_quality": {"disabled_capabilities": ["cm3"]},
        }
        expected = {**self._expected(), "allowed_diagnosis_status": ["insufficient_evidence"], "expected_constraint_domain": "economics_input", "expected_constraint_code_any_of": ["missing_cogs"], "expected_primary_stage_any_of": [], "expected_hard_boundaries": ["economics_input"], "expected_disabled_capabilities": ["cm3"], "required_claims": [], "expected_experiment_order": []}
        results = evaluate_report_assertions(report, expected)
        self.assertTrue(all(item["passed"] for item in results))

    def test_forbidden_claim_fails(self):
        report = {"diagnosis_status": "provisional", "primary_growth_constraint": None, "what_not_to_do": ["forbidden phrase"]}
        expected = {**self._expected(), "allowed_diagnosis_status": ["provisional"], "expected_constraint_domain": None, "expected_constraint_code_any_of": [], "expected_primary_stage_any_of": [], "required_claims": [], "expected_experiment_order": []}
        failures = [item for item in evaluate_report_assertions(report, expected) if not item["passed"]]
        self.assertEqual([item["assertion_id"] for item in failures], ["forbidden_claim_1"])


if __name__ == "__main__":
    unittest.main()
