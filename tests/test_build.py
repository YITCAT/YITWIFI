import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import build

ROOT = Path(__file__).resolve().parent.parent


class BuildValidationTest(unittest.TestCase):
    def test_rejects_bad_name(self):
        self.assertEqual(build.main(["--name", "../evil", "--no-log-file"]), build.EXIT_USAGE)

    def test_rejects_project_root_as_output(self):
        self.assertEqual(
            build.main(["--output", str(ROOT), "--no-log-file"]), build.EXIT_USAGE
        )

    def test_dry_run_has_no_side_effects(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "dist"
            code = build.main(
                ["--dry-run", "--output", str(output), "--no-log-file"]
            )
            self.assertEqual(code, 0)
            self.assertFalse(output.exists())

    def test_pyinstaller_mode_reports_missing_dependency(self):
        with mock.patch.object(build.shutil, "which", return_value=None), mock.patch.object(
            build.importlib.util, "find_spec", return_value=None
        ):
            code = build.main(
                ["--mode", "pyinstaller", "--output", str(ROOT / "dist"), "--no-log-file"]
            )
        self.assertEqual(code, build.EXIT_DEPENDENCY)


class BuildOutputTest(unittest.TestCase):
    def test_zipapp_creates_distributable_directory_and_archive(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "dist"
            code = build.main(
                [
                    "--mode",
                    "zipapp",
                    "--target",
                    "both",
                    "--output",
                    str(output),
                    "--no-log-file",
                ]
            )
            self.assertEqual(code, 0)
            dist_dir = output / "yitwifi"
            self.assertTrue((dist_dir / "yitwifi.pyz").is_file())
            self.assertTrue((dist_dir / "README.md").is_file())
            self.assertTrue((dist_dir / ".env.example").is_file())
            self.assertTrue((dist_dir / "INSTALL.txt").is_file())
            launchers = list(dist_dir.glob("run.*"))
            self.assertEqual(len(launchers), 1)
            archives = list(output.glob("yitwifi-*.zip")) + list(
                output.glob("yitwifi-*.tar.gz")
            )
            self.assertEqual(len(archives), 1)

    def test_log_contains_timestamp_and_level(self):
        with tempfile.TemporaryDirectory() as directory:
            log_file = Path(directory) / "build.log"
            code = build.main(
                [
                    "--dry-run",
                    "--output",
                    str(Path(directory) / "dist"),
                    "--log-file",
                    str(log_file),
                ]
            )
            self.assertEqual(code, 0)
            text = log_file.read_text(encoding="utf-8")
            self.assertRegex(text, r"\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\] \[INFO")
            self.assertIn("开始构建", text) if "开始构建" in text else self.assertIn("[dry-run]", text)


class DependencyFreeTest(unittest.TestCase):
    def test_project_has_no_third_party_runtime_dependency(self):
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn("dependencies = []", text)
        for source in (ROOT / "yit").glob("*.py"):
            self.assertNotIn("import requests", source.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
