import io
import re
import unittest

from yit import banner

_BANNER_CHARS = {" ", "_", "\\", "/", "|", "V"}


class BannerTest(unittest.TestCase):
    def test_all_widths_fit_and_use_only_banner_characters(self):
        for width in (120, 80, 44, 43, 35, 34, 10, 1):
            with self.subTest(width=width):
                art = banner.render(width=width, color=False)
                lines = art.splitlines()
                self.assertTrue(lines)
                self.assertLessEqual(max(banner.visible_width(line) for line in lines), width)
                allowed = _BANNER_CHARS | set(banner._WORD) | {"\n"}
                self.assertTrue(set(art) <= allowed, set(art) - allowed)

    def test_banner_matches_mooc_figlet(self):
        lines = banner.render(width=80, color=False).splitlines()
        self.assertEqual(len(lines), 5)
        self.assertEqual(lines[0], " __   __  ___  _____   ____     _     _____")
        self.assertEqual(lines[1], " \\ \\ / / |_ _||_   _| / ___|   / \\   |_   _|")
        self.assertEqual(lines[4], "   |_|   |___|  |_|   \\____|/_/   \\_\\  |_|")
        self.assertEqual(banner._FULL_WIDTH, 44)
        widths = [len(line) for line in lines]
        self.assertLessEqual(max(widths) - min(widths), 3)

    def test_narrow_terminal_falls_back_to_single_line(self):
        self.assertEqual(banner.render(width=43, color=False), "YITCAT")
        self.assertEqual(banner.render(width=10, color=False), "YITCAT")
        self.assertEqual(banner.render(width=1, color=False), "Y")

    def test_colors_are_optional_and_single(self):
        self.assertNotIn("\033[", banner.render(width=80, color=False))
        colored = banner.render(width=80, color=True)
        self.assertIn("\033[", colored)
        self.assertEqual(set(re.findall(r"\x1b\[[0-9;]*m", colored)), {"\033[1;90m", "\033[0m"})
        self.assertNotIn("\033[", banner.strip_ansi(colored))

    def test_print_banner_keeps_information_lines(self):
        stream = io.StringIO()
        banner.print_banner(
            ["  网关: 10.10.10.5", "  |  守护模式启动"],
            stream=stream,
            width=80,
            color=False,
        )
        output = stream.getvalue()
        self.assertIn("  网关: 10.10.10.5", output)
        self.assertIn("  |  守护模式启动", output)
        self.assertTrue(output.endswith("\n\n"))


if __name__ == "__main__":
    unittest.main()
