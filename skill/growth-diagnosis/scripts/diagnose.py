#!/usr/bin/env python3
"""Thin launcher for the repository's deterministic diagnose CLI."""

from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
RUNTIME = SKILL_ROOT / "runtime"
sys.path.insert(0, str(RUNTIME))


def main() -> int:
    # Execute the installed module in-process. This launcher never shells out,
    # selects an alternate interpreter, requests credentials, or invokes an external service.
    if not sys.executable:
        raise RuntimeError("A Python interpreter is required for the portable launcher.")
    from growth_diagnosis.cli import main as cli_main
    return cli_main(sys.argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())
