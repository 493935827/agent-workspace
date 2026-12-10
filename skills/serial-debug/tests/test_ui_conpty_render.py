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

G5 收敛渲染（2026-12-03 增量，用户报障「回格之后无法正常显示」驱动）：
方案 a 的追加式渲染对 PSReadLine 打字帧（光标隐藏/显示 ?25l..?25h 成对包裹
的整行重写）逐帧追加，每个按键把整行再叠一遍、退格后旧行残留——日志视图
无法正常显示。增量：AnsiLogParser 识别活行帧（line_frames 列表，含跨 feed
分包聚合与一次 feed 闭合多个帧的连击合并），GUI 对「纯打字块」做输入行
槽位**原地替换**（方案 b 最小落地）：块内可含多个帧（终态取最后一帧），
帧被传输拆断的悬挂文本按已知最优状态渲染、闭合后收敛；混有帧外文本的
块降级为普通追加并清掉悬挂状态。直发/HEX/暂停/持续日志/rebuild 语义保持。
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

# 2026-12-03 真实捕获（%TEMP%\serial_repro\bs_display\capture_three_views.py，
# proc://powershell + PSReadLine，connect --backspace-mode auto 发 \x7f）：
# 打字帧与退格帧均以光标隐藏/显示（?25l..?25h）成对包裹，帧内为
# 「CUP + SGR + 整行重写(+补位空格) + CUP」。退格帧的重写文本 = 删除后的
# 行 + 一个补位空格（擦除被删单元格）。逐字节照抄：
FRAME_Z = b'\x1b[?25l\x1b[2;48H\x1b[93mz\x1b[39;49m\x1b[0m\x1b[2;49H\x1b[?25h'
FRAME_ZQ = b'\x1b[?25l\x1b[2;48H\x1b[93mzq\x1b[39;49m\x1b[0m\x1b[2;50H\x1b[?25h'
FRAME_BS_Z = b'\x1b[?25l\x1b[2;48H\x1b[93mz\x1b[39;49m \x1b[0m\x1b[2;49H\x1b[?25h'
FRAME_BS_EMPTY = b'\x1b[?25l\x1b[2;48H\x1b[39;49m \x1b[0m\x1b[2;48H\x1b[?25h'
PROMPT_X = b'PS D:\\x> '
PROMPT_Y = b'PS D:\\y> '

# append_record 的行首标签前缀 f"{'RX':<5}  "（RX + 5 个空格）；视图全文断言
# 需要剥掉它与时间戳前缀（见 rx_view）。
RX_PREFIX = 'RX     '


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


