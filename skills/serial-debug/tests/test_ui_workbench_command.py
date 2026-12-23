"""工作台命令口：workbench_command 协议/客户端 + GUI CommandServer/BridgeOpenWorker。

Covers:
- validate_request 接受/拒绝矩阵与错误码。
- send_request 对真实本地 TCP 应答器：正常应答、连接拒绝、坏应答。
- CLI main：ping 正常、命令口不可达退出码 2。
- CommandServer（offscreen GUI）：ping、坏 JSON、未知动作、端口被占降级。
- BridgeOpenWorker：串口接入（真 SerialService）、串口桥不在跑的失败、
  proc:// 桥已在跑的接入。
- 命令口端到端：经 send_request 让 GUI 接入串口桥、拒绝不可达串口桥、
  代拉 proc://cmd 真桥（spawned=True）且复请求报 already_open。
- command_port 写入配置并被下一次启动恢复。
"""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import json
import queue
import shutil
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))

import workbench_command
from workbench_command import (ReplyError, RequestError, WorkbenchUnavailable,
                               send_request, validate_request)

try:
    from PySide6.QtWidgets import QApplication
    from serial_gui_qt import Workbench, BridgeOpenWorker, CommandServer
    import serial_gui_qt
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


def free_port():
    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


class Responder(threading.Thread):
    """一连接一应答的本地命令口替身。"""

    def __init__(self, reply=b'{"ok": true}\n', delay=0.0):
        super().__init__(daemon=True)
        self.reply = reply
        self.delay = delay
        self.sock = socket.socket()
        self.sock.bind(('127.0.0.1', 0))
        self.port = self.sock.getsockname()[1]
        self.sock.listen(4)

    def run(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            try:
                conn.recv(4096)
                if self.delay:
                    time.sleep(self.delay)
                conn.sendall(self.reply)
            except OSError:
                pass
            finally:
                try:
                    conn.close()
                except OSError:
                    pass

    def stop(self):
        try:
            self.sock.close()
        except OSError:
            pass


class ProtocolTests(unittest.TestCase):
    def ping(self):
        return validate_request({'v': 1, 'action': 'ping'})

    def test_ping_normalized(self):
        request = validate_request({'v': 1, 'action': 'ping', 'request_id': 7})
        self.assertEqual(request, {'v': 1, 'action': 'ping', 'request_id': 7})
        self.assertEqual(self.ping(), {'v': 1, 'action': 'ping'})

    def test_open_bridge_serial_normalized(self):
        request = validate_request({'v': 1, 'action': 'open_bridge', 'endpoint': ' COM10 ',
                                    'control': '8893', 'baud': None})
        self.assertEqual(request, {'v': 1, 'action': 'open_bridge', 'endpoint': 'COM10',
                                   'control': 8893, 'tcp': None, 'baud': 115200})

    def test_open_bridge_proc_normalized(self):
        request = validate_request({'v': 1, 'action': 'open_bridge',
                                    'endpoint': 'proc://powershell',
                                    'control': 8891, 'tcp': 8890})
        self.assertEqual(request['tcp'], 8890)
        self.assertEqual(request['proc_conpty'], 'auto')
        self.assertIsNone(request['proc_cwd'])

    def test_rejects(self):
        cases = [
            ({'v': 2, 'action': 'ping'}, 'bad_request'),
            ({'v': 1, 'action': 'nope'}, 'unknown_action'),
            ({'v': 1, 'action': 'open_bridge', 'endpoint': ' ', 'control': 1}, 'bad_request'),
            ({'v': 1, 'action': 'open_bridge', 'endpoint': 'COM 10', 'control': 1}, 'bad_request'),
            ({'v': 1, 'action': 'open_bridge', 'endpoint': 'service:127.0.0.1:1/COM10',
              'control': 1}, 'bad_request'),
            ({'v': 1, 'action': 'open_bridge', 'endpoint': 'COM10', 'control': 0}, 'bad_request'),
            ({'v': 1, 'action': 'open_bridge', 'endpoint': 'COM10', 'control': 70000}, 'bad_request'),
            ({'v': 1, 'action': 'open_bridge', 'endpoint': 'proc://', 'control': 1}, 'bad_request'),
            ({'v': 1, 'action': 'open_bridge', 'endpoint': 'proc://pw', 'control': 1,
              'proc_conpty': 'maybe'}, 'bad_request'),
            ({'v': 1, 'action': 'open_bridge', 'endpoint': 'COM10', 'control': 1,
              'baud': -1}, 'bad_request'),
            ({'v': 1, 'action': 'open_bridge', 'endpoint': 'COM10', 'control': 1,
              'request_id': 1.5}, 'bad_request'),
        ]
        for payload, code in cases:
            with self.subTest(payload=payload):
                with self.assertRaises(RequestError) as ctx:
                    validate_request(payload)
                self.assertEqual(ctx.exception.code, code)

    def test_send_request_roundtrip(self):
        responder = Responder()
        responder.start()
        self.addCleanup(responder.stop)
        reply = send_request(responder.port, self.ping(), timeout=5)
        self.assertEqual(reply, {'ok': True})

    def test_send_request_refused(self):
        with self.assertRaises(WorkbenchUnavailable):
            send_request(free_port(), self.ping(), timeout=5)

    def test_send_request_malformed_reply(self):
        responder = Responder(reply=b'not-json\n')
        responder.start()
        self.addCleanup(responder.stop)
        with self.assertRaises(ReplyError):
            send_request(responder.port, self.ping(), timeout=5)

    def test_send_request_closed_without_reply(self):
        responder = Responder(reply=b'')
        responder.start()
        self.addCleanup(responder.stop)
        with self.assertRaises(ReplyError):
            send_request(responder.port, self.ping(), timeout=5)

    def test_cli_ping_ok(self):
        responder = Responder(reply=json.dumps({'ok': True, 'protocol': 1},
                                               ensure_ascii=False).encode() + b'\n')
        responder.start()
        self.addCleanup(responder.stop)
        self.assertEqual(workbench_command.main(['--command-port', str(responder.port), 'ping']), 0)

    def test_cli_unreachable_exit_2(self):
        self.assertEqual(workbench_command.main(['--command-port', str(free_port()), 'ping']), 2)

    def test_cli_open_bridge_bad_args_exit_2(self):
        with self.assertRaises(SystemExit):
            workbench_command.main(['open-bridge', '--endpoint', 'COM 10', '--control', '1'])


@unittest.skipUnless(HAVE_QT, 'PySide6 is required for workbench command tests')
class BridgeOpenWorkerTests(unittest.TestCase):
    def request(self, **overrides):
        payload = {'v': 1, 'action': 'open_bridge', 'endpoint': 'COM10',
                   'control': free_port()}
        payload.update(overrides)
        return validate_request(payload)

    def result(self, events):
        worker, kind, payload, _ = events.get_nowait()
        self.assertEqual(kind, 'bridge_open_result')
        return payload

    def test_serial_not_running_fails_without_service(self):
        events = queue.Queue()
        worker = BridgeOpenWorker(self.request(), events,
                                  lambda *a, **kw: (_ for _ in ()).throw(AssertionError('no client')))
        worker.run()
        ok, message, service, spawned, code = self.result(events)
        self.assertFalse(ok)
        self.assertIsNone(service)
        self.assertFalse(spawned)
        self.assertEqual(code, 'bridge_unreachable')
        self.assertIn('bridge --port COM10', message)

    def test_serial_attach_when_bridge_ready(self):
        events = queue.Queue()
        from test_ui_shell_bridge import FakeControlClient
        worker = BridgeOpenWorker(self.request(baud=57600), events,
                                  lambda *a, **kw: FakeControlClient())
        worker.run()
        ok, message, service, spawned, code = self.result(events)
        self.assertTrue(ok)
        self.assertIsNone(code)
        self.assertFalse(spawned)
        self.assertEqual(service, {'host': '127.0.0.1', 'control': worker.request['control'],
                                   'device': 'COM10', 'baud': '57600'})

    def test_proc_attach_when_bridge_ready(self):
        events = queue.Queue()
        from test_ui_shell_bridge import FakeControlClient
        request = self.request(endpoint='proc://cmd', control=8891)
        worker = BridgeOpenWorker(request, events, lambda *a, **kw: FakeControlClient())
        worker.run()
        ok, message, service, spawned, code = self.result(events)
        self.assertTrue(ok)
        self.assertFalse(spawned)
        self.assertEqual(service['device'], 'proc://cmd')
        self.assertEqual(service['control'], 8891)


@unittest.skipUnless(HAVE_QT, 'PySide6 is required for workbench command tests')
class CommandServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def until(self, predicate, timeout=30):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.app.processEvents()
            if predicate():
                return
            time.sleep(.02)
        self.fail('workbench did not reach expected state')

    def make_window(self, **kwargs):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        window = Workbench(persist=False,
                           settings_path=Path(directory.name) / 'settings.json',
                           port_provider=lambda: [], command_port=0, **kwargs)
        self.addCleanup(window.close)
        return window

    def ask(self, window, request, timeout=30):
        """后台线程发送请求；主循环 processEvents 让 GUI 回写应答。"""
        result = {}

        def run():
            try:
                result['reply'] = send_request(window._command_port, request, timeout=timeout)
            except Exception as exc:  # noqa: BLE001 - 透传给断言
                result['error'] = exc

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        self.until(lambda: bool(result), timeout=timeout + 10)
        if 'error' in result:
            raise result['error']
        return result['reply']

    def test_ping_roundtrip(self):
        window = self.make_window()
        reply = self.ask(window, {'v': 1, 'action': 'ping'})
        self.assertTrue(reply['ok'])
        self.assertEqual(reply['protocol'], 1)
        self.assertEqual(reply['workbench'], 'serial_gui_qt')
        self.assertEqual(reply['sessions'], len(window.sessions))

    def test_ping_with_request_id_echoed(self):
        window = self.make_window()
        reply = self.ask(window, {'v': 1, 'action': 'ping', 'request_id': 'abc-1'})
        self.assertEqual(reply['request_id'], 'abc-1')

    def raw_request(self, window, payload):
        """裸 socket 发一行请求；等待应答期间泵事件循环让 GUI 线程回包。"""
        sock = socket.create_connection(('127.0.0.1', window._command_port), timeout=5)
        try:
            sock.sendall(payload)
            data = b''
            deadline = time.monotonic() + 10
            while b'\n' not in data and time.monotonic() < deadline:
                self.app.processEvents()
                try:
                    chunk = sock.recv(4096)
                    if not chunk:
                        break
                    data += chunk
                except socket.timeout:
                    continue
        finally:
            sock.close()
        return data

    def test_malformed_line_replies_bad_request(self):
        window = self.make_window()
        data = self.raw_request(window, b'not json at all\n')
        reply = json.loads(data.decode('utf-8'))
        self.assertFalse(reply['ok'])
        self.assertEqual(reply['error'], 'bad_request')

    def test_unknown_action_replies_error(self):
        window = self.make_window()
        data = self.raw_request(window, json.dumps({'v': 1, 'action': 'wat'}).encode() + b'\n')
        reply = json.loads(data.decode('utf-8'))
        self.assertFalse(reply['ok'])
        self.assertEqual(reply['error'], 'unknown_action')

    def test_oversized_request_replies_bad_request(self):
        window = self.make_window()
        data = self.raw_request(window, b'{"pad":"' + b'x' * (workbench_command.MAX_REQUEST_BYTES + 16) + b'"}\n')
        reply = json.loads(data.decode('utf-8'))
        self.assertFalse(reply['ok'])
        self.assertEqual(reply['error'], 'bad_request')

    def test_bind_conflict_degrades(self):
        occupied = free_port()
        blocker = socket.socket()
        blocker.bind(('127.0.0.1', occupied))
        blocker.listen(1)
        self.addCleanup(blocker.close)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        second = Workbench(persist=False,
                           settings_path=Path(directory.name) / 'settings.json',
                           port_provider=lambda: [], command_port=occupied)
        self.addCleanup(second.close)
        self.assertIsNone(second.command_server)
        self.assertIsNone(second._command_port)
        # 其余功能不受影响：还能开会话。
        index = second.create_session('COM6')
        self.assertEqual(second.sessions[index]['port'], 'COM6')


@unittest.skipUnless(HAVE_QT, 'PySide6 is required for workbench command tests')
class CommandEndToEndTests(unittest.TestCase):
    """经命令口打开真桥：串口接入、不可达拒绝、proc:// 代拉。"""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def until(self, predicate, timeout=60):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.app.processEvents()
            if predicate():
                return
            time.sleep(.02)
        self.fail('workbench did not reach expected state')

    def make_window(self, persist=False, settings_path=None):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        window = Workbench(persist=persist,
                           settings_path=settings_path or Path(directory.name) / 'settings.json',
                           port_provider=lambda: [], command_port=0)
        self.addCleanup(window.close)
        return window

    def ask(self, window, request, timeout=60):
        result = {}

        def run():
            try:
                result['reply'] = send_request(window._command_port, request, timeout=timeout)
            except Exception as exc:  # noqa: BLE001
                result['error'] = exc

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        self.until(lambda: bool(result), timeout=timeout + 10)
        if 'error' in result:
            raise result['error']
        return result['reply']

    def make_serial_service(self):
        from test_serial_service import FakeSerial
        from serial_service import SerialService

        holder = {}

        def factory(*_):
            holder['device'] = FakeSerial()
            return holder['device']

        service = SerialService(port='FAKE', tcp=0, control=0, serial_factory=factory).start()
        self.addCleanup(service.close)
        return service

    def test_open_serial_bridge_via_command(self):
        service = self.make_serial_service()
        window = self.make_window()
        control = service.control_port
        request = validate_request({'v': 1, 'action': 'open_bridge', 'endpoint': 'FAKE',
                                    'control': control, 'baud': 115200})
        reply = self.ask(window, request)
        self.assertTrue(reply['ok'], reply)
        self.assertFalse(reply['spawned'])
        self.assertEqual(reply['endpoint'], 'FAKE')
        self.assertEqual(reply['control'], control)
        name = f'service:127.0.0.1:{control}/FAKE'
        self.until(lambda: any(s['port'] == name for s in window.sessions))
        index = next(i for i, s in enumerate(window.sessions) if s['port'] == name)
        self.until(lambda: window.sessions[index]['state'] == 'connected')
        # 重复请求同一桥：直接报 already_open，不再起新 worker。
        with mock.patch.object(serial_gui_qt, 'BridgeOpenWorker',
                               side_effect=AssertionError('must not re-open')) as _:
            reply2 = self.ask(window, request)
        self.assertTrue(reply2['ok'])
        self.assertTrue(reply2['already_open'])

    def test_open_serial_bridge_unreachable(self):
        window = self.make_window()
        before = len(window.sessions)
        request = validate_request({'v': 1, 'action': 'open_bridge', 'endpoint': 'COM17',
                                    'control': free_port()})
        reply = self.ask(window, request)
        self.assertFalse(reply['ok'])
        self.assertEqual(reply['error'], 'bridge_unreachable')
        self.assertIn('bridge --port COM17', reply['message'])
        self.assertEqual(len(window.sessions), before)

    def test_spawn_proc_bridge_end_to_end(self):
        import serial_service_client
        window = self.make_window()
        tcp, control = free_port(), free_port()
        runtime = Path(tempfile.mkdtemp()) / 'runtime'
        self.addCleanup(shutil.rmtree, runtime, ignore_errors=True)
        runtime_patch = mock.patch('serial_gui_qt._shell_runtime_dir', return_value=runtime)
        runtime_patch.start()
        self.addCleanup(runtime_patch.stop)
        window.options()['log_directory'] = str(Path(tempfile.mkdtemp()) / 'logs')
        request = validate_request({'v': 1, 'action': 'open_bridge',
                                    'endpoint': 'proc://cmd', 'control': control,
                                    'tcp': tcp})
        reply = self.ask(window, request)
        self.assertTrue(reply['ok'], reply)
        self.assertTrue(reply['spawned'])
        name = f'service:127.0.0.1:{control}/proc://cmd'
        self.until(lambda: any(s['port'] == name for s in window.sessions))
        index = next(i for i, s in enumerate(window.sessions) if s['port'] == name)
        self.until(lambda: window.sessions[index]['state'] == 'connected')
        # 桥已在跑：复请求直接接入，不再代拉。
        reply2 = self.ask(window, request)
        self.assertTrue(reply2['ok'])
        self.assertTrue(reply2['already_open'])
        # 收尾：停桥，等待 worker 清理。
        client = serial_service_client.Client('127.0.0.1', control, timeout=5)
        try:
            instance = client.call('status').get('instance')
            client.call('service.stop', instance=instance)
        finally:
            client.close()
        # 外部 service.stop 后桥死亡：会话标签转为 error 保留现场（与手动
        # 停止终端桥的行为一致），不自动消失。
        self.until(lambda: window.sessions[index]['state'] in ('error', 'disconnected'),
                   timeout=30)

    def test_command_port_persisted_and_restored(self):
        settings = Path(tempfile.mkdtemp()) / 'settings.json'
        self.addCleanup(shutil.rmtree, settings.parent, ignore_errors=True)
        first = self.make_window(persist=True, settings_path=settings)
        self.assertGreater(first._command_port, 0)
        first.save_settings()
        data = json.loads(settings.read_text('utf-8'))
        self.assertEqual(data['command_port'], first._command_port)
        # 第二个窗口恢复配置里记录的端口；绑定显式传 0 走临时端口避免冲突。
        second = self.make_window(persist=True, settings_path=settings)
        self.assertEqual(second._settings_command_port, first._command_port)


if __name__ == '__main__':
    unittest.main()
