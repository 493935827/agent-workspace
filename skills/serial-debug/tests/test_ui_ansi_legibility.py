"""ANSI 内容色的主题可读性保底：亮黄配白底不再隐形。

设备 ANSI 调色板是固定的：#ffff00 / #00ffff / #00ff00 在浅色主题白底上
对比度只有 1.1~1.7:1（整行隐形，2026-11-30 用户报告「白底浅黄字」）；
标准 8 色里的暗绿/暗红在深色主题深底上也只有 ~2.5:1。渲染时按实际背景
做 legible_foreground 保底：不达标就压暗/提亮到位，达标颜色不动。
"""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from serial_common import AnsiLogParser
from serial_gui_qt import legible_foreground, _relative_luminance

def contrast(fg, bg):
    return (max(_relative_luminance(fg), _relative_luminance(bg)) + .05) / \
           (min(_relative_luminance(fg), _relative_luminance(bg)) + .05)

try:
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QApplication
    from serial_gui_qt import Workbench
    HAVE_QT = True
except ImportError:
    HAVE_QT = False

CANVAS_DARK = QColor('#282828')  # canvas_background dark token (warm charcoal since 2026-12-24)
CANVAS_LIGHT = QColor('#ffffff')


class LegibleForegroundTests(unittest.TestCase):
    def test_bright_yellow_is_not_invisible_on_white(self):
        fixed = legible_foreground(QColor('#ffff00'), CANVAS_LIGHT)
        self.assertGreaterEqual(contrast(fixed, CANVAS_LIGHT), 4.5)
        # 色相保持：仍是黄系（红≈绿、蓝远小于红），不是被换成了灰色/黑色。
        self.assertGreater(min(fixed.red(), fixed.green()), 2 * fixed.blue())
        self.assertLess(abs(fixed.red() - fixed.green()), 12)

    def test_bright_cyan_and_lime_survive_light_theme(self):
        for hexcolor in ('#00ffff', '#00ff00', '#c0c0c0'):
            fixed = legible_foreground(QColor(hexcolor), CANVAS_LIGHT)
            self.assertGreaterEqual(contrast(fixed, CANVAS_LIGHT), 4.5, hexcolor)

    def test_standard_dark_colors_are_lifted_on_dark_canvas(self):
        for hexcolor in ('#008000', '#800000', '#808000'):
            fixed = legible_foreground(QColor(hexcolor), CANVAS_DARK)
            self.assertGreaterEqual(contrast(fixed, CANVAS_DARK), 4.5, hexcolor)

    def test_already_readable_colors_untouched(self):
        for fg, bg in ((QColor('#cccccc'), CANVAS_DARK), (QColor('#273449'), CANVAS_LIGHT),
                       (QColor('#4daafc'), CANVAS_DARK)):
            self.assertEqual(legible_foreground(fg, bg), fg)

    def test_device_background_participates(self):
        # 设备显式设置的背景（亮黄）上的黑字本来就 19:1，不许被误改。
        black = QColor('#000000')
        self.assertEqual(legible_foreground(black, QColor('#ffff00')), black)


@unittest.skipUnless(HAVE_QT, 'PySide6 is required for workbench integration tests')
class AnsiRenderLegibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make_window(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        window = Workbench(persist=False,
                           settings_path=Path(directory.name) / 'settings.json',
                           port_provider=lambda: [])
        self.addCleanup(window.close)
        return window

    def fragment_colors(self, window):
        view = window.logs.currentWidget()
        doc = view.document()
        colors = set()
        for i in range(doc.blockCount()):
            it = doc.findBlockByNumber(i).begin()
            while it != it.atEnd() if False else not it.atEnd():
                frag = it.fragment()
                if frag.isValid() and frag.text().strip():
                    c = frag.charFormat().foreground().color()
                    colors.add((c.red(), c.green(), c.blue(), round(c.alphaF(), 2)))
                it += 1
        return colors

    def test_bright_yellow_body_is_readable_in_light_theme(self):
        window = self.make_window()
        window.theme(False)
        self.app.processEvents()
        window.receive(0, '\x1b[93mALARM value out of range\x1b[0m\n'.encode(), datetime.now())
        self.app.processEvents()
        for color in self.fragment_colors(window):
            fg = QColor(*color[:3])
            if fg.alphaF() < 1:
                continue
            self.assertGreaterEqual(contrast(fg, CANVAS_LIGHT), 4.5,
                                    f'{color} still unreadable on white')

    def test_dark_standard_green_is_readable_in_dark_theme(self):
        window = self.make_window()
        window.theme(True)
        self.app.processEvents()
        window.receive(0, '\x1b[32mOK ready 0x1F\x1b[0m\n'.encode(), datetime.now())
        self.app.processEvents()
        body = [c for c in self.fragment_colors(window)
                if c[:3] not in ((152, 152, 152), (157, 157, 157), (204, 204, 204))
                and c[:3] != (0, 128, 0)]
        self.assertTrue(body, 'expected a lifted (non-raw) green body color')
        for color in body:
            fg = QColor(*color[:3])
            self.assertGreaterEqual(contrast(fg, CANVAS_DARK), 4.5, f'{color}')

    def test_parser_emits_raw_bright_yellow(self):
        parser = AnsiLogParser()
        spans = parser.feed('\x1b[93mhi\x1b[0m\n')
        styled = [style[0] for _, style in spans if style[0]]
        self.assertIn('#ffff00', styled, 'parser must surface the raw device color')


if __name__ == '__main__':
    unittest.main()
