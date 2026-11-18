import unittest
from unittest import mock

from yit import network


class FakeIpTest(unittest.TestCase):
    def test_tun_fake_ips_are_detected(self):
        for value in ("198.18.0.1", "198.19.200.5", "127.0.0.1", "169.254.1.1", "not-an-ip"):
            with self.subTest(value=value):
                self.assertTrue(network._looks_like_fake_ip(value))

    def test_real_lan_ips_are_accepted(self):
        for value in ("172.29.33.120", "10.50.182.83", "192.168.1.10"):
            with self.subTest(value=value):
                self.assertFalse(network._looks_like_fake_ip(value))

    def test_get_local_ip_falls_back_when_udp_returns_fake_ip(self):
        class FakeSocket:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def connect(self, address):
                return None

            def getsockname(self):
                return ("198.18.0.1", 12345)

        with mock.patch.object(network.socket, "socket", return_value=FakeSocket()), \
             mock.patch.object(network, "_real_local_ip", return_value="172.29.33.120"):
            self.assertEqual(network.get_local_ip("10.10.10.5"), "172.29.33.120")

    def test_get_local_ip_keeps_real_udp_result(self):
        class FakeSocket:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def connect(self, address):
                return None

            def getsockname(self):
                return ("172.26.7.161", 12345)

        with mock.patch.object(network.socket, "socket", return_value=FakeSocket()):
            self.assertEqual(network.get_local_ip("10.10.10.5"), "172.26.7.161")


if __name__ == "__main__":
    unittest.main()
