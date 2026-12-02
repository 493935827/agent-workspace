# -*- coding: utf-8 -*-
"""L1-C 真实用户控制台驱动(契约 §5.1;抽自 docs/batches/b-20261202-connect-input-tests/repro/console_user_sim.py 并参数化)。

层定位:屏幕单元格层。spawn 真 connect 客户端(CREATE_NEW_CONSOLE 新控制台),
AttachConsole 附着该控制台,WriteConsoleInput 注入真实按键事件(down+up 成对),
ReadConsoleOutput 读回用户实际看到的屏幕单元格(VT 解释后),用完 FreeConsole
并尽力恢复原控制台。可行性依据:repro-findings.md §3。

相对 repro 的参数化/加固(契约 §5.1):
- ROOT 由本文件位置推导,PY 默认 sys.executable,BRIDGE 指 scripts/shared_serial_bridge.py;
- TCP/control 用 free_port() 临时口,不与真实桥冲突;
- repro 的固定 sleep 全部替换为 wait_screen()/wait_until() 轮询断言;
- read_screen() 的 cursor 换算为窗口相对坐标(srWindow),便于「光标列==行尾列+1」类断言;
- set_console_geometry():放大先缓冲后窗、缩小先窗后缓冲(契约 S3 顺序;反向会失败);
  缓冲高度只增不减(缩高会把活动区内容截掉),缓冲宽随目标收缩(行宽截断仅影响
  超宽旧行,提示符行安全);
- ConsoleSession 负责桥/connect 自起自停;close() 保证**进程级零残留**
  (detach 控制台 → kill connect → 控制口 service.stop → wait→kill 桥),
  临时日志目录为尽力清理(OpenConsole/ConPTY 句柄迟释与 rmtree 有竞态,
  短退避重试后仍失败则留给 %TEMP% 由系统回收——评审 F5);
- 启动失败分类(评审 F2):控制台环境不可用 → ConsoleUnavailableError
  (测试层 skip);桥启动失败(端口冲突/早退/控制口不可达)→
  BridgeStartupError(附端口/退出码/日志与 stderr 末尾,测试层 fail)。

直接运行 ``python tests/console_user_driver.py`` 走 _smoke() 手工冒烟,
逐步打印屏幕,供修缺陷时人工核对。
"""
import ctypes
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes
from pathlib import Path

IS_WINDOWS = os.name == 'nt'
ROOT = Path(__file__).resolve().parents[1]
BRIDGE_SCRIPT = ROOT / 'scripts' / 'shared_serial_bridge.py'
DEFAULT_SHELL = 'proc://powershell'

if str(ROOT / 'scripts') not in sys.path:
    sys.path.insert(0, str(ROOT / 'scripts'))

from serial_service_client import Client  # noqa: E402  (控制口 status 轮询 / service.stop)

if IS_WINDOWS:
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    user32 = ctypes.WinDLL('user32', use_last_error=True)
else:  # 非 Windows 仅保证可导入(pytest 收集期安全),运行时函数抛 OSError
    kernel32 = user32 = None

INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 1
FILE_SHARE_WRITE = 2
OPEN_EXISTING = 3
KEY_EVENT = 1
COMMON_LVB_TRAILING_BYTE = 0x4000  # 宽字符(WCJK)第二格标记


class ConsoleUnavailableError(OSError):
    """控制台环境不可用(AttachConsole 等前提失败)——测试层据此 skip。"""


class BridgeStartupError(OSError):
    """桥启动失败(端口冲突/早退/控制口不可达)——测试层据此 fail 并附诊断。"""


# --------------------------------------------------------------------------
# Win32 结构体(repro/console_user_sim.py:28-60 抽取)
# --------------------------------------------------------------------------

class COORD(ctypes.Structure):
    _fields_ = [("X", wintypes.SHORT), ("Y", wintypes.SHORT)]


class SMALL_RECT(ctypes.Structure):
    _fields_ = [("Left", wintypes.SHORT), ("Top", wintypes.SHORT),
                ("Right", wintypes.SHORT), ("Bottom", wintypes.SHORT)]


