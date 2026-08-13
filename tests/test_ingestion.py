import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from growth_diagnosis.ingestion import read_csv_source


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
CONFIG = ROOT / "fixtures/golden/G01_post_click_collapse/diagnosis_config.json"


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    import os
    return subprocess.run([sys.executable, "-m", "growth_diagnosis.cli", *args], cwd=ROOT, env={**os.environ, "PYTHONPATH": str(SRC)}, text=True, capture_output=True, check=False)


class IngestionTests(unittest.TestCase):
    def test_bom_and_empty_lines_are_supported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bom.csv"
            path.write_bytes("\ufeffdate,spend\n2026-07-01,10\n\n".encode("utf-8"))
            result = read_csv_source(path, dataset_type="ads", data_classification="simulated")
            self.assertEqual(result.headers, ("date", "spend"))
            self.assertEqual(result.dataset.row_count, 1)
            self.assertEqual(result.rows[0].row_number, 2)

    def test_multiline_quoted_field_keeps_physical_csv_line_number(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "multiline.csv"
            path.write_text('date,spend,notes\n2026-07-01,10,"first\nsecond"\n2026-07-02,11,ok\n', encoding="utf-8")
            result = read_csv_source(path, dataset_type="ads", data_classification="simulated")
            self.assertEqual([row.row_number for row in result.rows], [3, 4])

    def test_non_utf8_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "latin.csv"
            path.write_bytes("date,spend\n2026-07-01,é\n".encode("latin-1"))
            with self.assertRaises(ValueError):
                read_csv_source(path, dataset_type="ads", data_classification="simulated")

    def test_formula_like_values_are_only_reported_as_text(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "injection.csv"
            path.write_text("date,spend,notes\n2026-07-01,10,=1+1\n", encoding="utf-8")
            result = read_csv_source(path, dataset_type="ads", data_classification="simulated")
            self.assertEqual(result.rows[0].values["notes"], "=1+1")
            self.assertTrue(any(issue.rule_id == "DQ-SAFETY-001" for issue in result.issues))

    def test_duplicate_header_is_blocker(self) -> None:
        path = ROOT / "fixtures/schema/SCHEMA-04/input.csv"
        result = read_csv_source(path, dataset_type="ads", data_classification="simulated")
        self.assertTrue(any(issue.rule_id == "DQ-SCHEMA-001" and issue.severity == "blocker" for issue in result.issues))

    def test_pii_like_header_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pii.csv"
            path.write_text("date,customer_email\n2026-07-01,synthetic-value\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "PII"):
                read_csv_source(path, dataset_type="ads", data_classification="simulated")

    def test_wide_csv_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "wide.csv"
            path.write_text(",".join(f"c{i}" for i in range(201)) + "\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                read_csv_source(path, dataset_type="ads", data_classification="simulated")

    def test_symlink_csv_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "target.csv"
            target.write_text("date,spend\n2026-07-01,10\n", encoding="utf-8")
            link = Path(directory) / "link.csv"
            link.symlink_to(target)
            with self.assertRaisesRegex(ValueError, "symlink"):
                read_csv_source(link, dataset_type="ads", data_classification="simulated")

    def test_normalize_g01_is_deterministic_and_has_lineage(self) -> None:
        args = ["normalize", "--ads", "fixtures/golden/G01_post_click_collapse/ads.csv", "--web", "fixtures/golden/G01_post_click_collapse/web_funnel.csv", "--orders", "fixtures/golden/G01_post_click_collapse/orders.csv", "--config", str(CONFIG), "--out"]
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            first_result = run_cli(*args, first)
            second_result = run_cli(*args, second)
            self.assertEqual(first_result.returncode, 0, first_result.stderr)
            self.assertEqual(second_result.returncode, 0, second_result.stderr)
            first_bytes = (Path(first) / "canonical-facts.ndjson").read_bytes()
            second_bytes = (Path(second) / "canonical-facts.ndjson").read_bytes()
            self.assertEqual(first_bytes, second_bytes)
            row = json.loads(first_bytes.splitlines()[0])
            self.assertRegex(row["row_id"], r"^[0-9a-f]{64}$")
            self.assertTrue(row["source_lineage"])
            self.assertIn("source_row", row["source_lineage"][0])
            self.assertIn("source_column", row["source_lineage"][0])


if __name__ == "__main__":
    unittest.main()
