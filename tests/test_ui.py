import os
import unittest
from unittest import mock

from srs import ui


class UiTests(unittest.TestCase):
    def test_paint_is_plain_without_tty(self):
        with mock.patch.dict(os.environ, {"NO_COLOR": "1"}):
            self.assertEqual(ui.paint("x", "red"), "x")

    def test_box_has_equal_width_lines(self):
        with mock.patch.dict(os.environ, {"NO_COLOR": "1"}):
            out = ui.box("study", ["hello", "world"])
        self.assertEqual(len({len(line) for line in out.splitlines()}), 1)

    def test_visible_ignores_ansi(self):
        self.assertEqual(ui.visible("\033[32mok\033[0m"), 2)


if __name__ == "__main__":
    unittest.main()
