"""宏录制与收起条「使用宏」按钮的守卫测试（offscreen）。"""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

try:
    from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox
    from serial_gui_qt import Workbench
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, 'PySide6 is required for workbench integration tests')
class MacroRecordTests(unittest.TestCase):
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
        # Workbench 预置 6 条默认宏（status/help/version/ram/css_pwr/reboot）；
        # 守卫测试需要从受控空基线开始。
        window.macros.clear()
        window.named_macros.clear()
        window.macro_list.clear()
        window.strip_macro_index = 0
        window.strip_macro_sync()
        return window

    def test_record_capture_and_save(self):
        window = self.make_window()
        window.toggle_macro_recording()
        self.assertTrue(window.recording)
        window.capture_record('version')
        window.capture_record('status\nhelp\n')
        self.assertEqual(['version', 'status', 'help'], window.recorded_lines)
        with mock.patch.object(QInputDialog, 'getText', return_value=('rec1', True)):
            window.finish_macro_recording()
        self.assertFalse(getattr(window, 'recording', False))
        self.assertIn(('rec1', '录制宏'), window.macros)
        self.assertEqual('version\nstatus\nhelp', window.named_macros['rec1'])
        self.assertEqual(window.macros.index(('rec1', '录制宏')), window.macro_list.currentRow())

    def test_record_empty_reports_without_adding(self):
        window = self.make_window()
        before = list(window.macros)
        window.toggle_macro_recording()
        with mock.patch.object(QMessageBox, 'information') as info:
            window.finish_macro_recording()
        info.assert_called_once()
        self.assertEqual(before, window.macros)
        self.assertFalse(window.recording)

    def test_record_duplicate_name_rejected(self):
        window = self.make_window()
        window.add_macro_command('version', '预置')
        window.toggle_macro_recording()
        window.capture_record('help')
        with mock.patch.object(QMessageBox, 'warning') as warn:
            with mock.patch.object(QInputDialog, 'getText', return_value=('version', True)):
                window.finish_macro_recording()
        warn.assert_called_once()
        self.assertEqual(1, len(window.macros))

    def test_send_hook_captures_single_and_multiline(self):
        window = self.make_window()
        window.toggle_macro_recording()
        window.mode.setCurrentIndex(0)  # 默认「直接发送」会让 send() 早退
        window.dispatch_command = lambda *a, **k: True
        # 多行走 run_commands，需已连接会话才接受执行；这里只验证 send 挂钩接线
        window.run_commands = lambda text, **k: True
        window.command.setText('version')
        window.send()
        window.command.setText('[delay=200] status\nhelp')
        window.send()
        window.command.setText('AB CD')
        window.encoding.setCurrentText('HEX')
        window.send()
        self.assertEqual(['version', '[delay=200] status', 'help', 'AB CD'], window.recorded_lines)

    def test_send_failure_not_captured(self):
        window = self.make_window()
        window.toggle_macro_recording()
        window.dispatch_command = lambda *a, **k: False
        window.command.setText('version')
        window.send()
        self.assertEqual([], window.recorded_lines)

    def test_strip_wheel_selects_and_runs(self):
        window = self.make_window()
        window.add_macro_command('m1', '一')
        window.add_macro_command('m2', '二')
        # 新增宏会选中列表末项，strip 索引跟随选中（见 test_macro_list_selection_syncs_strip）
        window.strip_macro_pick(0)
        self.assertEqual(0, window.strip_macro_index)
        window.strip_macro_wheel(1)
        self.assertEqual(1, window.strip_macro_index)
        self.assertEqual(1, window.macro_list.currentRow())
        self.assertIn('m2', window.strip_macro_btn.toolTip())
        window.strip_macro_wheel(1)
        self.assertEqual(0, window.strip_macro_index, '滚轮应循环回绕')
        window.strip_macro_wheel(-1)
        self.assertEqual(1, window.strip_macro_index)
        seen = []
        with mock.patch.object(window, 'run_macro_command', side_effect=lambda i: seen.append(i)):
            window.strip_macro_run()
        self.assertEqual([1], seen)

    def test_strip_wheel_without_macros_is_noop(self):
        window = self.make_window()
        window.strip_macro_wheel(1)
        window.strip_macro_run()
        self.assertEqual(0, window.strip_macro_index)

    def test_macro_list_selection_syncs_strip(self):
        window = self.make_window()
        window.add_macro_command('m1', '一')
        window.add_macro_command('m2', '二')
        window.macro_list.setCurrentRow(1)
        self.assertEqual(1, window.strip_macro_index)
        self.assertIn('m2', window.strip_macro_btn.toolTip())

    def test_macro_button_lives_next_to_send_and_shows_name(self):
        # 2026-12-16 用户拍板：宏按钮放发送栏、紧挨发送按钮，正方形、实时显示宏名。
        window = self.make_window()
        window.add_macro_command('ab', '一')
        btn = window.strip_macro_btn
        self.assertIs(btn.parentWidget(), window.send_button.parentWidget(),
                      '宏按钮应与发送按钮同一行（发送栏）')
        self.assertEqual(btn.width(), btn.height(), '宏按钮应为正方形')
        self.assertEqual(btn.text(), 'ab', '按钮文字应实时显示当前宏名')
        # 侧边栏收起条不再承载宏按钮
        parent = window.sidebar_strip
        while parent is not None and parent is not btn:
            parent = parent.parentWidget()
        self.assertIsNone(parent, '宏按钮不应挂在侧边栏收起条上')
        # 无宏时按钮退化为「宏」占位字
        window.macros.clear()
        window.named_macros.clear()
        window.macro_list.clear()
        window.strip_macro_index = 0
        window.strip_macro_sync()
        self.assertEqual(window.strip_macro_btn.text(), '宏')

    def test_macro_button_long_name_shows_readable_prefix(self):
        # 2026-12-28 用户反馈：长宏名按钮显示成「…」，要求缩字号；实在放不下只显示前几个字母。
        from PySide6.QtGui import QFontMetrics
        window = self.make_window()
        long_name = 'rram_read_wl_very_long_name_20261228'
        window.add_macro_command(long_name, '长名')
        btn = window.strip_macro_btn
        text = btn.text()
        self.assertTrue(text, '长宏名不得显示为空')
        self.assertNotIn('…', text, '不应只剩省略号')
        self.assertTrue(long_name.startswith(text), '按钮文字应为宏名前缀')
        self.assertLess(len(text), len(long_name))
        self.assertIn(long_name, btn.toolTip())
        avail = btn.width() - round(4 * window.ui_scale)
        self.assertLessEqual(QFontMetrics(btn.font()).horizontalAdvance(text), avail,
                             '前缀宽度必须放得进按钮内容区')
        # 短名仍完整显示且字号恢复（长名循环回来后不能被永久缩字）
        window.add_macro_command('mbist', '短名')
        window.strip_macro_pick(len(window.macros) - 1)
        self.assertEqual('mbist', btn.text())
        self.assertLessEqual(QFontMetrics(btn.font()).horizontalAdvance('mbist'), avail)

    def test_direct_send_recording_reassembles_lines(self):
        # 2026-12-16 用户反馈：直接发送模式录制不生效。按键流按 Enter 断行
        # 重组，退格编辑半行，Ctrl+C 弃行独立成条，未断行尾巴丢弃。
        window = self.make_window()
        window.toggle_macro_recording()
        for ch in 'ver':
            window.capture_record_direct(ch)
        window.capture_record_direct('\r')
        for ch in 'help':
            window.capture_record_direct(ch)
        window.capture_record_direct('\x7f')
        window.capture_record_direct('p\r')
        window.capture_record_direct('\x03')
        window.capture_record_direct('ab')
        self.assertEqual(['ver', 'help', '\x03'], window.recorded_lines)
        # 停止录制后缓冲复位（有录制内容时停止会弹命名模态框，先 mock 掉）
        with mock.patch.object(QInputDialog, 'getText', return_value=('dm', True)):
            window.toggle_macro_recording()
        self.assertEqual('', window.record_buffer)

    def test_direct_send_hooks_recording_when_sent(self):
        window = self.make_window()
        window.toggle_macro_recording()
        with mock.patch.object(window, 'write_payload', return_value=True):
            window.direct_send(0, 'ver\r')
        self.assertEqual(['ver'], window.recorded_lines)
        # 发送失败不录制（与命令模式语义一致）
        with mock.patch.object(window, 'write_payload', return_value=False):
            window.direct_send(0, 'lost\r')
        self.assertEqual(['ver'], window.recorded_lines)

    def test_tab_on_multiline_macro_runs_directly(self):
        # 2026-12-16 用户拍板：宏名 + Tab = 展开为命令或直接发送，不开宏编辑器。
        window = self.make_window()
        window.macros.append(('mml', '多行宏'))
        window.named_macros['mml'] = 'version\nstatus'
        window.command.setText('mml')
        seen = []
        with mock.patch.object(window, 'run_macro_command', side_effect=lambda i: seen.append(i)):
            window.complete_macro()
        self.assertEqual([window.macros.index(('mml', '多行宏'))], seen)
        self.assertTrue(window.editor.isHidden(), '多行宏不得打开宏编辑器')


if __name__ == '__main__':
    unittest.main()
