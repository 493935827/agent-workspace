"""GUI 对 ConPTY 差分流的行为钉住测试（批次 b-20261202-connect-input-tests，契约 §4/§5.3）。

GUI 裁决为方案 a（PO#3）：日志视图保持追加式渲染，不引入 VT 屏幕模型——
- positioning_seen：AnsiLogParser 检测到非 SGR 的 CSI 终结符（CUP/CHA/EL/ED/
  光标显隐等）即置位（粘性），reset() 清零；spans 文本输出与 Tk /
  parse_log_text 导入路径不变（只加标记）。
- 擦除守卫：positioning_seen 后，后续流中的 \\x08/\\x7f 不再触发逐字符回显
  擦除（修复前会把差分帧已渲染的历史行删掉——G2 先红），控制字符仍从显示
  文本剔除，HEX 模式 raw 字节呈现不变。repro §2.2 的真实退格帧（CUP+空格
  覆盖+CUP，帧内无 \\x08）由伴随用例钉住现状：空格按追加渲染、既有行保留。
- 引导：proc:// 会话每次连接成功追加冻结文案的 SYS 提示，交互终端入口可达。
- 降级：非打字类多行 CUP/EL/ED 屏幕差分不崩溃、照常追加（契约子集外）。
「单次回显、退格可删」字面验收属真实控制台层 L1-C（AC1/AC2，契约 §5.3
层界注记），不在 GUI 层断言。
"""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import sys
import tempfile
import threading
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from serial_common import AnsiLogParser

try:
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication
    from serial_gui_qt import Workbench
    import serial_gui_qt
    HAVE_QT = True
except ImportError:
    HAVE_QT = False

# repro-findings.md §2 字节级事实：ConPTY（PS 5.1 + PSReadLine）逐键回显不是
# 单字符回显，而是「光标隐藏 + 绝对定位 + 整行重写 + 重新定位 + 光标显示」
# 的差分帧。忠实照抄：
KEYSTROKE_B = b'\x1b[?25l\x1b[2;48H\x1b[93m ab\x1b[39;49m\x1b[0m\x1b[2;50H\x1b[?25h'

# repro-findings.md §2.2：一次退格（0x08）时 ConPTY 回传的不是擦除字符，而是
# 「定位行首 + 两个空格覆盖（2 个单元格）+ 再定位」的擦除差分帧。忠实照抄：
BACKSPACE_FRAME_AB = b'\x1b[2;48H  \x1b[2;48H'


def dispose_window(window):
    """Destroy a Workbench inside a long-lived QApplication (see test_ui_style)."""
    window.close()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


class FakeWorker:
    """Just enough worker surface for the poll() event pump (see test_ui_direct_arrows)."""

    def __init__(self):
        self.commands = None
        self.stopped = threading.Event()


class PositioningSeenTests(unittest.TestCase):
    """契约 §4.1：非 'm' CSI 终结符置位、粘性、reset 清零、spans 输出不变。"""

    def test_positioning_finals_mark_the_flag(self):
        for sequence in ('\x1b[2;48H', '\x1b[2G', '\x1b[2K', '\x1b[0J', '\x1b[?25h', '\x1b[?25l'):
            parser = AnsiLogParser()
            parser.feed(sequence)
            self.assertTrue(parser.positioning_seen, sequence)

    def test_sgr_only_does_not_mark(self):
        parser = AnsiLogParser()
        parser.feed('\x1b[93mhi\x1b[0m\n')
        self.assertFalse(parser.positioning_seen)

    def test_flag_is_sticky_across_batches_and_cleared_by_reset(self):
        parser = AnsiLogParser()
        parser.feed('\x1b[2J\x1b[H')
        parser.feed('plain text')
        self.assertTrue(parser.positioning_seen)
        parser.reset()
        self.assertFalse(parser.positioning_seen)

    def test_spans_text_unchanged_for_positioning_streams(self):
        parser = AnsiLogParser()
        spans = parser.feed('\x1b[?25l\x1b[2;48H\x1b[93m ab\x1b[39;49m\x1b[0m\x1b[2;50H\x1b[?25h')
        self.assertEqual([value for value, _ in spans], [' ab'])
        self.assertEqual(spans[0][1][0], '#ffff00')


