# -*- coding: utf-8 -*-
"""Real-user repro: spawn the real connect client in a real console window,
inject real key events (WriteConsoleInput), and read back the screen cells
the user would actually see (ReadConsoleOutput)."""
import ctypes
import os
import socket
import subprocess
import sys
import time
from ctypes import wintypes

ROOT = r"D:\App\agent-workspace\skills\serial-debug"
PY = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
BRIDGE = os.path.join(ROOT, "scripts", "shared_serial_bridge.py")
TCP = 18890

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 1
FILE_SHARE_WRITE = 2
OPEN_EXISTING = 3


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


def open_con(name, access):
    handle = kernel32.CreateFileW(name, access, FILE_SHARE_READ | FILE_SHARE_WRITE,
                                  None, OPEN_EXISTING, 0, None)
    if handle == INVALID_HANDLE_VALUE or handle is None:
        raise OSError(f"cannot open {name}: WinError {ctypes.get_last_error()}")
    return handle


def attach(pid):
    if not kernel32.FreeConsole():
        pass  # no console attached yet is fine
    if not kernel32.AttachConsole(pid):
        raise OSError(f"AttachConsole({pid}) failed: WinError {ctypes.get_last_error()}")


def read_screen():
    out = open_con("CONOUT$", GENERIC_READ)
    try:
        info = CONSOLE_SCREEN_BUFFER_INFO()
        if not kernel32.GetConsoleScreenBufferInfo(out, ctypes.byref(info)):
            raise OSError("GetConsoleScreenBufferInfo failed")
        width = info.srWindow.Right - info.srWindow.Left + 1
        height = info.srWindow.Bottom - info.srWindow.Top + 1
        rect = SMALL_RECT(info.srWindow.Left, info.srWindow.Top,
                          info.srWindow.Right, info.srWindow.Bottom)
        buf = (CHAR_INFO * (width * height))()
        if not kernel32.ReadConsoleOutputW(out, buf, COORD(width, height), COORD(0, 0),
                                           ctypes.byref(rect)):
            raise OSError("ReadConsoleOutputW failed")
        rows = []
        for y in range(height):
            row = "".join(buf[y * width + x].Char.UnicodeChar for x in range(width))
            rows.append(row)
        return dict(width=width, height=height, cursor=(info.dwCursorPosition.X, info.dwCursorPosition.Y), rows=rows)
    finally:
        kernel32.CloseHandle(out)


def type_keys(text):
    conin = open_con("CONIN$", GENERIC_WRITE)
    try:
        written = wintypes.DWORD()
        records = []
        for ch in text:
            vk = ord(ch.upper()) if ch.isalnum() else {"\r": 0x0D, "\b": 0x08}.get(ch, ord(ch) & 0xFF)
            for down in (True, False):
                rec = INPUT_RECORD()
                rec.EventType = 1
                rec.Event.KeyEvent.bKeyDown = down
                rec.Event.KeyEvent.wRepeatCount = 1
                rec.Event.KeyEvent.wVirtualKeyCode = vk
                rec.Event.KeyEvent.wVirtualScanCode = 0
                rec.Event.KeyEvent.Char.UnicodeChar = ch
                rec.Event.KeyEvent.dwControlKeyState = 0
                records.append(rec)
        arr = (INPUT_RECORD * len(records))(*records)
        if not kernel32.WriteConsoleInputW(conin, arr, len(records), ctypes.byref(written)):
            raise OSError("WriteConsoleInputW failed")
    finally:
        kernel32.CloseHandle(conin)


def dump(tag, screen):
    print(f"--- {tag}: {screen['width']}x{screen['height']} cursor={screen['cursor']}")
    for i, row in enumerate(screen["rows"]):
        if row.strip():
            print(f"  [{i:02d}] {row.rstrip()!r}")


def main():
    bridge = subprocess.Popen(
        [PY, BRIDGE, "bridge", "--port", "proc://powershell", "--tcp", str(TCP),
         "--proc-conpty", "on"],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    child = None
    try:
        time.sleep(2.5)
        child = subprocess.Popen(
            [PY, BRIDGE, "connect", "--tcp", str(TCP)],
            cwd=ROOT, creationflags=subprocess.CREATE_NEW_CONSOLE)
        time.sleep(2.5)
        attach(child.pid)
        try:
            dump("initial screen", read_screen())
            time.sleep(0.5)
            type_keys("a")
            time.sleep(1.5)
            dump("after typing 'a'", read_screen())
            type_keys("b")
            time.sleep(1.5)
            dump("after typing 'b'", read_screen())
            type_keys("\b")
            time.sleep(1.5)
            dump("after BACKSPACE", read_screen())
            type_keys("\r")
            time.sleep(2.5)
            dump("after ENTER", read_screen())
        finally:
            kernel32.FreeConsole()
    finally:
        if child is not None:
            child.kill()
        bridge.terminate()
        try:
            out, _ = bridge.communicate(timeout=10)
            print("--- bridge log ---")
            print(out.decode("utf-8", "replace"))
        except subprocess.TimeoutExpired:
            bridge.kill()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
