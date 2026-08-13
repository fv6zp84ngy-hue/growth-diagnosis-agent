import unittest
from pathlib import Path

from growth_diagnosis.fixture_validation import runtime_fixture_files, validate_fixture_collection


ROOT = Path(__file__).resolve().parents[1]


class FixtureIntegrityTests(unittest.TestCase):
    def test_stage_one_collection_is_complete(self) -> None:
        self.assertEqual(validate_fixture_collection(ROOT), [])

    def test_expected_assertions_are_not_runtime_inputs(self) -> None:
        runtime_paths = runtime_fixture_files(ROOT)
        self.assertTrue(runtime_paths)
        self.assertFalse(any("/expected/" in str(path) for path in runtime_paths))

    def test_priority_cases_preserve_their_boundary_markers(self) -> None:
        cases = {
            "G05_attribution_conflict": "attribution_conflict",
            "G06_small_sample": "small_sample_protection",
            "G07_missing_cogs": "missing_cogs",
            "G08_multi_currency_no_fx": "multi_currency_no_fx",
        }
        for case_id, signal in cases.items():
            report = ROOT / "fixtures" / "golden" / case_id / "expected" / "report_assertions.json"
            self.assertIn(signal, report.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
