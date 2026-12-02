#!/usr/bin/env python3
"""Share one serial port between an interactive terminal and command senders."""

import argparse
import codecs
import os
import select
import socket
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import serial

from serial_baud_scan import DEFAULT_BAUDS


LINE_ENDINGS = {"cr": "\r", "lf": "\n", "crlf": "\r\n"}
BACKSPACES = {"bs": "\x08", "del": "\x7f"}

ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
_STD_OUTPUT_HANDLE = -11

# t14 F1: bounded size-sync retries — after a failed push the 0.25s console
# re-check backs off instead of hammering the control port, and gives up on
# that size after SIZE_SYNC_MAX_FAILURES consecutive failures (re-attempted
# when the size changes again; every (re)connect starts a fresh cycle).
SIZE_SYNC_BACKOFF_SECONDS = 5.0
SIZE_SYNC_MAX_FAILURES = 3


def _kernel32_console():
    """kernel32 binding for console calls; None wherever unavailable."""
    if os.name != "nt":
        return None
    import ctypes
    return ctypes.windll.kernel32


def enable_console_vt():
    """Enable VT processing on this process's stdout; return the saved mode.

    Returns None when anything is unavailable (non-Windows, no console,
    redirected output, old system): the caller degrades to raw-byte output
    and keeps running (contract §2.1). Input mode is never touched.
    """
    kernel32 = _kernel32_console()
    if kernel32 is None:
        return None
    import ctypes
    from ctypes import wintypes
    handle = kernel32.GetStdHandle(_STD_OUTPUT_HANDLE)
    if not handle or handle == -1:
        return None
    mode = wintypes.DWORD()
    if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
        return None
    if not kernel32.SetConsoleMode(handle, mode.value | ENABLE_VIRTUAL_TERMINAL_PROCESSING):
        return None
    return mode.value


def restore_console_vt(saved_mode):
    """Restore the console mode saved by enable_console_vt (best effort)."""
    if saved_mode is None:
        return
    kernel32 = _kernel32_console()
    if kernel32 is None:
        return
    handle = kernel32.GetStdHandle(_STD_OUTPUT_HANDLE)
    if not handle or handle == -1:
        return
    kernel32.SetConsoleMode(handle, saved_mode)


def console_size():
    """(cols, rows) of the console WINDOW (srWindow), or None when unknown.

    The window rectangle is what the user sees; the screen buffer (dwSize) is
    usually far taller and must not be reported as the pty size (§2.2).
    """
    kernel32 = _kernel32_console()
    if kernel32 is None:
        return None
    import ctypes
    from ctypes import wintypes

    class _COORD(ctypes.Structure):
        _fields_ = [("X", wintypes.SHORT), ("Y", wintypes.SHORT)]

    class _SMALL_RECT(ctypes.Structure):
        _fields_ = [(name, wintypes.SHORT)
                    for name in ("Left", "Top", "Right", "Bottom")]

    class _SCREEN_BUFFER_INFO(ctypes.Structure):
        _fields_ = [("dwSize", _COORD), ("dwCursorPosition", _COORD),
                    ("wAttributes", wintypes.WORD), ("srWindow", _SMALL_RECT),
                    ("dwMaximumWindowSize", _COORD)]

    handle = kernel32.GetStdHandle(_STD_OUTPUT_HANDLE)
    if not handle or handle == -1:
        return None
    info = _SCREEN_BUFFER_INFO()
    if not kernel32.GetConsoleScreenBufferInfo(handle, ctypes.byref(info)):
        return None
    cols = info.srWindow.Right - info.srWindow.Left + 1
    rows = info.srWindow.Bottom - info.srWindow.Top + 1
    if cols <= 0 or rows <= 0:
        return None
    return (cols, rows)


def translate_windows_key(first_char, get_char=None, line_ending="cr",
                          encoding="utf-8", backspace_mode="bs"):
    """Translate one msvcrt keypress to the bytes sent to the bridge.

    Promoted to module level (behavior identical to the former closure, §2.6)
    so the key contract is unit-testable: CR honors --line-ending, \b and DEL
    honor --backspace-mode, 0x00/0xE0 prefixes map to arrow/edit sequences.
    """
    if first_char == "\r":
        return LINE_ENDINGS[line_ending].encode(encoding)
    if first_char == "\t":
        return b"\t"
    if first_char in ("\b", "\x7f"):
        return BACKSPACES[backspace_mode].encode(encoding)
    if first_char in ("\x00", "\xe0"):
        second = get_char() if get_char is not None else ""
        return {
            "H": b"\x1b[A", "P": b"\x1b[B", "K": b"\x1b[D", "M": b"\x1b[C",
            "G": b"\x1b[H", "O": b"\x1b[F", "S": b"\x1b[3~",
        }.get(second, b"")
    return first_char.encode(encoding)


