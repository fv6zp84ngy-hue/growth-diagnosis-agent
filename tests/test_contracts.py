import json
import unittest
from pathlib import Path

from growth_diagnosis.contracts import load_json, validate_document, validate_file
from growth_diagnosis.models import CONSTRAINT_DOMAIN_VALUES, DIAGNOSIS_STATUS_VALUES, FUNNEL_STAGE_VALUES, FunnelStage


ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "src" / "growth_diagnosis" / "resources" / "schemas"


class ContractTests(unittest.TestCase):
    def test_r0_machine_contract_enums_are_closed(self) -> None:
        self.assertEqual(DIAGNOSIS_STATUS_VALUES, ("stable", "provisional", "insufficient_evidence"))
        self.assertEqual(CONSTRAINT_DOMAIN_VALUES, ("growth_funnel", "data_quality", "reconciliation", "economics_input"))
        self.assertEqual(FUNNEL_STAGE_VALUES, ("delivery", "engagement", "landing", "commerce", "payment", "refund_fulfillment", "economics", None))
        self.assertIsNone(FunnelStage.NULL.value)

    def test_all_public_schemas_are_versioned(self) -> None:
        schemas = sorted(SCHEMAS.glob("*.schema.json"))
        self.assertEqual({path.name for path in schemas}, {
            "diagnosis-config.schema.json",
            "source-dataset.schema.json",
            "canonical-fact-row.schema.json",
            "llm-context.schema.json",
            "llm-interpretation.schema.json",
            "growth-diagnosis-report.schema.json",
            "golden-report-assertions.schema.json",
        })
        for path in schemas:
            payload = load_json(path)
            expected_version = "0.2" if path.name in {"golden-report-assertions.schema.json", "growth-diagnosis-report.schema.json"} else "0.1"
            self.assertEqual(payload["schema_version"], expected_version, path.name)
            self.assertEqual(validate_document(payload, {"type": "object"}), [])

    def test_representative_documents_validate(self) -> None:
        samples = {
            "diagnosis-config.schema.json": load_json(ROOT / "fixtures" / "golden" / "G01_post_click_collapse" / "diagnosis_config.json"),
            "canonical-fact-row.schema.json": {
                "row_id": "row-1", "dataset_id": "ads-1", "fact_type": "ads_performance_daily", "date": "2026-07-01", "grain": "daily_campaign", "dimensions": {"platform": "meta", "campaign_id": "cmp-1"}, "measures": {"spend": "10.00"}, "currency": "USD", "source_lineage": [{"source_dataset_id": "ads-1", "source_file_hash": "sha256:abc", "source_row": 2, "source_column": "spend", "mapping_version": "meta-v1", "raw_value_hash": "sha256:def"}], "normalization_version": "0.1"
            },
            "source-dataset.schema.json": {"dataset_id": "ads-1", "dataset_type": "ads", "platform": "meta", "file_name": "ads.csv", "file_hash": "sha256:abc", "exported_at": None, "data_classification": "simulated", "source_timezone": "UTC", "source_currency": "USD", "row_count": 42},
            "llm-context.schema.json": {"schema_version": "0.1", "analysis_id": "demo", "data_disclosure": {}, "quality_issues": [], "metric_observations": [], "reconciliation": {}, "funnel_stages": [], "anomalies": [], "driver_contributions": [], "candidate_constraints": [], "evidence_items": [], "unknowns": ["cogs"], "allowed_outputs": ["explanation", "hypothesis"], "forbidden_outputs": ["budget_execution"]},
            "llm-interpretation.schema.json": {"schema_version": "0.1", "analysis_id": "demo", "executive_explanation": "", "hypothesis_drafts": [], "alternative_explanations": [], "what_not_to_do_rationale": [], "missing_evidence_questions": []},
            "growth-diagnosis-report.schema.json": {"schema_version": "0.2", "analysis_id": "demo", "generated_at": "2026-07-16T00:00:00Z", "engine_versions": {}, "data_disclosure": {"classification": "simulated", "reporting_timezone": "UTC", "reporting_currency": "USD"}, "data_quality": {"analysis_status": "blocked", "issues": [], "capability_statuses": {}, "disabled_capabilities": []}, "diagnosis_status": "insufficient_evidence", "report_status": "limited", "input_fingerprint": "a" * 64, "analysis_fingerprint": "b" * 64, "deterministic_fingerprint": "b" * 64, "interpretation_fingerprint": "c" * 64, "executive_diagnosis": {"status": "insufficient_evidence", "summary": "", "first_action": "补数据", "interpretation_status": "deterministic_fallback"}, "unknowns": [], "hard_boundaries": [], "metric_reconciliation": {}, "funnel_decomposition": [], "cm3_waterfall": {"status": "null", "waterfall": [], "cm3_delta": None, "reconciliation_delta": None}, "primary_growth_constraint": None, "evidence_and_confidence": {}, "ranked_hypotheses": [], "recommended_experiments": [], "budget_margin_impact": {"status": "not_monetized", "scenarios": []}, "what_not_to_do": [], "human_approval_checkpoint": {"status": "pending_review", "report_fingerprint": None, "experiments": []}, "audit_log": []},
            "golden-report-assertions.schema.json": {"expected_version": "0.2", "case_id": "G01", "case_signal": "demo", "allowed_diagnosis_status": ["provisional"], "expected_constraint_domain": "growth_funnel", "expected_primary_stage_any_of": ["landing"], "expected_hard_boundaries": [], "expected_disabled_capabilities": [], "required_claims": [], "forbidden_claims": [], "expected_experiment_order": []},
        }
        for schema_name, document in samples.items():
            errors = validate_document(document, load_json(SCHEMAS / schema_name))
            self.assertEqual(errors, [], schema_name)

    def test_additional_properties_are_rejected(self) -> None:
        path = ROOT / "fixtures" / "golden" / "G01_post_click_collapse" / "diagnosis_config.json"
        document = json.loads(path.read_text(encoding="utf-8"))
        document["unexpected"] = True
        errors = validate_document(document, load_json(SCHEMAS / "diagnosis-config.schema.json"))
        self.assertTrue(any("additional property" in error for error in errors))

    def test_validate_file_prefixes_errors(self) -> None:
        path = ROOT / "fixtures" / "golden" / "G01_post_click_collapse" / "diagnosis_config.json"
        errors = validate_file(path, SCHEMAS / "diagnosis-config.schema.json")
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
