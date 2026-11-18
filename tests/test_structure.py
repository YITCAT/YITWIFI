import subprocess
import sys
import unittest
from pathlib import Path

import yit
from yit.cli import build_parser


ROOT = Path(__file__).resolve().parent.parent


class StructureTest(unittest.TestCase):
    def test_cli_flags_preserved(self):
        args = build_parser().parse_args(
            ["-u", "user", "-p", "pass", "-d", "-i", "45", "--debug"]
        )
        self.assertEqual(
            (args.username, args.password, args.daemon, args.interval, args.debug),
            ("user", "pass", True, 45, True),
        )

    def test_public_api_preserved(self):
        for name in (
            "login",
            "daemon_loop",
            "load_credentials",
            "get_gateway",
            "get_local_ip",
            "check_connectivity",
        ):
            with self.subTest(name=name):
                self.assertTrue(hasattr(yit, name))

    def test_entrypoint_help(self):
        result = subprocess.run(
            [sys.executable, "main.py", "--help"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0)
        for flag in ("--username", "--password", "--daemon", "--interval", "--debug"):
            self.assertIn(flag, result.stdout)

    def test_build_dry_run(self):
        result = subprocess.run(
            [sys.executable, "build.py", "--dry-run", "--no-log-file"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("[dry-run]", result.stdout)
        self.assertIn("zipapp", result.stdout)

    def test_pyinstaller_dry_run_shows_command(self):
        result = subprocess.run(
            [
                sys.executable,
                "build.py",
                "--dry-run",
                "--mode",
                "pyinstaller",
                "--no-log-file",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--onedir", result.stdout)
        self.assertIn("yit.banner", result.stdout)


if __name__ == "__main__":
    unittest.main()
