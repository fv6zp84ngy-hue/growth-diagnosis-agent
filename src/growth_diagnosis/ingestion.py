"""Safe, read-only CSV ingestion for phase 2."""

from __future__ import annotations

import csv
import hashlib
import io
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


MAX_FILE_BYTES = 25 * 1024 * 1024
MAX_TOTAL_BYTES = 100 * 1024 * 1024
MAX_ROWS = 1_000_000
MAX_COLUMNS = 200
MAX_FIELD_BYTES = 1 * 1024 * 1024
csv.field_size_limit(MAX_FIELD_BYTES)

_PII_COLUMN_RE = re.compile(r"(?:^|[_\- .])(email|e_mail|phone|mobile|telephone|full[_\- ]?name|first[_\- ]?name|last[_\- ]?name|address|street|postcode|zip[_\- ]?code|customer[_\- ]?name|customer[_\- ]?email|user[_\- ]?email|ip[_\- ]?address)(?:$|[_\- .])", re.I)


@dataclass(frozen=True)
class SourceRow:
    row_number: int
    values: dict[str, str]


@dataclass(frozen=True)
class SourceDataset:
    dataset_id: str
    dataset_type: str
    platform: str | None
    file_name: str
    file_hash: str
    exported_at: str | None
    data_classification: str
    source_timezone: str | None
    source_currency: str | None
    row_count: int


@dataclass(frozen=True)
class IngestionIssue:
    rule_id: str
    severity: str
    message: str
    field: str | None = None
    source_row: int | None = None
    affected_capabilities: tuple[str, ...] = ()
    remediation: str = ""


@dataclass(frozen=True)
class SourceReadResult:
    dataset: SourceDataset
    headers: tuple[str, ...]
    rows: tuple[SourceRow, ...]
    issues: tuple[IngestionIssue, ...]


def _dataset_id(dataset_type: str, path: Path, file_hash: str) -> str:
    stable_name = hashlib.sha256(f"{path.name}:{file_hash}".encode("utf-8")).hexdigest()[:16]
    return f"{dataset_type}-{stable_name}"


def _issue(rule_id: str, severity: str, message: str, **kwargs: Any) -> IngestionIssue:
    return IngestionIssue(rule_id=rule_id, severity=severity, message=message, **kwargs)


def read_csv_source(path: Path, *, dataset_type: str, data_classification: str) -> SourceReadResult:
    """Read one explicit UTF-8 CSV while preserving raw cell text and row numbers."""

    issues: list[IngestionIssue] = []
    if path.exists() and path.is_dir():
        raise ValueError(f"CSV input must be a file, not a directory: {path}")
    if path.is_symlink():
        raise ValueError(f"CSV input symlinks are not supported: {path.name}")
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"CSV input does not exist or is not a file: {path}")
    raw_bytes = path.read_bytes()
    if len(raw_bytes) > MAX_FILE_BYTES:
        raise ValueError(f"CSV input exceeds the {MAX_FILE_BYTES} byte limit: {path.name}")
    file_hash = hashlib.sha256(raw_bytes).hexdigest()
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"CSV input must be UTF-8 or UTF-8 with BOM: {path.name}") from exc
    if not text.strip():
        issues.append(_issue("DQ-SCHEMA-001", "blocker", "CSV file is empty.", affected_capabilities=(dataset_type,), remediation="Provide a UTF-8 CSV with a header and data rows."))
        dataset = SourceDataset(_dataset_id(dataset_type, path, file_hash), dataset_type, None, path.name, file_hash, None, data_classification, None, None, 0)
        return SourceReadResult(dataset, (), (), tuple(issues))
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    try:
        headers_row = next(reader)
    except StopIteration:
        headers_row = []
    except csv.Error as exc:
        raise ValueError(f"CSV parsing failed for {path.name}: {exc}") from exc
    if not headers_row:
        issues.append(_issue("DQ-SCHEMA-001", "blocker", "CSV header is missing.", affected_capabilities=(dataset_type,), remediation="Provide a non-empty first row of column names."))
        dataset = SourceDataset(_dataset_id(dataset_type, path, file_hash), dataset_type, None, path.name, file_hash, None, data_classification, None, None, 0)
        return SourceReadResult(dataset, (), (), tuple(issues))
    headers = tuple(headers_row)
    if len(headers) > MAX_COLUMNS:
        raise ValueError(f"CSV input has {len(headers)} columns; the limit is {MAX_COLUMNS}: {path.name}")
    pii_headers = sorted(header for header in headers if _PII_COLUMN_RE.search(header.strip()))
    if pii_headers:
        raise ValueError(f"CSV input contains disallowed PII-like column name(s): {', '.join(pii_headers)}")
    if any(not header.strip() for header in headers):
        issues.append(_issue("DQ-SCHEMA-001", "blocker", "CSV header contains an empty column name.", affected_capabilities=(dataset_type,), remediation="Give every column a unique non-empty name."))
    duplicates = sorted({header for header in headers if headers.count(header) > 1})
    if duplicates:
        issues.append(_issue("DQ-SCHEMA-001", "blocker", f"CSV header contains duplicate column(s): {', '.join(duplicates)}.", affected_capabilities=(dataset_type,), remediation="Rename duplicate columns before import."))
    rows: list[SourceRow] = []
    empty_rows_skipped = 0
    try:
        for values in reader:
            physical_row = reader.line_num
            if not values or all(value == "" for value in values):
                empty_rows_skipped += 1
                continue
            if len(values) > len(headers):
                issues.append(_issue("DQ-SCHEMA-001", "error", "CSV row has more cells than the header.", source_row=physical_row, affected_capabilities=(dataset_type,), remediation="Ensure each row has the same number of cells as the header."))
            if len(rows) >= MAX_ROWS:
                raise ValueError(f"CSV input exceeds the {MAX_ROWS} row limit: {path.name}")
            if len(values) < len(headers):
                values = values + [""] * (len(headers) - len(values))
            row_values = dict(zip(headers, values))
            for column, value in row_values.items():
                if len(value.encode("utf-8")) > MAX_FIELD_BYTES:
                    issues.append(_issue("DQ-TYPE-001", "error", "CSV field exceeds the configured size limit.", field=column, source_row=physical_row, affected_capabilities=(dataset_type,), remediation="Split or shorten the field before import."))
                if value.startswith(("=", "+", "-", "@")) and not (value.startswith("-") and value[1:].replace(".", "", 1).isdigit()):
                    issues.append(_issue("DQ-SAFETY-001", "warning", "Formula-like or executable-looking text is preserved as data.", field=column, source_row=physical_row, affected_capabilities=("report_display",), remediation="Escape the value in any spreadsheet or HTML display."))
            rows.append(SourceRow(physical_row, row_values))
    except csv.Error as exc:
        raise ValueError(f"CSV parsing failed for {path.name}: {exc}") from exc
    if empty_rows_skipped:
        issues.append(_issue("DQ-SCHEMA-001", "info", f"Skipped {empty_rows_skipped} empty CSV row(s); physical row numbers are retained for non-empty rows.", affected_capabilities=(dataset_type,), remediation="No action required unless empty rows indicate an export problem."))
    dataset = SourceDataset(_dataset_id(dataset_type, path, file_hash), dataset_type, None, path.name, file_hash, None, data_classification, None, None, len(rows))
    return SourceReadResult(dataset, headers, tuple(rows), tuple(issues))
