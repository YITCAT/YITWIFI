import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from yit import config


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env_path = Path(self.tmp.name) / ".env"
        patcher = mock.patch.object(config, "_find_env_file", return_value=self.env_path)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)

    def write_env(self, text, encoding="utf-8"):
        self.env_path.write_bytes(text.encode(encoding))

    def test_parse_comments_quotes_and_invalid_lines(self):
        self.write_env(
            "# comment\n\nYIT_USERNAME=' alice '\nYIT_PASSWORD=\"secret\"\nBROKEN\n"
        )
        data = config._parse_dotenv(self.env_path)
        self.assertEqual(data["YIT_USERNAME"], "alice")
        self.assertEqual(data["YIT_PASSWORD"], "secret")
        self.assertNotIn("BROKEN", data)

    def test_gbk_and_utf16_env_files(self):
        self.write_env("YIT_USERNAME=小明\n", "gbk")
        self.assertEqual(config._parse_dotenv(self.env_path)["YIT_USERNAME"], "小明")
        self.write_env("YIT_USERNAME=小明\n", "utf-16")
        self.assertEqual(config._parse_dotenv(self.env_path)["YIT_USERNAME"], "小明")

    def test_gateway_normalization(self):
        cases = {
            "10.10.10.5": "10.10.10.5",
            "10.10.10.5:8080": "10.10.10.5:8080",
            "http://10.10.10.5": "10.10.10.5",
            "https://gw.example.com:9090/": "gw.example.com:9090",
            "  ": config.DEFAULT_GATEWAY,
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(config.normalize_gateway(raw), expected)

    def test_environment_overrides_dotenv(self):
        self.write_env("YIT_USERNAME=file_user\nYIT_PASSWORD=file_pass\n")
        with mock.patch.dict(
            os.environ,
            {"YIT_USERNAME": "env_user", "YIT_PASSWORD": "env_pass"},
            clear=True,
        ):
            self.assertEqual(config.load_credentials(), ("env_user", "env_pass"))

    def test_partial_environment_override(self):
        self.write_env("YIT_USERNAME=file_user\nYIT_PASSWORD=file_pass\n")
        with mock.patch.dict(os.environ, {"YIT_PASSWORD": "env_pass"}, clear=True):
            self.assertEqual(config.load_credentials(), ("file_user", "env_pass"))

    def test_legacy_keys_supported_from_dotenv(self):
        self.write_env("USERNAME=legacy\nPASSWORD=legacy_pass\n")
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(config.load_credentials(), ("legacy", "legacy_pass"))

    def test_urls_and_headers(self):
        with mock.patch.dict(os.environ, {"YIT_GATEWAY": "http://gw.test:81/"}, clear=True):
            self.assertEqual(config.get_base_url(), "http://gw.test:81")
            self.assertEqual(config.get_login_page_url(), "http://gw.test:81/a79.htm")
            self.assertEqual(config.get_login_api_url(), "http://gw.test:81/drcom/login")
            self.assertEqual(config.get_logout_url(), "http://gw.test:81/drcom/logout")
            self.assertEqual(config.get_headers()["Referer"], "http://gw.test:81/a79.htm")


if __name__ == "__main__":
    unittest.main()
