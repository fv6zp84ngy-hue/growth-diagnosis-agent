"""Stable identifiers and source lineage helpers for phase 2."""

from __future__ import annotations

import hashlib


CANONICAL_SCHEMA_VERSION = "0.1"


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def canonical_row_id(dataset_id: str, source_row: int) -> str:
    return sha256_text(f"{dataset_id}:{source_row}:{CANONICAL_SCHEMA_VERSION}")


def raw_value_hash(value: str) -> str:
    return sha256_text(value)


def lineage_entry(
    *,
    dataset_id: str,
    file_hash: str,
    source_row: int,
    source_column: str,
    mapping_version: str,
    raw_value: str,
) -> dict[str, object]:
    return {
        "source_dataset_id": dataset_id,
        "source_file_hash": file_hash,
        "source_row": source_row,
        "source_column": source_column,
        "mapping_version": mapping_version,
        "raw_value_hash": raw_value_hash(raw_value),
    }
