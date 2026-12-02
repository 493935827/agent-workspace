# -*- coding: utf-8 -*-
"""Byte-level repro: type one char into a proc:// ConPTY bridge, dump raw echo."""
import os
import socket
import subprocess
import sys
import time

ROOT = r"D:\App\agent-workspace\skills\serial-debug"
PY = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
BRIDGE = os.path.join(ROOT, "scripts", "shared_serial_bridge.py")
TCP = 18890

proc = subprocess.Popen(
    [PY, BRIDGE, "bridge", "--port", "proc://powershell", "--tcp", str(TCP),
     "--proc-conpty", "on"],
    cwd=ROOT,
    stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
sock = None
try:
    time.sleep(1.5)
    sock = socket.create_connection(("127.0.0.1", TCP), timeout=5)
    sock.settimeout(0.05)
    buf = bytearray()
    deadline = time.time() + 8
    while time.time() < deadline:
        try:
            chunk = sock.recv(65536)
            if not chunk:
                break
            buf.extend(chunk)
        except socket.timeout:
            if b"PS " in bytes(buf) or b">" in bytes(buf):
                break
    print("=== startup ===")
    print(repr(bytes(buf).decode("utf-8", "replace")))

    def type_bytes(data, wait=1.2):
        sock.sendall(data)
        time.sleep(wait)
        out = bytearray()
        while True:
            try:
                chunk = sock.recv(65536)
                if not chunk:
                    break
                out.extend(chunk)
            except socket.timeout:
                break
        return bytes(out)

    for label, data in [("type 'a'", b"a"), ("type 'b'", b"b"),
                        ("backspace \\x08", b"\x08"),
                        ("backspace \\x7f", b"\x7f"),
                        ("type 'z'", b"z"),
                        ("enter", b"\r")]:
        out = type_bytes(data)
        print(f"=== {label} ===")
        print("text:", repr(out.decode("utf-8", "replace")))
        print("hex :", out.hex(" "))
finally:
    if sock is not None:
        try:
            sock.close()
        except OSError:
            pass
    proc.terminate()
    try:
        out, _ = proc.communicate(timeout=10)
        print("=== bridge stdout ===")
        print(out.decode("utf-8", "replace"))
    except subprocess.TimeoutExpired:
        proc.kill()
