import json
import tempfile
import unittest
from pathlib import Path

from growth_diagnosis.ingestion import read_csv_source
from growth_diagnosis.normalization import normalize_source, resolve_mapping


ROOT = Path(__file__).resolve().parents[1]


class NormalizationTests(unittest.TestCase):
    def test_meta_native_mapping_is_unique(self) -> None:
        path = ROOT / "fixtures/golden/G01_post_click_collapse/ads.csv"
        source = read_csv_source(path, dataset_type="ads", data_classification="simulated")
        decision = resolve_mapping(source.headers, dataset_type="ads", platform="meta", mapping_dir=ROOT / "src/growth_diagnosis/resources/mappings")
        self.assertEqual(decision.mapping_version, "canonical-v1")
        self.assertEqual(decision.field_map["spend"], "spend")

    def test_tiktok_native_mapping_is_unique(self) -> None:
        headers = ("Date", "Advertiser ID", "Campaign ID", "Currency", "Cost", "Impressions", "Clicks (destination)", "Attribution setting")
        decision = resolve_mapping(headers, dataset_type="ads", platform="tiktok", mapping_dir=ROOT / "src/growth_diagnosis/resources/mappings")
        self.assertEqual(decision.mapping_version, "tiktok-v1")
        self.assertEqual(decision.field_map["spend"], "Cost")

    def test_reddit_clicks_are_not_guessed(self) -> None:
        headers = ("Date", "Account ID", "Campaign ID", "Currency", "Spend", "Impressions", "Clicks", "Attribution setting")
        decision = resolve_mapping(headers, dataset_type="ads", platform="reddit", mapping_dir=ROOT / "src/growth_diagnosis/resources/mappings")
        self.assertTrue(any(issue["severity"] == "blocker" for issue in decision.issues))

    def test_tiktok_ambiguous_clicks_is_blocked(self) -> None:
        path = ROOT / "fixtures/schema/SCHEMA-05/input.csv"
        source = read_csv_source(path, dataset_type="ads", data_classification="simulated")
        decision = resolve_mapping(("Date", "Cost", "Clicks"), dataset_type="ads", platform="tiktok", mapping_dir=ROOT / "src/growth_diagnosis/resources/mappings")
        self.assertTrue(any(item["severity"] == "blocker" for item in decision.issues))

    def test_leading_zero_id_is_preserved(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ads.csv"
            path.write_text("date,platform,account_id,campaign_id,currency,spend,impressions,link_clicks,attribution_setting\n2026-07-01,meta,acct,00123,USD,10.00,100,5,7d_click_1d_view\n", encoding="utf-8")
            source = read_csv_source(path, dataset_type="ads", data_classification="simulated")
            decision = resolve_mapping(source.headers, dataset_type="ads", platform="meta", mapping_dir=ROOT / "src/growth_diagnosis/resources/mappings")
            result = normalize_source(source, decision, platform="meta")
            self.assertEqual(result.facts[0]["dimensions"]["campaign_id"], "00123")

    def test_explicit_mapping_reusing_one_source_column_is_blocked(self) -> None:
        mapping = {"mapping_version": "bad-v1", "platform": "meta", "aliases": {"date": ["date"], "account_id": ["id"], "campaign_id": ["id"]}, "required_canonical_fields": [], "forbidden_ambiguous_aliases": [], "unit_hints": {}, "notes": []}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "mapping.json"
            path.write_text(json.dumps(mapping), encoding="utf-8")
            decision = resolve_mapping(("date", "id"), dataset_type="ads", platform="meta", mapping_dir=ROOT / "src/growth_diagnosis/resources/mappings", explicit_mapping=path)
            self.assertTrue(any(issue["severity"] == "blocker" for issue in decision.issues))


if __name__ == "__main__":
    unittest.main()
