import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import build

ROOT = Path(__file__).resolve().parent.parent
EXE_NAME = "yitwifi.exe" if sys.platform == "win32" else "yitwifi"


def _fake_build(args, command):
    """模拟 PyInstaller --onefile：单文件 exe 直接落在 --distpath 根目录。"""
    dist = Path(command[command.index("--distpath") + 1])
    dist.mkdir(parents=True, exist_ok=True)
    (dist / build.executable_name(args.name)).write_bytes(b"fake-exe")
    return mock.Mock(returncode=0)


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
            with mock.patch.object(build.shutil, "which", return_value="pyinstaller"):
                code = build.main(
                    ["--dry-run", "--output", str(output), "--no-log-file"]
                )
            self.assertEqual(code, 0)
            self.assertFalse(output.exists())

    def test_missing_pyinstaller_returns_dependency_code(self):
        with mock.patch.object(build.shutil, "which", return_value=None), mock.patch.object(
            build.importlib.util, "find_spec", return_value=None
        ):
            code = build.main(["--output", str(ROOT / "dist"), "--no-log-file"])
        self.assertEqual(code, build.EXIT_DEPENDENCY)

    def test_pyinstaller_failure_returns_build_code(self):
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.object(build.shutil, "which", return_value="pyinstaller"), mock.patch.object(
                build.subprocess, "run", return_value=mock.Mock(returncode=7)
            ), mock.patch.object(build, "clean_outputs"):
                code = build.main(
                    ["--output", str(Path(directory) / "dist"), "--no-log-file"]
                )
        self.assertEqual(code, build.EXIT_BUILD)


class BuildOutputTest(unittest.TestCase):
    def test_build_creates_single_executable_and_archive(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "dist"
            argv = ["--target", "archive", "--output", str(output), "--no-log-file"]
            with mock.patch.object(build.shutil, "which", return_value="pyinstaller"), mock.patch.object(
                build.subprocess,
                "run",
                side_effect=lambda command, **kwargs: _fake_build(
                    build.parse_args(argv), command
                ),
            ), mock.patch.object(build, "clean_outputs"):
                code = build.main(argv)
            self.assertEqual(code, 0)
            self.assertTrue((output / EXE_NAME).is_file())
            self.assertTrue((output / "README.md").is_file())
            self.assertTrue((output / ".env.example").is_file())
            self.assertTrue((output / "INSTALL.txt").is_file())
            archives = list(output.glob("yitwifi-*.zip")) + list(
                output.glob("yitwifi-*.tar.gz")
            )
            self.assertEqual(len(archives), 1)
            if sys.platform != "win32":
                self.assertTrue((output / EXE_NAME).stat().st_mode & 0o111)

    def test_env_credentials_never_enter_distribution(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "dist"
            argv = ["--output", str(output), "--no-log-file"]
            with mock.patch.object(build.shutil, "which", return_value="pyinstaller"), mock.patch.object(
                build.subprocess,
                "run",
                side_effect=lambda command, **kwargs: _fake_build(
                    build.parse_args(argv), command
                ),
            ), mock.patch.object(build, "clean_outputs"):
                code = build.main(argv)
            self.assertEqual(code, 0)
            self.assertFalse((output / ".env").exists())

    def test_clean_removes_old_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "dist"
            output.mkdir(parents=True)
            stale = output / "yitwifi.exe"
            stale.write_bytes(b"old")
            with mock.patch.object(build, "ROOT", Path(directory)):
                build.clean_outputs(build.Logger(level="INFO"), output)
            self.assertFalse(output.exists())
            self.assertFalse(stale.exists())

    def test_log_contains_timestamp_and_level(self):
        with tempfile.TemporaryDirectory() as directory:
            log_file = Path(directory) / "build.log"
            with mock.patch.object(build.shutil, "which", return_value="pyinstaller"):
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
            self.assertIn("[dry-run]", text)

    def test_hidden_imports_include_http_module(self):
        self.assertIn("yit.http", build.HIDDEN_IMPORTS)


class DependencyFreeTest(unittest.TestCase):
    def test_project_has_no_third_party_runtime_dependency(self):
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn("dependencies = []", text)
        for source in (ROOT / "yit").glob("*.py"):
            self.assertNotIn("import requests", source.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
