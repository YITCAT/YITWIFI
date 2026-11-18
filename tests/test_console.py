import io
import unittest
from unittest import mock

from yit import console


class ConsoleTest(unittest.TestCase):
    def test_mark_uses_unicode_when_supported(self):
        with mock.patch.object(console, "_encodable", return_value=True):
            self.assertEqual(console.mark(True), "✓")
            self.assertEqual(console.mark(False), "✗")

    def test_mark_falls_back_to_ascii(self):
        with mock.patch.object(console, "_encodable", return_value=False):
            self.assertEqual(console.mark(True), "OK")
            self.assertEqual(console.mark(False), "X")

    def test_spinner_is_silent_when_not_a_tty(self):
        stream = io.StringIO()
        with console.spinner("wait", stream=stream):
            pass
        self.assertEqual(stream.getvalue(), "")

    def test_spinner_clears_line_on_exit(self):
        stream = io.StringIO()
        stream.isatty = lambda: True
        with console.spinner("wait", stream=stream, delay=60):
            pass
        self.assertIn("\r", stream.getvalue())


if __name__ == "__main__":
    unittest.main()
