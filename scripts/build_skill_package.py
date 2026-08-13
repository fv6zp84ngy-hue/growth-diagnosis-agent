#!/usr/bin/env python3
"""Build the self-contained Growth Diagnosis Skill archive."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL_SOURCE = ROOT / "skill" / "growth-diagnosis"
OUTPUT_DEFAULT = ROOT / "outputs" / "portfolio-demo" / "growth-diagnosis.skill"
FIXTURE = ROOT / "fixtures" / "golden" / "G01_post_click_collapse"


def copy_tree(source: Path, destination: Path) -> None:
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"))


def validate_staging(staging: Path) -> None:
    required = [
        "SKILL.md", "agents/openai.yaml", "scripts/diagnose.py",
        "runtime/growth_diagnosis/__init__.py", "resources/mappings/meta-v1.json",
        "resources/schemas/growth-diagnosis-report.schema.json",
        "references/data-contract.md", "references/diagnosis-rules.md",
        "references/report-contract.md", "templates/report-skeleton.html",
    ]
    missing = [item for item in required if not (staging / item).is_file()]
    if missing:
        raise RuntimeError(f"staging missing required files: {missing}")
    frontmatter = (staging / "SKILL.md").read_text(encoding="utf-8")
    if not frontmatter.startswith("---\n") or "name: growth-diagnosis" not in frontmatter or "description:" not in frontmatter:
        raise RuntimeError("SKILL.md frontmatter is invalid")
    forbidden = {".DS_Store", "__pycache__", ".pyc", ".venv"}
    for path in staging.rglob("*"):
        if any(token in path.name for token in forbidden):
            raise RuntimeError(f"forbidden package artifact: {path}")


def quick_validate(staging: Path) -> None:
    """Validate frontmatter with PyYAML when the optional dev dependency exists."""
    try:
        import yaml
    except ImportError:
        return
    text = (staging / "SKILL.md").read_text(encoding="utf-8")
    _, frontmatter, _ = text.split("---", 2)
    metadata = yaml.safe_load(frontmatter)
    if not isinstance(metadata, dict) or metadata.get("name") != "growth-diagnosis" or not metadata.get("description"):
        raise RuntimeError("SKILL.md frontmatter is invalid")


def make_zip(staging: Path, archive: Path) -> None:
    archive.parent.mkdir(parents=True, exist_ok=True)
    entries = sorted(path for path in staging.rglob("*") if path.is_file())
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as handle:
        for path in entries:
            relative = Path("growth-diagnosis") / path.relative_to(staging)
            info = zipfile.ZipInfo(str(relative).replace("\\", "/"), date_time=(2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            handle.writestr(info, path.read_bytes())


def smoke_test(archive: Path, workspace: Path) -> None:
    extracted = workspace / "extracted"
    with zipfile.ZipFile(archive) as handle:
        handle.extractall(extracted)
    launcher = extracted / "growth-diagnosis" / "scripts" / "diagnose.py"
    version = subprocess.run([sys.executable, str(launcher), "versions"], cwd=workspace, capture_output=True, text=True, check=False)
    if version.returncode != 0:
        raise RuntimeError(f"unpacked versions smoke test failed: {version.stderr}")
    output = workspace / "smoke-output"
    command = [sys.executable, str(launcher), "--ads", str(FIXTURE / "ads.csv"), "--web", str(FIXTURE / "web_funnel.csv"), "--orders", str(FIXTURE / "orders.csv"), "--config", str(FIXTURE / "diagnosis_config.json"), "--out", str(output)]
    run = subprocess.run(command, cwd=workspace, capture_output=True, text=True, check=False)
    if run.returncode != 0 or not (output / "growth-diagnosis-report.json").is_file():
        raise RuntimeError(f"unpacked G01 smoke test failed: {run.stderr}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build a portable growth-diagnosis Skill package.")
    parser.add_argument("--out", type=Path, default=OUTPUT_DEFAULT)
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix="growth-diagnosis-package-") as temporary:
        staging = Path(temporary) / "growth-diagnosis"
        staging.mkdir(parents=True)
        shutil.copy2(SKILL_SOURCE / "SKILL.md", staging / "SKILL.md")
        for directory in ("agents", "references", "templates"):
            copy_tree(SKILL_SOURCE / directory, staging / directory)
        copy_tree(SKILL_SOURCE / "scripts", staging / "scripts")
        copy_tree(ROOT / "src" / "growth_diagnosis", staging / "runtime" / "growth_diagnosis")
        shutil.rmtree(staging / "runtime" / "growth_diagnosis" / "resources")
        copy_tree(ROOT / "src" / "growth_diagnosis" / "resources" / "mappings", staging / "resources" / "mappings")
        copy_tree(ROOT / "src" / "growth_diagnosis" / "resources" / "schemas", staging / "resources" / "schemas")
        validate_staging(staging)
        quick_validate(staging)
        archive = args.out
        make_zip(staging, archive)
        smoke_test(archive, Path(temporary))
    digest = hashlib.sha256(args.out.read_bytes()).hexdigest()
    args.out.with_suffix(args.out.suffix + ".sha256").write_text(digest + "  " + args.out.name + "\n", encoding="utf-8")
    print(json.dumps({"archive": str(args.out), "sha256": digest, "smoke_test": "passed"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
