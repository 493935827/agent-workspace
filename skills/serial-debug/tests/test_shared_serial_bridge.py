import contextlib
import importlib.util
import io
import os
import socket
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "shared_serial_bridge.py"
# Normally inherited from test_detect_serial_baud (alphabetically first);
# declared here so this file also runs standalone.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import serial_service_client  # noqa: E402

SPEC = importlib.util.spec_from_file_location("shared_serial_bridge", SCRIPT)
BRIDGE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BRIDGE)


def free_tcp_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def connect_with_retry(port, timeout=3):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            sock = socket.create_connection(("127.0.0.1", port), timeout=0.2)
            sock.settimeout(2)
            return sock
        except OSError:
            time.sleep(0.02)
    raise AssertionError("bridge did not start listening")


class FakePort:
    def __init__(self, release, payload=None, fail_after_payload=False):
        self.release = release
        self.payload = payload
        self.fail_after_payload = fail_after_payload
        self.payload_sent = False
        self.closed = False
        self.writes = bytearray()
        self.dtr = True
        self._parked = False
        self._parker = threading.Event()

    def park(self):
        """Silence the port forever: read() blocks and releases the GIL.

        The bridge thread outlives this test (daemon, stopped only at process
        exit). Without parking, its leaked service reader hot-loops on a
        released port and starves every later test in the same process.
        """
        self._parked = True

    def read(self, _size):
        if self._parked:
            self._parker.wait()
            return b""
        if self.closed:
            raise OSError("port closed")
        if not self.release.wait(0.01):
            return b""
        if not self.payload_sent and self.payload is not None:
            self.payload_sent = True
            return self.payload
        if self.fail_after_payload:
            raise OSError("simulated USB disconnect")
        return b""

    def write(self, data):
        if self.closed:
            raise OSError("port closed")
        self.writes.extend(data)
        return len(data)

    def close(self):
        self.closed = True

    def reset_input_buffer(self):
        pass


class SerialFactory:
    def __init__(self, ports):
        self.ports = list(ports)
        self.created = threading.Event()

    def __call__(self, *_args, **_kwargs):
        if not self.ports:
            raise OSError("port unavailable")
        port = self.ports.pop(0)
        if not self.ports:
            self.created.set()
        return port


