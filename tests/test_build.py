import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import build

ROOT = Path(__file__).resolve().parent.parent
EXE_NAME = "yitwifi.exe" if sys.platform == "win32" else "yitwifi"


def _fake_build(args, command):
    """模拟 PyInstaller 产出单目录可执行文件。"""
    dist = Path(command[command.index("--distpath") + 1])
    inner = dist / args.name
    inner.mkdir(parents=True, exist_ok=True)
    (inner / EXE_NAME).write_bytes(b"fake-exe")
    (inner / "base_library.zip").write_bytes(b"lib")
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
    def test_build_creates_executable_directory_and_archive(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "dist"
            with mock.patch.object(build.shutil, "which", return_value="pyinstaller"), mock.patch.object(
                build.subprocess,
                "run",
                side_effect=lambda command, **kwargs: _fake_build(
                    build.parse_args(
                        ["--target", "both", "--output", str(output), "--no-log-file"]
                    ),
                    command,
                ),
            ), mock.patch.object(build, "clean_outputs"):
                code = build.main(
                    ["--target", "both", "--output", str(output), "--no-log-file"]
                )
            self.assertEqual(code, 0)
            dist_dir = output / "yitwifi"
            self.assertTrue((dist_dir / EXE_NAME).is_file())
            self.assertTrue((dist_dir / "base_library.zip").is_file())
            self.assertTrue((dist_dir / "README.md").is_file())
            self.assertTrue((dist_dir / ".env.example").is_file())
            self.assertTrue((dist_dir / "INSTALL.txt").is_file())
            archives = list(output.glob("yitwifi-*.zip")) + list(
                output.glob("yitwifi-*.tar.gz")
            )
            self.assertEqual(len(archives), 1)
            if sys.platform != "win32":
                self.assertTrue((dist_dir / EXE_NAME).stat().st_mode & 0o111)

    def test_env_credentials_never_enter_distribution(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "dist"
            with mock.patch.object(build.shutil, "which", return_value="pyinstaller"), mock.patch.object(
                build.subprocess,
                "run",
                side_effect=lambda command, **kwargs: _fake_build(
                    build.parse_args(["--output", str(output), "--no-log-file"]),
                    command,
                ),
            ), mock.patch.object(build, "clean_outputs"):
                code = build.main(["--output", str(output), "--no-log-file"])
            self.assertEqual(code, 0)
            self.assertFalse((output / "yitwifi" / ".env").exists())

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
