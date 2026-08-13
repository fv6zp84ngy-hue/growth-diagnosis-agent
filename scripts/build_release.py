#!/usr/bin/env python3
"""Build the local v0.2.0 release artifact set without network access."""

from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.2.0"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build Growth Diagnosis release artifacts locally.")
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    args = parser.parse_args(argv)
    output = args.out.resolve()
    output.mkdir(parents=True, exist_ok=True)
    stale_names = {
        f"growth-diagnosis-{VERSION}.tar.gz",
        "growth-diagnosis.skill",
        "growth-diagnosis.skill.sha256",
        "RELEASE_NOTES.md",
        "COMPATIBILITY.md",
        "SHA256SUMS",
    }
    for stale in output.iterdir():
        if stale.name in stale_names or stale.suffix == ".whl":
            if stale.is_file():
                stale.unlink()
            else:
                raise RuntimeError(f"release output path is not a file: {stale}")
        else:
            raise RuntimeError(f"release output contains unexpected file: {stale}")
    subprocess.run([sys.executable, "-m", "pip", "wheel", "--no-deps", "--no-build-isolation", "--wheel-dir", str(output), str(ROOT)], check=True, cwd=ROOT)
    skill_archive = output / "growth-diagnosis.skill"
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_skill_package.py"), "--out", str(skill_archive)], check=True, cwd=ROOT)
    source_archive = output / f"growth-diagnosis-{VERSION}.tar.gz"
    if subprocess.run(["git", "rev-parse", "--verify", "HEAD"], cwd=ROOT, capture_output=True).returncode == 0:
        subprocess.run(["git", "archive", "--format=tar.gz", f"--output={source_archive}", f"--prefix=growth-diagnosis-{VERSION}/", "HEAD"], check=True, cwd=ROOT)
    else:
        staged = subprocess.check_output(["git", "diff", "--cached", "--name-only", "-z"], cwd=ROOT).split(b"\0")
        with tarfile.open(source_archive, "w:gz") as archive:
            for raw_name in staged:
                if not raw_name:
                    continue
                path = ROOT / raw_name.decode("utf-8")
                if path.is_file():
                    archive.add(path, arcname=f"growth-diagnosis-{VERSION}/{raw_name.decode('utf-8')}", recursive=False)
    for source, target in ((ROOT / "docs" / f"release-notes-v{VERSION}.md", output / "RELEASE_NOTES.md"), (ROOT / "docs" / "compatibility-matrix.md", output / "COMPATIBILITY.md")):
        shutil.copy2(source, target)
    # Hash only the release allowlist. Existing logs or stale files in --out
    # must never silently become public release assets.
    skill_sidecar = skill_archive.with_suffix(skill_archive.suffix + ".sha256")
    wheel_artifacts = sorted(output.glob("*.whl"))
    artifacts = [
        *wheel_artifacts,
        source_archive,
        skill_archive,
        skill_sidecar,
        output / "RELEASE_NOTES.md",
        output / "COMPATIBILITY.md",
    ]
    artifacts = sorted({path for path in artifacts if path.is_file()}, key=lambda path: path.name)
    expected_names = {
        source_archive.name,
        skill_archive.name,
        skill_sidecar.name,
        "RELEASE_NOTES.md",
        "COMPATIBILITY.md",
        *[path.name for path in wheel_artifacts],
    }
    missing = sorted(expected_names - {path.name for path in artifacts})
    if missing:
        raise RuntimeError(f"release artifact missing: {missing}")
    sums = "".join(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n" for path in artifacts)
    (output / "SHA256SUMS").write_text(sums, encoding="utf-8")
    print(f"built {len(artifacts)} release artifacts in {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
