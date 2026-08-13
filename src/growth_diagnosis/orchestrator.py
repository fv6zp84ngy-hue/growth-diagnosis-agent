"""End-to-end local CSV orchestration for the phase-6 CLI."""

from __future__ import annotations

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory, mkstemp
from typing import Any

from .pipeline import run_analyze, run_calculate, run_normalize, write_ndjson


def run_full(*, ads: list[Path], web: Path | None, orders: Path | None, config: Any, mapping_dir: Path, explicit_mapping: Path | None = None, platform: str | None = None) -> dict[str, Any]:
    normalized = run_normalize(ads=ads, web=web, orders=orders, config=config, mapping_dir=mapping_dir, explicit_mapping=explicit_mapping, platform=platform)
    with TemporaryDirectory(prefix="growth-diagnosis-") as temp:
        root = Path(temp)
        canonical = root / "canonical-facts.ndjson"
        quality = root / "data-quality-report.json"
        write_ndjson(canonical, normalized["canonical_facts"])
        fd, temporary = mkstemp(prefix=".data-quality-report.", dir=root)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(normalized["data_quality"], handle, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            Path(temporary).replace(quality)
        finally:
            if Path(temporary).exists():
                Path(temporary).unlink()
        calculated = run_calculate(canonical_path=canonical, quality_path=quality, config=config)
        analyzed = run_analyze(canonical_path=canonical, quality_path=quality, config=config)
    analyzed["normalized"] = normalized
    analyzed["calculated"] = calculated
    return analyzed