@unittest.skipUnless(HAVE_QT, 'PySide6 is required for workbench integration tests')
class ConptyRenderGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make_window(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        # 契约 §5.3：全程 patch _shell_runtime_dir，防止异步 pid 写落进真实
        # windows/.runtime（test_ui_shell_bridge 的既有纪律）。
        runtime = Path(directory.name) / 'runtime'
        patcher = mock.patch('serial_gui_qt._shell_runtime_dir', return_value=runtime)
        patcher.start()
        self.addCleanup(patcher.stop)
        window = Workbench(persist=False,
                           settings_path=Path(directory.name) / 'settings.json',
                           port_provider=lambda: [])
        self.addCleanup(dispose_window, window)
        return window

    def open_session(self, window, port='COM_FAKE', service_device=None):
        """造一个会话并经 poll() 走真实 'opened' 事件置 connected。"""
        if service_device:
            port = f'service:127.0.0.1:8891/{service_device}'
            index = window.create_session(port)
            window.sessions[index]['service'] = dict(host='127.0.0.1', control=8891,
                                                     device=service_device, baud='115200')
        else:
            index = window.create_session(port)
        s = window.sessions[index]
        worker = FakeWorker()
        s['worker'] = worker
        window.workers[worker] = s
        window.events.put((worker, 'opened', None, datetime.now()))
        window.poll()
        self.assertEqual(s['state'], 'connected')
        return index, s

    def rx_text(self, s):
        return ''.join(r['text'] for r in s['records'] if r['tag'] == 'RX')

    # ---- G1 引导 ----------------------------------------------------------

    def test_g1_proc_session_gets_guidance_and_terminal_entry(self):
        window = self.make_window()
        index, s = self.open_session(window, service_device='proc://cmd')
        sys_texts = [r['text'] for r in s['records'] if r['tag'] == 'SYS']
        self.assertTrue(any(serial_gui_qt.PROC_SESSION_HINT in text for text in sys_texts),
                        'proc:// 会话连接成功后必须有冻结文案的 SYS 引导')
        # 交互终端入口可达（命令行 --control 细节归 t10 的 test_ui_shell_bridge）。
        self.assertTrue(window.shell_terminal.isEnabled())

    def test_g1_serial_session_gets_no_guidance(self):
        window = self.make_window()
        index, s = self.open_session(window, port='COM_FAKE')
        sys_texts = [r['text'] for r in s['records'] if r['tag'] == 'SYS']
        self.assertFalse(any(serial_gui_qt.PROC_SESSION_HINT in text for text in sys_texts))

    def test_g1_guidance_repeats_on_reconnect(self):
        """每次连接成功追加一次（重连后再来一条）。"""
        window = self.make_window()
        index, s = self.open_session(window, service_device='proc://powershell')
        worker = s['worker']
        window.events.put((worker, 'opened', None, datetime.now()))
        window.poll()
        sys_texts = [r['text'] for r in s['records'] if r['tag'] == 'SYS']
        self.assertGreaterEqual(sum(text.count(serial_gui_qt.PROC_SESSION_HINT)
                                    for text in sys_texts), 2)

    # ---- G2 擦除守卫 ------------------------------------------------------

    def test_g2_backspace_after_positioning_does_not_erase_history(self):
        """差分帧（CUP+整行重写）之后到达的 \\x08 不得擦除已渲染历史。

        修复前（先红）：receive_text 见 \\x08 就走 erase_received /
        erase_record_char / erase_view，把差分帧渲染出的 "ab" 删掉。
        """
        window = self.make_window()
        index, s = self.open_session(window, service_device='proc://cmd')
        view = window.views[index]
        window.receive(index, KEYSTROKE_B, datetime.now())
        self.assertIn('ab', view.toPlainText())
        window.receive(index, b'\x08', datetime.now())
        self.assertIn('ab', view.toPlainText(), 'positioning_seen 后 \\x08 不得擦除历史行')
        self.assertIn('ab', self.rx_text(s))
        # 控制字符仍从显示文本剔除；HEX 呈现用的 raw 字节不变。
        self.assertNotIn('\x08', view.toPlainText())
        self.assertNotIn('\x08', self.rx_text(s))
        raw_records = [r for r in s['records'] if r['tag'] == 'RX' and r['raw'] == b'\x08']
        self.assertTrue(raw_records)

    def test_g2_del_marker_after_positioning_does_not_erase_history(self):
        window = self.make_window()
        index, s = self.open_session(window, service_device='proc://cmd')
        view = window.views[index]
        window.receive(index, KEYSTROKE_B, datetime.now())
        window.receive(index, b'\x7f', datetime.now())
        self.assertIn('ab', view.toPlainText())

    def test_g2_repro_2_2_backspace_overwrite_frame_appends(self):
        """repro §2.2 真实退格差分帧（t15 R2 伴随钉住）：行 "ab" 收到退格，
        ConPTY 回传 CUP+两空格+CUP 的空格覆盖帧（帧内无 \\x08）。

        方案 a 现状正确行为：既有行保留、两个空格按追加渲染、不崩溃；
        帧内 CUP 置位 positioning_seen（此后到达的 \\x08 才由守卫挡住）。
        """
        window = self.make_window()
        index, s = self.open_session(window, service_device='proc://cmd')
        view = window.views[index]
        window.receive(index, KEYSTROKE_B, datetime.now())
        self.assertIn('ab', view.toPlainText())
        window.receive(index, BACKSPACE_FRAME_AB, datetime.now())  # 不得抛异常
        self.assertIn('ab', view.toPlainText(), '空格覆盖帧不得影响既有行')
        self.assertNotIn('\x1b', view.toPlainText())
        rx_records = [r for r in s['records'] if r['tag'] == 'RX']
        self.assertEqual(rx_records[-1]['text'], '  ', '两个空格按追加渲染为独立 RX 记录')
        self.assertTrue(view.toPlainText().endswith('  '), '两空格实际进入视图尾部')
        self.assertTrue(s['ansi'].positioning_seen, '帧内 CUP 置位 §4.1 标记')

    # ---- G3 COM 回归 ------------------------------------------------------

    def test_g3_echo_backspace_without_positioning_still_erases(self):
        """无定位序列的逐字符回显擦除保持现状（不回归）。"""
        window = self.make_window()
        index, s = self.open_session(window, port='COM_FAKE')
        view = window.views[index]
        window.receive(index, b'ab', datetime.now())
        self.assertIn('ab', view.toPlainText())
        window.receive(index, b'\x08', datetime.now())
        self.assertNotIn('ab', view.toPlainText())
        self.assertIn('a', view.toPlainText())
        self.assertEqual(self.rx_text(s), 'a')

    # ---- G4 降级 ----------------------------------------------------------

    def test_g4_multiline_screen_diff_appends_without_crash(self):
        """非打字类多行 CUP/EL/ED 屏幕差分：不崩溃、照常追加、控制字符不显示。"""
        window = self.make_window()
        index, s = self.open_session(window, service_device='proc://cmd')
        view = window.views[index]
        stream = (b'\x1b[2J\x1b[H'                          # 清屏 + 归位（ED）
                  b'\x1b[1;1H banner \x1b[K'                # 行定位 + EL
                  b'\x1b[3;1H line one\nline two\x1b[J'     # 跨行定位 + ED
                  b'\x1b[999;999H\x1b[?25l\x1b[?25h')       # 越界定位 + 光标显隐
        window.receive(index, stream, datetime.now())       # 不得抛异常
        text = view.toPlainText()
        self.assertIn('banner', text)
        self.assertIn('line one', text)
        self.assertIn('line two', text)
        self.assertNotIn('\x1b', text)


if __name__ == '__main__':
    unittest.main()