class CONSOLE_SCREEN_BUFFER_INFO(ctypes.Structure):
    _fields_ = [("dwSize", COORD), ("dwCursorPosition", COORD),
                ("wAttributes", wintypes.WORD),
                ("srWindow", SMALL_RECT), ("dwMaximumWindowSize", COORD)]


class CHAR_UNION(ctypes.Union):
    _fields_ = [("UnicodeChar", wintypes.WCHAR), ("AsciiChar", ctypes.c_char)]


class CHAR_INFO(ctypes.Structure):
    _fields_ = [("Char", CHAR_UNION), ("Attributes", wintypes.WORD)]


class KEY_EVENT_RECORD(ctypes.Structure):
    _fields_ = [("bKeyDown", wintypes.BOOL), ("wRepeatCount", wintypes.WORD),
                ("wVirtualKeyCode", wintypes.WORD), ("wVirtualScanCode", wintypes.WORD),
                ("Char", CHAR_UNION), ("dwControlKeyState", wintypes.DWORD)]


class INPUT_RECORD(ctypes.Structure):
    class _Event(ctypes.Union):
        _fields_ = [("KeyEvent", KEY_EVENT_RECORD)]
    _fields_ = [("EventType", wintypes.WORD), ("Event", _Event)]


def _require_windows():
    if not IS_WINDOWS:
        raise OSError('Win32 控制台驱动仅支持 Windows')


def open_con(name, access):
    """打开 CONIN$/CONOUT$;无附着控制台或权限不足时抛 OSError。"""
    _require_windows()
    handle = kernel32.CreateFileW(name, access, FILE_SHARE_READ | FILE_SHARE_WRITE,
                                  None, OPEN_EXISTING, 0, None)
    if not handle or handle in (INVALID_HANDLE_VALUE, -1):
        raise OSError(f'cannot open {name}: WinError {ctypes.get_last_error()}')
    return handle


def original_console_pid():
    """附着前记录原控制台宿主 pid(无控制台返回 None),供退出恢复。"""
    _require_windows()
    hwnd = kernel32.GetConsoleWindow()
    if not hwnd:
        return None
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value or None


def attach_console(pid, timeout=5.0):
    """附着到 pid 的控制台;附着前先脱离当前控制台(可能本来就没有)。

    子进程的控制台创建相对父进程是异步完成的:spawn 刚返回时子进程已存在,
    但 AttachConsole 可能仍报 WinError 6(句柄无效),需短时重试(实测
    ~0.5s 内就绪)。
    """
    _require_windows()
    kernel32.FreeConsole()  # 尚无控制台时失败是正常的
    deadline = time.monotonic() + timeout
    while True:
        if kernel32.AttachConsole(pid):
            return
        if time.monotonic() >= deadline:
            raise ConsoleUnavailableError(
                f'AttachConsole({pid}) failed: WinError {ctypes.get_last_error()}')
        time.sleep(0.1)


def detach_console(restore_pid=None):
    """脱离当前控制台;若有原控制台则尽力恢复。"""
    _require_windows()
    kernel32.FreeConsole()
    if restore_pid:
        kernel32.AttachConsole(restore_pid)  # best-effort