def close_socket(sock):
    if sock is None:
        return
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    try:
        sock.close()
    except OSError:
        pass


def open_serial(port, baud, proc_args=None, proc_cwd=None,
                proc_terminal='auto', proc_cols=120, proc_rows=30):
    # proc:// spawns a local process terminal; everything else goes to
    # serial_for_url, which also accepts normal COM names and loop:// for tests.
    from process_terminal import open_endpoint
    return open_endpoint(port, baud, proc_args=proc_args, proc_cwd=proc_cwd,
                         proc_terminal=proc_terminal, proc_cols=proc_cols,
                         proc_rows=proc_rows)


def run_bridge(args):
    # Also importable by the original standalone importlib test harness.
    script_dir = str(Path(__file__).resolve().parent)
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)
    from serial_service import SerialService

    auto_baud = None
    if getattr(args, 'autobaud', False):
        if args.port and args.port.lower().startswith('proc://'):
            print("[串口桥] 进程终端没有波特率，--autobaud 已忽略", flush=True)
        else:
            auto_baud = dict(enabled=True, active=bool(args.autobaud_probe))
            if args.autobaud_bauds:
                auto_baud['bauds'] = args.autobaud_bauds
            if args.autobaud_seconds is not None:
                auto_baud['seconds'] = args.autobaud_seconds
            if args.autobaud_rounds is not None:
                auto_baud['rounds'] = args.autobaud_rounds
    safe_port = ''.join(c if c.isalnum() else '_' for c in (args.port or 'released'))
    log_path = args.log or f"serial_{safe_port}_{datetime.now():%Y%m%d_%H%M%S}.log"
    # getattr: the standalone importlib test harness builds args namespaces
    # without the newer proc fields.
    proc_terminal = getattr(args, 'proc_conpty', 'auto') or 'auto'
    factory = (lambda p, b: open_serial(p, b, proc_args=getattr(args, 'proc_args', None),
                                        proc_cwd=getattr(args, 'proc_cwd', None),
                                        proc_terminal=proc_terminal,
                                        proc_cols=getattr(args, 'proc_cols', 120),
                                        proc_rows=getattr(args, 'proc_rows', 30)))
    if args.port and args.port.lower().startswith('proc://'):
        from process_terminal import conpty_backend, conpty_supported
        effective = proc_terminal if proc_terminal != 'auto' else (
            'conpty' if conpty_supported() else 'pipe')
        if proc_terminal == 'auto' and effective == 'pipe':
            print("[串口桥] 本机不支持 ConPTY，proc 终端退回管道模式（行编辑，Ctrl+C 仅清行）", flush=True)
        if effective == 'conpty':
            note = f"（真终端：提示符/逐字回显/Ctrl+C 可中断；后端 {conpty_backend()}）"
        else:
            note = ""
        print(f"[串口桥] proc 终端模式：{effective}{note}", flush=True)
    service = SerialService(
        port=args.port, baud=args.baud, host=args.host, tcp=args.tcp,
        control=getattr(args, 'control', None) or args.tcp + 1,
        chardelay=args.chardelay, log=log_path, serial_factory=factory,
        auto_baud=auto_baud,
    ).start()
    print(f"bridge_start port={args.port} baud={args.baud} "
          f"tcp={args.host}:{service.tcp_port} control={service.control_port} log={log_path} "
          f"autobaud={'on' if auto_baud else 'off'}", flush=True)
    try:
        while not service.stop.wait(.2):
            pass
    except KeyboardInterrupt:
        pass
    finally:
        service.close()


EMPTY_RESPONSE_HINT = ("[串口桥] 已发送但未收到任何回应；命令可能已送达，空回应不等于设备死亡。"
                       "如需确认链路，可向共享端口发送一个裸回车并等待提示符。\n")


