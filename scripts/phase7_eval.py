from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from growth_diagnosis.golden_assertions import assertion_summary, evaluate_report_assertions


CASES = [f"G{index:02d}_{name}" for index, name in ((1, "post_click_collapse"), (2, "cpa_decomposition"), (3, "roas_up_cm3_down"), (4, "refund_fulfillment_erosion"), (5, "attribution_conflict"), (6, "small_sample"), (7, "missing_cogs"), (8, "multi_currency_no_fx"), (9, "tracking_change"), (10, "stable_ranking"))]
VOLATILE_REPORT_KEYS = {"generated_at", "audit_log", "human_approval_checkpoint"}
SNAPSHOT_FILES = ("canonical-fact-hashes.json", "metric-observations.json", "anomalies.json", "driver-decomposition.json", "constraint-order.json", "experiment-ranking.json")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def stable_report(report: dict):
    value = json.loads(json.dumps(report, ensure_ascii=False, sort_keys=True))
    for key in VOLATILE_REPORT_KEYS:
        value.pop(key, None)
    value.pop("interpretation_fingerprint", None)
    value.pop("ranked_hypotheses", None)
    value.pop("what_not_to_do", None)
    executive = value.get("executive_diagnosis")
    if isinstance(executive, dict):
        executive.pop("summary", None)
        executive.pop("interpretation_status", None)
    return value


def run_case(case_name: str, run_number: int, root: Path) -> dict:
    case = root / "fixtures" / "golden" / case_name
    output = root / "outputs" / "evaluation" / "runs" / case_name / f"run-{run_number}"
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)
    command = [sys.executable, "-m", "growth_diagnosis.cli", "--ads", str(case / "ads.csv"), "--web", str(case / "web_funnel.csv"), "--orders", str(case / "orders.csv"), "--config", str(case / "diagnosis_config.json"), "--out", str(output)]
    process = subprocess.run(command, cwd=root, env={**os.environ, "PYTHONPATH": str(root / "src")}, text=True, capture_output=True)
    report_path = output / "growth-diagnosis-report.json"
    result = {"case": case_name, "run": run_number, "exit_code": process.returncode, "stderr": process.stderr, "files": {}, "snapshot_hashes": {}, "key_assertions": {}, "assertions": []}
    if not report_path.exists():
        return result
    report = load(report_path)
    expected = load(case / "expected" / "report_assertions.json")
    result["files"] = {name: sha256(output / name) for name in ("growth-diagnosis-report.html", "executive-summary.md", "llm-context.json") if (output / name).exists()}
    result["snapshot_hashes"] = {name: sha256(output / name) for name in SNAPSHOT_FILES if (output / name).exists()}
    result["business_object"] = stable_report(report)
    assertions = evaluate_report_assertions(report, expected)
    result["assertions"] = assertions
    experiments = report.get("recommended_experiments", [])
    context = load(output / "llm-context.json") if (output / "llm-context.json").exists() else {}
    result["key_assertions"] = {
        "report_schema_version_0_2": report.get("schema_version") == "0.2",
        "ten_report_modules_present": all(key in report for key in ("executive_diagnosis", "metric_reconciliation", "funnel_decomposition", "primary_growth_constraint", "evidence_and_confidence", "ranked_hypotheses", "recommended_experiments", "budget_margin_impact", "what_not_to_do", "human_approval_checkpoint")),
        "simulated_disclosure_visible": report.get("data_disclosure", {}).get("classification") == "simulated",
        "all_experiments_pending_review": all(item.get("approval", {}).get("status") == "pending_review" for item in experiments),
        "html_exists": (output / "growth-diagnosis-report.html").exists(),
        "summary_exists": (output / "executive-summary.md").exists(),
        "unknowns_visible": "unknowns" in report,
        "snapshot_files_present": all((output / name).exists() for name in SNAPSHOT_FILES),
        **assertion_summary(assertions),
    }
    return result


def _pair(first: dict, second: dict, case_name: str) -> dict:
    same_snapshots = first.get("snapshot_hashes") == second.get("snapshot_hashes")
    same_files = first.get("files") == second.get("files")
    same_business = first.get("business_object") == second.get("business_object")
    return {
        "case": case_name,
        "run_1_exit": first["exit_code"],
        "run_2_exit": second["exit_code"],
        "deterministic_files_equal": same_files,
        "deterministic_snapshot_hashes_equal": same_snapshots,
        "business_object_equal": same_business,
        "all_deterministic_components_equal": same_snapshots and same_business,
        "key_assertions": first.get("key_assertions", {}),
        "assertion_failures": [item for item in first.get("assertions", []) if not item["passed"]],
        "run_1": first,
        "run_2": second,
    }


def main() -> int:
    root = ROOT
    output_root = root / "outputs" / "evaluation"
    output_root.mkdir(parents=True, exist_ok=True)
    test_process = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py", "-q"], cwd=root, env={**os.environ, "PYTHONPATH": str(root / "src")}, text=True, capture_output=True)
    test_count = None
    for line in (test_process.stdout + test_process.stderr).splitlines():
        if line.startswith("Ran ") and " tests" in line:
            try:
                test_count = int(line.split()[1])
            except (IndexError, ValueError):
                pass
    all_results = []
    for case in CASES:
        all_results.append(run_case(case, 1, root))
        all_results.append(run_case(case, 2, root))
    pairs = []
    for case in CASES:
        first = next(item for item in all_results if item["case"] == case and item["run"] == 1)
        second = next(item for item in all_results if item["case"] == case and item["run"] == 2)
        pairs.append(_pair(first, second, case))
    all_deterministic = all(item["all_deterministic_components_equal"] for item in pairs)
    all_assertions_true = all(all(value is True for value in item["key_assertions"].values()) for item in pairs)
    payload = {"phase": 7, "evaluation_version": "0.2", "test_command": "python -m unittest discover -s tests -p 'test_*.py' -q", "unit_test_count": test_count, "unit_tests_passed": test_process.returncode == 0, "cases": pairs, "all_deterministic": all_deterministic, "all_assertions_true": all_assertions_true}
    (output_root / "golden-regression.json").write_text(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"all_deterministic": all_deterministic, "all_assertions_true": all_assertions_true, "cases": len(CASES), "assertion_failures": sum(len(item["assertion_failures"]) for item in pairs)}, ensure_ascii=False))
    return 0 if test_process.returncode == 0 and all_deterministic and all_assertions_true else 1


if __name__ == "__main__":
    raise SystemExit(main())
