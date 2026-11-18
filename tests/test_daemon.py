import logging
import unittest
from unittest import mock

from yit import daemon


class StopLoop(Exception):
    pass


class DaemonTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(daemon.banner, "print_banner")
        patcher.start()
        self.addCleanup(patcher.stop)
        print_patcher = mock.patch.object(daemon, "print")
        print_patcher.start()
        self.addCleanup(print_patcher.stop)
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)

    def run_once(self, internet, gateway, login_result=(True, ""), ticks=1, interval=30):
        calls = {"login": 0, "sleep": []}

        def nap(seconds):
            calls["sleep"].append(seconds)
            if len(calls["sleep"]) >= ticks:
                raise StopLoop

        def do_login(user, password):
            calls["login"] += 1
            return login_result

        try:
            daemon.daemon_loop(
                "user",
                "pass",
                interval,
                internet_probe=lambda gw: internet,
                gateway_probe=lambda gw: gateway,
                login_fn=do_login,
                sleep=nap,
            )
        except StopLoop:
            pass
        return calls

    def test_online_does_not_login(self):
        calls = self.run_once(internet=True, gateway=True)
        self.assertEqual(calls["login"], 0)

    def test_gateway_down_does_not_login(self):
        calls = self.run_once(internet=False, gateway=False)
        self.assertEqual(calls["login"], 0)

    def test_unauthenticated_triggers_login(self):
        calls = self.run_once(internet=False, gateway=True)
        self.assertEqual(calls["login"], 1)

    def test_failed_login_retries_next_tick(self):
        calls = self.run_once(
            internet=False, gateway=True, login_result=(False, "wrong password"), ticks=2
        )
        self.assertEqual(calls["login"], 2)

    def test_successful_login_stops_retrying(self):
        sequence = iter([False, True, True])

        def nap(seconds):
            if len(nap.seen) >= 3:
                raise StopLoop
            nap.seen.append(seconds)

        nap.seen = []
        internet = lambda gw: next(sequence)
        logins = []

        def do_login(user, password):
            logins.append(1)
            return True, ""

        try:
            daemon.daemon_loop(
                "user",
                "pass",
                30,
                internet_probe=internet,
                gateway_probe=lambda gw: True,
                login_fn=do_login,
                sleep=nap,
            )
        except StopLoop:
            pass
        self.assertEqual(len(logins), 1)

    def test_interval_is_clamped(self):
        calls = self.run_once(internet=True, gateway=True, interval=0)
        self.assertEqual(calls["sleep"], [1])

    def test_probe_exception_does_not_kill_loop(self):
        calls = {"login": 0, "sleep": 0}

        def broken_probe(gw):
            raise RuntimeError("probe failed")

        def nap(seconds):
            calls["sleep"] += 1
            if calls["sleep"] >= 2:
                raise StopLoop

        try:
            daemon.daemon_loop(
                "user",
                "pass",
                30,
                internet_probe=broken_probe,
                gateway_probe=lambda gw: True,
                login_fn=lambda u, p: (True, ""),
                sleep=nap,
            )
        except StopLoop:
            pass
        self.assertEqual(calls["sleep"], 2)
        self.assertEqual(calls["login"], 0)


if __name__ == "__main__":
    unittest.main()