def receive_until_idle(sock, idle_seconds, max_seconds):
    output = bytearray()
    disconnected = False
    deadline = time.monotonic() + max_seconds
    last_receive = time.monotonic()
    while time.monotonic() < deadline:
        try:
            chunk = sock.recv(4096)
        except socket.timeout:
            if time.monotonic() - last_receive >= idle_seconds:
                break
            continue
        if not chunk:
            disconnected = True
            break
        output.extend(chunk)
        last_receive = time.monotonic()
    return bytes(output), disconnected


def receive_until_match(sock, pattern, max_seconds, encoding):
    """Read until the decoded stream contains pattern (substring), or deadline.

    Unlike receive_until_idle, a quiet gap does not end the read: devices may
    pause between the echo and the answer, so only the pattern, the deadline,
    or a disconnect stops it. Returns (text, matched, disconnected).
    """
    decoder = codecs.getincrementaldecoder(encoding)(errors="replace")
    parts = []
    # Keep a tail that could hold a pattern split across chunk boundaries.
    tail = ""
    keep = max(len(pattern) - 1, 1)
    matched = False
    disconnected = False
    deadline = time.monotonic() + max_seconds
    while time.monotonic() < deadline:
        try:
            chunk = sock.recv(4096)
        except socket.timeout:
            continue
        if not chunk:
            disconnected = True
            break
        window = tail + decoder.decode(chunk)
        if pattern in window:
            parts.append(window)
            tail = ""
            matched = True
            break
        if len(window) > keep:
            parts.append(window[:-keep])
            tail = window[-keep:]
        else:
            tail = window
    return "".join(parts) + tail, matched, disconnected


def run_send(args):
    payload = args.data
    if args.newline:
        payload += LINE_ENDINGS[args.line_ending]
    sock = socket.create_connection((args.host, args.tcp), timeout=args.socket_timeout)
    sock.settimeout(args.socket_timeout)
    if payload:
        sock.sendall(payload.encode(args.encoding))
    if args.expect is None:
        output, disconnected = receive_until_idle(sock, args.idle, args.max_wait)
        text = output.decode(args.encoding, errors="replace")
        matched = None
    else:
        text, matched, disconnected = receive_until_match(
            sock, args.expect, args.expect_timeout, args.encoding)
    close_socket(sock)
    sys.stdout.write(text)
    if disconnected:
        sys.stderr.write("[串口桥] 响应稳定前连接已经断开\n")
        return 2
    if args.expect is not None and not matched:
        # The command went out, so report what actually happened instead of a
        # blanket success: nothing at all is exit 3, unrelated output is exit 4.
        if not text:
            sys.stderr.write(EMPTY_RESPONSE_HINT)
            return 3
        sys.stderr.write(
            f"[串口桥] 已收到输出，但在 {args.expect_timeout:g}s 内未匹配到期望片段 {args.expect!r}。\n")
        return 4
    if not text:
        sys.stderr.write(EMPTY_RESPONSE_HINT)
        return 3
    return 0