def read_screen():
    """读取当前附着控制台的可见屏幕(ReadConsoleOutput,VT 解释后用户所见)。

    返回 {width, height, cursor, rows};cursor 为窗口相对坐标
    (dwCursorPosition - srWindow 左上角),行号与 rows 下标一致。rows 为
    逻辑字符行(宽字符第二格已跳过),含宽字符的行长度可小于 width。
    """
    _require_windows()
    out = open_con('CONOUT$', GENERIC_READ)
    try:
        info = CONSOLE_SCREEN_BUFFER_INFO()
        if not kernel32.GetConsoleScreenBufferInfo(out, ctypes.byref(info)):
            raise OSError(f'GetConsoleScreenBufferInfo failed: WinError {ctypes.get_last_error()}')
        width = info.srWindow.Right - info.srWindow.Left + 1
        height = info.srWindow.Bottom - info.srWindow.Top + 1
        rect = SMALL_RECT(info.srWindow.Left, info.srWindow.Top,
                          info.srWindow.Right, info.srWindow.Bottom)
        buf = (CHAR_INFO * (width * height))()
        if not kernel32.ReadConsoleOutputW(out, buf, COORD(width, height), COORD(0, 0),
                                           ctypes.byref(rect)):
            raise OSError(f'ReadConsoleOutputW failed: WinError {ctypes.get_last_error()}')
        rows = []
        for y in range(height):
            chars = []
            for x in range(width):
                cell = buf[y * width + x]
                if cell.Attributes & COMMON_LVB_TRAILING_BYTE:
                    continue  # 宽字符第二格携带同一字符,跳过避免读成重复
                chars.append(cell.Char.UnicodeChar)
            rows.append(''.join(chars))
        cursor = (info.dwCursorPosition.X - info.srWindow.Left,
                  info.dwCursorPosition.Y - info.srWindow.Top)
        return dict(width=width, height=height, cursor=cursor, rows=rows)
    finally:
        kernel32.CloseHandle(out)


def type_keys(text):
    """向当前附着控制台注入真实按键事件(WriteConsoleInput,down+up 成对)。"""
    _require_windows()
    conin = open_con('CONIN$', GENERIC_WRITE)
    try:
        written = wintypes.DWORD()
        records = []
        for ch in text:
            vk = ord(ch.upper()) if ch.isalnum() else {'\r': 0x0D, '\b': 0x08}.get(ch, ord(ch) & 0xFF)
            for down in (True, False):
                rec = INPUT_RECORD()
                rec.EventType = KEY_EVENT
                rec.Event.KeyEvent.bKeyDown = down
                rec.Event.KeyEvent.wRepeatCount = 1
                rec.Event.KeyEvent.wVirtualKeyCode = vk
                rec.Event.KeyEvent.wVirtualScanCode = 0
                rec.Event.KeyEvent.Char.UnicodeChar = ch
                rec.Event.KeyEvent.dwControlKeyState = 0
                records.append(rec)
        arr = (INPUT_RECORD * len(records))(*records)
        if not kernel32.WriteConsoleInputW(conin, arr, len(records), ctypes.byref(written)):
            raise OSError(f'WriteConsoleInputW failed: WinError {ctypes.get_last_error()}')
    finally:
        kernel32.CloseHandle(conin)


def set_console_geometry(width, height):
    """重设当前附着控制台几何为 width x height(可见窗口)。

    顺序规则(契约 §5.1 S3;反向会失败):放大先缓冲后窗,缩小先窗后缓冲。
    缓冲高度只增不减:缩高会把光标所在的活动区内容截掉;可滚动缓冲(高>窗)是
    正常控制台形态,connect 尺寸测量按契约读 srWindow,不受影响。缓冲宽随目标
    收缩:行宽截断只影响超宽旧行,提示符/输入行(短行)安全。窗口矩形取光标
    所在区域,保证提示符不丢。
    """
    _require_windows()
    out = open_con('CONOUT$', GENERIC_READ | GENERIC_WRITE)
    try:
        info = CONSOLE_SCREEN_BUFFER_INFO()
        if not kernel32.GetConsoleScreenBufferInfo(out, ctypes.byref(info)):
            raise OSError(f'GetConsoleScreenBufferInfo failed: WinError {ctypes.get_last_error()}')
        buf_w, buf_h = info.dwSize.X, info.dwSize.Y
        cur_w = info.srWindow.Right - info.srWindow.Left + 1
        cur_h = info.srWindow.Bottom - info.srWindow.Top + 1
        new_buf_h = max(height, buf_h)

        def set_buffer():
            if not kernel32.SetConsoleScreenBufferSize(out, COORD(width, new_buf_h)):
                raise OSError(f'SetConsoleScreenBufferSize({width}x{new_buf_h}) failed: '
                              f'WinError {ctypes.get_last_error()}')

        def set_window():
            bottom = min(new_buf_h - 1, max(height - 1, info.dwCursorPosition.Y))
            top = bottom - height + 1
            rect = SMALL_RECT(0, top, width - 1, bottom)
            if not kernel32.SetConsoleWindowInfo(out, True, ctypes.byref(rect)):
                raise OSError(f'SetConsoleWindowInfo({width}x{height}) failed: '
                              f'WinError {ctypes.get_last_error()}')

        needs_buffer = (width != buf_w) or (new_buf_h != buf_h)
        grow = (width > buf_w) or (new_buf_h > buf_h)
        if needs_buffer and grow:
            set_buffer()
        set_window()
        if needs_buffer and not grow:
            set_buffer()
    finally:
        kernel32.CloseHandle(out)


