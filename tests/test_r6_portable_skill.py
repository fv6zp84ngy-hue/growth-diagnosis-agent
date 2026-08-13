import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class PortableSkillTests(unittest.TestCase):
    def test_build_package_has_self_contained_layout_and_smoke_test(self):
        with tempfile.TemporaryDirectory(prefix="中文 portable ") as directory:
            archive = Path(directory) / "增长 诊断.skill"
            result = subprocess.run([sys.executable, str(ROOT / "scripts/build_skill_package.py"), "--out", str(archive)], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["smoke_test"], "passed")
            self.assertTrue((archive.with_suffix(archive.suffix + ".sha256")).is_file())
            with zipfile.ZipFile(archive) as handle:
                names = set(handle.namelist())
            self.assertIn("growth-diagnosis/runtime/growth_diagnosis/cli.py", names)
            self.assertIn("growth-diagnosis/resources/mappings/meta-v1.json", names)
            self.assertIn("growth-diagnosis/resources/schemas/growth-diagnosis-report.schema.json", names)
            self.assertNotIn("growth-diagnosis/templates/report.schema.json", names)
            self.assertEqual(sum(name.endswith("growth-diagnosis-report.schema.json") for name in names), 1)
            self.assertFalse(any(".venv" in name or "__pycache__" in name or name.endswith(".pyc") for name in names))

    def test_unpacked_launcher_runs_from_unicode_space_path_for_boundary_cases(self):
        with tempfile.TemporaryDirectory(prefix="中文 Skill 工作目录 ") as directory:
            archive = Path(directory) / "portable.skill"
            result = subprocess.run([sys.executable, str(ROOT / "scripts/build_skill_package.py"), "--out", str(archive)], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            extracted = Path(directory) / "中文 解压目录"
            with zipfile.ZipFile(archive) as handle:
                handle.extractall(extracted)
            launcher = extracted / "growth-diagnosis" / "scripts" / "diagnose.py"
            for case_name in ("G01_post_click_collapse", "G05_attribution_conflict", "G06_small_sample", "G07_missing_cogs"):
                case = ROOT / "fixtures" / "golden" / case_name
                output = Path(directory) / f"结果 {case_name}"
                run = subprocess.run([sys.executable, str(launcher), "--ads", str(case / "ads.csv"), "--web", str(case / "web_funnel.csv"), "--orders", str(case / "orders.csv"), "--config", str(case / "diagnosis_config.json"), "--out", str(output)], cwd=Path(directory), capture_output=True, text=True)
                self.assertIn(run.returncode, (0, 3), run.stderr)
                self.assertTrue((output / "growth-diagnosis-report.json").is_file(), run.stderr)


if __name__ == "__main__":
    unittest.main()