def run_connect(args):
    stop = threading.Event()
    socket_lock = threading.Lock()
    socket_state = {"socket": None}
    connected_once = False
    # Control port for terminal.resize short connections (§2.4: --control,
    # default raw TCP + 1). The parser resolves the default; this fallback
    # covers parse_known_args callers and old test namespaces.
    control = getattr(args, "control", None) or (args.tcp + 1)
    size_lock = threading.Lock()
    size_state = {"last": None, "hinted": False, "inflight": False,
                  "fails": 0, "failed_size": None, "next_try": 0.0}
    # Plan B arbitration (contract §9): the backspace byte is picked per
    # endpoint because ConPTY input translation turns a raw \x08 into
    # Ctrl+Backspace (kill-word). Explicit bs/del modes skip the probe; auto
    # resolves once per (re)connect and falls back to the legacy \x08.
    requested_backspace = getattr(args, "backspace_mode", "bs") or "bs"
    backspace_state = {
        "mode": "bs" if requested_backspace == "auto" else requested_backspace,
        "hinted": False,
    }

    # A ConPTY child echoes itself as VT differential frames; without VT
    # processing the local console shows escape bytes as garbage and redraw
    # frames pile up as repeated text. Enable once, restore on exit (§2.1);
    # anything unavailable degrades to the old raw-byte behavior.
    saved_mode = None
    try:
        saved_mode = enable_console_vt()
    except OSError:
        saved_mode = None
    if saved_mode is None and os.name == "nt":
        print("[串口桥] 本控制台不支持 VT（Virtual Terminal）处理，输出按原始字节显示",
              flush=True)

    def get_socket():
        with socket_lock:
            return socket_state["socket"]

    def set_socket(value):
        with socket_lock:
            socket_state["socket"] = value

    def drop_socket(failed_socket):
        with socket_lock:
            if socket_state["socket"] is failed_socket:
                socket_state["socket"] = None
        close_socket(failed_socket)

    def send_bytes(data):
        current = get_socket()
        if current is None:
            print("\n[串口桥] 当前未连接，本次输入已丢弃", flush=True)
            return
        try:
            current.sendall(data)
        except OSError:
            drop_socket(current)
            print("\n[串口桥] 连接丢失，正在重新连接", flush=True)

    def push_console_size(size):
        """One short control connection: terminal.resize {cols, rows}."""
        from serial_service_client import Client, RemoteError

        # Catch-all on purpose: this runs in a best-effort daemon thread, and
        # any escape would print a traceback that pollutes the terminal.
        try:
            client = Client(args.host, control, timeout=5)
        except Exception:
            return "unreachable"
        try:
            client.call("terminal.resize", cols=size[0], rows=size[1])
            return "ok"
        except RemoteError as exc:
            return "busy" if exc.code == "busy" else "rejected"
        except Exception:
            return "unreachable"
        finally:
            try:
                client.close()
            except Exception:
                pass

    def note_sync_failure():
        with size_lock:
            hinted = size_state["hinted"]
            size_state["hinted"] = True
        if not hinted:
            print(f"[串口桥] 控制台尺寸同步失败（控制端口 {args.host}:{control}），"
                  "已跳过；其余功能不受影响", flush=True)

    def resolve_backspace_mode():
        """Pick the backspace byte from the endpoint kind (contract §9).

        One short status query per (re)connect: process (ConPTY) endpoints
        get DEL (\\x7f) because their line editors treat a raw \\x08 as
        Ctrl+Backspace (kill-word); anything else, unknown, or a failed query
        keeps the legacy \\x08 and prints a single hint — never a retry storm.
        """
        if requested_backspace != "auto":
            return
        from serial_service_client import Client

        kind = None
        try:
            client = Client(args.host, control, timeout=5)
            try:
                kind = client.call("status").get("endpoint_kind")
            finally:
                try:
                    client.close()
                except Exception:
                    pass
        except Exception:
            kind = None
        if kind == "process":
            backspace_state["mode"] = "del"
            return
        backspace_state["mode"] = "bs"
        if kind is None and not backspace_state["hinted"]:
            backspace_state["hinted"] = True
            print("[串口桥] 无法查询端点类型，退格键按默认 \\x08 发送", flush=True)

    def sync_console_size(attempts=1, retry_wait=1.0, reset=False):
        """Measure this console and push its size to the pty when it changed.

        Reader and keyboard threads share the last-reported state, so only a
        changed size is sent (last-writer-wins on the bridge, §2.3). A
        measurement failure skips the sync entirely (§2.2); a push failure
        retries up to `attempts` times 1s apart and prints one hint (§2.4).
        Bounded retries (t14 F1): after a failure the 0.25s re-check backs
        off for SIZE_SYNC_BACKOFF_SECONDS, and a size is abandoned after
        SIZE_SYNC_MAX_FAILURES consecutive failures — until it changes again
        or a (re)connect resets the cycle, so recovery still syncs.
        """
        if not control:
            return
        size = console_size()
        if size is None:
            return
        with size_lock:
            if reset:
                size_state["fails"] = 0
                size_state["failed_size"] = None
                size_state["next_try"] = 0.0
            if size == size_state["last"] or size_state["inflight"]:
                return
            if (size_state["fails"] >= SIZE_SYNC_MAX_FAILURES
                    and size_state["failed_size"] == size):
                return  # abandoned after repeated failures (t14 F1)
            if time.monotonic() < size_state["next_try"]:
                return  # backoff between attempts (t14 F1)
            if size_state["failed_size"] != size:
                size_state["fails"] = 0
            size_state["inflight"] = True
        try:
            outcome = "rejected"
            for attempt in range(max(1, attempts)):
                outcome = push_console_size(size)
                if outcome == "ok":
                    with size_lock:
                        size_state["last"] = size
                        size_state["fails"] = 0
                        size_state["failed_size"] = None
                        size_state["next_try"] = 0.0
                    return
                if outcome != "busy" or attempt >= attempts - 1:
                    break
                stop.wait(retry_wait)
            with size_lock:
                size_state["fails"] += 1
                size_state["failed_size"] = size
                size_state["next_try"] = time.monotonic() + SIZE_SYNC_BACKOFF_SECONDS
            note_sync_failure()
        finally:
            with size_lock:
                size_state["inflight"] = False

    def reader():
        nonlocal connected_once
        while not stop.is_set():
            current = get_socket()
            if current is None:
                try:
                    current = socket.create_connection((args.host, args.tcp), timeout=1)
                except OSError:
                    stop.wait(1)
                    continue
                current.settimeout(0.05)
                set_socket(current)
                state = "已重新连接" if connected_once else "已连接"
                connected_once = True
                print(f"{state} {args.host}:{args.tcp}; Ctrl+C exits", flush=True)
                # Plan B (§9) backspace probe and pty size sync both run
                # off-thread: a slow or blackholed control port (Windows
                # excluded port ranges drop instead of refusing) must never
                # stall the reader's reconnect loop.
                threading.Thread(target=resolve_backspace_mode, daemon=True,
                                 name="connect-backspace-probe").start()
                # Every (re)connect re-anchors the pty to this console so a
                # restarted bridge's default 120x30 pty cannot drift from the
                # window (§2.3①); retries run in a daemon thread and never
                # stall the reader.
                threading.Thread(target=sync_console_size,
                                 kwargs=dict(attempts=3, reset=True), daemon=True,
                                 name="connect-size-sync").start()
            try:
                data = current.recv(4096)
            except socket.timeout:
                continue
            except OSError:
                data = b""
            if not data:
                drop_socket(current)
                if not stop.is_set():
                    print("\n[串口桥] 已断开，正在重新连接", flush=True)
                    stop.wait(1)
                continue
            sys.stdout.write(data.decode(args.encoding, errors="replace"))
            sys.stdout.flush()

    threading.Thread(target=reader, daemon=True).start()
    try:
        if os.name == "nt":
            import msvcrt

            next_size_check = time.monotonic() + 0.25
            while True:
                if time.monotonic() >= next_size_check:
                    next_size_check = time.monotonic() + 0.25
                    # Window resized: report once per change (§2.3②).
                    sync_console_size()
                if msvcrt.kbhit():
                    char = msvcrt.getwch()
                    if char == "\x03":
                        break
                    send_bytes(translate_windows_key(
                        char, msvcrt.getwch,
                        line_ending=getattr(args, "line_ending", "cr"),
                        encoding=getattr(args, "encoding", "utf-8"),
                        backspace_mode=backspace_state["mode"]))
                time.sleep(0.01)
        else:
            while True:
                ready, _, _ = select.select([sys.stdin], [], [], 0.1)
                if not ready:
                    continue
                data = os.read(sys.stdin.fileno(), 1024)
                if not data or b"\x03" in data:
                    break
                data = data.replace(b"\x7f",
                                    BACKSPACES[backspace_state["mode"]].encode())
                if args.line_ending != "lf":
                    data = data.replace(b"\n", LINE_ENDINGS[args.line_ending].encode())
                send_bytes(data)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        close_socket(get_socket())
        if saved_mode is not None:
            restore_console_vt(saved_mode)
        print("\n已退出串口终端")


