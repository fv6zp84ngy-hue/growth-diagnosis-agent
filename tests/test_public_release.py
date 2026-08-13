from __future__ import annotations

import re
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ALLOWED_ROOT_FILES = {
    ".gitattributes",
    ".gitignore",
    "CONTRIBUTING.md",
    "LICENSE",
    "README.md",
    "SECURITY.md",
    "pyproject.toml",
}
ALLOWED_PREFIXES = (".github/", "docs/", "examples/", "fixtures/", "scripts/", "skill/", "src/", "tests/")


def tracked_files() -> list[Path]:
    output = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
    return [ROOT / raw.decode("utf-8") for raw in output.split(b"\0") if raw]


class PublicReleaseTests(unittest.TestCase):
    def test_tracked_paths_match_public_whitelist(self) -> None:
        invalid = []
        for path in tracked_files():
            relative = path.relative_to(ROOT).as_posix()
            if relative not in ALLOWED_ROOT_FILES and not relative.startswith(ALLOWED_PREFIXES):
                invalid.append(relative)
        self.assertEqual(invalid, [])

    def test_tracked_text_has_no_private_paths_or_secret_assignments(self) -> None:
        patterns = [
            re.compile("/" + "Users/", re.IGNORECASE),
            re.compile("/" + "home/", re.IGNORECASE),
            re.compile(r"[A-Za-z]:\\Users\\", re.IGNORECASE),
            re.compile("BEGIN (RSA |OPENSSH |EC |PGP )?" + "PRIVATE KEY", re.IGNORECASE),
            re.compile("AK" + "IA[0-9A-Z]{16}"),
            re.compile("gh" + r"[pousr]_[A-Za-z0-9_]{20,}"),
            re.compile("sk" + r"-[A-Za-z0-9_-]{20,}"),
            re.compile("api" + r"[_-]?key\s*[:=]\s*[A-Za-z0-9]", re.IGNORECASE),
            re.compile("access" + r"[_-]?token\s*[:=]\s*[A-Za-z0-9]", re.IGNORECASE),
            re.compile("password" + r"\s*[:=]\s*[^<\s]", re.IGNORECASE),
            re.compile(r"[A-Za-z0-9._%+-]+" + "@" + r"[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
        ]
        findings = []
        for path in tracked_files():
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            relative = path.relative_to(ROOT).as_posix()
            for line_number, line in enumerate(text.splitlines(), 1):
                if any(pattern.search(line) for pattern in patterns):
                    findings.append(f"{relative}:{line_number}")
        self.assertEqual(findings, [])


if __name__ == "__main__":
    unittest.main()
