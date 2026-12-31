"""Chrome 式「空白即拖」拖拽面的守卫测试（offscreen）。

会话信息条、日志工具行、设备列表空白区的拖拽行为：
可交互控件自吃事件，空白/文字区左键拖动窗口，双击空白最大化。
"""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

try:
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication
    from serial_gui_qt import Workbench
    import serial_gui_qt_prototype as proto
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


def press_event(widget, pos):
    x, y = pos
    return QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(x, y), QPointF(widget.mapToGlobal(QPointF(x, y))),
                       Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)


def dblclick_event(widget, pos):
    x, y = pos
    return QMouseEvent(QEvent.Type.MouseButtonDblClick, QPointF(x, y), QPointF(widget.mapToGlobal(QPointF(x, y))),
                       Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)




@unittest.skipUnless(HAVE_QT, 'PySide6 is required for workbench integration tests')
class ChromeDragTests(unittest.TestCase):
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
        window.show()  # 激活布局：未 show 时子控件几何未铺开，childAt 扫不到真实空白
        self.app.processEvents()
        return window

    def blank_point(self, widget, height=None):
        """在 widget 上找一个 childAt 为 None 的空白点；找不到返回 None。"""
        y = widget.height() // 2 if height is None else height
        for x in range(10, widget.width() - 10, 8):
            if widget.childAt(x, y) is None:
                return x, y
        return None

    def test_header_blank_area_drags_window(self):
        window = self.make_window()
        header = window.header_row
        point = self.blank_point(header)
        self.assertIsNotNone(point)
        calls = []
        original = proto.begin_window_move
        proto.begin_window_move = lambda widget, event: calls.append(widget)
        try:
            header.mousePressEvent(press_event(header, point))
            self.assertEqual([header], calls)
            # 双击空白最大化（Chrome 同款）
            maxed = []
            window.toggle_maximize, saved = (lambda: maxed.append(True)), window.toggle_maximize
            header.mouseDoubleClickEvent(dblclick_event(header, point))
            window.toggle_maximize = saved
            self.assertEqual([True], maxed)
        finally:
            proto.begin_window_move = original

    def test_toolbar_blank_area_drags_window(self):
        window = self.make_window()
        toolbar = window.search_row
        point = self.blank_point(toolbar)
        self.assertIsNotNone(point)
        calls = []
        original = proto.begin_window_move
        proto.begin_window_move = lambda widget, event: calls.append(widget)
        try:
            toolbar.mousePressEvent(press_event(toolbar, point))
            self.assertEqual([toolbar], calls)
        finally:
            proto.begin_window_move = original

    def test_device_list_blank_drags_but_items_stay_native(self):
        window = self.make_window()
        devices = window.devices
        calls = []
        original = proto.begin_window_move
        proto.begin_window_move = lambda widget, event: calls.append(widget)
        try:
            # 有效条目上：走原生选择，不拖窗口（默认单会话，只有 item(0)）
            self.assertGreaterEqual(devices.count(), 1)
            on_item = devices.visualItemRect(devices.item(0)).center()
            devices.mousePressEvent(press_event(devices, (on_item.x(), on_item.y())))
            self.assertEqual([], calls)
            # 空白区（最后一项之下）：拖窗口
            below = devices.viewport().height() - 5
            self.assertLess(0, below)
            devices.mousePressEvent(press_event(devices, (10, below)))
            self.assertEqual([devices], calls)
        finally:
            proto.begin_window_move = original

    def test_window_requests_dwm_rounded_corners(self):
        """四角圆弧：窗口须向 Win11 DWM 请求 DWMWCP_ROUND（attr 33, pref 2）。"""
        import ctypes
        window = self.make_window()
        calls = []

        def fake(hwnd, attr, pref, size):
            calls.append((attr, pref._obj.value))  # byref() 传进来是 CArgObject
            return 0

        original = ctypes.windll.dwmapi.DwmSetWindowAttribute
        ctypes.windll.dwmapi.DwmSetWindowAttribute = fake
        try:
            window._apply_rounded_corners()
        finally:
            ctypes.windll.dwmapi.DwmSetWindowAttribute = original
        self.assertEqual([(33, 2)], [c for c in calls if c[0] == 33])  # 34=DWMWA_BORDER_COLOR 另测

    def test_window_uses_per_pixel_alpha_not_mask(self):
        """RDP 等 DWM 圆角被禁用的会话里由 WA_TranslucentBackground 逐像素透明兜底：
        描边与圆角由 Qt 抗锯齿一次画成、四角平滑闭合。setMask 硬裁剪会切掉描边弧线的
        抗锯齿过渡像素（四角断线/锯齿，2026-12-21 实机取证），已弃用且不得回归。"""
        from PySide6.QtCore import QPoint
        window = self.make_window()
        self.assertTrue(window.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground))
        self.assertTrue(window.mask().isEmpty())          # 不再设置任何硬遮罩
        self.assertFalse(window.mask().contains(QPoint(0, 0)))

    def test_native_title_window_keeps_opaque(self):
        """原生标题栏模式不启用逐像素透明（与系统边框合成会出伪影），也不做圆角裁剪。"""
        import tempfile
        from pathlib import Path
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        window = Workbench(native_title=True, persist=False,
                           settings_path=Path(directory.name) / 'settings.json',
                           port_provider=lambda: [])
        self.addCleanup(window.close)
        window.show()
        self.app.processEvents()
        self.assertFalse(window.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground))
        self.assertTrue(window.mask().isEmpty())

    def test_serial_log_has_no_border(self):
        """日志区无边框：QSS 边框被行号栏子控件切成不闭合的孤线（左缘/底部悬空线）。"""
        window = self.make_window()
        qss = QApplication.instance().styleSheet()  # QSS 挂在 app 级
        self.assertIn('QPlainTextEdit#serialLog', qss)
        rule = qss.split('QPlainTextEdit#serialLog {', 1)[1].split('}', 1)[0]
        self.assertIn('border: none', rule)

    def test_window_frame_border_rounded_soft(self):
        """窗口边框:唯一描边=#windowFrame QSS 自绘(系统黑线已由 attr-34 关掉,见 test_window_hides_dwm_border_line),
        QSS 圆角半径与 _corner_radius×ui_scale 一致,由逐像素透明窗口抗锯齿收边,常态色用
        border_primary、激活态由 [windowActive="true"] 规则切 focus_border。"""
        import re
        window = self.make_window()
        qss = QApplication.instance().styleSheet()  # QSS 挂在 app 级
        self.assertIn('#windowFrame {', qss)
        rule = qss.split('#windowFrame {', 1)[1].split('}', 1)[0]
        self.assertIn(window.c['border_primary'], rule)  # 渲染后是色值(常态边框)
        active_rule = qss.split('#windowFrame[windowActive="true"]', 1)[1].split('}', 1)[0]
        self.assertIn(window.c['focus_border'], active_rule)  # 激活态加亮
        self.assertNotIn('#000000', rule)
        m = re.search(r'border-radius:\s*([0-9.]+)px', rule)
        self.assertIsNotNone(m)  # 圆角描边,四角闭合
        self.assertEqual(window._corner_radius * window.ui_scale, float(m.group(1)))  # QSS px 统一乘 ui_scale
        # Qt 6.12 起 QWidget 自带只读 maximized 元属性，动态属性改用 winMaximized
        max_rule = qss.split('#windowFrame[winMaximized="true"]', 1)[1].split('}', 1)[0]
        self.assertIn('border-radius: 0px', max_rule)  # 最大化/全屏直角铺满(透明窗口下圆角背景会露出桌面)

    def test_window_hides_dwm_border_line(self):
        """系统 1px 边框线关闭:attr 34 = DWMWA_COLOR_NONE(物理/RDP 一致)。
        系统黑线与 QSS 描边叠加是「大粗线」,且被 setMask 裁出四角断口;描边统一由 QSS 自绘承担。"""
        import ctypes
        window = self.make_window()
        calls = []

        def fake(hwnd, attr, pref, size):
            calls.append((attr, pref._obj.value))  # byref() 传进来是 CArgObject
            return 0

        original = ctypes.windll.dwmapi.DwmSetWindowAttribute
        ctypes.windll.dwmapi.DwmSetWindowAttribute = fake
        try:
            window._apply_rounded_corners()
        finally:
            ctypes.windll.dwmapi.DwmSetWindowAttribute = original
        self.assertEqual([(34, 5)], [c for c in calls if c[0] == 34])  # 5=DWMWA_COLOR_NONE

    def test_header_drag_works_in_immersive_too(self):
        window = self.make_window()
        window.set_immersive(True)
        header = window.header_row
        point = self.blank_point(header)
        self.assertIsNotNone(point)
        calls = []
        original = proto.begin_window_move
        proto.begin_window_move = lambda widget, event: calls.append(widget)
        try:
            header.mousePressEvent(press_event(header, point))
            self.assertEqual([header], calls)
        finally:
            proto.begin_window_move = original


    def test_immersive_right_strip_spares_corner_arc(self):
        """沉浸态检查器折叠条(#rightStrip)不得盖住右上角描边弧线(2026-12-22 实机取证)。

        沉浸模式隐藏标题行后,检查器折叠时的右侧全高手柄条(#rightStrip「<」)顶到
        窗口右缘,其方角不透明背景(surface_secondary 色带)平铺进 TR 角、盖掉
        #windowFrame 描边弧线的抗锯齿渐变——用户看到的就是「右上角粗线不闭合」
        (色带即粗线,弧线被截即不闭合;激活态描边着色后才显眼)。与 leftStrip
        的 TL 角修复同类:沉浸态给 rightStrip 补 border-top-right-radius 让出弧线。"""
        from PySide6.QtGui import QColor
        from PySide6.QtWidgets import QPlainTextEdit
        window = self.make_window()
        window.set_immersive(True)
        window.set_sidebar_collapsed(True)
        window.set_inspector_collapsed(True)
        self.app.processEvents()
        qss = QApplication.instance().styleSheet()  # QSS 挂在 app 级
        immersive_rule = qss.split('#windowFrame[immersive="true"] #inspectorHost', 1)[1].split('}', 1)[0]
        right_rule = qss.split('#windowFrame[immersive="true"] #rightStrip', 1)[1].split('}', 1)[0]
        self.assertIn('border-top-right-radius', right_rule)  # rightStrip 让出 TR 弧线
        reset = qss.split('#windowFrame[winMaximized="true"] #leftStrip', 1)[1].split('}', 1)[0]
        self.assertIn('#rightStrip', reset)  # 最大化时圆角归零(直角铺满)
        # 渲染级:满日志(用户常态)下 TR 角从右缘扫入的首个非透明像素必须是描边
        # 弧线,不能是 rightStrip 的背景色带
        logs = [wd for wd in window.findChildren(QPlainTextEdit)
                if wd.objectName() == 'serialLog' and wd.isVisible()]
        self.assertTrue(logs, '应存在可见日志视图')
        for wd in logs:
            wd.setPlainText('\n'.join('RX %04d 55 AA 03 F0' % i for i in range(600)))
        self.app.processEvents()
        self.assertTrue(any(wd.verticalScrollBar().maximum() > 0 for wd in logs),
                        '日志须溢出(复现用户满日志常态)')
        img = window.grab().toImage()
        W = img.width()
        strip = QColor(window.c['surface_secondary'])
        strip_rgb = (strip.red(), strip.green(), strip.blue())
        for y in (2, 3, 4, 5):
            first = None
            for x in range(W - 2, W - 16, -1):  # 从右缘向左找第一个非透明像素
                c = img.pixelColor(x, y)
                if c.alpha() > 10:
                    first = c
                    break
            self.assertIsNotNone(first, f'y={y} 角部应有描边弧线像素')
            self.assertNotEqual((first.red(), first.green(), first.blue()), strip_rgb,
                                f'y={y} 首个非透明像素是 rightStrip 背景带(盖住了弧线)')

if __name__ == '__main__':
    unittest.main()