# --------------------------------------------------------------------------
# 轮询/调试助手
# --------------------------------------------------------------------------

def free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def kill_tree(pid):
    """按进程树强杀(venv python 启动器会派生真实解释器,单杀可能留孤儿)。"""
    subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   timeout=10,
                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))


def wait_until(predicate, timeout=15.0, interval=0.05, message=None):
    """通用轮询断言(非屏幕条件,如控制口 status)。"""
    deadline = time.monotonic() + timeout
    while True:
        if predicate():
            return True
        if time.monotonic() >= deadline:
            raise AssertionError(message or f'条件未在 {timeout:.0f}s 内满足')
        time.sleep(interval)


def cursor_row(screen):
    """光标所在行原文(窗口相对坐标;光标越界返回空串)。"""
    _, y = screen['cursor']
    if 0 <= y < len(screen['rows']):
        return screen['rows'][y]
    return ''


def format_screen(screen):
    """非空行调试转储(失败信息用)。"""
    if not screen:
        return '(无屏幕快照)'
    lines = [f"{screen['width']}x{screen['height']} cursor={screen['cursor']}"]
    lines += [f'[{i:02d}] {row.rstrip()!r}'
              for i, row in enumerate(screen['rows']) if row.strip()]
    return '\n'.join(lines)


# --------------------------------------------------------------------------
# 会话编排:桥 + connect 子进程 + 控制台附着
# --------------------------------------------------------------------------

