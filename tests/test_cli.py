import unittest
from unittest import mock

from yit import cli


class MainAlreadyOnlineTest(unittest.TestCase):
    """已登录时运行单次模式不应再次发起认证。"""

    def _run_main(self, online):
        with mock.patch.object(cli, "prompt_credentials", return_value=("u", "p")), \
             mock.patch.object(cli, "setup_logging"), \
             mock.patch.object(cli.console, "setup"), \
             mock.patch.object(cli.banner, "print_banner"), \
             mock.patch.object(cli, "check_internet", return_value=online) as probe, \
             mock.patch.object(cli, "login", return_value=(True, "")) as do_login:
            with mock.patch("sys.argv", ["main.py"]):
                code = cli.main()
        return code, probe, do_login

    def test_online_skips_login(self):
        code, probe, do_login = self._run_main(online=True)
        self.assertEqual(code, 0)
        probe.assert_called_once()
        do_login.assert_not_called()

    def test_offline_still_logs_in(self):
        code, probe, do_login = self._run_main(online=False)
        self.assertEqual(code, 0)
        probe.assert_called_once()
        do_login.assert_called_once_with("u", "p")


if __name__ == "__main__":
    unittest.main()
