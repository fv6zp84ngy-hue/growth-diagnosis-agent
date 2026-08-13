"""Build the nine schema edge-case inputs used by Stage 1 acceptance tests."""

from __future__ import annotations

import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parent / "schema"
CASES = {
    "SCHEMA-01": ("missing_spend", "date,impressions,link_clicks\n2026-07-01,100,5\n"),
    "SCHEMA-02": ("leading_zero_id", "date,campaign_id,spend\n2026-07-01,00123,10.00\n"),
    "SCHEMA-03": ("formatted_currency", "date,spend\n2026-07-01,$1,234.00\n"),
    "SCHEMA-04": ("duplicate_columns", "date,spend,spend\n2026-07-01,10,10\n"),
    "SCHEMA-05": ("unknown_platform_column", "date,spend,platform_magic_score\n2026-07-01,10,99\n"),
    "SCHEMA-06": ("duplicate_same_values", "date,campaign_id,spend\n2026-07-01,cmp-1,10\n2026-07-01,cmp-1,10\n"),
    "SCHEMA-07": ("duplicate_conflicting_values", "date,campaign_id,spend\n2026-07-01,cmp-1,10\n2026-07-01,cmp-1,11\n"),
    "SCHEMA-08": ("mixed_grain", "date,grain,campaign_id,ad_id,spend\n2026-07-01,campaign,cmp-1,,100\n2026-07-01,ad,cmp-1,ad-1,60\n"),
    "SCHEMA-09": ("formula_html_script_text", "date,campaign_id,spend,notes\n2026-07-01,cmp-1,=1+1,<script>alert('@')</script>\n"),
}


def main() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    for case_id, (slug, csv_text) in CASES.items():
        path = ROOT / case_id
        if path.exists():
            shutil.rmtree(path)
        path.mkdir(parents=True)
        (path / "input.csv").write_text(csv_text, encoding="utf-8")
        (path / "CASE.md").write_text("\n".join([f"# {case_id}: {slug}", "", "data_classification: simulated", "expected_boundary: fixture is an input edge case, not a normalization result.", "expected_action: preserve evidence and expose a typed quality issue; never silently coerce.", ""]), encoding="utf-8")
    print(f"generated {len(CASES)} schema fixtures under {ROOT}")


if __name__ == "__main__":
    main()