class ConsoleSession:
    """桥 + connect 客户端 + 控制台附着的完整真实用户会话(每场景独立)。"""

    def __init__(self, shell=DEFAULT_SHELL, cols=120, rows=30, python=None, root=None):
        self.shell = shell
        self.cols = cols
        self.rows = rows
        self.python = str(python or sys.executable)
        self.root = Path(root) if root else ROOT
        self.tcp = free_port()
        # 桥不传 --control 时缺省 control=tcp+1(shared_serial_bridge.py:89),
        # 与 connect 的 --control 缺省(契约 §2.4)天然对齐:connect 的尺寸
        # 上报才打得中桥控制口(单独取临时口会让上报静默失联)。
        self.control = self.tcp + 1
        self.bridge = None
        self.child = None
        self.console_restored = False
        self._restore_pid = None
        self._attached = False
        self._stopped = False
        self._log_dir = None
        self._log_path = None

    # -- 生命周期 ---------------------------------------------------------

    def start(self):
        """起桥 → 起 connect(CREATE_NEW_CONSOLE)→ 附着控制台 → 归一几何 → 等提示符。"""
        try:
            self._spawn_bridge()
            self._wait_bridge_ready()
            self._spawn_child()
            self._attach()
            self.resize_console(self.cols, self.rows)
            self._wait_prompt()
        except BaseException:
            self.close()
            raise
        return self

    def close(self):
        """detach 控制台 → kill connect → 控制口 service.stop → wait→kill 桥。

        进程级零残留(子进程与桥必终止);临时日志目录尽力清理——
        OpenConsole/ConPTY 句柄迟释与 rmtree 存在竞态,短退避重试,仍失败则
        留给 %TEMP% 由系统回收(评审 F5)。"""
        if self._stopped:
            return
        self._stopped = True
        if self._attached:
            self._attached = False
            detach_console(self._restore_pid)
            self.console_restored = True
        if self.child is not None:
            if self.child.poll() is None:
                kill_tree(self.child.pid)
            try:
                self.child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                pass
        if self.bridge is not None and self.bridge.poll() is None:
            try:
                client = Client('127.0.0.1', self.control, timeout=3)
                try:
                    client.call('service.stop')
                finally:
                    client.close()
            except Exception:
                pass  # 控制口已死时直接走 kill 兜底
            try:
                self.bridge.wait(timeout=5)
            except subprocess.TimeoutExpired:
                kill_tree(self.bridge.pid)
                try:
                    self.bridge.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    pass
        if self._log_dir is not None:
            self._cleanup_log_dir()

    @property
    def log_dir(self):
        """临时日志目录;close() 清理成功后为 None(尽力清理,残留可由此可见)。"""
        return self._log_dir

    def _cleanup_log_dir(self):
        """尽力清理临时日志目录(评审 F5):短退避重试;仍失败则留给 %TEMP%。"""
        directory = self._log_dir
        for delay in (0.0, 0.1, 0.25, 0.5):
            if delay:
                time.sleep(delay)
            try:
                shutil.rmtree(directory)
                self._log_dir = None
                return
            except OSError:
                continue  # 句柄迟释竞态:稍后重试
        shutil.rmtree(directory, ignore_errors=True)  # 最终兜底
        self._log_dir = None

    def __enter__(self):
        if self.bridge is None and self.child is None:
            self.start()
        return self

    def __exit__(self, *exc_info):
        self.close()
        return False

    # -- 操作 -------------------------------------------------------------

    def screen(self):
        return read_screen()

    def type_keys(self, text):
        type_keys(text)

    def resize_console(self, width, height):
        """重设子控制台几何(须处于附着状态)。"""
        set_console_geometry(width, height)

    def wait_screen(self, predicate, timeout=15.0, interval=0.05, stable=1, message=None):
        """轮询读屏直到 predicate 连续 stable 次成立;超时抛带屏幕转储的断言。"""
        deadline = time.monotonic() + timeout
        hits = 0
        last = None
        while time.monotonic() < deadline:
            last = read_screen()
            try:
                ok = bool(predicate(last))
            except Exception:
                ok = False
            hits = hits + 1 if ok else 0
            if hits >= stable:
                return last
            time.sleep(interval)
        detail = f'\n{message}' if message else ''
        raise AssertionError(f'屏幕在 {timeout:.0f}s 内未达预期状态:\n{format_screen(last)}{detail}')

    # -- 内部 -------------------------------------------------------------

    def _spawn_bridge(self):
        self._log_dir = tempfile.mkdtemp(prefix='console_user_bridge_')
        self._log_path = Path(self._log_dir) / 'bridge.log'
        # stdout/stderr 落盘而非 DEVNULL:启动失败诊断需要(评审 F2)。
        with open(Path(self._log_dir) / 'bridge.stdout', 'wb') as out_f, \
                open(Path(self._log_dir) / 'bridge.stderr', 'wb') as err_f:
            try:
                self.bridge = subprocess.Popen(
                    [self.python, str(BRIDGE_SCRIPT), 'bridge', '--port', self.shell,
                     '--tcp', str(self.tcp),
                     '--proc-conpty', 'on', '--log', str(self._log_path)],
                    cwd=str(self.root), stdout=out_f, stderr=err_f)
            except OSError as exc:
                raise BridgeStartupError(f'起桥失败: {exc}') from exc

    def _startup_diagnosis(self, headline):
        """桥启动失败诊断:端口/退出码/日志与 stderr 末尾(评审 F2)。"""
        lines = [headline,
                 f'tcp={self.tcp} control={self.control} shell={self.shell}',
                 f'bridge exitcode={self.bridge.poll() if self.bridge else None}']
        if self._log_dir is not None:
            for name in ('bridge.stderr', 'bridge.stdout', 'bridge.log'):
                path = Path(self._log_dir) / name
                if not path.exists():
                    continue
                try:
                    tail = path.read_text(encoding='utf-8', errors='replace').splitlines()[-8:]
                except OSError:
                    continue
                if tail:
                    lines.append(f'--- {name} 末尾 ---')
                    lines.extend(tail)
        return '\n'.join(lines)

    def _wait_bridge_ready(self, timeout=10.0):
        """等桥 raw TCP 可达、进程存活,并探测控制口 status 可达(评审 F2:
        tcp+1 被占用时桥会早退,必须 fail 而非静默——启动探测失败抛
        BridgeStartupError 并附诊断)。"""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.bridge.poll() is not None:
                raise BridgeStartupError(self._startup_diagnosis('bridge 提前退出'))
            try:
                probe = socket.create_connection(('127.0.0.1', self.tcp), timeout=0.3)
            except OSError:
                time.sleep(0.05)
                continue
            probe.close()
            self._wait_control_ready()
            return
        raise BridgeStartupError(
            self._startup_diagnosis(f'bridge 未在 {timeout:.0f}s 内监听 TCP {self.tcp}'))

    def _wait_control_ready(self, timeout=3.0):
        """控制口 status 可达性探测(桥进程存活但控制口被占/未绑的死形态)。"""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.bridge.poll() is not None:
                raise BridgeStartupError(self._startup_diagnosis('bridge 在控制口探测期退出'))
            try:
                client = Client('127.0.0.1', self.control, timeout=1)
                try:
                    client.call('status')
                finally:
                    client.close()
                return
            except Exception:
                time.sleep(0.05)
        raise BridgeStartupError(
            self._startup_diagnosis(f'bridge 控制口 {self.control} 不可达(status 探测失败)'))

    def _spawn_child(self):
        try:
            self.child = subprocess.Popen(
                [self.python, str(BRIDGE_SCRIPT), 'connect', '--host', '127.0.0.1',
                 '--tcp', str(self.tcp)],
                cwd=str(self.root), creationflags=subprocess.CREATE_NEW_CONSOLE)
        except OSError as exc:
            raise BridgeStartupError(
                self._startup_diagnosis(f'起 connect 失败: {exc}')) from exc

    def _attach(self):
        self._restore_pid = original_console_pid()
        try:
            attach_console(self.child.pid)
        except OSError:
            detach_console(self._restore_pid)  # 恢复原控制台再上抛
            self.console_restored = True
            raise
        self._attached = True

    def _wait_prompt(self, timeout=30.0):
        def prompt_ready(screen):
            row = cursor_row(screen).rstrip()
            x, y = screen['cursor']
            # PSReadLine 提示符带尾随空格:光标停在 rstrip 行尾或其后一格。
            return (row.endswith('>') and 0 <= y < screen['height']
                    and x - len(row) in (0, 1))

        self.wait_screen(prompt_ready, timeout=timeout, interval=0.1, stable=2,
                         message=f'未等到 shell 提示符(shell={self.shell})')