def run_autobaud(args):
    """Trigger an online baud scan on a running bridge and report the outcome."""
    from serial_service_client import Client, RemoteError

    try:
        client = Client(args.host, args.control, timeout=5)
    except OSError as exc:
        sys.stderr.write(f"[串口桥] 无法连接控制端口 {args.host}:{args.control}：{exc}\n")
        return 4
    try:
        status = client.call('status')
        if not status.get('connected'):
            sys.stderr.write("[串口桥] 串口桥未连接物理串口，无法在线检测波特率。\n")
            return 4
        before = client.call('autobaud.status')
        params = dict(mode=args.mode, seconds=args.seconds, rounds=args.rounds)
        if args.bauds:
            params['bauds'] = list(args.bauds)
        if args.min_bytes:
            params['min_bytes'] = args.min_bytes
        try:
            client.call('serial.autobaud', **params)
        except RemoteError as exc:
            sys.stderr.write(f"[串口桥] 无法开始在线检测：{exc}\n")
            return 6 if exc.code in ('occupied', 'busy') else 4
        deadline = time.monotonic() + args.wait
        state = before
        while True:
            state = client.call('autobaud.status')
            if not state.get('scanning') and not state.get('requested'):
                break
            if time.monotonic() >= deadline:
                break
            time.sleep(0.3)
        # 'requested' without 'scanning' means the queued scan never started
        # (the device vanished after serial.autobaud); reporting "unchanged"
        # would hide the failure, and later scans keep answering 'busy'.
        if state.get('scanning') or state.get('requested'):
            sys.stderr.write("[串口桥] 等待超时，扫描仍在进行或尚未开始；可用 autobaud.status 查询结果。\n")
            return 5
        if state.get('last_reason'):
            print(f"在线检测失败：{state['last_reason']}", file=sys.stderr)
            return 3 if state['last_reason'] == 'ambiguous' else 2
        change = state.get('last_change')
        if change and change != before.get('last_change'):
            print(f"在线检测完成：波特率已从 {change['from']} 切换为 {change['to']}")
            print(f"autobaud_result: changed from={change['from']} to={change['to']}")
            return 0
        baud = status.get('config', {}).get('baudrate')
        print(f"在线检测完成：波特率保持 {baud}")
        print(f"autobaud_result: unchanged baud={baud}")
        return 0
    except (OSError, EOFError, RemoteError) as exc:
        # A dead control channel means the scan outcome is unknown (exit 4 =
        # bridge unreachable), not 'no signal' (2): the generic OSError handler
        # in main() would otherwise misreport it to automation.
        sys.stderr.write(f"[串口桥] 控制连接在检测期间断开：{exc}\n")
        return 4
    finally:
        client.close()