class LiveFrameTests(unittest.TestCase):
    """活行帧识别（G5 收敛渲染的解析器侧）：?25l..?25h 包裹、含文本、无换行。"""

    def feed(self, *chunks):
        parser = AnsiLogParser()
        for chunk in chunks:
            parser.feed(chunk.decode('utf-8') if isinstance(chunk, bytes) else chunk)
        return parser

    def frame_texts(self, parser):
        frames, _, _ = parser.consume_line_frames()
        return [''.join(value for value, _ in spans) for spans in frames]

    def test_frame_detected_with_styled_spans(self):
        parser = self.feed(FRAME_Z)
        frames, _, _ = parser.consume_line_frames()
        self.assertEqual(len(frames), 1)
        self.assertEqual(''.join(value for value, _ in frames[0]), 'z')
        self.assertEqual(frames[0][0][1][0], '#ffff00', '帧内 SGR 应进入活行帧样式')

    def test_frame_base_and_cursor_capture_first_and_last_cup(self):
        """折行判定要两个定位：基行取帧首个 CUP，光标取帧末个 CUP。

        真实 PSReadLine 帧会在重绘起点前先重画窗口提示符（帧内两个 CUP），
        只看其中一个会把基行取成光标行、永远判不出折行。折行判定用两者的
        行号差（收尾 CUP 折到下一行 = 软换行），容量按光标列反推。
        """
        parser = self.feed(PROMPT_X, FRAME_Z, FRAME_ZQ)
        _, bases, cursors = parser.consume_line_frames()
        self.assertEqual(bases, [(2, 48), (2, 48)])
        self.assertEqual(cursors, [(2, 49), (2, 50)])
        # 真实捕获形状：文本跨折行点连续排布（无中间 CUP），收尾 CUP 折到
        # 下一行——基行仍是首个 CUP，光标仍是末个 CUP。
        frame = (b'\x1b[?25l\x1b[30;56H\x1b[93m' + b'x' * 65 + b'\x1b[39;49m'
                 b'\x1b[0m\x1b[31;20H\x1b[?25h')
        parser = self.feed(frame)
        _, bases, cursors = parser.consume_line_frames()
        self.assertEqual(bases, [(30, 56)], '基行 = 首个 CUP 的行')
        self.assertEqual(cursors, [(31, 20)], '光标 = 收尾 CUP（已折到下一行）')

    def test_consecutive_frames_and_exhaustion(self):
        parser = self.feed(FRAME_Z)
        self.assertEqual(self.frame_texts(parser), ['z'])
        parser.feed(FRAME_ZQ.decode('utf-8'))
        self.assertEqual(self.frame_texts(parser), ['zq'])
        self.assertEqual(self.frame_texts(parser), [], '帧信号一次性消费')

    def test_multiple_frames_in_one_feed(self):
        self.assertEqual(self.frame_texts(self.feed(FRAME_Z + FRAME_ZQ)), ['z', 'zq'],
                         '一次 feed 闭合的多个帧按序各自成帧（连击合并）')

    def test_plain_stream_no_frame(self):
        self.assertEqual(self.frame_texts(self.feed('hello\r\nworld')), [])

    def test_bracketless_diff_no_frame(self):
        self.assertEqual(self.frame_texts(self.feed(BACKSPACE_FRAME_AB)), [],
                         '无 ?25l..?25h 包裹的旧式退格差分帧不是活行帧')

    def test_empty_bracket_no_frame(self):
        self.assertEqual(self.frame_texts(self.feed(b'\x1b[?25l\x1b[2;48H\x1b[?25h')), [],
                         '无文本的成对包裹不构成活行帧')

    def test_crlf_inside_bracket_discards(self):
        self.assertEqual(self.frame_texts(self.feed(b'\x1b[?25l\x1b[2;50H\r\n\x1b[?25h')), [],
                         '帧内出现换行（回车提交/输出）即废弃，不是打字帧')

    def test_split_frame_accumulates_across_feeds(self):
        parser = self.feed(b'\x1b[?25l\x1b[2;48H\x1b[93mz')
        self.assertEqual(parser.pending_live_text(), 'z', '未闭合的悬挂文本可查询')
        self.assertEqual(self.frame_texts(parser), [])
        parser.feed(b'q\x1b[39;49m\x1b[0m\x1b[2;50H\x1b[?25h'.decode('utf-8'))
        self.assertEqual(self.frame_texts(parser), ['zq'], '跨 feed 分包应聚合出完整帧')
        self.assertEqual(parser.pending_live_text(), '')

    def test_cursor_show_without_hide_no_frame(self):
        self.assertEqual(self.frame_texts(self.feed(b'\x1b[2;48Hz\x1b[?25h')), [],
                         '无 ?25l 开头的 ?25h 不是活行帧闭合')

    def test_reset_clears_pending_frame(self):
        parser = self.feed(FRAME_Z)
        parser.reset()
        self.assertEqual(self.frame_texts(parser), [])
        self.assertEqual(parser.pending_live_text(), '')

    def test_discard_live_drops_pending_state(self):
        parser = self.feed(b'\x1b[?25l\x1b[2;48H\x1b[93mz')
        parser.discard_live()
        parser.feed(b'q\x1b[39;49m\x1b[0m\x1b[2;50H\x1b[?25h'.decode('utf-8'))
        self.assertEqual(self.frame_texts(parser), [],
                         '降级清掉悬挂状态后，孤儿 ?25h 不再闭合成帧')

    def test_spans_output_unchanged_for_frames(self):
        parser = AnsiLogParser()
        spans = parser.feed(FRAME_ZQ.decode('utf-8'))
        self.assertEqual([value for value, _ in spans], ['zq'],
                         'spans 文本输出契约不变（活行帧检测只是旁路信号）')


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

    def rx_view(self, window, index):
        """重放为「仅 RX、无时间戳」并剥掉行首标签前缀后的视图正文。

        SYS 引导行与时间戳前缀使视图全文无法逐字比对，而收敛语义只关心 RX
        内容行。活渲染路径先按原样断言（endswith / 包含），再经本助手重放
        records（rebuild_view，records 是显示的唯一事实源）做精确断言。
        """
        s = window.sessions[index]
        s['options']['timestamps'] = False
        s['options']['tags'] = ['RX']
        window.rebuild_view(index)
        lines = window.views[index].toPlainText().split('\n')
        return '\n'.join(line[len(RX_PREFIX):] if line.startswith(RX_PREFIX) else line
                         for line in lines)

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
        # 控制字符仍从显示文本剔除；HEX 呈现仍保留控制字节的 raw 审计（见
        # test_g5_control_only_chunk_keeps_raw_in_hex_mode）。纯控制批次不再
        # 追加空记录，视图中也无字符可擦除。
        self.assertNotIn('\x08', view.toPlainText())
        self.assertNotIn('\x08', self.rx_text(s))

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

    # ---- G5 收敛渲染（活行帧槽位替换） ------------------------------------

    def test_g5_typing_converges_to_single_line(self):
        """逐键整行重写帧必须收敛为一行，不得逐帧叠加（用户报障主诉）。"""
        window = self.make_window()
        index, s = self.open_session(window, service_device='proc://powershell')
        view = window.views[index]
        window.receive(index, PROMPT_X, datetime.now())
        window.receive(index, FRAME_Z, datetime.now())
        window.receive(index, FRAME_ZQ, datetime.now())
        self.assertTrue(view.toPlainText().endswith(RX_PREFIX + 'PS D:\\x> zq'),
                        '活渲染：输入行恰为提示符+zq（追加式会得到 zzq）')
        rx = [r['text'] for r in s['records'] if r['tag'] == 'RX']
        self.assertEqual(rx, ['PS D:\\x> ', 'zq'],
                         '打字帧应收敛为单个输入行记录（槽位替换，不追加）')
        self.assertEqual(self.rx_view(window, index), 'PS D:\\x> zq')

    def test_g5_backspace_converges_and_removes_old_line(self):
        """退格帧（重写=删除后的行+补位空格）应让旧显示消失——旧行残留即本缺陷。"""
        window = self.make_window()
        index, s = self.open_session(window, service_device='proc://powershell')
        view = window.views[index]
        for chunk in (PROMPT_X, FRAME_Z, FRAME_ZQ, FRAME_BS_Z):
            window.receive(index, chunk, datetime.now())
        text = view.toPlainText()
        self.assertTrue(text.endswith(RX_PREFIX + 'PS D:\\x> z '),
                        '退格帧应把输入行原地改写为 z+补位空格')
        self.assertNotIn('zq', text,
                         '退格后旧整行不得残留（这正是用户看到的不正常显示）')
        window.receive(index, FRAME_BS_EMPTY, datetime.now())
        rx = [r['text'] for r in s['records'] if r['tag'] == 'RX']
        self.assertEqual(rx, ['PS D:\\x> ', ' '],
                         '整个打字/退格过程始终只有两个 RX 记录（不叠加）')
        self.assertTrue(view.toPlainText().endswith(RX_PREFIX + 'PS D:\\x>  '))
        self.assertEqual(self.rx_view(window, index), 'PS D:\\x>  ')

    def test_g5_enter_finalizes_slot_then_new_line_opens(self):
        """回车（帧内换行）关闭槽位：提交行定稿，输出/新提示符追加，下次打字开新槽。"""
        window = self.make_window()
        index, s = self.open_session(window, service_device='proc://powershell')
        view = window.views[index]
        for chunk in (PROMPT_X, FRAME_Z, FRAME_ZQ, FRAME_BS_Z, FRAME_BS_EMPTY):
            window.receive(index, chunk, datetime.now())
        window.receive(index, b'\r\n', datetime.now())
        window.receive(index, PROMPT_Y, datetime.now())
        window.receive(index, FRAME_Z, datetime.now())
        rx = [r['text'] for r in s['records'] if r['tag'] == 'RX']
        self.assertEqual(rx, ['PS D:\\x> ', ' ', '\n', 'PS D:\\y> ', 'z'],
                         '槽位生命周期：定稿→换行记录→新提示符→新槽位')
        self.assertTrue(view.toPlainText().endswith(RX_PREFIX + 'PS D:\\y> z'),
                        '新提示符与新一轮打字应各起一行')
        self.assertEqual(self.rx_view(window, index), 'PS D:\\x>  \nPS D:\\y> z',
                         '旧输入行定稿后不再被后续帧改写')

    def test_g5_split_frame_converges_across_chunks(self):
        """帧被传输拆断（分包）：只呈现已收到的完整帧，闭合后原地收敛、不叠加。

        帧内文本分片未闭合时不进槽位——否则同一帧余下的文本分片只能另开
        新槽追加（长按连发/分片时整行重写退化成逐段叠加）。
        """
        window = self.make_window()
        index, s = self.open_session(window, service_device='proc://powershell')
        view = window.views[index]
        window.receive(index, PROMPT_X, datetime.now())
        window.receive(index, b'\x1b[?25l\x1b[2;48H\x1b[93mz', datetime.now())
        after_open = view.toPlainText()
        self.assertTrue(after_open.endswith(RX_PREFIX + 'PS D:\\x> '),
                        '未闭合帧的文本不得提前占用输入行槽位')
        rx = [r['text'] for r in s['records'] if r['tag'] == 'RX']
        self.assertEqual(rx, ['PS D:\\x> '], '帧内分片不产生记录')
        window.receive(index, b'q\x1b[39;49m\x1b[0m\x1b[2;50H\x1b[?25h', datetime.now())
        self.assertTrue(view.toPlainText().endswith(RX_PREFIX + 'PS D:\\x> zq'),
                        '闭合后整帧原地呈现（跨分片收全，不叠加）')
        rx = [r['text'] for r in s['records'] if r['tag'] == 'RX']
        self.assertEqual(rx, ['PS D:\\x> ', 'zq'])
        window.receive(index, FRAME_BS_Z, datetime.now())
        self.assertEqual(self.rx_view(window, index), 'PS D:\\x> z ')

    def test_g5_frame_split_inside_control_sequence_converges(self):
        """帧内控制序列被拆断（?25l 与光标显示被切成两包）：不叠加、不抛异常。

        分片点落在 CSI 内部时，前半包不会闭合帧——若前半包的文本提前进了
        槽位，后半包闭合后只能另起一槽，整行重写退化成逐段叠加。
        """
        window = self.make_window()
        index, s = self.open_session(window, service_device='proc://powershell')
        window.receive(index, PROMPT_X, datetime.now())
        window.receive(index, b'\x1b[?25l\x1b[2;48H\x1b[93mzq\x1b[', datetime.now())
        window.receive(index, b'39;49m\x1b[0m\x1b[2;50H\x1b[?25h', datetime.now())
        rx = [r['text'] for r in s['records'] if r['tag'] == 'RX']
        self.assertEqual(rx, ['PS D:\\x> ', 'zq'], '控制序列拆断也不得叠加')
        self.assertEqual(self.rx_view(window, index), 'PS D:\\x> zq')

    def test_g5_long_press_frames_converge_under_fragmentation(self):
        """长按连发（逐键整行重写）在多包分片下仍收敛为一行（用户报障主诉）。

        真实捕获 %TEMP%\\serial_repro\\longpress\\steps.json：15 个 a 的自动
        连发按「小片」分片重放。修复前该行显示成 'a' + 'aa' + 'aaa'… 逐段
        叠加；修复后全程只有一条输入行记录，末行 = 提示符 + 全部按键。
        """
        window = self.make_window()
        index, s = self.open_session(window, service_device='proc://powershell')
        window.receive(index, PROMPT_X, datetime.now())
        keys = b''
        for count in range(1, 16):
            keys += (b'\x1b[?25l\x1b[2;48H\x1b[93m' + b'a' * count
                     + b'\x1b[39;49m\x1b[0m\x1b[2;%dH\x1b[?25h' % (48 + count))
        # 每 3 字节一刀：把每帧的控制序列、文本、光标显示都切碎。
        chunks = [keys[i:i + 3] for i in range(0, len(keys), 3)]
        for chunk in chunks:
            window.receive(index, chunk, datetime.now())
        rx = [r['text'] for r in s['records'] if r['tag'] == 'RX']
        self.assertEqual(rx, ['PS D:\\x> ', 'a' * 15],
                         '分片长按必须收敛为「提示符 + 整行」，不得逐段叠加')
        self.assertEqual(self.rx_view(window, index), 'PS D:\\x> ' + 'a' * 15)

    def test_g5_control_only_chunks_neither_append_nor_finalize(self):
        """帧间纯控制分片（无文本）：不产生空记录、不定稿槽位。

        空记录会把输入行槽位挤离视图尾部，下一次整行重写另开新槽→叠加。
        """
        window = self.make_window()
        index, s = self.open_session(window, service_device='proc://powershell')
        window.receive(index, PROMPT_X, datetime.now())
        window.receive(index, FRAME_Z, datetime.now())
        baseline = [r['text'] for r in s['records'] if r['tag'] == 'RX']
        window.receive(index, b'\x1b[0m', datetime.now())     # 帧间 SGR 分片
        window.receive(index, b'\x1b[', datetime.now())       # 被拆断的 CSI 前缀
        window.receive(index, b'0m', datetime.now())          # 补齐
        self.assertEqual([r['text'] for r in s['records'] if r['tag'] == 'RX'], baseline,
                         '纯控制分片不得产生空 RX 记录')
        self.assertIsNotNone(s.get('live_line_record'), '控制分片不得定稿输入行槽位')
        window.receive(index, FRAME_ZQ, datetime.now())
        self.assertEqual(self.rx_view(window, index), 'PS D:\\x> zq',
                         '夹控制分片后的打字帧仍原地替换同一输入行')

    def test_g5_control_only_chunk_keeps_raw_in_hex_mode(self):
        """HEX 呈现下纯控制分片仍留 raw 审计记录（raw 模式按字节显示）。"""
        window = self.make_window()
        index, s = self.open_session(window, service_device='proc://powershell')
        s['options']['display_mode'] = 'HEX'
        window.receive(index, PROMPT_X, datetime.now())
        window.receive(index, b'\x1b[', datetime.now())
        rx = [r for r in s['records'] if r['tag'] == 'RX']
        self.assertEqual(rx[-1]['text'], '')
        self.assertEqual(rx[-1]['raw'], b'\x1b[', 'HEX 下控制字节必须可审计')

    def test_g5_multi_frame_chunk_converges_to_last(self):
        """多个按键帧合并到同一块（读合并/连击）：终态取最后一帧，不逐帧叠加。"""
        window = self.make_window()
        index, s = self.open_session(window, service_device='proc://powershell')
        view = window.views[index]
        window.receive(index, PROMPT_X, datetime.now())
        window.receive(index, FRAME_Z + FRAME_ZQ, datetime.now())
        self.assertNotIn('zzq', view.toPlainText(), '合并帧不得按追加式串接')
        self.assertTrue(view.toPlainText().endswith(RX_PREFIX + 'PS D:\\x> zq'))
        rx = [r['text'] for r in s['records'] if r['tag'] == 'RX']
        self.assertEqual(rx, ['PS D:\\x> ', 'zq'])
        window.receive(index, FRAME_BS_Z, datetime.now())
        self.assertEqual(self.rx_view(window, index), 'PS D:\\x> z ')

    def test_g5_mixed_chunk_degrades_to_append(self):
        """一包混入提示符与打字帧（块粒度不一致）时降级为追加，不吞文本。"""
        window = self.make_window()
        index, s = self.open_session(window, service_device='proc://powershell')
        view = window.views[index]
        window.receive(index, PROMPT_X + FRAME_Z, datetime.now())  # 不得抛异常
        self.assertIn('PS D:\\x> ', view.toPlainText())
        self.assertIn('z', view.toPlainText())
        window.receive(index, FRAME_ZQ, datetime.now())
        self.assertIn('zq', view.toPlainText(), '降级后后续帧照常渲染')

    def test_g5_hex_mode_updates_records_without_view_surgery(self):
        """HEX 模式下活行帧只更新 records（raw 呈现由既有路径负责），不碰视图。"""
        window = self.make_window()
        index, s = self.open_session(window, service_device='proc://powershell')
        s['options']['display_mode'] = 'HEX'
        for chunk in (PROMPT_X, FRAME_Z, FRAME_ZQ):
            window.receive(index, chunk, datetime.now())  # 不得抛异常
        slot = s.get('live_line_record')
        self.assertIsNotNone(slot)
        self.assertEqual(slot['text'], 'zq', 'HEX 下 records 仍按帧收敛更新')

    def test_g5_paused_updates_records_and_rebuild_converges(self):
        """暂停时只更新 records；恢复（rebuild_view 重放）后视图收敛、不叠加。"""
        window = self.make_window()
        index, s = self.open_session(window, service_device='proc://powershell')
        view = window.views[index]
        before = view.toPlainText()
        s['options']['paused'] = True
        for chunk in (PROMPT_X, FRAME_Z, FRAME_ZQ, FRAME_BS_Z):
            window.receive(index, chunk, datetime.now())
        self.assertEqual(view.toPlainText(), before, '暂停期间视图不渲染')
        s['options']['paused'] = False
        self.assertEqual(self.rx_view(window, index), 'PS D:\\x> z ',
                         '重放 records 后视图应收敛为替换后的输入行')
        self.assertEqual([r['text'] for r in s['records'] if r['tag'] == 'RX'],
                         ['PS D:\\x> ', 'z '])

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

    # ---- G6 软换行（输入超过屏幕宽度）-------------------------------------

    def wrap_frames(self, text, base_row=29, prompt_col=20, width=30, prompt='> '):
        """按 2026-12-12 真实捕获的帧语法逐键生成整行重写帧。

        捕获（120 列 ConPTY + PSReadLine，输入 138 字符的
        `Write-Output ('--…')`）：每次按键一个帧，`?25l` + CUP 到基行行首 +
        整行重写 + CUP 到新光标列 + `?25h`。关键事实：重绘文本**跨折行点
        连续排布、没有折行边界的中间 CUP**（终端自己折行），光标越过屏幕
        宽度后收尾 CUP 落到基行的下一行。这里在 30 列窄屏上逐键照抄。
        返回 (帧字节流, 各帧光标)。
        """
        chunks, cursors = [], []
        start = prompt_col - 1               # 行首在 0 起屏幕偏移里的位置
        for index in range(1, len(text) + 1):
            line = prompt + text[:index]
            offset = start + len(line)       # 光标 0 起屏幕偏移（紧跟末字符）
            column, row = offset % width, base_row + offset // width
            frame = (b'\x1b[?25l\x1b[%d;%dH\x1b[93m' % (base_row, prompt_col)
                     + line.encode('utf-8') + b'\x1b[39;49m\x1b[0m')
            frame += b'\x1b[%d;%dH\x1b[?25h' % (row, column + 1)
            chunks.append(frame)
            cursors.append((row, column + 1))
        return b''.join(chunks), cursors

    def frame_chunks(self, stream):
        """按 `?25h` 收尾帧边界重新切分生成流（帧内再分片用）。"""
        parts = stream.split(b'\x1b[?25h')
        return [part + b'\x1b[?25h' for part in parts[:-1]]

    def test_g6_wrapped_input_splits_at_the_screen_edge(self):
        """输入超过一屏宽度：输入行折成两行，续写行从一列开始（用户报障）。

        30 列屏上提示符占第 20–21 列：基行放得下 9 个 x（第 10 个起溢出）。
        修复前：折行后的整行重写把「本行全部已键入字符」原样当可见文本，
        输入行的行首/行尾堆出成串作废的中间态；修复后基行只剩一屏内容、
        其余折到续写行（容量按光标列反推 = 11，真实捕获 65 同款算式）。
        """
        window = self.make_window()
        index, s = self.open_session(window, service_device='proc://powershell')
        text = 'x' * 40          # 提示符 2 + 文本 40 > 30（测试用窄屏宽度）
        stream, cursors = self.wrap_frames(text, width=30)
        # 按帧边界分片（帧内再用 7 字节一刀）：真实传输的切点不会落进单个
        # 帧的中部，但解码器可能拿到半帧，两种都要收敛。
        for frame in self.frame_chunks(stream):
            for start in range(0, len(frame), 7):
                window.receive(index, frame[start:start + 7], datetime.now())
        rx = [r['text'] for r in s['records'] if r['tag'] == 'RX']
        self.assertEqual(rx, ['> ' + 'x' * 9 + '\n' + 'x' * 31],
                         '折行后基行只显示一屏内容，其余折到续写行')
        self.assertEqual(self.rx_view(window, index), '> ' + 'x' * 9 + '\n' + 'x' * 31)

    def test_g6_backspace_back_into_the_base_row_undoes_the_wrap(self):
        """折行后逐键退格、光标回到基行：续写行消失，输入行回到单行。"""
        window = self.make_window()
        index, s = self.open_session(window, service_device='proc://powershell')
        window.receive(index, self.wrap_frames('x' * 12, width=30)[0], datetime.now())
        self.assertIn('\n', s['records'][-1]['text'], '先折行')
        # 退格帧（真实语法）：整行重写为「删除后的行 + 补位空格」，光标停在
        # 被删字符的位置（补位空格上）。从 12 个 x 退到 8 个：光标回到基行。
        backspaces = b''
        for count in range(12, 8, -1):
            line = b'> ' + b'x' * (count - 1)
            cursor_offset = 19 + count + 1            # 光标 0 起（停在补位格上）
            backspaces += (b'\x1b[?25l\x1b[29;20H\x1b[93m' + line + b' \x1b[39;49m\x1b[0m'
                           b'\x1b[%d;%dH\x1b[?25h' % (29 + cursor_offset // 30,
                                                      cursor_offset % 30 + 1))
        window.receive(index, backspaces, datetime.now())
        rx = [r['text'] for r in s['records'] if r['tag'] == 'RX']
        self.assertEqual(rx, ['> ' + 'x' * 8 + ' '],
                         '光标回到基行即撤销续写行（补位空格按 G5 语义保留）')
        self.assertEqual(self.rx_view(window, index), '> ' + 'x' * 8 + ' ')

    def test_g6_cursor_wrap_without_text_spill_renders_single_line(self):
        """光标折到下一行但文本恰放满基行（第 9 个 x）：不拆行、不误判。"""
        window = self.make_window()
        index, s = self.open_session(window, service_device='proc://powershell')
        stream, _ = self.wrap_frames('x' * 9, width=30)
        window.receive(index, stream, datetime.now())
        rx = [r['text'] for r in s['records'] if r['tag'] == 'RX']
        self.assertEqual(rx, ['> ' + 'x' * 9],
                         '文本仍在基行上（光标折行但无溢出字符）时保持单行')
        self.assertIsNone(s.get('live_line_capacity'), '没有真实溢出不得缓存容量')

    def test_g6_unwrapped_input_keeps_single_slot(self):
        """折行判定用的 CUP 可往返：同一行上普通输入不受影响、不折行。"""
        window = self.make_window()
        index, s = self.open_session(window, service_device='proc://powershell')
        stream, cursors = self.wrap_frames('abcdefgh', width=30)
        window.receive(index, stream, datetime.now())
        rx = [r['text'] for r in s['records'] if r['tag'] == 'RX']
        self.assertEqual(rx, ['> abcdefgh'])
        self.assertIsNone(s.get('live_line_capacity'), '未折行的行不缓存容量')


class WrappedUnitTests(unittest.TestCase):
    """软换行的纯函数面：折行判定（基行/光标行号差）。"""

    def test_cursor_wrapped_only_when_base_row_known(self):
        from serial_gui_qt import Workbench
        s = {}
        self.assertFalse(Workbench.live_cursor_wrapped(s, (30, 5)),
                         '基行未知时不折行（无 CUP 行号的设备保持原样）')
        s['live_line_base_row'] = 29
        self.assertTrue(Workbench.live_cursor_wrapped(s, (30, 5)))
        self.assertFalse(Workbench.live_cursor_wrapped(s, (29, 120)))
        self.assertFalse(Workbench.live_cursor_wrapped(s, None))


if __name__ == '__main__':
    unittest.main()
