"""GUI 对话框与交互动作回归：补齐 2026-12-21 覆盖率实测（65%）的主要缺口。

缺口集中在两类（coverage --branch 实测 serial_gui_qt.py）：
1. 对话框族——带内联校验的嵌套 accept()（连接设置/共享服务/终端桥/条件提醒/
   宏编辑）与设置类对话框的应用路径（时间戳与文件/搜索选项/布局模块）；
2. 交互动作——逐行宏 run_commands/macro_step/ack/stop、暂停、快照、持续日志、
   发送历史与 HEX、ServiceWorker 事件泵与 proc:// 附着/接管失败分支、
   _app_dir 冻结三态、restore_settings 往返与损坏配置、detect/poll_ports 边缘分支。

手法：DialogDriver patch QDialog.exec 拦截弹窗（不进模态事件循环），prepare 回调
定制控件后 emit button box 的 accepted——挂在该信号上的嵌套 accept() 校验失败时
不调用 d.accept()，result() 保持 0，post-exec 块不执行，与真实模态行为一致
（2026-12-21 探针实证：坏波特率保持 115200，好波特率写入 9600）。
"""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import base64
import queue
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

try:
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
        QDialogButtonBox, QLabel, QLineEdit, QPlainTextEdit)
    import serial_gui_qt as GUI
    from serial_gui_qt import ServiceWorker, Workbench, _app_dir
    from serial_common import AlertMonitor
    from serial_service_client import RemoteError
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


def dispose_window(window):
    """Destroy a Workbench inside a long-lived QApplication (see test_ui_style)."""
    window.close()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


class FakeWorker:
    """Just enough worker surface for write_payload / run_commands / stop_macro."""

    def __init__(self):
        self.commands = queue.Queue(maxsize=256)
        self.stopped = threading.Event()


class FakeSerialPort:
    """serial.Serial stand-in：SerialWorker.run() 主循环够用的最小面。"""

    def __init__(self, *args, **kwargs):
        self.closed = False
        self.written = []

    def write(self, data):
        self.written.append(bytes(data))
        return len(data)

    def read(self, size=1):
        return b''

    @property
    def in_waiting(self):
        return 0

    def close(self):
        self.closed = True

    def apply_settings(self, settings):
        pass


class ScriptedClient:
    """ServiceClient stand-in with scriptable call outcomes (runs in worker threads)."""

    def __init__(self, connected=True, takeover_error=None):
        self.actions = []
        self.connected = connected
        self.takeover_error = takeover_error
        self.events = queue.Queue()
        self.gaps = 0
        self.closed = False

    def subscribe(self):
        pass

    def call(self, action, **params):
        self.actions.append(action)
        if action == 'serial.open':
            if self.connected:
                return {'connected': True, 'owner': 'agent'}
            return {'connected': False, 'error': 'released'}
        if action == 'status':
            return {'connected': self.connected}
        if action == 'agent.takeover':
            if self.takeover_error:
                raise RemoteError('busy', 'Device transition in progress')
            return {'owner': 'human'}
        raise RemoteError('unknown_action', action)

    def next_event(self, timeout=0):
        return self.events.get(timeout=timeout)

    def close(self):
        self.closed = True