def bauds_list(value):
    try:
        bauds = tuple(dict.fromkeys(int(item.strip()) for item in value.split(",") if item.strip()))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("波特率列表必须是逗号分隔的正整数") from exc
    if not bauds or any(baud <= 0 for baud in bauds):
        raise argparse.ArgumentTypeError("波特率列表必须包含正整数")
    return bauds


def expect_pattern(value):
    if not value:
        raise argparse.ArgumentTypeError("--expect 不能为空")
    return value


class BridgeArgumentParser(argparse.ArgumentParser):
    """connect 的 --control 默认值引用同命令的 --tcp（argparse 默认值做不到），
    与 bridge 的控制端口约定一致（raw TCP + 1，§2.4）。"""

    def parse_args(self, args=None, namespace=None):
        namespace = super().parse_args(args, namespace)
        if (getattr(namespace, "control", None) is None
                and getattr(namespace, "func", None) is run_connect):
            namespace.control = namespace.tcp + 1
        return namespace


def build_parser():
    parser = BridgeArgumentParser(description="共享串口桥")
    commands = parser.add_subparsers(dest="command", required=True)

    bridge = commands.add_parser("bridge", help="独占串口并提供本机 TCP 共享端点")
    bridge.add_argument("--port", help="Omit to start with the device released")
    bridge.add_argument("--baud", type=int, default=115200)
    bridge.add_argument("--host", default="127.0.0.1")
    bridge.add_argument("--tcp", type=int, default=8888)
    bridge.add_argument("--chardelay", type=float, default=0.0)
    bridge.add_argument("--log")
    bridge.add_argument("--control", type=int, help="Management TCP port; default raw TCP + 1")
    bridge.add_argument("--proc-args", default=None,
                        help="proc:// 终端的额外启动参数（例：'-NoProfile -ExecutionPolicy Bypass'）")
    bridge.add_argument("--proc-cwd", default=None,
                        help="proc:// 终端子进程的工作目录（默认随桥进程）")
    bridge.add_argument("--proc-conpty", choices=("auto", "on", "off"), default="auto",
                        help="proc:// 终端模式：auto=可用则用 ConPTY 真终端，on=强制（不支持即报错），"
                             "off=强制旧管道模式（行编辑，Ctrl+C 仅清行）")
    bridge.add_argument("--proc-cols", type=int, default=120,
                        help="ConPTY 终端列数（默认 120）")
    bridge.add_argument("--proc-rows", type=int, default=30,
                        help="ConPTY 终端行数（默认 30）")
    bridge.add_argument("--autobaud", action="store_true",
                        help="监视接收乱码并自动重扫波特率（被动，不发送任何数据）")
    bridge.add_argument("--autobaud-probe", action="store_true",
                        help="允许自动重扫发送回车探测（适合安静设备；默认关闭）")
    bridge.add_argument("--autobaud-bauds", type=bauds_list, default=None,
                        help="自动重扫候选波特率，逗号分隔（默认 " + ",".join(map(str, DEFAULT_BAUDS)) + "）")
    bridge.add_argument("--autobaud-seconds", type=float, default=None,
                        help="自动重扫每个候选的监听秒数（默认 0.5）")
    bridge.add_argument("--autobaud-rounds", type=int, default=None,
                        help="自动重扫轮数（默认 1）")
    bridge.set_defaults(func=run_bridge)

    autobaud = commands.add_parser("autobaud", help="对运行中的串口桥发起在线波特率检测（桥保持运行）")
    autobaud.add_argument("--host", default="127.0.0.1")
    autobaud.add_argument("--control", type=int, default=8889, help="控制端口（默认 raw TCP + 1）")
    autobaud.add_argument("--mode", choices=("passive", "active"), default="passive",
                          help="passive 只监听；active 会发送回车探测")
    autobaud.add_argument("--bauds", type=bauds_list, default=None, help="候选波特率，逗号分隔")
    autobaud.add_argument("--seconds", type=float, default=0.5, help="每个候选每轮监听秒数")
    autobaud.add_argument("--rounds", type=int, default=1, help="轮询候选的轮数")
    autobaud.add_argument("--min-bytes", type=int, default=None, help="判定所需最少接收字节数")
    autobaud.add_argument("--wait", type=float, default=30.0, help="等待扫描完成的最长秒数")
    autobaud.set_defaults(func=run_autobaud)

    connect = commands.add_parser("connect", help="打开交互串口终端")
    connect.add_argument("--host", default="127.0.0.1")
    connect.add_argument("--tcp", type=int, default=8888)
    connect.add_argument("--control", type=int, default=None,
                         help="控制端口（终端尺寸同步用；默认 raw TCP + 1）")
    connect.add_argument("--encoding", default="utf-8")
    connect.add_argument("--line-ending", choices=LINE_ENDINGS, default="cr")
    connect.add_argument("--backspace-mode", choices=("bs", "del", "auto"),
                         default="auto",
                         help="退格键字节：bs=\\x08（串口设备惯例）、del=\\x7f、"
                              "auto=按端点自动（进程终端 del，其余/未知/查询失败 bs；默认）")
    connect.set_defaults(func=run_connect)

    send = commands.add_parser("send", help="通过串口桥发送一条命令")
    send.add_argument("data", nargs="?", default="")
    send.add_argument("--host", default="127.0.0.1")
    send.add_argument("--tcp", type=int, default=8888)
    send.add_argument("--encoding", default="utf-8")
    send.add_argument("--newline", action="store_true")
    send.add_argument("--line-ending", choices=LINE_ENDINGS, default="cr")
    send.add_argument("--idle", type=float, default=0.8)
    send.add_argument("--max-wait", type=float, default=5.0)
    send.add_argument("--socket-timeout", type=float, default=0.2)
    send.add_argument("--expect", type=expect_pattern, default=None,
                      help="持续读到输出包含该片段为止（子串匹配；忽略 --idle/--max-wait）。"
                           "命中退出码 0；有输出未命中为 4；无任何输出为 3")
    send.add_argument("--expect-timeout", type=float, default=10.0,
                      help="--expect 的最长等待秒数（默认 10）")
    send.set_defaults(func=run_send)
    return parser


def main():
    args = build_parser().parse_args()
    try:
        result = args.func(args)
    except (OSError, serial.SerialException) as exc:
        sys.stderr.write(f"[串口桥] {exc}\n")
        result = 2
    except KeyboardInterrupt:
        result = 130
    if isinstance(result, int):
        raise SystemExit(result)


if __name__ == "__main__":
    main()