class SharedSerialBridgeTests(unittest.TestCase):
    def test_bridge_recovers_after_serial_disconnect(self):
        first_release = threading.Event()
        second_release = threading.Event()
        first = FakePort(first_release, b"before\r\n", fail_after_payload=True)
        second = FakePort(second_release, b"after\r\n")
        factory = SerialFactory([first, second])
        original_open_serial = BRIDGE.open_serial
        BRIDGE.open_serial = factory
        tcp_port = free_tcp_port()

        try:
            args = SimpleNamespace(
                port="FAKE1",
                baud=115200,
                host="127.0.0.1",
                tcp=tcp_port,
                chardelay=0,
                log=os.devnull,
            )
            thread = threading.Thread(target=BRIDGE.run_bridge, args=(args,), daemon=True)
            thread.start()

            old_client = connect_with_retry(tcp_port)
            try:
                old_client.sendall(b"ready")
                deadline = time.time() + 2
                while bytes(first.writes) != b"ready" and time.time() < deadline:
                    time.sleep(0.01)
                self.assertEqual(bytes(first.writes), b"ready")
                first_release.set()
                self.assertEqual(old_client.recv(4096), b"before\r\n")
                self.assertTrue(factory.created.wait(2), "serial port was not reopened")
                self.assertEqual(old_client.recv(4096), b"", "stale client stayed connected")
            finally:
                old_client.close()

            new_client = connect_with_retry(tcp_port)
            try:
                new_client.sendall(b"ready2")
                deadline = time.time() + 2
                while bytes(second.writes) != b"ready2" and time.time() < deadline:
                    time.sleep(0.01)
                self.assertEqual(bytes(second.writes), b"ready2")
                second.writes.clear()
                second_release.set()
                self.assertEqual(new_client.recv(4096), b"after\r\n")
                new_client.sendall(b"help\r")

                deadline = time.time() + 2
                while bytes(second.writes) != b"help\r" and time.time() < deadline:
                    time.sleep(0.01)
                self.assertEqual(bytes(second.writes), b"help\r")
            finally:
                new_client.close()
        finally:
            BRIDGE.open_serial = original_open_serial
            first.park()
            second.park()

    def test_recv_until_idle_reports_peer_disconnect(self):
        left, right = socket.socketpair()
        try:
            right.sendall(b"partial")
            right.close()
            data, disconnected = BRIDGE.receive_until_idle(left, 0.05, 0.5)
            self.assertEqual(data, b"partial")
            self.assertTrue(disconnected)
        finally:
            left.close()

    def test_interactive_client_reconnects_without_traceback(self):
        tcp_port = free_tcp_port()
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", tcp_port))
        listener.listen(2)
        listener.settimeout(3)
        first_connected = threading.Event()
        second_connected = threading.Event()
        release_second = threading.Event()

        def serve_two_connections():
            first, _ = listener.accept()
            first_connected.set()
            first.close()
            second, _ = listener.accept()
            second_connected.set()
            release_second.wait(2)
            second.close()
            listener.close()

        server = threading.Thread(target=serve_two_connections, daemon=True)
        server.start()
        process = subprocess.Popen(
            [sys.executable, str(SCRIPT), "connect", "--tcp", str(tcp_port)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            self.assertTrue(first_connected.wait(2), "client did not make its first connection")
            self.assertTrue(second_connected.wait(3), "client did not reconnect")
            self.assertIsNone(process.poll(), "interactive client exited after disconnect")
        finally:
            release_second.set()
            process.terminate()
            _, stderr = process.communicate(timeout=3)
        self.assertNotIn("Traceback", stderr)

    def test_send_returns_nonzero_when_bridge_disconnects_early(self):
        tcp_port = free_tcp_port()
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", tcp_port))
        listener.listen(1)

        def close_after_command():
            connection, _ = listener.accept()
            connection.recv(4096)
            connection.close()
            listener.close()

        server = threading.Thread(target=close_after_command, daemon=True)
        server.start()
        args = SimpleNamespace(
            data="help",
            newline=True,
            line_ending="cr",
            host="127.0.0.1",
            tcp=tcp_port,
            encoding="utf-8",
            idle=0.05,
            max_wait=0.5,
            socket_timeout=0.05,
            expect=None,
            expect_timeout=2.0,
        )
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            result = BRIDGE.run_send(args)
        self.assertEqual(result, 2)
        self.assertIn("连接已经断开", stderr.getvalue())


class RunSendResponseContractTests(unittest.TestCase):
    """An empty response must stay distinguishable from success: the command
    may already have been delivered while the device answered nothing inside
    the response window (slow boot chain, swallowed first byte). Exit 3 plus a
    stderr warning replaces the old silent exit 0, and --expect gives scripted
    callers a real answer criterion (0 matched, 4 output-but-no-match)."""

    @staticmethod
    def _args(**overrides):
        base = dict(data="help", newline=True, line_ending="cr", host="127.0.0.1",
                    tcp=0, encoding="utf-8", idle=0.05, max_wait=0.5, socket_timeout=0.05,
                    expect=None, expect_timeout=2.0)
        base.update(overrides)
        return SimpleNamespace(**base)

    @staticmethod
    def _serve_once(behavior):
        """One-connection TCP stand-in for the bridge's raw endpoint."""
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = listener.getsockname()[1]
        finished = threading.Event()

        def run():
            conn, _ = listener.accept()
            try:
                behavior(conn)
            finally:
                conn.close()
                listener.close()
                finished.set()

        threading.Thread(target=run, daemon=True).start()
        return port, finished

    @staticmethod
    def _run_send(args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            result = BRIDGE.run_send(args)
        return result, stdout.getvalue(), stderr.getvalue()

    @staticmethod
    def _silent_device(conn):
        conn.settimeout(1)
        conn.recv(4096)  # the command bytes arrive; the device stays mute
        time.sleep(0.3)  # keep the connection open past the idle window

    def test_silent_device_returns_exit_3_with_warning(self):
        port, finished = self._serve_once(self._silent_device)
        result, out, err = self._run_send(self._args(tcp=port))
        self.assertTrue(finished.wait(2))
        self.assertEqual(3, result)
        self.assertEqual("", out)
        self.assertIn("未收到任何回应", err)
        self.assertIn("不等于设备死亡", err)

    def test_expect_match_returns_exit_0(self):
        def answering(conn):
            conn.settimeout(1)
            conn.recv(4096)
            conn.sendall(b"\r\nok\r\natom_io>> ")

        port, finished = self._serve_once(answering)
        result, out, _ = self._run_send(self._args(tcp=port, expect="atom_io>>"))
        self.assertTrue(finished.wait(2))
        self.assertEqual(0, result)
        self.assertIn("atom_io>>", out)

    def test_expect_timeout_with_unrelated_output_returns_exit_4(self):
        def chatty(conn):
            conn.settimeout(1)
            conn.recv(4096)
            conn.sendall(b"boot log line\r\n")
            time.sleep(0.5)

        port, finished = self._serve_once(chatty)
        result, out, err = self._run_send(
            self._args(tcp=port, expect="atom_io>>", expect_timeout=0.3))
        self.assertTrue(finished.wait(2))
        self.assertEqual(4, result)
        self.assertIn("boot log line", out)
        self.assertIn("未匹配", err)

    def test_expect_with_nothing_received_returns_exit_3(self):
        # Expect deadline (0.2s) fires before the silent server closes (0.3s):
        # a live bridge that sends nothing is exit 3, not the disconnect code.
        port, finished = self._serve_once(self._silent_device)
        result, out, err = self._run_send(
            self._args(tcp=port, expect="atom_io>>", expect_timeout=0.2))
        self.assertTrue(finished.wait(2))
        self.assertEqual(3, result)
        self.assertEqual("", out)
        self.assertIn("未收到任何回应", err)

    def test_parser_defaults_for_expect_flags(self):
        with_expect = BRIDGE.build_parser().parse_args(["send", "hi", "--expect", "atom_io>>"])
        self.assertEqual("atom_io>>", with_expect.expect)
        self.assertEqual(10.0, with_expect.expect_timeout)
        without = BRIDGE.build_parser().parse_args(["send", "hi"])
        self.assertIsNone(without.expect)


class RunAutoBaudExitCodeTests(unittest.TestCase):
    """The autobaud CLI must keep its documented exit-code contract at the
    failure seams: a dead control connection is 4 (bridge unreachable), not
    the generic OSError exit 2 ('no signal') that automation would misread;
    and a queued scan that never started must time out as 5, not fall through
    to a bogus 'unchanged' success."""

    @staticmethod
    def _args(**overrides):
        base = dict(host="127.0.0.1", control=8889, mode="passive", bauds=None,
                    seconds=0.5, rounds=1, min_bytes=None, wait=30.0)
        base.update(overrides)
        return SimpleNamespace(**base)

    def test_control_channel_death_maps_to_exit_4(self):
        class DyingClient:
            def __init__(self, *_args, **_kwargs):
                self.calls = 0

            def call(self, action, **_params):
                self.calls += 1
                if action == "status":
                    return dict(connected=True, config={"baudrate": 115200})
                if self.calls == 2:  # the 'before' snapshot
                    return dict(scanning=False, requested=False,
                                last_reason=None, last_change=None)
                raise OSError("connection reset")

            def close(self):
                pass

        with mock.patch.object(serial_service_client, "Client", DyingClient):
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                result = BRIDGE.run_autobaud(self._args())
        self.assertEqual(4, result)
        self.assertIn("断开", stderr.getvalue())

    def test_never_started_scan_times_out_with_exit_5(self):
        class StuckClient:
            def __init__(self, *_args, **_kwargs):
                pass

            def call(self, action, **_params):
                if action == "status":
                    return dict(connected=True, config={"baudrate": 115200})
                # requested but never picked up: the device vanished after
                # serial.autobaud queued the request.
                return dict(scanning=False, requested=True,
                            last_reason=None, last_change=None)

            def close(self):
                pass

        with mock.patch.object(serial_service_client, "Client", StuckClient):
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                result = BRIDGE.run_autobaud(self._args(wait=0.05))
        self.assertEqual(5, result)

    def test_completed_scan_still_reports_unchanged_exit_0(self):
        class DoneClient:
            def __init__(self, *_args, **_kwargs):
                pass

            def call(self, action, **_params):
                if action == "status":
                    return dict(connected=True, config={"baudrate": 115200})
                return dict(scanning=False, requested=False,
                            last_reason=None, last_change=None)

            def close(self):
                pass

        with mock.patch.object(serial_service_client, "Client", DoneClient):
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                result = BRIDGE.run_autobaud(self._args())
        self.assertEqual(0, result)
        self.assertIn("autobaud_result: unchanged baud=115200", stdout.getvalue())


class RunConnectContractTests(unittest.TestCase):
    """connect 交互终端契约测试（批次 b-20261202-connect-input-tests）。

    用例映射批次契约 §2/§5.2；红绿纪律：以下 seam 由 T1（t11）实现，实现合入
    前为红——
    - 模块级 ``translate_windows_key(first_char, get_char=None, line_ending='cr',
      encoding='utf-8', backspace_mode='bs')``（契约 §2.6：行为零变化，仅为 L0
      可测性提升到模块级）；
    - 模块级控制台 seam：``enable_console_vt()``（§2.1：成功返回原模式；失败
      抛错/返回 None → 打印一次提示并降级为现状）、``restore_console_vt(saved)``
      （§2.1 finally 恢复；启用失败时不动作）、``console_size()``（§2.2：取
      srWindow 宽高，失败返回 None → 尺寸同步整体跳过）；
    - 尺寸上报走 ``serial_service_client.Client`` 短连接
      ``call('terminal.resize', cols=..., rows=...)``（§2.4，与 run_autobaud
      同款函数内 import，测试 patch serial_service_client.Client）。
    run_connect 行为用例用伪造 msvcrt 模块 + 本地监听 socket 驱动，不起真控制台；
    键盘循环按契约 §2.3② 每 0.25s 复查控制台尺寸、仅变化时上报。
    """

    @staticmethod
    def _args(**overrides):
        base = dict(host="127.0.0.1", tcp=0, control=0, encoding="utf-8",
                    line_ending="cr", backspace_mode="bs")
        base.update(overrides)
        return SimpleNamespace(**base)

    # ---- fakes --------------------------------------------------------------

    class _ConsoleStub:
        """enable_console_vt/restore_console_vt/console_size 的模块级替身。"""

        def __init__(self, size=None, enable_saved=7, enable_error=None):
            self.size = size
            self.enable_saved = enable_saved
            self.enable_error = enable_error
            self.enable_calls = 0
            self.restore_calls = []

        def enable_console_vt(self):
            self.enable_calls += 1
            if self.enable_error is not None:
                raise self.enable_error
            return self.enable_saved

        def restore_console_vt(self, saved):
            self.restore_calls.append(saved)

        def console_size(self):
            value = self.size
            return value() if callable(value) else value

    class _QuietKeyboard:
        """msvcrt 替身：默认静默 quiet 秒后依次按 keys（默认一次 Ctrl+C 退出）。

        gate 提供时改为事件驱动放键（t14 F7）：kbhit 只在 gate() 为真时放行，
        固定 quiet 探针不参与判定——§9 auto 用例靠 probe-done 事件回执消除
        「建连+探针必须在 quiet 窗口内完成」的负载竞态。
        """

        def __init__(self, quiet_seconds, keys=("\x03",), gate=None):
            self.quiet_until = time.monotonic() + quiet_seconds
            self.keys = list(keys)
            self.gate = gate

        def kbhit(self):
            if self.gate is not None:
                return self.gate()
            return time.monotonic() >= self.quiet_until

        def getwch(self):
            return self.keys.pop(0) if self.keys else "\x03"

    @staticmethod
    def _resize_recording_client(on_resize=None):
        calls = []

        class RecordingClient:
            def __init__(self, host, port, timeout=None):
                calls.append({"kind": "connect", "host": host, "port": port})

            def call(self, action, **params):
                calls.append({"kind": "call", "action": action, "params": params})
                if action == "terminal.resize" and on_resize is not None:
                    on_resize()
                return {}

            def close(self):
                calls.append({"kind": "close"})

        return RecordingClient, calls

    @staticmethod
    def _endpoint_client(endpoint_kind, calls=None, probe_done=None):
        """serial_service_client.Client 替身：status 返回指定 endpoint_kind。

        probe_done 在 status 查询时置位（t14 F7 事件回执）：探针线程随即提交
        退格键字节并退出，键盘替身以此事件驱动放键，替代固定 quiet 探针。
        """

        class EndpointClient:
            def __init__(self, host, port, timeout=None):
                if calls is not None:
                    calls.append("connect")

            def call(self, action, **params):
                if calls is not None:
                    calls.append(action)
                if action == "status":
                    if probe_done is not None:
                        probe_done.set()
                    return {"endpoint_kind": endpoint_kind}
                return {}

            def close(self):
                pass

        return EndpointClient

    @staticmethod
    def _unreachable_client(calls=None, probe_done=None):
        """serial_service_client.Client 替身：构造即失败（控制口不可达）。"""

        class UnreachableClient:
            def __init__(self, host, port, timeout=None):
                if calls is not None:
                    calls.append("connect")
                if probe_done is not None:
                    probe_done.set()  # 探针已运行并失败 → 回退路径即将提交
                raise OSError("control port unreachable")

            def call(self, action, **params):
                raise AssertionError("client construction already failed")

            def close(self):
                pass

        return UnreachableClient

    @staticmethod
    def _probe_gate(probe_done, settle_seconds=0.5):
        """t14 F7：probe-done 事件回执 → 等 probe 线程收尾后再放键。

        resolve_backspace_mode 在 connect-backspace-probe 线程内提交退格键
        字节；事件在 status 查询时置位、线程随后才写回模式，故以「线程不再
        存活」为已提交的确定性谓词。线程改名/缺失时谓词恒真——退化为纯事件
        语义，不会挂死；事件 5s 未到同样放行，让断言给出明确失败。
        """

        def gate():
            if not probe_done.wait(5.0):
                return True
            deadline = time.monotonic() + settle_seconds
            while time.monotonic() < deadline:
                if not any(t.name == "connect-backspace-probe"
                           for t in threading.enumerate()):
                    return True
                time.sleep(0.005)
            return True

        return gate

    @staticmethod
    def _failing_resize_client(resize_log=None, fail_first=None):
        """serial_service_client.Client 替身：terminal.resize 失败（F1 有界重试路径）。

        fail_first=None 时恒失败；否则前 fail_first 次失败、其后成功（恢复用例）。
        每次调用（含成功）以 {"at": time.monotonic(), "params": {...}} 记入 resize_log。
        """
        counter = {"n": 0}

        class FailingResizeClient:
            def __init__(self, host, port, timeout=None):
                pass

            def call(self, action, **params):
                if action != "terminal.resize":
                    return {}
                counter["n"] += 1
                if resize_log is not None:
                    resize_log.append({"at": time.monotonic(),
                                       "params": dict(params)})
                if fail_first is not None and counter["n"] > fail_first:
                    return {}
                raise serial_service_client.RemoteError("device_error",
                                                        "resize refused")

            def close(self):
                pass

        return FailingResizeClient

    # ---- driver -------------------------------------------------------------

    @contextlib.contextmanager
    def driven_connect(self, args, quiet=0.15, size=None, on_resize=None,
                       enable_error=None, keys=("\x03",), client_class=None,
                       sent_log=None, key_gate=None):
        """在伪造控制台 seam/键盘/控制通道下同步执行 run_connect。

        yields (result, console_stub, calls, stdout_text)；reader 线程连到本地
        监听 socket 并保持连接（建连同步触发点），退出时清理连接。client_class
        覆盖 serial_service_client.Client 替身（auto 键位用例断言 status 查询）；
        sent_log 非 None 时服务端把收到的字节追加进去（键字节断言用）。key_gate
        非 None 时键盘替身事件驱动放键（t14 F7），quiet 探针不参与判定。
        """
        stub = self._ConsoleStub(size=size, enable_error=enable_error)
        RecordingClient, calls = self._resize_recording_client(on_resize)
        keyboard = self._QuietKeyboard(quiet, keys, gate=key_gate)
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        accepted = threading.Event()
        held = []

        def serve():
            try:
                conn, _ = listener.accept()
                held.append(conn)  # 保持连接：reader 不进入 1s 重连循环
                conn.settimeout(0.05)
                while True:
                    try:
                        chunk = conn.recv(4096)
                    except socket.timeout:
                        continue
                    except OSError:
                        break
                    if not chunk:
                        break
                    if sent_log is not None:
                        sent_log.append(chunk)
            except OSError:
                pass
            finally:
                accepted.set()

        threading.Thread(target=serve, daemon=True).start()
        args.tcp = listener.getsockname()[1]
        args.control = args.tcp + 1
        out = io.StringIO()
        try:
            with mock.patch.dict(sys.modules, {"msvcrt": keyboard}), \
                 mock.patch.object(serial_service_client, "Client",
                                   client_class or RecordingClient), \
                 mock.patch.object(BRIDGE, "enable_console_vt", stub.enable_console_vt, create=True), \
                 mock.patch.object(BRIDGE, "restore_console_vt", stub.restore_console_vt, create=True), \
                 mock.patch.object(BRIDGE, "console_size", stub.console_size, create=True), \
                 contextlib.redirect_stdout(out):
                result = BRIDGE.run_connect(args)
            yield result, stub, calls, out.getvalue()
        finally:
            for conn in held:
                conn.close()
            listener.close()

    @staticmethod
    def wait_for(predicate, timeout=2.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return True
            time.sleep(0.02)
        return False

    @staticmethod
    def resize_calls(calls):
        return [c for c in calls
                if c["kind"] == "call" and c["action"] == "terminal.resize"]

    # ---- §2.1 stdout VT 启停 --------------------------------------------------

    @unittest.skipUnless(os.name == "nt", "run_connect keyboard path is Windows-only")
    def test_connect_enables_stdout_vt_and_restores_on_exit(self):
        args = self._args()
        with self.driven_connect(args, quiet=0.05) as (result, stub, calls, out):
            pass
        self.assertEqual(1, stub.enable_calls, "进入 run_connect 应启用一次 stdout VT")
        self.assertEqual([7], stub.restore_calls, "finally 应以保存的原模式恢复")

    @unittest.skipUnless(os.name == "nt", "run_connect keyboard path is Windows-only")
    def test_connect_vt_failure_degrades_gracefully(self):
        args = self._args()
        with self.driven_connect(args, quiet=0.05,
                                 enable_error=OSError("no console")) as (
                result, stub, calls, out):
            pass
        self.assertEqual(1, stub.enable_calls)
        self.assertEqual([], stub.restore_calls, "启用失败时 finally 不应执行恢复")
        self.assertTrue(any(token in out for token in ("VT", "Virtual", "虚拟终端")),
                        f"降级时应打印一次提示（契约 §2.1）：{out!r}")

    # ---- §2.2/§2.3 尺寸同步 -----------------------------------------------------

    @unittest.skipUnless(os.name == "nt", "run_connect keyboard path is Windows-only")
    def test_connect_reports_console_size_once_on_connect(self):
        args = self._args()
        with self.driven_connect(args, quiet=0.15, size=(100, 30)) as (
                result, stub, calls, out):
            pass
        self.assertTrue(self.wait_for(lambda: len(self.resize_calls(calls)) >= 1),
                        f"建连成功后应上报一次实测尺寸（契约 §2.3①）: {calls!r}")
        self.assertEqual([{"cols": 100, "rows": 30}],
                         [c["params"] for c in self.resize_calls(calls)])

    @unittest.skipUnless(os.name == "nt", "run_connect keyboard path is Windows-only")
    def test_connect_reports_size_again_after_change(self):
        holder = {"size": (100, 30)}

        def read_size():
            return holder["size"]

        def bump_once():
            holder["size"] = (120, 40)

        args = self._args()
        with self.driven_connect(args, quiet=0.8, size=read_size,
                                 on_resize=bump_once) as (result, stub, calls, out):
            pass
        self.assertTrue(self.wait_for(lambda: len(self.resize_calls(calls)) >= 2),
                        f"尺寸变化后应再次上报（契约 §2.3②）: {calls!r}")
        self.assertEqual([(100, 30), (120, 40)],
                         [(c["params"]["cols"], c["params"]["rows"])
                          for c in self.resize_calls(calls)])

    @unittest.skipUnless(os.name == "nt", "run_connect keyboard path is Windows-only")
    def test_connect_skips_size_sync_when_measurement_fails(self):
        args = self._args()
        with self.driven_connect(args, quiet=0.4, size=None) as (result, stub, calls, out):
            pass
        self.assertEqual([], self.resize_calls(calls), "测量失败应整体跳过尺寸同步（契约 §2.2）")
        self.assertEqual(1, stub.enable_calls, "VT 启用与尺寸同步相互独立")

    # ---- §2.4 尺寸同步有界重试（t14 F1：不再 0.25s 无限静默重试） -------------------

    @unittest.skipUnless(os.name == "nt", "run_connect keyboard path is Windows-only")
    def test_connect_size_sync_failure_backs_off_not_storms(self):
        resize_log = []
        args = self._args()
        with mock.patch.object(BRIDGE, "SIZE_SYNC_BACKOFF_SECONDS", 0.4):
            with self.driven_connect(args, quiet=1.8, size=(100, 30),
                                     client_class=self._failing_resize_client(
                                         resize_log)) as (result, stub, calls, out):
                pass
        # 旧实现在本窗口内会以恒定 0.25s 间隔无限静默重试（~8 次）；有界策略下
        # 相邻尝试间隔必须 ≥ 退避值（0.4s，叠加 0.25s 复查粒度 → 实测 ~0.5s）。
        self.assertGreaterEqual(len(resize_log), 2,
                                f"退避到期后应再次尝试（恢复后仍能同步）: {resize_log!r}")
        for earlier, later in zip(resize_log, resize_log[1:]):
            self.assertGreaterEqual(later["at"] - earlier["at"], 0.35,
                                    f"相邻尝试间隔 <0.35s，疑似 0.25s 重试风暴: {resize_log!r}")
        self.assertLessEqual(len(resize_log), 4,
                             f"退避窗口内尝试次数应有界: {len(resize_log)}")

    @unittest.skipUnless(os.name == "nt", "run_connect keyboard path is Windows-only")
    def test_connect_size_sync_abandons_after_three_failures(self):
        resize_log = []
        args = self._args()
        with mock.patch.object(BRIDGE, "SIZE_SYNC_BACKOFF_SECONDS", 0.05):
            with self.driven_connect(args, quiet=2.0, size=(100, 30),
                                     client_class=self._failing_resize_client(
                                         resize_log)) as (result, stub, calls, out):
                pass
        # 连续 SIZE_SYNC_MAX_FAILURES=3 次失败后放弃同一尺寸：2.0s 窗口（0.25s 复查
        # 约 8 次机会）恰 3 次尝试且不再增长；旧实现会持续 0.25s 重试。
        self.assertEqual(3, len(resize_log),
                         f"连续失败达上限后应放弃该尺寸直至下次变化: {resize_log!r}")
        self.assertEqual(1, out.count("尺寸同步失败"),
                         f"多次失败只提示一次（§2.4 不刷屏）: {out!r}")

    @unittest.skipUnless(os.name == "nt", "run_connect keyboard path is Windows-only")
    def test_connect_size_sync_resumes_after_size_change(self):
        resize_log = []
        holder = {"size": (100, 30)}

        def flip_after_three():
            deadline = time.monotonic() + 3.0
            while time.monotonic() < deadline:
                if len(resize_log) >= 3:
                    holder["size"] = (120, 40)
                    return
                time.sleep(0.01)

        threading.Thread(target=flip_after_three, daemon=True).start()
        args = self._args()
        with mock.patch.object(BRIDGE, "SIZE_SYNC_BACKOFF_SECONDS", 0.05):
            with self.driven_connect(args, quiet=1.6, size=lambda: holder["size"],
                                     client_class=self._failing_resize_client(
                                         resize_log, fail_first=3)) as (
                    result, stub, calls, out):
                pass
        # 前 3 次 (100,30) 失败 → 放弃；尺寸变化重新计数并恰同步一次新尺寸；
        # 成功后回到稳态（无第 5 次尝试）——恢复后仍能同步。
        self.assertEqual(
            [{"cols": 100, "rows": 30}] * 3 + [{"cols": 120, "rows": 40}],
            [entry["params"] for entry in resize_log],
            f"尺寸变化后应放弃旧尺寸计数、恢复同步新尺寸: {resize_log!r}")

    # ---- §2.6 键位翻译 -----------------------------------------------------------

    def test_translate_windows_key_module_level_contract(self):
        translate = getattr(BRIDGE, "translate_windows_key", None)
        self.assertIsNotNone(translate, "translate_windows_key 应提升为模块级（契约 §2.6）")
        args = BRIDGE.build_parser().parse_args(["connect"])
        # --backspace-mode 默认 auto 是 connect 层的运行时端点选择策略（契约 §9）；
        # translate_windows_key 只接受已解析的 bs/del（映射表行为零变化）。
        kwargs = dict(line_ending=args.line_ending, encoding=args.encoding,
                      backspace_mode="bs")
        self.assertEqual(b"\r", translate("\r", **kwargs))
        self.assertEqual(b"\r\n", translate("\r", line_ending="crlf",
                                            encoding="utf-8", backspace_mode="bs"))
        self.assertEqual(b"\t", translate("\t", **kwargs))
        self.assertEqual(b"\x08", translate("\b", **kwargs))
        self.assertEqual(b"\x08", translate("\x7f", **kwargs))
        self.assertEqual(b"\x7f", translate("\b", line_ending="cr",
                                            encoding="utf-8", backspace_mode="del"))
        for first, second, expected in (
                ("\x00", "H", b"\x1b[A"), ("\x00", "P", b"\x1b[B"),
                ("\x00", "K", b"\x1b[D"), ("\x00", "M", b"\x1b[C"),
                ("\x00", "G", b"\x1b[H"), ("\x00", "O", b"\x1b[F"),
                ("\x00", "S", b"\x1b[3~"), ("\xe0", "H", b"\x1b[A"),
                ("\xe0", "M", b"\x1b[C")):
            self.assertEqual(expected, translate(first, lambda s=second: s, **kwargs),
                             f"{first!r}+{second!r} 应翻译为 {expected!r}")
        self.assertEqual(b"", translate("\x00", lambda: "Z", **kwargs),
                         "未映射的方向键后缀应丢弃（行为零变化）")
        self.assertEqual("中".encode("utf-8"), translate("中", **kwargs))
        self.assertEqual("中".encode("gbk"),
                         translate("中", line_ending="cr", encoding="gbk",
                                   backspace_mode="bs"))

    # ---- §2.4 控制端口约定 ---------------------------------------------------------

    def test_connect_parser_control_defaults_to_tcp_plus_one(self):
        args = BRIDGE.build_parser().parse_args(["connect", "--tcp", "9000"])
        self.assertEqual(9001, getattr(args, "control", "MISSING"),
                         "connect --control 默认应为 tcp+1（契约 §2.4）")
        explicit = BRIDGE.build_parser().parse_args(
            ["connect", "--tcp", "9000", "--control", "9100"])
        self.assertEqual(9100, explicit.control)

    # ---- §9 退格键字节 auto（仲裁落地，方案 B） ----------------------------------

    def test_backspace_parser_defaults_to_auto(self):
        args = BRIDGE.build_parser().parse_args(["connect"])
        self.assertEqual("auto", getattr(args, "backspace_mode", "MISSING"),
                         "connect --backspace-mode 默认应为 auto（契约 §9）")
        for mode in ("bs", "del", "auto"):
            parsed = BRIDGE.build_parser().parse_args(
                ["connect", "--backspace-mode", mode])
            self.assertEqual(mode, parsed.backspace_mode)
        with self.assertRaises(SystemExit):
            BRIDGE.build_parser().parse_args(["connect", "--backspace-mode", "other"])

    @unittest.skipUnless(os.name == "nt", "run_connect keyboard path is Windows-only")
    def test_backspace_auto_selects_del_for_process_endpoints(self):
        status_calls = []
        sent = []
        probe_done = threading.Event()
        args = self._args(backspace_mode="auto")
        with self.driven_connect(args, keys=("\b", "\x03"),
                                 client_class=self._endpoint_client(
                                     "process", status_calls, probe_done=probe_done),
                                 sent_log=sent,
                                 key_gate=self._probe_gate(probe_done)) as (
                result, stub, calls, out):
            pass
        self.assertEqual(b"\x7f", b"".join(sent),
                         "进程终端（ConPTY）退格应发 DEL（契约 §9：\\x08 被译为 Ctrl+Backspace 删词）")
        self.assertEqual(["connect", "status"], status_calls,
                         "auto 应在建连后恰查一次 status")

    @unittest.skipUnless(os.name == "nt", "run_connect keyboard path is Windows-only")
    def test_backspace_auto_selects_bs_for_serial_endpoints(self):
        sent = []
        probe_done = threading.Event()
        args = self._args(backspace_mode="auto")
        with self.driven_connect(args, keys=("\b", "\x03"),
                                 client_class=self._endpoint_client(
                                     "serial", probe_done=probe_done),
                                 sent_log=sent,
                                 key_gate=self._probe_gate(probe_done)) as (
                result, stub, calls, out):
            pass
        self.assertEqual(b"\x08", b"".join(sent),
                         "非进程端点应保持现状回退 \\x08（契约 §9）")
        self.assertNotIn("退格", out, "已知端点解析不打提示")

    @unittest.skipUnless(os.name == "nt", "run_connect keyboard path is Windows-only")
    def test_backspace_auto_falls_back_to_bs_when_status_fails(self):
        sent = []
        probe_done = threading.Event()
        args = self._args(backspace_mode="auto")
        with self.driven_connect(args, keys=("\b", "\x03"),
                                 client_class=self._unreachable_client(
                                     probe_done=probe_done),
                                 sent_log=sent,
                                 key_gate=self._probe_gate(probe_done)) as (
                result, stub, calls, out):
            pass
        self.assertEqual(b"\x08", b"".join(sent),
                         "status 查询失败应回退现状 \\x08（契约 §9）")
        self.assertIn("[串口桥]", out)
        self.assertEqual(1, out.count("退格"), "查询失败应打印一条提示，不重试风暴")


if __name__ == "__main__":
    unittest.main()