class FakeShellWorker:
    """ShellBridgeStartWorker stand-in：记录构造参数，不真拉起桥。"""

    instances = []

    def __init__(self, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs
        self.started = False
        FakeShellWorker.instances.append(self)

    def start(self):
        self.started = True


class DialogDriver:
    """拦截 QDialog.exec：记录弹窗、执行 prepare(dialog) 后触发 OK 按钮。

    emit 的是 button box 的 accepted 信号：带内联校验的对话框在该信号上挂着
    嵌套 accept()，校验失败时不调用 d.accept()，result() 保持 0，post-exec
    块不执行；未重接信号的对话框由默认连接 dialog.accept 收尾。
    """

    def __init__(self, prepare=None):
        self.prepare = prepare
        self.dialogs = []
        self._patch = None

    def _exec(self, dialog):
        self.dialogs.append(dialog)
        if self.prepare:
            self.prepare(dialog)
            box = dialog.findChild(QDialogButtonBox)
            if box is not None:
                box.accepted.emit()
        return dialog.result()

    def __enter__(self):
        driver = self
        def fake_exec(dialog):
            # 必须是普通函数（描述符）：shiboken 元类把绑定方法当静态属性，
            # 调用 d.exec() 时不会传 dialog（探针实证）。
            return driver._exec(dialog)
        self._patch = mock.patch.object(QDialog, 'exec', fake_exec, create=True)
        self._patch.__enter__()
        return self

    def __exit__(self, *exc_info):
        return self._patch.__exit__(*exc_info)

    @property
    def last(self):
        assert self.dialogs, '没有弹出对话框'
        return self.dialogs[-1]

    def inline_error(self):
        """内联校验错误文本（inline_form_error 的 danger 角色标签）。"""
        for label in self.last.findChildren(QLabel):
            if label.property('role') == 'danger' and not label.isHidden():
                return label.text()
        return None


def drain_kinds(events):
    kinds = []
    while True:
        try:
            _worker, kind, payload, _stamp = events.get_nowait()
        except queue.Empty:
            return kinds
        kinds.append((kind, payload))


def wait_for_kind(events, kind, timeout=2.0):
    seen = []
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            _worker, got, payload, _stamp = events.get(timeout=.1)
        except queue.Empty:
            continue
        seen.append((got, payload))
        if got == kind:
            return seen
    return seen


@unittest.skipUnless(HAVE_QT, 'PySide6 is required for workbench integration tests')
class WorkbenchCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make_window(self, **kwargs):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        kwargs.setdefault('persist', False)
        kwargs.setdefault('settings_path', Path(directory.name) / 'settings.json')
        kwargs.setdefault('port_provider', lambda: [])
        window = Workbench(**kwargs)
        self.addCleanup(dispose_window, window)
        return window

    def connect_fake(self, window, port='COM_FAKE'):
        index = window.create_session(port)
        s = window.sessions[index]
        worker = FakeWorker()
        s['worker'] = worker
        window.workers[worker] = s
        s['state'] = 'connected'
        return index, s, worker


class ConnectionSettingsDialogTests(WorkbenchCase):
    """串口连接设置：校验分支与应用分支。"""

    def test_accept_updates_session_and_title(self):
        window = self.make_window()
        index = window.create_session('COM9')

        def prepare(dialog):
            combos = dialog.findChildren(QComboBox)
            combos[1].setCurrentText('9600')   # port/baud/fmt/flow

        with DialogDriver(prepare):
            window.connection_settings()
        self.assertEqual(window.sessions[index]['baud'], '9600')
        self.assertEqual(window.title.text(), 'COM9')

    def test_invalid_baud_stays_and_shows_inline_error(self):
        window = self.make_window()
        index = window.create_session('COM9')

        def prepare(dialog):
            dialog.findChildren(QComboBox)[1].setCurrentText('abc')

        with DialogDriver(prepare) as driver:
            window.connection_settings()
        self.assertEqual(window.sessions[index]['baud'], '115200')
        self.assertEqual(driver.inline_error(), '请输入串口及正整数波特率')

    def test_duplicate_port_rejected(self):
        window = self.make_window()
        window.create_session('COM9')
        window.create_session('COM2')          # active → 1

        def prepare(dialog):
            dialog.findChildren(QComboBox)[0].setCurrentText('COM9')

        with DialogDriver(prepare) as driver:
            window.connection_settings()
        self.assertEqual(driver.inline_error(), '该串口已有会话')
        self.assertEqual(window.sessions[window.active]['port'], 'COM2')

    def test_toggle_connection_without_port_opens_settings(self):
        window = self.make_window()
        with DialogDriver() as driver:
            window.toggle_connection()
        self.assertEqual(len(driver.dialogs), 1)
        self.assertEqual(window.sessions[0]['port'], '')
        self.assertIsNone(window.sessions[0].get('worker'))


class ConnectServiceDialogTests(WorkbenchCase):
    """连接共享服务对话框：会话创建与 proc:// 波特率豁免。"""

    def make_window(self, **kwargs):
        client = ScriptedClient()
        kwargs.setdefault('service_client_factory', lambda host, port: client)
        self.client = client
        return super().make_window(**kwargs)

    def test_accept_creates_service_session_and_connects(self):
        window = self.make_window()

        def prepare(dialog):
            combos = dialog.findChildren(QComboBox)
            combos[0].setCurrentText('COM8')
            combos[1].setCurrentText('9600')

        with DialogDriver(prepare):
            window.connect_service_dialog()
        s = window.sessions[-1]
        self.assertEqual(s['port'], 'service:127.0.0.1:8889/COM8')
        self.assertEqual(s['service'], dict(host='127.0.0.1', control=8889,
                                            device='COM8', baud='9600'))
        worker = s.get('worker')
        self.assertIsNotNone(worker)
        window.disconnect_session(s)
        worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertTrue(self.client.closed)

    def test_proc_endpoint_skips_baud_validation(self):
        window = self.make_window()

        def prepare(dialog):
            dialog.findChildren(QComboBox)[0].setCurrentText('proc://powershell')
            dialog.findChildren(QComboBox)[1].setCurrentText('abc')

        with DialogDriver(prepare) as driver:
            window.connect_service_dialog()
        s = window.sessions[-1]
        self.assertIsNone(driver.inline_error())
        self.assertEqual(s['service']['device'], 'proc://powershell')
        worker = s.get('worker')
        self.assertIsNotNone(worker)
        window.disconnect_session(s)
        worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertIn('status', self.client.actions)
        self.assertNotIn('serial.open', self.client.actions)

    def test_invalid_baud_for_serial_target_rejected(self):
        window = self.make_window()

        def prepare(dialog):
            dialog.findChildren(QComboBox)[0].setCurrentText('COM8')
            dialog.findChildren(QComboBox)[1].setCurrentText('abc')

        with DialogDriver(prepare) as driver:
            window.connect_service_dialog()
        self.assertEqual(driver.inline_error(), '请填写目标串口和正整数波特率')
        self.assertEqual(len(window.sessions), 1)


class StartShellDialogTests(WorkbenchCase):
    """启动共享终端桥对话框：预设/端口校验与 worker 拉起。"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        FakeShellWorker.instances = []

    def line_edits(self, dialog):
        # 可编辑预设组合框自带一个内嵌 QLineEdit，只取对话框直接子级的前三个：
        # 共享 TCP / 控制 / 工作目录（本地 gdb 桥字段追加在其后的 gdb elf/ANDES_ROOT）。
        return [le for le in dialog.findChildren(QLineEdit) if le.parent() is dialog][:3]

    def test_rejects_same_ports(self):
        window = self.make_window()

        def prepare(dialog):
            tcp, control, _cwd = self.line_edits(dialog)
            tcp.setText('8890')
            control.setText('8890')

        with DialogDriver(prepare) as driver:
            window.start_shell_dialog()
        self.assertEqual(driver.inline_error(), '共享端口与控制端口不能相同')
        self.assertFalse(window._shell_start_pending)

    def test_rejects_blank_preset(self):
        window = self.make_window()

        def prepare(dialog):
            dialog.findChildren(QComboBox)[0].setCurrentText('   ')

        with DialogDriver(prepare) as driver:
            window.start_shell_dialog()
        self.assertEqual(driver.inline_error(), '请填写终端预设')

    def test_accept_starts_bridge_worker(self):
        window = self.make_window()

        def prepare(dialog):
            tcp, control, _cwd = self.line_edits(dialog)
            tcp.setText('8890')
            control.setText('8891')

        with mock.patch.object(GUI, 'ShellBridgeStartWorker', FakeShellWorker):
            with DialogDriver(prepare):
                window.start_shell_dialog()
        self.assertTrue(window._shell_start_pending)
        self.assertFalse(window.shell_start.isEnabled())
        self.assertEqual(window.state.text(), '正在启动终端桥…')
        worker, = FakeShellWorker.instances
        self.assertTrue(worker.started)
        self.assertEqual(worker.args[0], 'powershell')
        self.assertTrue(worker.kwargs['conpty'])
        self.assertIn(worker, window.workers)
        self.assertEqual(window.workers[worker], GUI._BRIDGE_SERVICE)


class AlertSettingsDialogTests(WorkbenchCase):
    """条件提醒对话框：保存、校验失败与「测试提醒」预览。"""

    def test_accept_saves_valid_options(self):
        window = self.make_window()
        s = window.sessions[window.active]

        def prepare(dialog):
            dialog.findChildren(QPlainTextEdit)[0].setPlainText('error')
            dialog.findChildren(QLineEdit)[0].setText('10')

        with DialogDriver(prepare):
            window.show_alert_settings()
        self.assertEqual(s['alerts'].options['keywords'], 'error')
        self.assertEqual(s['alerts'].options['seconds'], 10.0)
        self.assertEqual(window.state.text(), '提醒已重新计数')

    def test_invalid_seconds_keeps_dialog_open(self):
        window = self.make_window()
        s = window.sessions[window.active]

        def prepare(dialog):
            dialog.findChildren(QLineEdit)[0].setText('abc')

        with DialogDriver(prepare) as driver:
            window.show_alert_settings()
        self.assertIsNotNone(driver.inline_error())
        self.assertEqual(s['alerts'].options['seconds'], 0.0)

    def test_preview_button_fires_notify(self):
        window = self.make_window()
        s = window.sessions[window.active]

        def prepare(dialog):
            for button in dialog.findChildren(type(window.shell_start)):
                if button.text() == '测试提醒方式':
                    button.click()

        with DialogDriver(prepare):
            window.show_alert_settings()
        self.assertTrue(any(r['tag'] == 'WARN' and '测试提醒' in r['text']
                            for r in s['records']))
        self.assertTrue(window.notice_windows, '弹窗提醒应登记进 notice_windows')
        for box in list(window.notice_windows):
            box.close()

    def test_notify_alerts_appends_warn_record(self):
        window = self.make_window()
        s = window.sessions[window.active]
        options = dict(s['alerts'].options)
        options.update(sound=False, taskbar=False, windows=False, popup=True)
        window.notify_alerts(s, ['关键词命中'], options)
        self.assertTrue(any(r['tag'] == 'WARN' and '关键词命中' in r['text']
                            for r in s['records']))


class FileSettingsDialogTests(WorkbenchCase):
    """时间戳与文件设置：选项应用与目录兜底。"""

    def test_accept_applies_options(self):
        window = self.make_window()
        target = tempfile.mkdtemp()
        self.addCleanup(lambda: None)   # mkdtemp dir left for inspection-free speed

        def prepare(dialog):
            boxes = dialog.findChildren(QCheckBox)
            boxes[2].setChecked(True)       # timestamps/log_timestamp/log_append/log_auto
            dialog.findChildren(QLineEdit)[0].setText(target)

        with DialogDriver(prepare):
            window.show_file_settings()
        o = window.options()
        self.assertTrue(o['log_append'])
        self.assertEqual(o['log_directory'], target)

    def test_blank_directory_falls_back_to_default(self):
        window = self.make_window()

        def prepare(dialog):
            dialog.findChildren(QLineEdit)[0].setText('  ')

        with DialogDriver(prepare):
            window.show_file_settings()
        self.assertEqual(window.options()['log_directory'],
                         str(GUI.DEFAULT_OPTIONS['log_directory']))


class SearchSettingsDialogTests(WorkbenchCase):
    """搜索选项对话框：大小写/全词标志应用。"""

    def test_accept_updates_flags(self):
        window = self.make_window()

        def prepare(dialog):
            for box in dialog.findChildren(QCheckBox):
                if box.text() == '区分大小写':
                    box.setChecked(True)

        with DialogDriver(prepare):
            window.show_search_settings()
        self.assertTrue(window.options()['case'])
        self.assertFalse(window.options()['whole'])


class ModulesDialogTests(WorkbenchCase):
    """布局模块对话框：模块显隐与双侧栏折叠。"""

    def test_accept_applies_visibility(self):
        window = self.make_window()

        def prepare(dialog):
            boxes = dialog.findChildren(QCheckBox)
            boxes[0].setChecked(False)                       # 第一个模块
            for box in boxes:
                if box.text() == '设备栏展开':
                    box.setChecked(False)
                if box.text() == '右侧面板展开':
                    box.setChecked(False)

        with DialogDriver(prepare):
            window.show_modules()
        widget, _title = window.modules[0]
        self.assertFalse(window.inspector.isTabVisible(window.inspector.indexOf(widget)))
        self.assertTrue(window.sidebar_collapsed)
        self.assertTrue(window.inspector_collapsed)


class MacroEditorDialogTests(WorkbenchCase):
    """宏编辑器：新增、重名拒绝与命名保存。"""

    def test_add_macro(self):
        window = self.make_window()

        def prepare(dialog):
            name, desc = dialog.findChildren(QLineEdit)[:2]
            name.setText('ping')
            desc.setText('两连发')
            dialog.findChildren(QPlainTextEdit)[0].setPlainText('help\r\ndelay=100\nversion')

        with DialogDriver(prepare):
            window.edit_macro_dialog(-1)
        self.assertEqual(window.macros[-1], ('ping', '两连发'))
        # QPlainTextEdit 归一化行尾：toPlainText() 返回 \n。
        self.assertEqual(window.named_macros['ping'], 'help\ndelay=100\nversion')
        self.assertEqual(window.macro_list.currentRow(), len(window.macros) - 1)

    def test_duplicate_name_rejected(self):
        window = self.make_window()
        before = [n for n, _ in window.macros]
        window.macros.extend([('ping', ''), ('pong', '')])
        window.named_macros.update(ping='help', pong='version')

        def prepare(dialog):
            dialog.findChildren(QLineEdit)[0].setText('ping')

        with DialogDriver(prepare) as driver:
            window.edit_macro_dialog(1)
        self.assertEqual(driver.inline_error(), '名称不能为空或与其他宏重复')
        self.assertEqual([n for n, _ in window.macros], before + ['ping', 'pong'])

    def test_save_editor_macro_and_duplicate(self):
        window = self.make_window()
        count = len(window.macros)
        window.macro_text.setPlainText('help')
        stub = SimpleNamespace(getText=lambda *a, **k: ('saveme', True))
        with mock.patch.object(GUI, 'QInputDialog', stub):
            window.save_editor_macro()
        self.assertIn('saveme', [n for n, _ in window.macros])
        self.assertEqual(window.named_macros['saveme'], 'help')
        with mock.patch.object(GUI, 'QInputDialog', stub):
            window.save_editor_macro()
        self.assertIn('名称已存在', window._status_error[0])
        self.assertEqual(len(window.macros), count + 1)


class MacroRunTests(WorkbenchCase):
    """逐行宏：执行、确认推进、收尾、忙碌/断开拒绝与停止清队。"""

    def test_run_commands_full_flow(self):
        window = self.make_window()
        index, s, worker = self.connect_fake(window)
        self.assertTrue(window.run_commands('help\r\nversion'))
        self.assertTrue(s['locked'])
        token, payload, shown = worker.commands.get_nowait()
        self.assertIs(token, window.macro_job['token'])
        self.assertEqual(payload, b'help\r')
        self.assertEqual(shown, 'help')
        self.assertEqual(window.macro_progress.text(), '宏：1/2 · COM_FAKE')
        window.macro_ack()
        self.assertEqual(window.macro_job['index'], 1)
        window.macro_step()                       # 真实由定时器触发
        _token, payload, _shown = worker.commands.get_nowait()
        self.assertEqual(payload, b'version\r')
        window.macro_ack()
        window.macro_step()                       # index == len → 收尾
        self.assertIsNone(window.macro_job)
        self.assertFalse(s['locked'])
        self.assertFalse(window.macro_stop.isEnabled())
        self.assertIn('2/2 完成', window.macro_progress.text())

    def test_second_run_rejected_while_busy(self):
        window = self.make_window()
        self.connect_fake(window)
        self.assertTrue(window.run_commands('help'))
        self.assertFalse(window.run_commands('version'))
        self.assertIn('已有宏正在执行', window._status_error[0])
        window.stop_macro()

    def test_disconnected_target_rejected(self):
        window = self.make_window()
        window.create_session('COM_X')
        self.assertFalse(window.run_commands('help'))
        self.assertIn('未连接', window._status_error[0])

    def test_stop_macro_unlocks_and_cancels_queue(self):
        window = self.make_window()
        index, s, worker = self.connect_fake(window)
        self.assertTrue(window.run_commands('help\r\nversion'))
        self.assertEqual(worker.commands.qsize(), 1)
        window.stop_macro()
        self.assertIsNone(window.macro_job)
        self.assertFalse(s['locked'])
        self.assertEqual(worker.commands.qsize(), 0)
        self.assertEqual(window.macro_progress.text(), '宏已停止')

    def test_step_stops_when_target_disconnected(self):
        window = self.make_window()
        index, s, worker = self.connect_fake(window)
        self.assertTrue(window.run_commands('help\r\nversion'))
        s['state'] = 'disconnected'
        window.macro_step()
        self.assertEqual(window.macro_progress.text(), '第 1 行目标已断开，宏已停止')
        self.assertIsNone(window.macro_job)


class PauseSnapshotLoggingTests(WorkbenchCase):
    """暂停、快照与持续日志动作。"""

    def test_toggle_pause_roundtrip(self):
        window = self.make_window()
        window.toggle_pause()
        self.assertTrue(window.paused)
        self.assertTrue(window.pause_tool.isChecked())
        self.assertEqual(window.pause_tool.text(), '恢复接收')
        self.assertTrue(window.options()['paused'])
        window.toggle_pause(False)
        self.assertFalse(window.paused)
        self.assertEqual(window.pause_tool.text(), '暂停接收')

    def test_save_snapshot_writes_records(self):
        window = self.make_window()
        index, s, _worker = self.connect_fake(window)
        s['records'].append(dict(tag='RX', text='hello', stamp=datetime.now(),
                                 spans=[('hello', '')], raw=b'hello'))
        path = Path(window.options()['log_directory']) / 'snap.log'
        self.assertTrue(window.save_snapshot(index, path))
        self.assertIn('hello', path.read_text(encoding='utf-8'))

    def test_save_snapshot_failure_reports(self):
        window = self.make_window()
        index, _s, _worker = self.connect_fake(window)
        blocker = Path(tempfile.mkdtemp()) / 'blocker'
        blocker.write_text('x', encoding='utf-8')
        self.addCleanup(lambda: None)
        self.assertFalse(window.save_snapshot(index, blocker / 'snap.log'))
        self.assertTrue(window._status_error[0].startswith('保存失败'))

    def test_logging_lifecycle_and_reopen_guard(self):
        window = self.make_window()
        index, s, _worker = self.connect_fake(window)
        path = Path(tempfile.mkdtemp()) / 'run.log'
        self.addCleanup(lambda: None)
        self.assertTrue(window.start_logging(path, index))
        self.assertIsNotNone(s['log_file'])
        self.assertEqual(s['log_path'], path.resolve())
        self.assertTrue(window.start_logging(path, index))    # 已在记录 → 早退
        with self.assertRaises(OSError):
            window.open_log_file(path, s['options'])
        stream = s['log_file']
        window.stop_logging(index)
        self.assertIsNone(s['log_file'])
        self.assertTrue(stream.closed)

    def test_toggle_logging_uses_file_dialog(self):
        window = self.make_window()
        target = Path(tempfile.mkdtemp()) / 'auto.log'
        self.addCleanup(lambda: None)
        stub = SimpleNamespace(getSaveFileName=lambda *a, **k: (str(target), ''))
        with mock.patch.object(GUI, 'QFileDialog', stub):
            window.toggle_logging()
        self.assertIsNotNone(window.sessions[window.active]['log_file'])
        with mock.patch.object(GUI, 'QFileDialog', stub):
            window.toggle_logging()
        self.assertIsNone(window.sessions[window.active]['log_file'])

    def test_load_log_file_guards(self):
        window = self.make_window()
        missing = Path(tempfile.mkdtemp()) / 'nope.log'
        self.addCleanup(lambda: None)
        self.assertFalse(window.load_log_file(0, missing))
        self.assertIn('打开日志失败', window._status_error[0])
        empty = missing.parent / 'empty.log'
        empty.write_bytes(b'')
        self.assertFalse(window.load_log_file(0, empty))
        self.assertIn('没有可识别的内容', window._status_error[0])


class SendInputTests(WorkbenchCase):
    """发送入口：文本/HEX/历史与无效输入。"""

    def test_text_send_history_and_clear(self):
        window = self.make_window()
        index, s, worker = self.connect_fake(window)
        window.mode.setCurrentIndex(0)          # HEX 显示模式下 send() 直接返回
        window.command.setText('hello')
        window.send()
        token, payload, shown = worker.commands.get_nowait()
        self.assertEqual(payload, b'hello\r')
        self.assertEqual(shown, 'hello')
        self.assertEqual(s['sent_log'], ['hello'])
        self.assertEqual(window.command.text(), '')

    def test_hex_send_and_invalid_input(self):
        window = self.make_window()
        index, s, worker = self.connect_fake(window)
        window.mode.setCurrentIndex(0)
        window.encoding.setCurrentText('HEX')
        window.command.setText('AA 55')
        window.send()
        _token, payload, shown = worker.commands.get_nowait()
        self.assertEqual(payload, b'\xaa\x55')
        self.assertEqual(shown, 'AA 55')
        window.command.setText('AA ZZ')
        window.send()
        self.assertIn('HEX 输入无效', window._status_error[0])
        self.assertEqual(worker.commands.qsize(), 0)
        self.assertEqual(s['sent_log'], ['AA 55'])


class RestoreSettingsTests(WorkbenchCase):
    """配置恢复：持久化往返与损坏配置兜底。"""

    def test_settings_roundtrip(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / 'settings.json'
        window1 = Workbench(persist=True, settings_path=path, port_provider=lambda: [])
        self.addCleanup(dispose_window, window1)
        window1.create_session('COM9')
        window1.options()['case'] = True
        window1.sessions[1]['alerts'].options = AlertMonitor.validate(
            {'enabled': True, 'keywords': 'err'})
        window1.macros.append(('m1', 'd'))
        window1.named_macros['m1'] = 'help'
        window1.save_settings()
        self.assertTrue(path.exists())

        # restore_settings 以 persist 为开关：persist=False 直接返回，不读配置。
        window2 = Workbench(persist=True, settings_path=path, port_provider=lambda: [])
        self.addCleanup(dispose_window, window2)
        self.assertEqual(len(window2.sessions), 2)
        self.assertEqual(window2.sessions[1]['port'], 'COM9')
        self.assertEqual(window2.sessions[1]['port'], window2.sessions[window2.active]['port'])
        self.assertTrue(window2.options()['case'])
        self.assertEqual(window2.sessions[1]['alerts'].options['keywords'], 'err')
        self.assertTrue(window2.sessions[1]['alerts'].options['enabled'])
        self.assertIn('m1', [n for n, _ in window2.macros])
        self.assertEqual(window2.named_macros['m1'], 'help')
        self.assertFalse(window2._restoring)

    def test_corrupt_settings_reports_and_survives(self):
        path = Path(tempfile.mkdtemp()) / 'settings.json'
        self.addCleanup(lambda: None)
        path.write_text('{oops', encoding='utf-8')
        # command_port=0：默认 8893 若被真实工作台或其他实例占用，绑定失败的
        # report_error 会覆盖 _status_error，顶掉「配置恢复失败」断言（2026-12-23
        # 全量门禁）。
        window = Workbench(persist=True, settings_path=path, port_provider=lambda: [],
                           command_port=0)
        self.assertTrue(window._status_error[0].startswith('配置恢复失败'))
        self.assertFalse(window._restoring)


class AppDirTests(unittest.TestCase):
    """_app_dir：源码态 / 冻结可写 / 冻结只读回退 %APPDATA%。"""

    def test_source_mode_uses_script_dir(self):
        self.assertEqual(_app_dir(), Path(GUI.__file__).resolve().parent)

    def test_frozen_uses_writable_exe_dir(self):
        exe_dir = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: None)
        with mock.patch.object(sys, 'frozen', True, create=True), \
             mock.patch.object(sys, 'executable', str(exe_dir / 'SerialWorkbench.exe')):
            self.assertEqual(_app_dir(), exe_dir)

    def test_frozen_falls_back_to_appdata_when_readonly(self):
        exe_dir = Path(tempfile.mkdtemp())
        appdata = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: None)
        with mock.patch.object(sys, 'frozen', True, create=True), \
             mock.patch.object(sys, 'executable', str(exe_dir / 'SerialWorkbench.exe')), \
             mock.patch.dict(os.environ, {'APPDATA': str(appdata)}), \
             mock.patch.object(Path, 'touch', side_effect=OSError('denied')):
            self.assertEqual(_app_dir(), appdata / 'SerialWorkbench')


class DetectPollBranchTests(WorkbenchCase):
    """自动检测等待开关与端口枚举异常分支。"""

    def test_detect_wait_toggle_and_cancel(self):
        window = self.make_window()
        stub = SimpleNamespace(getItem=lambda *a, **k: ('等待新设备插入', True))
        with mock.patch.object(GUI, 'QInputDialog', stub):
            window.detect()
        self.assertTrue(window.detecting)
        self.assertTrue(window.detect_timer.isActive())
        self.assertIn('等待新串口', window.state.text())
        window.detect()
        self.assertFalse(window.detecting)
        self.assertFalse(window.detect_timer.isActive())
        self.assertEqual(window.state.text(), '已停止等待新串口')

    def test_detect_provider_error_reports(self):
        window = self.make_window()
        window.port_provider = lambda: (_ for _ in ()).throw(RuntimeError('枚举失败'))
        window.detect()
        self.assertIn('枚举失败', window._status_error[0])
        self.assertFalse(window.detecting)

    def test_poll_ports_multiple_additions(self):
        window = self.make_window()
        window.detecting = True
        window.detect_timer.start()
        window.known_ports = set()
        window.port_provider = lambda: [SimpleNamespace(device='COM3'),
                                        SimpleNamespace(device='COM4')]
        window.poll_ports()
        self.assertIn('检测到多个新串口', window.state.text())
        self.assertFalse(window.detecting)
        self.assertFalse(window.detect_timer.isActive())

    def test_poll_ports_provider_error(self):
        window = self.make_window()
        window.detecting = True
        window.detect_timer.start()
        window.port_provider = lambda: (_ for _ in ()).throw(RuntimeError('拔出竞态'))
        window.poll_ports()
        self.assertIn('拔出竞态', window._status_error[0])
        self.assertFalse(window.detecting)
        self.assertFalse(window.detect_timer.isActive())


class ServiceWorkerBranchTests(unittest.TestCase):
    """ServiceWorker：proc:// 附着/引导、接管失败非致命与事件泵渲染分支。"""

    def make_worker(self, client, device='FAKE', baud='115200'):
        service = dict(host='127.0.0.1', control=1, device=device, baud=baud)
        events = queue.Queue()
        return ServiceWorker(service, events, lambda host, port: client), events

    def test_pump_events_renders_all_branches(self):
        client = ScriptedClient()
        worker, events = self.make_worker(client)
        pending = {'jp': ('tok', b'x', 'shown'),
                   'ju': ('tok2', b'y', 'shown2'),
                   'jc': ('tok3', b'z', 'shown3')}
        tx_bytes = {}
        ev = client.events
        ev.put({'event': 'rx', 'data': base64.b64encode(b'hi').decode()})
        ev.put({'event': 'tx', 'job_id': 'j1', 'data': base64.b64encode(b'AB').decode()})
        ev.put({'event': 'job', 'job_id': 'j1', 'state': 'written'})
        ev.put({'event': 'job', 'job_id': 'jp', 'state': 'written'})
        ev.put({'event': 'job', 'job_id': 'ju', 'state': 'unknown'})
        ev.put({'event': 'job', 'job_id': 'jc', 'state': 'cancelled'})
        ev.put({'event': 'baud_scan', 'state': 'started', 'mode': 'active',
                'candidates': [9600, 115200]})
        ev.put({'event': 'baud_scan', 'state': 'unchanged', 'baud': 115200})
        ev.put({'event': 'baud_scan', 'state': 'failed', 'reason': 'no-signal'})
        ev.put({'event': 'baud_scan', 'state': 'other'})
        ev.put({'event': 'baud_changed', 'from': 9600, 'to': 115200})
        ev.put({'event': 'state', 'state': {'connected': True}})
        worker.pump_events(client, pending, tx_bytes)
        kinds = drain_kinds(events)
        by_kind = {}
        for kind, payload in kinds:
            by_kind.setdefault(kind, []).append(payload)
        self.assertEqual(by_kind['rx'], [b'hi'])
        self.assertEqual(by_kind['peer_tx'], [b'AB'])
        self.assertEqual(by_kind['sent'], [('tok', b'x', 'shown')])
        self.assertEqual(len(by_kind['send_failed']), 2)
        # send_failed 载荷是 (token, 文本) 元组，按成员判断文本位。
        self.assertTrue(any('未知' in p[1] for p in by_kind['send_failed']))
        self.assertTrue(any('取消' in p[1] for p in by_kind['send_failed']))
        notices = by_kind['baud_notice']
        self.assertTrue(any('主动' in p and '9600、115200' in p for p in notices))
        self.assertTrue(any('115200 有效' in p for p in notices))
        self.assertTrue(any('在线检测失败' in p and 'no-signal' in p for p in notices))
        self.assertTrue(any('波特率扫描：other' in p for p in notices))
        self.assertEqual(by_kind['baud_changed'], [(9600, 115200)])
        self.assertEqual(by_kind['service_state'], [{'connected': True}])

    def test_proc_attach_skips_serial_open_when_connected(self):
        client = ScriptedClient(connected=True)
        worker, events = self.make_worker(client, device='proc://python', baud='abc')
        worker.start()
        seen = wait_for_kind(events, 'opened')
        worker.stopped.set()
        worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertIn('opened', [k for k, _ in seen])
        self.assertIn('status', client.actions)
        self.assertNotIn('serial.open', client.actions)

    def test_proc_bootstrap_opens_released_endpoint(self):
        client = ScriptedClient(connected=False)
        worker, events = self.make_worker(client, device='proc://python')
        worker.start()
        worker.join(2)
        self.assertFalse(worker.is_alive())
        kinds = [k for k, _ in drain_kinds(events)]
        self.assertIn('error', kinds)
        self.assertIn('serial.open', client.actions)

    def test_takeover_failure_is_nonfatal(self):
        client = ScriptedClient(connected=True, takeover_error='busy')
        worker, events = self.make_worker(client)
        worker.takeover.set()                    # 运行循环每轮检查该标志
        worker.start()
        seen = wait_for_kind(events, 'takeover_failed')
        worker.stopped.set()
        worker.join(2)
        kinds = [k for k, _ in seen] + [k for k, _ in drain_kinds(events)]
        self.assertIn('takeover_failed', kinds)
        self.assertNotIn('error', kinds)


class SerialWorkerScanTests(unittest.TestCase):
    """SerialWorker._run_scan：换挡成功 / 扫描失败冷却。"""

    def make_worker(self, baud='9600'):
        options = dict(port='COM_FAKE', baud=baud, fmt='8N1', flow='无',
                       options={'autobaud_monitor': True})
        events = queue.Queue()
        worker = GUI.SerialWorker(options, events, FakeSerialPort)
        return worker, events

    def test_scan_switches_baud(self):
        worker, events = self.make_worker()
        port = FakeSerialPort()
        with mock.patch.object(GUI, 'scan_open_device', return_value=(115200, {}, 'ok')):
            worker._run_scan(port)
        kinds = {k: p for k, p in drain_kinds(events)}
        self.assertEqual(kinds['baud_changed'], (9600, 115200))
        self.assertEqual(worker.options['baud'], '115200')
        self.assertGreater(worker._cooldown_until, time.monotonic())

    def test_scan_failure_enters_cooldown(self):
        worker, events = self.make_worker()
        with mock.patch.object(GUI, 'scan_open_device',
                               side_effect=ValueError('no signal')), \
             mock.patch.object(GUI, 'COOLDOWN_FAIL', 5):
            worker._run_scan(FakeSerialPort())
        kinds = drain_kinds(events)
        notices = [p for k, p in kinds if k == 'baud_notice']
        self.assertTrue(any('波特率扫描出错' in p for p in notices))
        self.assertGreater(worker._cooldown_until, time.monotonic())
        self.assertEqual(worker.options['baud'], '9600')


if __name__ == '__main__':
    unittest.main()