def _smoke():
    """手工冒烟:逐步打印屏幕,核对驱动与缩窗行为(修缺陷时的人工核对工具)。"""
    notes = []

    def note(tag, screen=None, error=None):
        text = f'--- {tag}'
        if error is not None:
            text += f'\n{error}'
        elif screen is not None:
            text += f'\n{format_screen(screen)}'
        notes.append(text)

    session = ConsoleSession()
    session.start()
    try:
        note('prompt ready', session.screen())
        session.type_keys('z')
        note("typed 'z'", session.wait_screen(
            lambda sc: cursor_row(sc).rstrip().endswith('z'), timeout=10))
        session.resize_console(90, 24)
        note('resized 90x24', session.screen())
        session.type_keys('q')
        try:
            note("typed 'q'", session.wait_screen(
                lambda sc: cursor_row(sc).rstrip().endswith('zq'), timeout=10))
        except AssertionError as exc:
            note("typed 'q'(缩窗后渲染异常)", error=str(exc))
        session.type_keys('\b')
        try:
            note('backspace', session.wait_screen(
                lambda sc: cursor_row(sc).rstrip().endswith('z')
                and 'zq' not in cursor_row(sc), timeout=8))
        except AssertionError as exc:
            note('backspace(当前缺陷:双删,预期红)', error=str(exc))
    finally:
        session.close()
    note(f'cleanup child.poll={session.child.poll()} bridge.poll={session.bridge.poll()} '
         f'console_restored={session.console_restored}')
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    print('\n'.join(notes))


if __name__ == '__main__':
    _smoke()
