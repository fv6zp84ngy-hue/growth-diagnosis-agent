import unittest

from growth_diagnosis.lineage import canonical_row_id, lineage_entry


class LineageTests(unittest.TestCase):
    def test_row_id_is_stable_and_row_specific(self) -> None:
        self.assertEqual(canonical_row_id("dataset", 2), canonical_row_id("dataset", 2))
        self.assertNotEqual(canonical_row_id("dataset", 2), canonical_row_id("dataset", 3))

    def test_lineage_hash_does_not_store_raw_value(self) -> None:
        entry = lineage_entry(dataset_id="dataset", file_hash="sha256:file", source_row=2, source_column="Amount spent", mapping_version="meta-v1", raw_value="10.00")
        self.assertEqual(set(entry), {"source_dataset_id", "source_file_hash", "source_row", "source_column", "mapping_version", "raw_value_hash"})
        self.assertNotIn("10.00", entry.values())
        self.assertEqual(len(entry["raw_value_hash"]), 64)


if __name__ == "__main__":
    unittest.main()
