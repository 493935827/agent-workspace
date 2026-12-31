"""专注模式（隐藏标题栏/页签/发送栏 + 滚轮切会话）的守卫测试（offscreen）。"""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

try:
    from PySide6.QtWidgets import QApplication
    from serial_gui_qt import Workbench
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, 'PySide6 is required for workbench integration tests')
class ImmersiveModeTests(unittest.TestCase):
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

    def test_immersive_hides_top_and_sendbar(self):
        window = self.make_window()
        # offscreen 窗口未 show()，isVisible() 恒 False；isHidden() 只反映显隐标志
        self.assertFalse(window.title_strip.isHidden())
        self.assertFalse(window.tab_row.isHidden())
        self.assertFalse(window.send_row.isHidden())
        window.set_immersive(True)
        self.assertTrue(window.title_strip.isHidden())
        self.assertTrue(window.tab_row.isHidden())
        self.assertTrue(window.send_row.isHidden())
        self.assertTrue(window.immersive)
        self.assertTrue(window.immersive_button.isChecked())
        # 状态栏本身不参与隐藏，恢复入口常在
        self.assertFalse(window.immersive_button.isHidden())
        window.set_immersive(False)
        self.assertFalse(window.title_strip.isHidden())
        self.assertFalse(window.tab_row.isHidden())
        self.assertFalse(window.send_row.isHidden())

    def test_immersive_parts_are_independently_hideable(self):
        window = self.make_window()
        window.set_immersive(True)
        self.assertTrue(window.title_strip.isHidden())
        self.assertTrue(window.tab_row.isHidden())
        self.assertTrue(window.send_row.isHidden())
        # 只放开标题栏：页签与发送栏保持隐藏
        window.set_immersive_part('title', False)
        self.assertFalse(window.title_strip.isHidden())
        self.assertTrue(window.tab_row.isHidden())
        self.assertTrue(window.send_row.isHidden())
        # 只放开发送栏：此时标题栏分开关仍是放开态，不应被藏
        window.set_immersive_part('sendbar', False)
        self.assertFalse(window.send_row.isHidden())
        self.assertFalse(window.title_strip.isHidden())
        self.assertTrue(window.tab_row.isHidden())
        # 收回标题栏
        window.set_immersive_part('title', True)
        self.assertTrue(window.title_strip.isHidden())
        self.assertFalse(window.send_row.isHidden())
        # 退出专注：无视模块开关，全部恢复
        window.set_immersive(False)
        self.assertFalse(window.title_strip.isHidden())
        self.assertFalse(window.tab_row.isHidden())
        self.assertFalse(window.send_row.isHidden())

    def test_header_and_toolbar_parts_are_independently_hideable(self):
        window = self.make_window()
        window.set_immersive(True)
        self.assertTrue(window.header_row.isHidden())
        self.assertTrue(window.search_row.isHidden())
        # 只放开会话信息条：工具行保持隐藏
        window.set_immersive_part('header', False)
        self.assertFalse(window.header_row.isHidden())
        self.assertTrue(window.search_row.isHidden())
        # 只放开工具行：信息条分开关仍是放开态，不应被藏
        window.set_immersive_part('toolbar', False)
        self.assertFalse(window.search_row.isHidden())
        self.assertFalse(window.header_row.isHidden())
        # 收回信息条
        window.set_immersive_part('header', True)
        self.assertTrue(window.header_row.isHidden())
        self.assertFalse(window.search_row.isHidden())
        # 退出专注：全部恢复
        window.set_immersive(False)
        self.assertFalse(window.header_row.isHidden())
        self.assertFalse(window.search_row.isHidden())

    def test_open_search_transiently_shows_toolbar(self):
        window = self.make_window()
        window.set_immersive(True)
        self.assertTrue(window.search_row.isHidden())
        # Ctrl+F（open_search）临时唤出搜索框；失焦回调应收起
        window.open_search()
        self.assertFalse(window.search_row.isHidden())
        window._maybe_rehide_toolbar()
        self.assertTrue(window.search_row.isHidden())
        # 工具行不在隐藏清单时，回收路径不得把它藏掉
        window.set_immersive_part('toolbar', False)
        window.open_search()
        window._maybe_rehide_toolbar()
        self.assertFalse(window.search_row.isHidden())
        # 退出专注后工具行恢复常显
        window.set_immersive(False)
        self.assertFalse(window.search_row.isHidden())

    def test_sendbar_part_off_survives_rehide(self):
        window = self.make_window()
        window.set_immersive(True)
        window.set_immersive_part('sendbar', False)
        self.assertFalse(window.send_row.isHidden())
        # 发送栏不在隐藏清单时，失焦回收路径不得把它藏掉
        window._maybe_rehide_sendbar()
        self.assertFalse(window.send_row.isHidden())

    def test_immersive_part_ignores_unknown_key(self):
        window = self.make_window()
        before = dict(window.immersive_parts)
        window.set_immersive_part('bogus', False)
        self.assertEqual(before, window.immersive_parts)

    def test_immersive_parts_roundtrip_in_settings(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        settings = Path(directory.name) / 'settings.json'
        window = Workbench(persist=True, settings_path=settings, port_provider=lambda: [])
        self.addCleanup(window.close)
        window.set_immersive(True)
        window.set_immersive_part('title', False)
        window.set_immersive_part('toolbar', False)
        window.save_settings()
        restored = Workbench(persist=True, settings_path=settings, port_provider=lambda: [])
        self.addCleanup(restored.close)
        self.assertTrue(restored.immersive)
        self.assertFalse(restored.immersive_parts['title'])
        self.assertTrue(restored.immersive_parts['tabs'])
        self.assertTrue(restored.immersive_parts['sendbar'])
        self.assertTrue(restored.immersive_parts['header'])
        self.assertFalse(restored.immersive_parts['toolbar'])
        self.assertFalse(restored.title_strip.isHidden())
        self.assertTrue(restored.tab_row.isHidden())
        # title/toolbar 两块放开 → 恢复后可见；tabs/header 未动 → 恢复后仍隐藏
        self.assertFalse(restored.search_row.isHidden())
        self.assertTrue(restored.header_row.isHidden())

    def test_status_bar_drag_surface_follows_immersive(self):
        import serial_gui_qt_prototype as proto
        from PySide6.QtCore import QEvent, QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtWidgets import QWidget
        window = self.make_window()
        status = window.findChild(QWidget, 'status')
        self.assertIsNotNone(status)

        def press():
            event = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(5, 5), QPointF(5, 5),
                                Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                                Qt.KeyboardModifier.NoModifier)
            status.mousePressEvent(event)

        calls = []
        original = proto.begin_window_move
        proto.begin_window_move = lambda widget, event: calls.append(widget)
        try:
            # 普通态：状态栏不是拖拽面（标题栏条承担）
            press()
            self.assertEqual([], calls)
            window.set_immersive(True)
            press()
            self.assertEqual([status], calls)
        finally:
            proto.begin_window_move = original

    def test_immersive_button_toggles(self):
        window = self.make_window()
        window.immersive_button.click()
        self.assertTrue(window.immersive)
        window.immersive_button.click()
        self.assertFalse(window.immersive)

    def test_focus_command_transiently_shows_sendbar(self):
        window = self.make_window()
        window.set_immersive(True)
        self.assertTrue(window.send_row.isHidden())
        window.focus_command()
        self.assertFalse(window.send_row.isHidden())
        # 失焦回调（eventFilter 里由 FocusOut 定时触发）应收起
        window._maybe_rehide_sendbar()
        self.assertTrue(window.send_row.isHidden())
        # 退出专注态后发送栏恢复常显
        window.focus_command()
        window.set_immersive(False)
        self.assertFalse(window.send_row.isHidden())

    def test_wheel_step_cycles_sessions_with_wrap(self):
        window = self.make_window()
        # 单会话：滚轮是 no-op，不越界
        window.cycle_session(1)
        self.assertEqual(0, window.devices.currentRow())
        window.create_session('COM9')
        self.assertEqual(2, window.devices.count())
        window.devices.setCurrentRow(0)
        window.cycle_session(1)
        self.assertEqual(1, window.devices.currentRow())
        # 到头循环回第一个
        window.cycle_session(1)
        self.assertEqual(0, window.devices.currentRow())
        # 反向滚到头再循环回最后一个
        window.cycle_session(-1)
        self.assertEqual(1, window.devices.currentRow())

    def test_title_hover_wheel_switches_only_when_immersive(self):
        from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
        from PySide6.QtGui import QWheelEvent
        window = self.make_window()
        window.create_session('COM9')
        window.devices.setCurrentRow(0)

        def wheel_on_title():
            event = QWheelEvent(QPointF(10, 10), QPointF(10, 10),
                                QPoint(0, 0), QPoint(0, -120), Qt.MouseButton.NoButton,
                                Qt.KeyboardModifier.NoModifier,
                                Qt.ScrollPhase.ScrollUpdate, False)
            window.eventFilter(window.title, event)

        # 非专注态：标题滚轮不切会话
        wheel_on_title()
        self.assertEqual(0, window.devices.currentRow())
        window.set_immersive(True)
        wheel_on_title()
        self.assertEqual(1, window.devices.currentRow())
        wheel_on_title()
        self.assertEqual(0, window.devices.currentRow())

    def test_session_switch_follows_wheel(self):
        window = self.make_window()
        index = window.create_session('COM9')
        self.assertEqual(1, index)
        window.devices.setCurrentRow(0)
        active_before = window.active
        window.cycle_session(1)
        self.assertNotEqual(active_before, window.active)
        self.assertEqual(window.devices.currentRow(), window.active)

    def test_alt_left_press_drags_window_anywhere(self):
        # Alt+左键 = 窗口内任意位置拖动窗口（与 Alt+滚轮切会话同一修饰键语义）；
        # 专注模式下占面积主体的日志区也能抓起窗口，无 Alt 的普通按下不拦截
        import serial_gui_qt_prototype as proto
        from PySide6.QtCore import QEvent, QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        window = self.make_window()
        log = window.views[0]

        def press(modifiers):
            event = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(5, 5), QPointF(5, 5),
                                Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, modifiers)
            return window.eventFilter(log, event)

        calls = []
        original = proto.begin_window_move
        proto.begin_window_move = lambda widget, event: calls.append(widget)
        try:
            # 普通态可用
            self.assertTrue(press(Qt.KeyboardModifier.AltModifier))
            self.assertEqual([log], calls)
            calls.clear()
            # 专注态同样可用（核心诉求：日志区直接抓起窗口）
            window.set_immersive(True)
            self.assertTrue(press(Qt.KeyboardModifier.AltModifier))
            self.assertEqual([log], calls)
            calls.clear()
            # 无 Alt：不拦截，原生按下行为（文本选择等）保留
            self.assertFalse(press(Qt.KeyboardModifier.NoModifier))
            self.assertEqual([], calls)
        finally:
            proto.begin_window_move = original

    def test_alt_left_press_ignores_native_title(self):
        # 原生标题栏窗口保持系统行为：Alt+左键不接管
        from PySide6.QtCore import QEvent, QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        window = Workbench(native_title=True, persist=False,
                           settings_path=Path(directory.name) / 'settings.json',
                           port_provider=lambda: [])
        self.addCleanup(window.close)
        event = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(5, 5), QPointF(5, 5),
                            Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                            Qt.KeyboardModifier.AltModifier)
        self.assertFalse(window.eventFilter(window.views[0], event))

    def test_immersive_top_edge_drag_surface(self):
        # 专注态顶部隐形拖拽条：标题栏隐藏后顶上、几何让位缩放柄、按压移交拖动
        import serial_gui_qt_prototype as proto
        from PySide6.QtCore import QEvent, QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtWidgets import QWidget
        window = self.make_window()
        window.show()
        self.app.processEvents()
        edge = window.findChild(QWidget, 'immersiveTopEdge')
        self.assertIsNotNone(edge)
        # 普通态：不出现（标题条承担拖拽）
        self.assertTrue(edge.isHidden())
        window.set_immersive(True)
        self.assertFalse(edge.isHidden())
        # Chrome 同款层次：顶缘 6px 留给「上」缩放柄，四角 12px 让给对角缩放
        self.assertEqual(6, edge.y())
        self.assertEqual(12, edge.x())
        self.assertEqual(window.width() - 2 * edge.x(), edge.width())
        self.assertGreaterEqual(edge.height(), 6)

        def mouse(kind):
            return QMouseEvent(kind, QPointF(4, 4), QPointF(4, 4),
                               Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                               Qt.KeyboardModifier.NoModifier)

        calls = []
        original = proto.begin_window_move
        proto.begin_window_move = lambda widget, event: calls.append(widget)
        maxed = []
        saved_toggle, window.toggle_maximize = window.toggle_maximize, (lambda: maxed.append(True))
        try:
            edge.mousePressEvent(mouse(QEvent.Type.MouseButtonPress))
            self.assertEqual([edge], calls)
            edge.mouseDoubleClickEvent(mouse(QEvent.Type.MouseButtonDblClick))
            self.assertEqual([True], maxed)
        finally:
            window.toggle_maximize = saved_toggle
            proto.begin_window_move = original
        # 放开标题栏模块：顶部条让位；再勾回：顶上
        window.set_immersive_part('title', False)
        self.assertTrue(edge.isHidden())
        window.set_immersive_part('title', True)
        self.assertFalse(edge.isHidden())
        # 退出专注：隐藏
        window.set_immersive(False)
        self.assertTrue(edge.isHidden())

    def test_immersive_top_edge_follows_window_resize(self):
        from PySide6.QtWidgets import QWidget
        window = self.make_window()
        window.show()
        self.app.processEvents()
        window.set_immersive(True)
        window.resize(1200, 700)
        self.app.processEvents()
        edge = window.findChild(QWidget, 'immersiveTopEdge')
        self.assertEqual(6, edge.y())
        self.assertEqual(12, edge.x())
        self.assertEqual(window.width() - 2 * edge.x(), edge.width())
        self.assertFalse(edge.isHidden())

    def test_native_title_window_has_no_top_edge(self):
        from PySide6.QtWidgets import QWidget
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        window = Workbench(native_title=True, persist=False,
                           settings_path=Path(directory.name) / 'settings.json',
                           port_provider=lambda: [])
        self.addCleanup(window.close)
        self.assertIsNone(window.findChild(QWidget, 'immersiveTopEdge'))


if __name__ == '__main__':
    unittest.main()
