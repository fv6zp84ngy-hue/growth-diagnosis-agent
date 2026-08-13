from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from growth_diagnosis.config import canonical_config_bytes, config_hash, load_config
from growth_diagnosis.errors import ConfigError


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures" / "config"


class ConfigTests(unittest.TestCase):
    def test_valid_config_loads_and_serializes_decimal_as_string(self) -> None:
        config = load_config(FIXTURES / "valid_minimal.json", today=date(2026, 8, 12))
        canonical = json.loads(canonical_config_bytes(config))
        self.assertEqual(canonical["reporting_currency"], "USD")
        self.assertEqual(canonical["targets"]["target_cpa"], "35.0")
        self.assertEqual(canonical["analysis_period"]["start"], "2026-08-01")

    def test_hash_is_stable(self) -> None:
        first = load_config(FIXTURES / "valid_minimal.json", today=date(2026, 8, 12))
        second = load_config(FIXTURES / "valid_minimal.json", today=date(2026, 8, 12))
        self.assertEqual(config_hash(first), config_hash(second))
        self.assertEqual(canonical_config_bytes(first), canonical_config_bytes(second))

    def test_missing_currency_is_rejected(self) -> None:
        with self.assertRaisesRegex(ConfigError, "reporting_currency"):
            load_config(FIXTURES / "invalid_missing_currency.json", today=date(2026, 8, 12))

    def test_comparison_period_must_be_equal_length(self) -> None:
        with self.assertRaisesRegex(ConfigError, "same length"):
            load_config(FIXTURES / "invalid_incomplete_period.json", today=date(2026, 8, 12))

    def test_analysis_period_start_after_end_is_rejected(self) -> None:
        payload = json.loads((FIXTURES / "valid_minimal.json").read_text(encoding="utf-8"))
        payload["analysis_period"] = {"start": "2026-08-07", "end": "2026-08-01"}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "reversed.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(ConfigError, "on or before"):
                load_config(path, today=date(2026, 8, 12))

    def test_invalid_currency_format_is_rejected(self) -> None:
        payload = json.loads((FIXTURES / "valid_minimal.json").read_text(encoding="utf-8"))
        payload["reporting_currency"] = "usd"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "currency.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(ConfigError, "three-letter uppercase"):
                load_config(path, today=date(2026, 8, 12))

    def test_invalid_data_classification_is_rejected(self) -> None:
        payload = json.loads((FIXTURES / "valid_minimal.json").read_text(encoding="utf-8"))
        payload["data_classification"] = "live"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "classification.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(ConfigError, "simulated or desensitized"):
                load_config(path, today=date(2026, 8, 12))

    def test_production_data_is_outside_v02_local_scope(self) -> None:
        payload = json.loads((FIXTURES / "valid_minimal.json").read_text(encoding="utf-8"))
        payload["data_classification"] = "production"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "production.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(ConfigError, "v0.2 local scope"):
                load_config(path, today=date(2026, 8, 12))

    def test_analysis_period_containing_today_is_rejected(self) -> None:
        payload = json.loads((FIXTURES / "valid_minimal.json").read_text(encoding="utf-8"))
        payload["analysis_period"]["end"] = "2026-08-12"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "current.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(ConfigError, "before the current reporting date"):
                load_config(path, today=date(2026, 8, 12))

    def test_default_current_date_gate_uses_configured_timezone(self) -> None:
        payload = json.loads((FIXTURES / "valid_minimal.json").read_text(encoding="utf-8"))
        payload["reporting_timezone"] = "Pacific/Kiritimati"
        payload["analysis_period"]["end"] = "2999-12-30"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "timezone.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(ConfigError, "before the current reporting date"):
                load_config(path)

    def test_unknown_top_level_key_is_rejected(self) -> None:
        payload = json.loads((FIXTURES / "valid_minimal.json").read_text(encoding="utf-8"))
        payload["typo_targets"] = {}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "unknown.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(ConfigError, "unknown key"):
                load_config(path, today=date(2026, 8, 12))

    def test_known_tracking_change_is_explicit_and_validated(self) -> None:
        payload = json.loads((FIXTURES / "valid_minimal.json").read_text(encoding="utf-8"))
        payload["known_tracking_change"] = {"date": "2026-08-01", "kind": "event_definition", "description": "purchase event v2"}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tracking.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            config = load_config(path, today=date(2026, 8, 12))
            self.assertEqual(config.known_tracking_change["kind"], "event_definition")

    def test_known_tracking_change_rejects_unknown_kind(self) -> None:
        payload = json.loads((FIXTURES / "valid_minimal.json").read_text(encoding="utf-8"))
        payload["known_tracking_change"] = {"date": "2026-08-01", "kind": "inferred_drop", "description": "not evidence"}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tracking.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(ConfigError, "event_definition or consent"):
                load_config(path, today=date(2026, 8, 12))
