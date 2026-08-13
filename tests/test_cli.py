from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
CONFIG = ROOT / "fixtures" / "config" / "valid_minimal.json"
INVALID_CONFIG = ROOT / "fixtures" / "config" / "invalid_missing_currency.json"


def run_cli(*args: str, cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    environment = {"PYTHONPATH": str(SRC)}
    return subprocess.run(
        [sys.executable, "-m", "growth_diagnosis.cli", *args],
        cwd=cwd,
        env={**__import__("os").environ, **environment},
        text=True,
        capture_output=True,
        check=False,
    )


class CliTests(unittest.TestCase):
    def test_help_is_available(self) -> None:
        result = run_cli("--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("validate-config", result.stdout)
        self.assertEqual(result.stderr, "")

    def test_versions_are_machine_readable(self) -> None:
        result = run_cli("versions")
        self.assertEqual(result.returncode, 0)
        versions = json.loads(result.stdout)
        self.assertEqual(versions["package_version"], "0.2.0")
        self.assertEqual(versions["metric_engine_version"], "0.1")
        self.assertEqual(versions["rule_engine_version"], "0.2")

    def test_validate_config_writes_expected_phase_zero_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "out"
            result = run_cli("validate-config", "--config", str(CONFIG), "--out", str(output))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                {path.name for path in output.iterdir()},
                {"config.normalized.json", "analysis-manifest.json", "audit-log.ndjson", "phase-0.json"},
            )
            manifest = json.loads((output / "analysis-manifest.json").read_text(encoding="utf-8"))
            self.assertFalse(manifest["business_data_loaded"])
            self.assertFalse(manifest["downstream_allowed"])
            self.assertRegex(manifest["deterministic_fingerprint"], r"^[0-9a-f]{64}$")
            self.assertEqual(manifest["config_file"], CONFIG.name)
            self.assertNotIn(str(CONFIG.parent.resolve()), json.dumps(manifest))
            self.assertNotIn(str(output.resolve()), json.dumps(manifest))
            self.assertEqual(manifest["command"][-1], output.name)
            self.assertNotIn("growth-diagnosis-report.json", {path.name for path in output.iterdir()})
            phase_scope = json.loads((output / "phase-0.json").read_text(encoding="utf-8"))
            self.assertEqual(phase_scope["status"], "config_validated")
            self.assertFalse(phase_scope["next_phase_entry_ready"])
            audit_lines = (output / "audit-log.ndjson").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(audit_lines), 2)
            self.assertEqual(json.loads(audit_lines[0])["event"], "config_validation_started")
            self.assertEqual(json.loads(audit_lines[1])["event"], "config_validation_succeeded")

    def test_invalid_config_returns_input_exit_code_and_stderr(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "out"
            result = run_cli("validate-config", "--config", str(INVALID_CONFIG), "--out", str(output))
            self.assertEqual(result.returncode, 2)
            self.assertIn("reporting_currency", result.stderr)
            self.assertEqual(result.stdout, "")

    def test_existing_output_is_not_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "out"
            output.mkdir()
            existing = output / "config.normalized.json"
            existing.write_text("keep", encoding="utf-8")
            result = run_cli("validate-config", "--config", str(CONFIG), "--out", str(output))
            self.assertEqual(result.returncode, 2)
            self.assertEqual(existing.read_text(encoding="utf-8"), "keep")

    def test_existing_audit_log_is_not_appended_to(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "out"
            output.mkdir()
            audit = output / "audit-log.ndjson"
            audit.write_text("keep\n", encoding="utf-8")
            result = run_cli("validate-config", "--config", str(CONFIG), "--out", str(output))
            self.assertEqual(result.returncode, 2)
            self.assertEqual(audit.read_text(encoding="utf-8"), "keep\n")

    def test_output_directory_cannot_contain_input_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "out"
            output.mkdir()
            copied_config = output / "config.json"
            copied_config.write_bytes(CONFIG.read_bytes())
            result = run_cli("validate-config", "--config", str(copied_config), "--out", str(output))
            self.assertEqual(result.returncode, 2)
            self.assertIn("contain an input file", result.stderr)

    def test_out_is_required(self) -> None:
        result = run_cli("validate-config", "--config", str(CONFIG))
        self.assertEqual(result.returncode, 2)
        self.assertIn("--out", result.stderr)
