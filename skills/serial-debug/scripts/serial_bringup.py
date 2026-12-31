"""ATOM02 ICON die bring-up console (non-modal dialog for the Qt workbench).

Wraps the battle-tested scripts instead of reimplementing them — the dialog
only assembles arguments, spawns hidden QProcesses and streams their output
into a log pane:

  - SRAM 一键重载 / 取证探针 / 交互调试窗 -> die-bringup recover_icon_sram.ps1
  - ICON die bin 直写烧录 / 探测         -> die-bringup windows/atom_burn/icon_die_burn.py
                                              （自包含：按住 CPU 复位 -> 写 bin 非零岛到
                                               SRAM（稀疏跳零）-> 回读校验 -> 释放复位起跑；
                                               10 字节帧/32 位地址，与 ATOM die 的 9 字节
                                               帧协议不同；CH347/FT232 后端随技能分发）
  - ATOM die SPI 烧录 / VECT+放行 / 探测  -> die-bringup windows/atom_burn/atom_die_burn.py
                                             （自包含：写 SRAM -> 设 reset vector ->
                                              释放 CPU 复位；烧录/VECT 地址可指定；
                                              CH347/FT232 后端随技能分发，不依赖工程仓库）
  - ATOM die JTAG 连接测试 / gdb 调试     -> WCH OpenOCD（%USERPROFILE%\\CH347_Tool，CH347F
                                             走 CH347DLL+WCH 驱动，不换驱动）+ 工程
                                             v542\\gdb_wrapper_ch347.bat（独立窗口交互 gdb，
                                             自动拉起/清理 OpenOCD；ANDES_ROOT 注入 v532；
                                             串口桥页勾选『dbg 桥』则改为共享终端桥跑同一份 bat）
  - SPI flash 烧写 / JEDEC 探测          -> <repo>/ICON_DIE/validation/c/burn_flash/burn_flash.ps1
  - 固件编译 LOAD|BURN x Debug x clean    -> compile_without_ide (cygwin bash + make,
                                             same environment as v532/build_wrapper.bat)
  - ATOM die 固件编译 LOAD|BURN|XIP       -> ATOM_DIE compile_without_ide（同 v532
                                             build_wrapper.bat，但 32 位软浮点工具链
                                             nds32le-elf-newlib-v5——别用 -v5d 硬浮点）
  - ATOM die flash 烧写（尽力而为）      -> <repo>/ATOM_DIE/validation/c/Flash Algo/
                                             target_burn_frontend.exe（--addr 真实传参，
                                             连 ICEman/OpenOCD telnet :4444；后端不在线
                                             先明确提示「ATOM 2.0 die 不走 flash 启动」）
  - 共享串口桥 启动/停止/状态             -> serial_console.ps1 (same skill)

「停止」= taskkill /PID <pid> /T /F 杀整棵子进程树。recover 不自带起桥：勾选
「重载前自动起桥」时先跑 serial_console -Action Start，成败都继续重载。
"""
from __future__ import annotations

import codecs
import json
import os
import shlex
import socket
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QProcess, QProcessEnvironment
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox,
    QTabWidget, QVBoxLayout, QWidget)

from serial_gui_qt_prototype import button, label, row, set_role


def app_dir():
    """Base dir for user-writable files (settings/logs)。

    Frozen (PyInstaller onefile) 时 __file__ 落在每次运行都重新解压的临时目录，
    设置会丢；锚到 exe 所在目录。源码运行时保持 scripts/ 目录。
    serial_common.app_dir 已被并行会话的终端渲染改造移除（2026-12-08），
    bring-up 侧本地化同款实现（serial_gui_qt._app_dir 同语义）。
    """
    import sys
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).parent
    return Path(__file__).parent


# JTAG 三条路线（ATOM2.0 两个 die 都支持，2026-12-08 确认；ICON/ATOM 两页引用）
JTAG_ROUTES = (
    "① J-Link：JLinkGDBServer :2331 —— 本机实测最全，日常首选",
    "② CH347 + OpenOCD：WCH 官方构建（CH347F 走 WCH 驱动，不换驱动）",
    "③ ICEman：Andes ICE —— vendor ASIC 侧实测过；本机曾报 Can not open usb",
)


def _jtag_routes_label(note: str) -> QLabel:
    lab = QLabel("JTAG 路线一览（三选一）\n" + "\n".join(JTAG_ROUTES) + "\n" + note)
    lab.setWordWrap(True)
    return lab

# ---------- machine-specific defaults (换机器改这里，与 bringup_gui.ps1 保持一致) ----------
DEFAULT_REPO = r"C:\QUAN\Code\ATOM02_ate"
CYGBASH = r"C:\Andestech\AndeSight_STD_v532\cygwin\bin\bash.exe"
TOOLCHAIN_CYG = "/cygdrive/c/Andestech/AndeSight_STD_v532/toolchains/nds64le-elf-newlib-v5d/bin"
ATOM_TOOLCHAIN_CYG = "/cygdrive/c/Andestech/AndeSight_STD_v532/toolchains/nds32le-elf-newlib-v5/bin"
DIE_BRINGUP_WIN = Path(r"C:\Users\E0465\.agents\skills\die-bringup\windows")
CH347_OOCD_HOME = os.path.expandvars(r"%USERPROFILE%\CH347_Tool")  # OpenOCD 安装根（其下 openocd\bin）
CH347_ANDES_ROOT = r"C:\Andestech\AndeSight_STD_v532"              # gdb_wrapper_ch347.bat 的 ANDES_ROOT
JLINK_DIR = r"C:\Program Files\SEGGER\JLink_V796f"                 # J-Link PLUS V11（两块板共用）
ANDES_V532 = r"C:\Andestech\AndeSight_STD_v532"                    # 本机 AndeSight（v542 未装）
ICEMAN_PORT = 9901                                                 # ICEman -p（repo v542\iceman_wrapper.bat 同款）
BRIDGE_HOST = "127.0.0.1"
BRIDGE_TCP = 8888
# dbg 桥：proc://cmd 终端桥包交互 gdb（人/agent 共享同一条 gdb 会话）。
# 端口规划：8888=共享串口桥、8890/8891=共享终端桥（Workbench），8892/8893=dbg 桥。
DBG_BRIDGE_TCP = 8892
DBG_BRIDGE_CONTROL = 8893
CREATE_NO_WINDOW = 0x08000000

RECOVER_HINTS = {
    1: "退出码1：app 已起但串口没验到 — 先看桥在不在线（多半是桥，不是板）",
    2: "退出码2：load 失败（回读不符/链路掉），脚本已自动换新会话重试过",
    3: "退出码3：环境错误（镜像/工具缺失）",
}

ATOM_HINTS = {
    2: "退出码2：SRAM 回读校验失败（或参数用法错误）— CPU 在跑时覆写会偶发错字节，断电冷态重烧",
    3: "退出码3：参数/镜像/适配器错误（CH347 没插、被占用等）",
}

ICON_HINTS = {
    2: "退出码2：SRAM 回读校验失败（或参数用法错误）— CPU 在跑时覆写会偶发错字节，断电冷态重烧",
    3: "退出码3：参数/镜像/适配器错误（CH347 没插、被占用等）",
}

ATOM_PYTHON = "python"   # 跑 atom_die_burn.py 的解释器（只需标准库+ctypes）

DEFAULT_SETTINGS = {
    "repo": DEFAULT_REPO,
    "image": "",
    "flash": "",
    "flash_offset": "0x0",
    "mode": "LOAD",
    "debug": True,
    "skip_probe": False,
    "no_console_check": False,
    "no_retry": False,
    "auto_bridge": True,
    "no_boot": False,
    "make_clean": False,
    "icon_bin": "",
    "icon_addr": "0x0",
    "icon_adapter": "ch347",
    "icon_verify": True,
    "icon_release": True,
    "atom_bin": "",
    "atom_addr": "0xEC0000",
    "atom_vect": "",
    "atom_die": 0,
    "atom_adapter": "ch347",
    "atom_verify": True,
    "atom_release": True,
    "atom_hold": False,
    "atom_mode": "LOAD",
    "atom_debug": False,
    "atom_clean": False,
    "atom_flash": "",
    "atom_flash_addr": "0x0",
    "atom_flash_verify": True,
    "ch347_elf": "",
    "ch347_andes": CH347_ANDES_ROOT,
    "ch347_oocd": CH347_OOCD_HOME,
    "icon_ch347_elf": "",
    "dbg_bridge": False,
}


def powershell_exe():
    root = os.environ.get("SystemRoot", r"C:\Windows")
    return str(Path(root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe")


def skill_root():
    """Skill root (scripts/ parent). Frozen exe ships inside windows\, so never
    anchor to the onefile temp extraction dir — use the exe location instead."""
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).resolve().parent.parent
    return Path(__file__).resolve().parent.parent


def serial_console_ps1():
    """serial_console.ps1 that owns the managed bridge (same skill preferred)."""
    local = skill_root() / "windows" / "serial_console.ps1"
    if local.exists():
        return str(local)
    return r"C:\Users\E0465\.agents\skills\serial-debug\windows\serial_console.ps1"


def recover_ps1():
    """recover_icon_sram.ps1 lives in the die-bringup skill."""
    primary = DIE_BRINGUP_WIN / "recover_icon_sram.ps1"
    if primary.exists():
        return str(primary)
    return str(skill_root() / "windows" / "recover_icon_sram.ps1")


def atom_burn_script():
    """Self-contained ATOM die burner shipped with the die-bringup skill
    (windows/atom_burn/atom_die_burn.py + CH347/FT232 backends + DLLs)."""
    primary = DIE_BRINGUP_WIN / "atom_burn" / "atom_die_burn.py"
    if primary.exists():
        return str(primary)
    return str(skill_root() / "windows" / "atom_burn" / "atom_die_burn.py")


def icon_burn_script():
    """Self-contained ICON die burner shipped with the die-bringup skill
    (windows/atom_burn/icon_die_burn.py; shares the CH347/FT232 backends + DLLs
    with atom_die_burn.py — 10-byte frames / 32-bit addresses instead of 9/24)."""
    primary = DIE_BRINGUP_WIN / "atom_burn" / "icon_die_burn.py"
    if primary.exists():
        return str(primary)
    return str(skill_root() / "windows" / "atom_burn" / "icon_die_burn.py")


def cygwin_path(win_path: str) -> str:
    win_path = win_path.replace("\\", "/")
    if len(win_path) >= 2 and win_path[1] == ":":
        return "/cygdrive/%s%s" % (win_path[0].lower(), win_path[2:])
    return win_path


def ps_command(script: str, argline: str = ""):
    """(program, arguments) running a .ps1 with UTF-8 forced stdout."""
    inner = "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; & '%s'%s" % (
        script, (" " + argline) if argline else "")
    return powershell_exe(), ["-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", inner]


def recover_argline(repo, image="", skip_probe=False, no_console_check=False, no_retry=False, probe_only=False):
    args = ["-RepoPath '%s'" % repo]
    if probe_only:
        args.insert(0, "-ProbeOnly")
    elif image:
        args.append("-Image '%s'" % image)
    if skip_probe:
        args.append("-SkipProbe")
    if no_console_check:
        args.append("-NoConsoleCheck")
    if no_retry:
        args.append("-NoRetry")
    return " ".join(args)


def atom_burn_command(script, bin_path="", addr="0xEC0000", vect="", die=0,
                      adapter="ch347", verify=True, release=True, hold=False,
                      release_only=False, probe_only=False, python=ATOM_PYTHON):
    """(program, arguments) running the self-contained atom_die_burn.py.

    流程：写 bin 到 SRAM（--addr，可指定）-> 回读校验 -> 设 reset vector
    （--vect，可指定，默认=烧录地址）-> 释放 CPU 复位（SYS_REG_RST bit4）。
    """
    args = [str(script)]
    if bin_path:
        args += ["--bin", str(bin_path)]
    if addr:
        args += ["--addr", str(addr)]
    if vect:
        args += ["--vect", str(vect)]
    if die:
        args += ["--die", str(die)]
    if adapter and adapter.lower() != "ch347":
        args += ["--adapter", adapter.lower()]
    if not verify:
        args.append("--no-verify")
    if not release:
        args.append("--no-release")
    if hold:
        args.append("--hold-reset")
    if release_only:
        args.append("--release-only")
    if probe_only:
        args.append("--probe-only")
    return python, args


def atom_release_command(die=0, python=ATOM_PYTHON):
    """(program, arguments) 跑 atom_die_burn.py --release-only：
    仅设 SYS_REG_VECT + 释放 CPU 复位（不写 SRAM）。ATOM die 上电 CPU 在
    复位里，不先释放则 OpenOCD examine 永远失败（Hart 0 unavailable），
    gdb 一连就被掐（Remote connection closed）。"""
    return atom_burn_command(atom_burn_script(), bin_path="", addr="",
                             die=die, release_only=True, python=python)


def atom_release_reset(die=0, timeout=120, python=ATOM_PYTHON):
    """同步执行释放复位，返回 (ok, output)；output 为 stdout+stderr 合并尾部。"""
    program, arguments = atom_release_command(die=die, python=python)
    try:
        proc = subprocess.run([str(program)] + [str(a) for a in arguments],
                              capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, "自动释放复位执行失败：%s" % exc
    output = ((proc.stdout or b"") + (proc.stderr or b"")).decode("utf-8", "replace")
    return proc.returncode == 0, output.strip()[-2000:]


def icon_burn_command(script, bin_path="", addr="0x0", adapter="ch347",
                      verify=True, release=True, probe_only=False,
                      python=ATOM_PYTHON):
    """(program, arguments) running the self-contained icon_die_burn.py.

    流程：按住 CPU 复位（RCC srstcon0 bit10=0）-> 写 bin 双岛到 SRAM（--addr 起，
    LOAD-ram1 平铺镜像跳 16MB 零洞）-> 全量回读校验 -> 释放 CPU 复位（bit10=1，
    CPU 从复位向量起跑）。ICON die 与 ATOM die 不同：无需设 SYS_REG_VECT，
    复位释放即从 SRAM 镜像起跑。
    """
    args = [str(script)]
    if bin_path:
        args += ["--bin", str(bin_path)]
    if addr:
        args += ["--addr", str(addr)]
    if adapter and adapter.lower() != "ch347":
        args += ["--adapter", adapter.lower()]
    if not verify:
        args.append("--no-verify")
    if not release:
        args.append("--no-release")
    if probe_only:
        args.append("--probe-only")
    return python, args


def make_command(repo, mode="LOAD", debug=True, clean=False):
    """(program, arguments) replicating v532/build_wrapper.bat env, with make vars."""
    src_cyg = cygwin_path(str(Path(repo) / "ICON_DIE" / "validation" / "c" / "compile_without_ide"))
    cmd = ("export TERM=dumb; export LANG=en_US.UTF-8; export LC_ALL=en_US.UTF-8; "
           "export PATH=%s:$PATH; cd '%s'; %smake -Otarget -j$(nproc) MODE=%s DEBUG=%d 2>&1"
           % (TOOLCHAIN_CYG, src_cyg, "make clean && " if clean else "", mode, 1 if debug else 0))
    return CYGBASH, ["--login", "-c", cmd]


def bridge_online(host=BRIDGE_HOST, port=BRIDGE_TCP, timeout=0.4):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def dbg_bridge_command(bat, elf=None, andes_root=None,
                       tcp=DBG_BRIDGE_TCP, control=DBG_BRIDGE_CONTROL):
    """(argv, env, log_path) 隐藏窗口拉起一条 proc://cmd 终端桥包交互 gdb。

    与 serial_gui_qt.ShellBridgeStartWorker 同构：--port proc://cmd 解析成
    cmd /Q /K + --proc-args（shlex posix=False 拆分，引号原样保留），gdb 在
    ConPTY 真终端里跑，人与 agent（connect/send --tcp）共享同一条 gdb 会话。
    gdb quit 后 bat 收尾（CH347 wrapper 会回收 OpenOCD），cmd 回到提示符；
    子进程退出只释放端口不退桥（no_respawn，serial_service._disconnect），
    彻底停桥走控制口 service.stop。JLink bat 末尾是 pause，quit 后停在按键提示。

    ANDES_ROOT 注入桥进程 env（gdb_wrapper_ch347.bat 靠它找 gdb/OpenOCD）。
    打包形态没有独立 shared_serial_bridge.py：以 exe 自身 --bridge 双模式入口
    拉起（BringupConsole.exe 见 serial_bringup_main.main，Workbench 同款）。
    """
    proc_args = 'call "%s"' % bat
    if elf:
        proc_args += ' "%s"' % elf
    # 与 gdb 独立窗口同一条解析路径，提前暴露 bat 路径里的坏引号/悬空引号
    tokens = shlex.split(proc_args, posix=False)
    if not tokens or tokens[0].strip('"') != "call":
        raise ValueError("dbg 桥 proc-args 解析异常：%r" % proc_args)
    log_path = app_dir() / "logs" / ("dbg_bridge_%s.log"
                                     % datetime.now().strftime("%Y%m%d_%H%M%S"))
    argv = ["bridge", "--port", "proc://cmd",
            "--host", BRIDGE_HOST, "--tcp", str(tcp), "--control", str(control),
            "--log", str(log_path), "--proc-cwd", str(Path(bat).parent),
            "--proc-args", proc_args]
    env = dict(os.environ)
    if andes_root:
        env["ANDES_ROOT"] = str(andes_root)
    if getattr(sys, "frozen", False):
        return [sys.executable, "--bridge"] + argv, env, log_path
    script = Path(__file__).resolve().parent / "shared_serial_bridge.py"
    return [sys.executable, str(script)] + argv, env, log_path


def dbg_bridge_status(host=BRIDGE_HOST, control=DBG_BRIDGE_CONTROL, timeout=2.0):
    """查询桥的会话状态（控制口 subscribe→state 事件）；不可达/不兼容返回 None。

    返回 dict 含 connected（proc 子进程是否还活着）、reconnect、instance 等，
    用于区分「桥在线且 gdb 会话进行中」与「gdb 已退出只剩驻留桥」
    （no_respawn：proc:// 子进程退出只释放会话，桥进程继续挂着）。
    """
    try:
        with socket.create_connection((host, control), timeout=timeout) as sock:
            stream = sock.makefile("rb")
            sock.sendall(json.dumps({"version": 1, "id": 1, "action": "subscribe",
                                     "params": {}}).encode("ascii") + b"\n")
            ack = json.loads(stream.readline(262145))
            event = json.loads(stream.readline(262145))
    except (OSError, ValueError):
        return None
    if not (isinstance(ack, dict) and ack.get("ok")):
        return None
    state = event.get("state") if isinstance(event, dict) else None
    return state if isinstance(state, dict) else None


def dbg_bridge_stop(host=BRIDGE_HOST, control=DBG_BRIDGE_CONTROL, instance="", timeout=2.0):
    """经控制口发 service.stop 停掉驻留桥；serial_service 要求带 instance 身份。"""
    try:
        with socket.create_connection((host, control), timeout=timeout) as sock:
            stream = sock.makefile("rb")
            sock.sendall(json.dumps({"version": 1, "id": 2, "action": "service.stop",
                                     "params": {"instance": instance}}).encode("ascii") + b"\n")
            resp = json.loads(stream.readline(262145))
    except (OSError, ValueError):
        return False
    return isinstance(resp, dict) and bool(resp.get("ok"))


_DBG_ROUTE_BAT = {
    'icon_ch347': 'icon_gdb_ch347.bat',
    'atom_ch347': 'gdb_wrapper_ch347.bat',
    'atom_jlink': 'atom_jlink_debug.bat',
}


def load_bringup_settings(settings_path=None):
    """(dict) Bring-up 控制台的持久化设置（repo / ch347_elf / ch347_andes 等键同 DEFAULT_SETTINGS）。

    Workbench 的 gdb 调试桥选项与控制台共用同一份 serial_bringup_settings.json，
    路线 bat 定位（尤其 ATOM die v542 的工程内 bat）与 elf 预填都以它为单一来源。
    """
    data = dict(DEFAULT_SETTINGS)
    path = Path(settings_path) if settings_path else \
        app_dir() / "serial_bringup_settings.json"
    try:
        data.update(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return data


def save_bringup_settings(updates, settings_path=None):
    """(Path|None) 合并写回 serial_bringup_settings.json；失败返回 None（best-effort）。

    供 Workbench 的 gdb 调试桥选项持久化路线参数（ch347_elf / ch347_andes）：
    下次打开对话框 elf 栏可直接预填，不用每次手填。值为 None 的键跳过。
    """
    data = load_bringup_settings(settings_path)
    data.update({k: v for k, v in dict(updates).items() if v is not None})
    try:
        path = Path(settings_path) if settings_path else \
            app_dir() / "serial_bringup_settings.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                        encoding="utf-8")
        return path
    except OSError:
        return None


def dbg_route_bat(route_key, repo=None):
    """(Path) gdb 路线 bat 绝对路径；未知路线抛 KeyError。

    atom_ch347 的 gdb_wrapper_ch347.bat 属工程 compile_without_ide\\v542（与
    _ch347_gdb 同一条定位路径，repo 取设置里的 repo 键，缺省 DEFAULT_REPO）；
    icon 与 jlink 的 bat 随 die-bringup 技能分发（DIE_BRINGUP_WIN）。
    """
    if route_key not in _DBG_ROUTE_BAT:
        raise KeyError(route_key)
    if route_key == 'atom_ch347':
        return Path(repo or DEFAULT_REPO) / "ATOM_DIE" / "validation" / "c" / \
            "compile_without_ide" / "v542" / "gdb_wrapper_ch347.bat"
    return DIE_BRINGUP_WIN / _DBG_ROUTE_BAT[route_key]


def atom_make_command(repo, mode="LOAD", debug=False, clean=False):
    """(program, arguments) building the ATOM die firmware.

    复刻 ATOM_DIE v532/build_wrapper.bat 环境（cygwin bash + make -Otarget -jN）；
    32 位软浮点（rv32imaxandes/ilp32）必须用 nds32le-elf-newlib-v5 工具链——
    -v5d 变体是硬浮点 double ABI，链接报 can't link double-float modules with
    soft-float modules。MODE：LOAD=SRAM 镜像 / BURN|XIP=flash 面向（.bootloader
    @0x300000 + 代码 @0xEC0000）。
    """
    src_cyg = cygwin_path(str(Path(repo) / "ATOM_DIE" / "validation" / "c" / "compile_without_ide"))
    cmd = ("export TERM=dumb; export LANG=en_US.UTF-8; export LC_ALL=en_US.UTF-8; "
           "export PATH=%s:$PATH; cd '%s'; %smake -Otarget -j$(nproc) MODE=%s DEBUG=%d 2>&1"
           % (ATOM_TOOLCHAIN_CYG, src_cyg, "make clean && " if clean else "", mode, 1 if debug else 0))
    return CYGBASH, ["--login", "-c", cmd]


def atom_flash_command(frontend, image, addr="0x0", algorithm="", verify=True,
                       host="127.0.0.1", port=4444):
    """(program, arguments) running the repo's ATOM die flash burner frontend.

    target_burn_frontend.exe：先把 --algorithm-bin（target_burn.bin，flash 算法）
    经 JTAG 后端烧进目标 RAM，再由算法驱动 QSPI flash 写 --image 到 --addr。
    后端 = ICEman/OpenOCD 的 telnet（默认 127.0.0.1:4444）。
    注意：① 前端用 sscanf("0x%x") 解析 --addr，纯十进制会被静默忽略退回 0——
    这里统一把地址规格化成 0x 前缀十六进制再传；② exe 是 cygwin 构建（依赖
    cygwin1.dll），spawn 时必须把 atom_flash_env_path() 前置到 PATH，否则
    0xC0000135 起不来。
    """
    addr_val = int(str(addr), 0)
    args = ["--image", str(image), "--addr", "0x%X" % (addr_val & 0xFFFFFFFF)]
    if algorithm:
        args += ["--algorithm-bin", str(algorithm)]
    if verify:
        args.append("--verify")
    if host and port:
        args += ["--host", str(host), "--telnet", str(port)]
    return str(frontend), args


def atom_flash_env_path():
    """target_burn_frontend.exe 是 cygwin 构建（依赖 cygwin1.dll）：返回要前置到
    子进程 PATH 的目录（v532 cygwin\\bin）。"""
    return str(Path(CYGBASH).parent)


def ch347_probe_command(oocd_home, cfg):
    """(program, arguments) running the WCH OpenOCD one-shot chain test.

    CH347F JTAG 路线（2026-12-03/04 实测）：WCH 官方 OpenOCD（走 CH347DLL+WCH
    驱动，接口保持出厂 CH341_A64 绑定不换驱动）单发 init/halt/reg pc/shutdown，
    读回 pc 即全链路（扫链->examine->halt）通过。cfg 由工程 v542 目录提供
    （speed 500、telnet_port/tcl_port 0 避开常驻 ICEman 的 4444/6666）。
    """
    home = Path(oocd_home)
    return str(home / "openocd" / "bin" / "openocd.exe"), [
        "-s", str(home / "openocd" / "share" / "openocd" / "scripts"),
        "-f", str(cfg),
        "-c", "init", "-c", "halt", "-c", "reg pc", "-c", "shutdown"]


def ch347_gdb_cmdline(bat, elf, andes_root):
    """(command line, env) 独立控制台窗口跑 gdb_wrapper_ch347.bat（交互 gdb）。

    wrapper 自己拉起/复用 OpenOCD（3333）并在 gdb 退出后清理，非交互槽不能
    占用 GUI 的 QProcess —— 用独立控制台窗口。
    ANDES_ROOT 必须显式注入（wrapper 默认 D:\\Andestech...，本机只有 C 盘 v532）。

    坑（2026-12-04 实锤）：QProcess.startDetached 对含引号的参数做 MSVC 风格
    转义（内部 " 变 \\"），cmd 不认 → `call "…bat"` 变坏 token 报 not
    recognized，wrapper 根本没跑、cmd 报错即退 = 窗口一闪而过。所以命令行
    用【字符串原样】传（subprocess 字符串命令行不经 list2cmdline 转义），
    环境变量走 env 而不是 cmd 的 set。
    """
    cmdline = 'cmd /c call "' + str(bat) + '"'
    if elf:
        cmdline += ' "' + str(elf) + '"'
    env = dict(os.environ)
    env['ANDES_ROOT'] = str(andes_root)
    return cmdline, env


# die -> (JLinkGDBServer device 名, 交互 gdb exe)。ICON 交互 gdb 用 v532 的
# nds64le-elf-mculib-v5\riscv64-elf-gdb（repo tools\gdb_debug_window.bat 同款），
# ATOM 用 nds32le-elf-newlib-v5\riscv32-elf-gdb（ND100-DDC200 实测那套）。
JLINK_DIE_PROFILES = {
    "atom": {"device": "RV32", "gdb": r"toolchains\nds32le-elf-newlib-v5\bin\riscv32-elf-gdb.exe"},
    "icon": {"device": "RV64", "gdb": r"toolchains\nds64le-elf-mculib-v5\bin\riscv64-elf-gdb.exe"},
}


def jlink_probe_command(die, jlink_dir=JLINK_DIR, andes_root=ANDES_V532,
                        port=2331, speed=4000):
    """(program, arguments) JLink 一次性链路探测（die-bringup\\windows\\jlink_probe.ps1）。

    临时起 JLinkGDBServerCL -singlerun（:port），监听后 gdb batch 连上
    target remote + info registers pc，再收掉临时服务端；读回 pc = 链路通
    （板断电/排线松时 gdb 连接失败或读不到寄存器）。
    """
    profile = JLINK_DIE_PROFILES[die]
    argline = ("-Die %s -JLinkDir '%s' -AndesRoot '%s' -Device %s -Port %d -Speed %d"
               % (die, jlink_dir, andes_root, profile["device"], port, speed))
    return ps_command(str(DIE_BRINGUP_WIN / "jlink_probe.ps1"), argline)


def jlink_gdb_cmdline(bat, elf):
    """(command line) 独立控制台窗口跑 die-bringup 的 *_jlink_debug.bat（交互 gdb）。

    bat 自带：:2331 不在听就先起 JLinkGDBServer -singlerun，gdb 连 :2331 后停在
    当前位置。字符串命令行原样传（同 ch347_gdb_cmdline 的 MSVC 转义坑）。
    """
    cmdline = 'cmd /c start "gdb-jlink" "' + str(bat) + '"'
    if elf:
        cmdline += ' "' + str(elf) + '"'
    return cmdline


def iceman_cmdline(andes_root=ANDES_V532):
    """(command line) 新控制台窗口启动 ICEman（两 die 同款）。

    -Z v5 -p 9901 -X -c 14 与 repo v542\\iceman_wrapper.bat 一致（wrapper 只是
    经 msys2_shell 包了一层）；gdb 连 127.0.0.1:9901。注意：常驻 ICEman 占
    4444/6666 会挤掉 OpenOCD 的 tcl 绑定。
    """
    exe = str(Path(andes_root) / "ice" / "ICEman.exe")
    return 'cmd /c start "ICEman" "' + exe + '" -Z v5 -p ' + str(ICEMAN_PORT) + ' -X -c 14'


CREATE_NEW_CONSOLE = 0x00000010


class BringupDialog(QDialog):
    """One-stop bring-up console; open from the workbench (non-modal)."""

    def __init__(self, parent=None, *, settings_path=None):
        super().__init__(parent)
        self.setWindowTitle("Bring-up 控制台 — ATOM02 ICON/ATOM die")
        self.resize(880, 600)
        self.setModal(False)
        if parent is not None and parent.styleSheet():
            self.setStyleSheet(parent.styleSheet())
        self.settings_path = Path(settings_path) if settings_path else \
            app_dir() / "serial_bringup_settings.json"
        self.proc = None
        self._action = None
        self._pending_cmd = None
        self._manual_stop = False
        self._streams = {
            name: {"decoder": codecs.getincrementaldecoder("utf-8")(errors="replace"), "tail": ""}
            for name in ("out", "err")
        }
        self._build_ui()
        self._load_settings()
        self._refresh_bridge()

    # ---------------- UI ----------------
    def _build_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 10, 10, 10)
        v.setSpacing(6)

        # ---- 共用区：工程目录（recover/flash/编译按 repo 找文件；ATOM bin 的默认提示也按 repo 算）----
        path_box = QGroupBox("路径")
        pv = QVBoxLayout(path_box)
        pv.setContentsMargins(8, 6, 8, 6)
        pv.setSpacing(4)
        self.repo_edit = QLineEdit()
        self.repo_edit.setMinimumWidth(420)
        pv.addWidget(row(label("工程目录："), self.repo_edit,
                         button("浏览…", self._browse_repo), None, spacing=4))
        v.addWidget(path_box)

        # ---- die 专属功能分页：一次只见一个 die 的功能区；共用功能（路径/日志/停止）留在外层 ----
        self.tabs = QTabWidget()
        v.addWidget(self.tabs)

        # == ICON die 页 ==
        icon_tab = QWidget()
        iv = QVBoxLayout(icon_tab)
        iv.setContentsMargins(4, 6, 4, 6)
        iv.setSpacing(6)
        self.image_edit = QLineEdit()
        self.image_edit.setMinimumWidth(420)
        iv.addWidget(row(label("SRAM 镜像："), self.image_edit,
                         button("默认", self._reset_image),
                         button("浏览…", self._browse_image), None, spacing=4))

        sram_box = QGroupBox("SRAM 烧录（JLink —— 三路线之①）")
        sv = QVBoxLayout(sram_box)
        sv.setContentsMargins(8, 6, 8, 6)
        sv.setSpacing(4)
        sv.addWidget(_jtag_routes_label(
            "本组按钮即路线①；路线②见 ATOM die 页「JTAG 调试」，ICON die 的 CH347+OpenOCD 板级 cfg 待补。"))
        self.btn_recover = button("▶ 烧录 SRAM", self._recover, primary=True)
        self.btn_probe = button("状态探针（只读）", self._probe)
        self.btn_gdb = button("交互调试窗", self._gdb_window)
        sv.addWidget(row(self.btn_recover, self.btn_probe, self.btn_gdb, None, spacing=6))
        self.ck_skip_probe = QCheckBox("跳过前置探针")
        self.ck_no_cc = QCheckBox("跳过串口检查")
        self.ck_no_retry = QCheckBox("失败不自动重试")
        self.ck_auto_bridge = QCheckBox("烧录前自动起桥（离线时）")
        self.ck_auto_bridge.setChecked(True)
        sv.addWidget(row(self.ck_skip_probe, self.ck_no_cc, self.ck_no_retry, None, spacing=6))
        sv.addWidget(self.ck_auto_bridge)
        iv.addWidget(sram_box)

        # ICON die CH347 JTAG 调试（三路线之②）：cfg 在 die-bringup\windows\icon_ch347.cfg，
        # 不带 expected-id——连接测试扫链会打印实际 JTAG ID，确认后回填（2026-12-08 未实测）
        icon_ch347_box = QGroupBox("JTAG 调试（CH347 + OpenOCD —— 三路线之②，未实测）")
        icv = QVBoxLayout(icon_ch347_box)
        icv.setContentsMargins(8, 6, 8, 6)
        icv.setSpacing(4)
        self.icon_ch347_elf_edit = QLineEdit()
        self.icon_ch347_elf_edit.setMinimumWidth(420)
        self.icon_ch347_elf_edit.setPlaceholderText(
            "留空 = <repo>/ICON_DIE/validation/c/compile_without_ide/out/atom_io_emulation.elf"
            "（不存在则裸连）")
        icv.addWidget(row(label("固件 elf："), self.icon_ch347_elf_edit,
                          button("浏览…", self._browse_icon_ch347_elf), None, spacing=4))
        self.btn_icon_ch347_probe = button("连接测试（只读）", self._icon_ch347_probe)
        self.btn_icon_ch347_probe.setToolTip(
            "OpenOCD 单发 init/halt/reg pc/shutdown；cfg 不带 expected-id，"
            "扫链 'tap/device found: 0x…' 即实际 JTAG ID（回填 icon_ch347.cfg 用）")
        self.btn_icon_ch347_gdb = button("▶ gdb 调试窗口", self._icon_ch347_gdb, primary=True)
        self.btn_icon_ch347_gdb.setToolTip("独立控制台跑 die-bringup\\windows\\icon_gdb_ch347.bat"
                                           "（OpenOCD 3333 + riscv64-elf-gdb）")
        icv.addWidget(row(self.btn_icon_ch347_probe, self.btn_icon_ch347_gdb, None, spacing=6))
        icv.addWidget(label("未实测：ICON die 板级参数（JTAG ID/IRLen）待连接测试确认；cfg 无 "
                            "expected-id，探针只验扫链。OpenOCD 目录复用 ATOM 页的设置。", "muted"))
        iv.addWidget(icon_ch347_box)

        # ICON die ICEman（三路线之③）：vendor ASIC 侧实测过；本机 "Can not open usb" 未恢复
        icon_iceman_box = QGroupBox("JTAG 调试（ICEman —— 三路线之③，本机 USB 不可用）")
        iiv = QVBoxLayout(icon_iceman_box)
        iiv.setContentsMargins(8, 6, 8, 6)
        iiv.setSpacing(4)
        self.btn_icon_iceman = button("启动 ICEman 会话", self._iceman_start)
        self.btn_icon_iceman.setToolTip("新控制台跑 <AndeSight>\\ice\\ICEman.exe -Z v5 -p 9901 "
                                        "-X -c 14；gdb 连 127.0.0.1:9901")
        iiv.addWidget(row(self.btn_icon_iceman, None, spacing=6))
        iiv.addWidget(label("启动参数两 die 相同（repo v542\\iceman_wrapper.bat 同款）；本机历史报 Can "
                            "not open usb（2026-10），恢复前预期失败；常驻 ICEman 占 4444/6666 会挤掉 "
                            "OpenOCD。", "muted"))
        iv.addWidget(icon_iceman_box)

        icon_burn_box = QGroupBox("SRAM 烧录（SPI 直写）")
        ibv = QVBoxLayout(icon_burn_box)
        ibv.setContentsMargins(8, 6, 8, 6)
        ibv.setSpacing(4)
        self.icon_bin_edit = QLineEdit()
        self.icon_bin_edit.setMinimumWidth(420)
        ibv.addWidget(row(label("固件 bin："), self.icon_bin_edit,
                          button("默认", self._reset_icon_bin),
                          button("浏览…", self._browse_icon_bin), None, spacing=4))
        self.icon_addr_edit = QLineEdit("0x0")
        self.icon_addr_edit.setMaximumWidth(100)
        self.icon_iface_combo = QComboBox()
        self.icon_iface_combo.addItems(["ch347", "ft232"])
        self.icon_iface_combo.setToolTip("USB-SPI 适配器：ch347=WCH CH347F，ft232=FTDI FT232H")
        ibv.addWidget(row(label("烧录地址："), self.icon_addr_edit,
                          label("适配器："), self.icon_iface_combo, None, spacing=6))
        self.ck_icon_verify = QCheckBox("回读校验")
        self.ck_icon_verify.setChecked(True)
        self.ck_icon_release = QCheckBox("烧完释放复位启动")
        self.ck_icon_release.setChecked(True)
        self.btn_icon_burn = button("▶ 烧录 SRAM", self._icon_burn, primary=True)
        self.btn_icon_probe = button("探测（只读）", lambda: self._icon_burn(probe_only=True))
        ibv.addWidget(row(self.ck_icon_verify, self.ck_icon_release,
                          self.btn_icon_burn, self.btn_icon_probe, None, spacing=6))
        iv.addWidget(icon_burn_box)

        flash_box = QGroupBox("flash 烧录")
        fv = QVBoxLayout(flash_box)
        fv.setContentsMargins(8, 6, 8, 6)
        fv.setSpacing(4)
        self.flash_edit = QLineEdit()
        self.flash_edit.setMinimumWidth(380)
        fv.addWidget(row(label("flash 镜像："), self.flash_edit,
                         button("浏览…", self._browse_flash), None, spacing=4))
        self.btn_burn = button("▶ 烧录 flash", self._burn, primary=True)
        self.btn_jedec = button("读 JEDEC（只读）", self._jedec)
        self.ck_no_boot = QCheckBox("烧完不启动")
        self.flash_offset_edit = QLineEdit("0x0")
        self.flash_offset_edit.setMaximumWidth(90)
        self.flash_offset_edit.setToolTip("flash 内烧写偏移（burn_flash.ps1 -FlashOffset，默认 0）")
        fv.addWidget(row(self.btn_burn, self.btn_jedec, self.ck_no_boot,
                         label("烧录地址："), self.flash_offset_edit, None, spacing=6))
        iv.addWidget(flash_box)

        build_box = QGroupBox("固件编译")
        bv = QVBoxLayout(build_box)
        bv.setContentsMargins(8, 6, 8, 6)
        bv.setSpacing(4)
        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["LOAD", "BURN"])
        self.ck_debug = QCheckBox("Debug 构建")
        self.ck_debug.setChecked(True)
        self.ck_clean = QCheckBox("先 make clean")
        self.btn_build = button("▶ 编译", self._build, primary=True)
        bv.addWidget(row(label("模式："), self.mode_combo, self.ck_debug,
                         self.ck_clean, self.btn_build, None, spacing=6))
        iv.addWidget(build_box)
        iv.addStretch(1)
        self.tabs.addTab(icon_tab, "ICON die")

        # == ATOM die 页 ==
        atom_tab = QWidget()
        tv = QVBoxLayout(atom_tab)
        tv.setContentsMargins(4, 6, 4, 6)
        tv.setSpacing(6)
        atom_box = QGroupBox("SRAM 烧录（SPI 直写）")
        ab = QVBoxLayout(atom_box)
        ab.setContentsMargins(8, 6, 8, 6)
        ab.setSpacing(4)
        self.atom_bin_edit = QLineEdit()
        self.atom_bin_edit.setMinimumWidth(420)
        ab.addWidget(row(label("固件 bin："), self.atom_bin_edit,
                         button("默认", self._reset_atom_bin),
                         button("浏览…", self._browse_atom_bin), None, spacing=4))
        self.atom_addr_edit = QLineEdit("0xEC0000")
        self.atom_addr_edit.setMaximumWidth(100)
        self.atom_vect_edit = QLineEdit()
        self.atom_vect_edit.setMaximumWidth(100)
        self.atom_vect_edit.setPlaceholderText("= 烧录地址")
        self.atom_die_spin = QSpinBox()
        self.atom_die_spin.setRange(0, 63)
        self.atom_die_spin.setToolTip("ft232 后端按 GPIO 片选 0-7；ch347 后端固定 0")
        self.atom_iface_combo = QComboBox()
        self.atom_iface_combo.addItems(["ch347", "ft232"])
        self.atom_iface_combo.setToolTip("USB-SPI 适配器：ch347=WCH CH347F（B0 板），ft232=FTDI FT232H（ATE 板）")
        ab.addWidget(row(label("烧录地址："), self.atom_addr_edit,
                         label("启动向量："), self.atom_vect_edit,
                         label("die："), self.atom_die_spin,
                         label("适配器："), self.atom_iface_combo, None, spacing=6))
        self.ck_atom_verify = QCheckBox("回读校验")
        self.ck_atom_verify.setChecked(True)
        self.ck_atom_release = QCheckBox("烧完设向量 + 释放复位")
        self.ck_atom_release.setChecked(True)
        self.ck_atom_hold = QCheckBox("烧前按住 CPU 复位")
        ab.addWidget(row(self.ck_atom_verify, self.ck_atom_release, self.ck_atom_hold, None, spacing=6))
        self.btn_atom_burn = button("▶ 烧录 SRAM", self._atom_burn, primary=True)
        self.btn_atom_release = button("仅设向量 + 释放复位", lambda: self._atom_burn(release_only=True))
        self.btn_atom_probe = button("探测（只读）", lambda: self._atom_burn(probe_only=True))
        ab.addWidget(row(self.btn_atom_burn, self.btn_atom_release, self.btn_atom_probe, None, spacing=6))
        tv.addWidget(atom_box)

        # ATOM die 固件编译（32 位软浮点工具链，对照 ICON die 页的编译组）
        atom_build_box = QGroupBox("固件编译")
        abv = QVBoxLayout(atom_build_box)
        abv.setContentsMargins(8, 6, 8, 6)
        abv.setSpacing(4)
        self.atom_mode_combo = QComboBox()
        self.atom_mode_combo.addItems(["LOAD", "BURN", "XIP"])
        self.ck_atom_debug = QCheckBox("Debug 构建")   # 仓库默认 DEBUG=0（-O1）
        self.ck_atom_clean = QCheckBox("先 make clean")
        self.btn_atom_build = button("▶ 编译", self._atom_build, primary=True)
        abv.addWidget(row(label("模式："), self.atom_mode_combo, self.ck_atom_debug,
                          self.ck_atom_clean, self.btn_atom_build, None, spacing=6))
        tv.addWidget(atom_build_box)

        # ATOM die flash 烧写（尽力而为：后端 = ICEman/OpenOCD telnet :4444）
        atom_flash_box = QGroupBox("flash 烧录")
        afv = QVBoxLayout(atom_flash_box)
        afv.setContentsMargins(8, 6, 8, 6)
        afv.setSpacing(4)
        self.atom_flash_edit = QLineEdit()
        self.atom_flash_edit.setMinimumWidth(420)
        afv.addWidget(row(label("flash 镜像："), self.atom_flash_edit,
                          button("浏览…", self._browse_atom_flash), None, spacing=4))
        self.atom_flash_addr_edit = QLineEdit("0x0")
        self.atom_flash_addr_edit.setMaximumWidth(100)
        self.atom_flash_addr_edit.setToolTip("flash 目标烧写地址（--addr，前端按 0x 十六进制解析，默认 0x0）")
        self.ck_atom_flash_verify = QCheckBox("回读校验")
        self.ck_atom_flash_verify.setChecked(True)
        afv.addWidget(row(label("烧录地址："), self.atom_flash_addr_edit,
                          self.ck_atom_flash_verify, None, spacing=6))
        self.btn_atom_flash_burn = button("▶ 烧录 flash", self._atom_flash_burn, primary=True)
        afv.addWidget(row(self.btn_atom_flash_burn, None, spacing=6))
        tv.addWidget(atom_flash_box)

        # ATOM die CH347 JTAG 调试（OpenOCD；2026-12-04 接入，三路线之②：
        # gdb+JLinkGDBServer / ICEman 之外走 CH347F，WCH 驱动不切换）
        ch347_box = QGroupBox("JTAG 调试（CH347 + OpenOCD —— 三路线之②）")
        cv = QVBoxLayout(ch347_box)
        cv.setContentsMargins(8, 6, 8, 6)
        cv.setSpacing(4)
        cv.addWidget(_jtag_routes_label(
            "本组按钮即路线②（连接测试 / gdb 调试窗口）；路线①见 ICON die 页，路线③ ICEman 需另行启动。"))
        self.ch347_elf_edit = QLineEdit()
        self.ch347_elf_edit.setMinimumWidth(420)
        self.ch347_elf_edit.setPlaceholderText("留空 = <repo>/ATOM_DIE/.../out/atom_emulation.elf（不存在则裸连）")
        cv.addWidget(row(label("固件 elf："), self.ch347_elf_edit,
                          button("浏览…", self._browse_ch347_elf), None, spacing=4))
        self.ch347_andes_edit = QLineEdit(CH347_ANDES_ROOT)
        self.ch347_andes_edit.setToolTip("gdb_wrapper_ch347.bat 的 ANDES_ROOT（本机 AndeSight 在 C 盘 v532）")
        cv.addWidget(row(label("AndeSight："), self.ch347_andes_edit, None, spacing=4))
        self.ch347_oocd_edit = QLineEdit(CH347_OOCD_HOME)
        self.ch347_oocd_edit.setToolTip("OpenOCD 安装根（其下应有 openocd\\bin\\openocd.exe；首次先跑 install_openocd.bat）")
        cv.addWidget(row(label("OpenOCD："), self.ch347_oocd_edit, None, spacing=4))
        self.btn_ch347_probe = button("连接测试（只读）", self._ch347_probe)
        self.btn_ch347_probe.setToolTip("OpenOCD 单发 init/halt/reg pc/shutdown：读回 pc = 全链路通")
        self.btn_ch347_gdb = button("▶ gdb 调试窗口", self._ch347_gdb, primary=True)
        self.btn_ch347_gdb.setToolTip("独立控制台跑 v542\\gdb_wrapper_ch347.bat：自动拉起 OpenOCD(3333)，"
                                      "gdb 连接 elf 停在断点/当前位置，退出自动清理")
        cv.addWidget(row(self.btn_ch347_probe, self.btn_ch347_gdb, None, spacing=6))
        tv.addWidget(ch347_box)

        # ATOM die JLink 调试（三路线之①）：临时/复用 JLinkGDBServer(RV32 :2331) + 交互 gdb
        jlink_box = QGroupBox("JTAG 调试（J-Link —— 三路线之①）")
        jv = QVBoxLayout(jlink_box)
        jv.setContentsMargins(8, 6, 8, 6)
        jv.setSpacing(4)
        self.btn_atom_jlink_probe = button("连接测试（只读）", self._atom_jlink_probe)
        self.btn_atom_jlink_probe.setToolTip("临时起 JLinkGDBServer(RV32 :2331 -singlerun)，gdb batch "
                                             "读 pc 后收掉服务端；读回 pc = 链路通")
        self.btn_atom_jlink_gdb = button("▶ gdb 调试窗口", self._atom_jlink_gdb, primary=True)
        self.btn_atom_jlink_gdb.setToolTip("独立控制台：确保 JLinkGDBServer(RV32 :2331) 在听，"
                                           "gdb 连接 elf 停在当前位置；仅连接不装载")
        jv.addWidget(row(self.btn_atom_jlink_probe, self.btn_atom_jlink_gdb, None, spacing=6))
        jv.addWidget(label("RV32 @ :2331；仅连接不装载（ATOM SRAM 装载走上方 SPI 直写区/"
                            "Workflow B.1，JLink load 须先恢复 CSR）；elf 路径复用上方 CH347 区。", "muted"))
        tv.addWidget(jlink_box)

        # ATOM die ICEman（三路线之③）：与 ICON die 同款入口（参数两 die 相同）
        atom_iceman_box = QGroupBox("JTAG 调试（ICEman —— 三路线之③，本机 USB 不可用）")
        aiv = QVBoxLayout(atom_iceman_box)
        aiv.setContentsMargins(8, 6, 8, 6)
        aiv.setSpacing(4)
        self.btn_atom_iceman = button("启动 ICEman 会话", self._iceman_start)
        self.btn_atom_iceman.setToolTip("新控制台跑 <AndeSight>\\ice\\ICEman.exe -Z v5 -p 9901 "
                                        "-X -c 14；gdb 连 127.0.0.1:9901")
        aiv.addWidget(row(self.btn_atom_iceman, None, spacing=6))
        aiv.addWidget(label("本机历史报 Can not open usb（2026-10），恢复前预期失败；常驻 ICEman 占 "
                            "4444/6666 会挤掉 OpenOCD。", "muted"))
        tv.addWidget(atom_iceman_box)

        tv.addStretch(1)
        self.tabs.addTab(atom_tab, "ATOM die")

        # == 串口桥页（两个 die 共用的工具） ==
        bridge_tab = QWidget()
        bv2 = QVBoxLayout(bridge_tab)
        bv2.setContentsMargins(4, 6, 4, 6)
        bv2.setSpacing(6)
        bridge_box = QGroupBox("串口桥 %s:%s" % (BRIDGE_HOST, BRIDGE_TCP))
        brv = QVBoxLayout(bridge_box)
        brv.setContentsMargins(8, 6, 8, 6)
        brv.setSpacing(4)
        self.bridge_label = label("状态：检测中…", "muted")
        brv.addWidget(self.bridge_label)
        self.btn_bridge_refresh = button("刷新", self._refresh_bridge)
        self.btn_bridge_start = button("启动", self._bridge_start)
        self.btn_bridge_stop = button("停止", self._bridge_stop)
        brv.addWidget(row(self.btn_bridge_refresh, self.btn_bridge_start,
                          self.btn_bridge_stop, None, spacing=4))
        bv2.addWidget(bridge_box)
        dbg_box = QGroupBox("dbg 桥（共享 gdb 调试会话） %s:%d（控制口 %d）"
                            % (BRIDGE_HOST, DBG_BRIDGE_TCP, DBG_BRIDGE_CONTROL))
        dgv = QVBoxLayout(dbg_box)
        dgv.setContentsMargins(8, 6, 8, 6)
        dgv.setSpacing(4)
        self.ck_dbg_bridge = QCheckBox("gdb 调试走共享 dbg 桥（不开独立窗口）")
        self.ck_dbg_bridge.setToolTip(
            "勾选后两条 CH347 与两条 JLink gdb 路线都不再开独立控制台窗口，\n"
            "而是在隐藏的共享终端桥里跑 gdb：人（Workbench『打开交互终端』）与\n"
            "agent（connect/send）接入同一条 gdb 会话。gdb quit 后回到 cmd 提示\n"
            "符（CH347 wrapper 此刻回收 OpenOCD；JLink bat 末尾有 pause）；会话\n"
            "不自动结束，彻底停桥用『停止终端桥』（控制口）。")
        dgv.addWidget(self.ck_dbg_bridge)
        dgv.addWidget(label("接入：Workbench『打开交互终端』端口填 %d；agent 用 "
                            "connect/send --tcp %d。结束：gdb 里 quit → cmd 提示符；"
                            "彻底停桥控制口输 %d。"
                            % (DBG_BRIDGE_TCP, DBG_BRIDGE_TCP, DBG_BRIDGE_CONTROL), "muted"))
        bv2.addWidget(dbg_box)
        bv2.addStretch(1)
        self.tabs.addTab(bridge_tab, "串口桥")

        # ---- 共用区：日志窗 + 底栏 ----
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(5000)
        self.log_view.setFont(QFont("Consolas", 9))
        v.addWidget(self.log_view, 1)

        self.btn_stop = button("■ 停止运行", self._stop)
        self.btn_stop.setEnabled(False)
        self.status_label = label("空闲", "muted")
        bar = QHBoxLayout()
        bar.addWidget(self.btn_stop)
        bar.addStretch(1)
        bar.addWidget(self.status_label)
        v.addLayout(bar)

        self._action_buttons = [self.btn_recover, self.btn_probe, self.btn_gdb,
                                self.btn_icon_ch347_probe, self.btn_icon_ch347_gdb,
                                self.btn_icon_iceman, self.btn_icon_burn,
                                self.btn_icon_probe,
                                self.btn_atom_burn, self.btn_atom_release,
                                self.btn_atom_probe, self.btn_atom_build,
                                self.btn_atom_flash_burn,
                                self.btn_ch347_probe, self.btn_ch347_gdb,
                                self.btn_atom_jlink_probe, self.btn_atom_jlink_gdb,
                                self.btn_atom_iceman,
                                self.btn_burn, self.btn_jedec, self.btn_build,
                                self.btn_bridge_start, self.btn_bridge_stop]

    # ---------------- helpers ----------------
    def _log(self, text=""):
        self.log_view.appendPlainText(text)

    def _status(self, text, role="muted"):
        self.status_label.setText(text)
        set_role(self.status_label, role)

    def _repo(self):
        repo = self.repo_edit.text().strip()
        if not repo or not Path(repo).exists():
            QMessageBox.warning(self, "bring-up", "工程目录不存在：%s" % repo)
            return None
        return repo

    def _browse_repo(self):
        d = QFileDialog.getExistingDirectory(self, "选择工程根目录", self.repo_edit.text() or "")
        if d:
            self.repo_edit.setText(d)

    def _browse_image(self):
        d, _ = QFileDialog.getOpenFileName(self, "选择 SRAM 镜像", self.repo_edit.text(),
                                           "固件镜像 (*.elf *.bin);;所有文件 (*)")
        if d:
            self.image_edit.setText(d)

    def _browse_flash(self):
        d, _ = QFileDialog.getOpenFileName(self, "选择 BURN flash 镜像", self.repo_edit.text(),
                                           "BURN 镜像 (*.bin);;所有文件 (*)")
        if d:
            self.flash_edit.setText(d)

    def _browse_atom_bin(self):
        d, _ = QFileDialog.getOpenFileName(self, "选择 ATOM die 固件 bin", self.repo_edit.text(),
                                           "固件镜像 (*.bin);;所有文件 (*)")
        if d:
            self.atom_bin_edit.setText(d)

    def _browse_atom_flash(self):
        d, _ = QFileDialog.getOpenFileName(self, "选择 ATOM die flash 镜像（BURN/XIP 产物）",
                                           self.repo_edit.text(),
                                           "固件镜像 (*.bin);;所有文件 (*)")
        if d:
            self.atom_flash_edit.setText(d)

    def _browse_icon_bin(self):
        d, _ = QFileDialog.getOpenFileName(self, "选择 ICON die 固件 bin（LOAD 平铺镜像）",
                                           self.repo_edit.text(),
                                           "固件镜像 (*.bin);;所有文件 (*)")
        if d:
            self.icon_bin_edit.setText(d)

    def _reset_icon_bin(self):
        self.icon_bin_edit.clear()

    def _reset_atom_bin(self):
        self.atom_bin_edit.clear()

    def _reset_image(self):
        self.image_edit.clear()

    def _refresh_bridge(self):
        if bridge_online():
            self.bridge_label.setText("● 桥在线   %s:%s" % (BRIDGE_HOST, BRIDGE_TCP))
            set_role(self.bridge_label, "success")
        else:
            self.bridge_label.setText("○ 桥离线")
            set_role(self.bridge_label, "danger")

    # ---------------- process framework ----------------
    def _start(self, name, program, arguments, kind="generic", workdir=None,
               prepend_path=None):
        if self.proc is not None:
            QMessageBox.information(self, "bring-up", "有动作正在运行：等它结束，或先点「停止运行」。")
            return
        if kind != "bridge":
            self._pending_cmd = None
        self._manual_stop = False
        self._action = (name, kind)
        self._log("===== [%s] %s =====" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), name))
        self._log("[GUI] $ %s %s" % (program, " ".join(arguments)[:400]))
        p = QProcess(self)
        p.setProgram(program)
        p.setArguments(list(arguments))
        if workdir:
            p.setWorkingDirectory(str(workdir))
        if prepend_path:
            # 子进程依赖额外 DLL 目录（如 target_burn_frontend.exe 的 cygwin1.dll）
            env = QProcessEnvironment.systemEnvironment()
            env.insert("PATH", prepend_path + os.pathsep + env.value("PATH"))
            p.setProcessEnvironment(env)
        p.readyReadStandardOutput.connect(self._read_stdout)
        p.readyReadStandardError.connect(self._read_stderr)
        p.finished.connect(self._finished)
        for stream in self._streams.values():
            stream["decoder"].reset()
            stream["tail"] = ""
        self.proc = p
        for b in self._action_buttons:
            b.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self._status("▶ %s …" % name, "muted")
        p.start()

    def _read_stdout(self):
        if self.proc is not None:
            self._emit_bytes(bytes(self.proc.readAllStandardOutput()), self._streams["out"])

    def _read_stderr(self):
        if self.proc is not None:
            self._emit_bytes(bytes(self.proc.readAllStandardError()), self._streams["err"])

    def _emit_bytes(self, data, stream):
        # 行缓冲：跨 chunk 的半行挂 tail，凑齐换行才落日志（UTF-8 由增量解码器拼接）。
        text = stream["tail"] + stream["decoder"].decode(data)
        if "\n" in text:
            lines = text.split("\n")
            stream["tail"] = lines.pop()
            for line in lines:
                self._log(line.rstrip("\r"))
        else:
            stream["tail"] = text

    def _finished(self, code, status):
        for stream in self._streams.values():
            tail = stream["tail"] + stream["decoder"].decode(b"", True)
            stream["tail"] = ""
            if tail.strip():
                self._log(tail.rstrip("\r"))
        entry = self.proc
        if entry is None:
            return
        self.proc = None
        name, kind = self._action or ("", "generic")
        self._action = None
        for b in self._action_buttons:
            b.setEnabled(True)
        self.btn_stop.setEnabled(False)
        if self._manual_stop:
            self._log("===== 已手动停止（子进程退出码 %s）=====" % code)
            self._status("■ 已手动停止", "muted")
        else:
            self._log("===== 完成：退出码 %s =====" % code)
            if code == 0:
                self._status("✅ %s — 成功（退出码 0）" % name, "success")
            elif kind == "recover" and int(code) in RECOVER_HINTS:
                self._status("%s — %s" % (name, RECOVER_HINTS[int(code)]), "danger")
            elif kind == "atom" and int(code) in ATOM_HINTS:
                self._status("%s — %s" % (name, ATOM_HINTS[int(code)]), "danger")
            elif kind == "icon" and int(code) in ICON_HINTS:
                self._status("%s — %s" % (name, ICON_HINTS[int(code)]), "danger")
            else:
                self._status("❌ %s — 失败（退出码 %s）" % (name, code), "danger")
        self._refresh_bridge()
        if self._pending_cmd is not None and kind == "bridge":
            name, cmd, k, workdir = self._pending_cmd
            self._pending_cmd = None
            if bridge_online():
                self._log("[GUI] 桥已在线，开始重载。")
            else:
                self._log("[GUI] WARN：桥启动后仍离线（串口被占？），照常继续重载 — 串口检查多半过不去。")
            self._start(name, cmd[0], cmd[1], k, workdir=workdir)
        elif kind != "bridge":
            self._pending_cmd = None

    def _stop(self):
        if self.proc is None:
            return
        box = QMessageBox(QMessageBox.Icon.Warning, "确认停止",
                          "确定终止当前动作？会杀掉整棵子进程树（含 gdb / JLink 服务端 / 桥）。\n"
                          "recover 下次运行会自动换全新会话，影响有限。", parent=self)
        yes = box.addButton("停止", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(box.buttons()[-1])
        box.exec()
        if box.clickedButton() is not yes or self.proc is None:
            return
        self._manual_stop = True
        subprocess.run(["taskkill", "/PID", str(self.proc.processId()), "/T", "/F"],
                       creationflags=CREATE_NO_WINDOW, capture_output=True)

    def closeEvent(self, event):
        if self.proc is not None:
            box = QMessageBox(QMessageBox.Icon.Warning, "确认关闭",
                              "还有动作在跑，关闭窗口并终止子进程？", parent=self)
            yes = box.addButton("关闭并终止", QMessageBox.ButtonRole.AcceptRole)
            box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
            box.setDefaultButton(box.buttons()[-1])
            box.exec()
            if box.clickedButton() is not yes:
                event.ignore()
                return
            self._manual_stop = True
            subprocess.run(["taskkill", "/PID", str(self.proc.processId()), "/T", "/F"],
                           creationflags=CREATE_NO_WINDOW, capture_output=True)
        self._save_settings()
        super().closeEvent(event)

    # ---------------- actions ----------------
    def _recover(self):
        repo = self._repo()
        if repo is None:
            return
        image = self.image_edit.text().strip()
        if image and not Path(image).exists():
            QMessageBox.warning(self, "bring-up", "镜像不存在：%s" % image)
            return
        argline = recover_argline(repo, image, self.ck_skip_probe.isChecked(),
                                  self.ck_no_cc.isChecked(), self.ck_no_retry.isChecked())
        cmd = ps_command(recover_ps1(), argline)
        if self.ck_auto_bridge.isChecked() and not bridge_online():
            # recover 只连既有桥不自带起桥：离线时先起桥再重载，成败都继续。
            self._log("[GUI] 串口桥离线 — 先自动启动桥，成功与否都会继续重载。")
            bcmd = ps_command(serial_console_ps1(), "-Action Start")
            self._pending_cmd = ("烧录 SRAM（JLink）", cmd, "recover", repo)
            self._start("自动启动串口桥", bcmd[0], bcmd[1], "bridge",
                        workdir=Path(serial_console_ps1()).parent)
        else:
            self._start("烧录 SRAM（JLink）", cmd[0], cmd[1], "recover", workdir=repo)

    def _probe(self):
        repo = self._repo()
        if repo is None:
            return
        cmd = ps_command(recover_ps1(), recover_argline(repo, probe_only=True))
        self._start("取证探针（只读）", cmd[0], cmd[1], "recover", workdir=repo)

    def _icon_burn(self, probe_only=False):
        script = Path(icon_burn_script())
        if not script.exists():
            QMessageBox.warning(self, "bring-up",
                                "找不到自包含烧录脚本：\n%s\n（die-bringup 技能 windows\\atom_burn\\）" % script)
            return
        bin_path = self.icon_bin_edit.text().strip()
        if not probe_only and not bin_path:
            # 留空 = 按工程目录推导默认 LOAD bin（与提示行一致）
            bin_path = str(Path(self.repo_edit.text().strip() or DEFAULT_REPO) / "ICON_DIE" /
                           "validation" / "c" / "compile_without_ide" / "out" /
                           "atom_io_emulation.bin")
        addr = self.icon_addr_edit.text().strip() or "0x0"
        try:
            int(addr, 0)
        except ValueError:
            QMessageBox.warning(self, "bring-up",
                                "烧录地址不是合法数值（支持 0x… / 十进制）：%s" % addr)
            return
        if not probe_only and not Path(bin_path).exists():
            QMessageBox.warning(self, "bring-up", "ICON die 镜像不存在：%s" % bin_path)
            return
        adapter = self.icon_iface_combo.currentText().lower()
        program, arguments = icon_burn_command(
            script,
            bin_path="" if probe_only else bin_path,
            addr=addr, adapter=adapter,
            verify=self.ck_icon_verify.isChecked(),
            release=self.ck_icon_release.isChecked(),
            probe_only=probe_only)
        if probe_only:
            name, kind = "ICON die 探测（只读）", "icon"
        else:
            name, kind = "ICON die 烧录 bin", "icon"
        self._start(name, program, arguments, kind, workdir=script.parent)
        if not probe_only:
            self._log("[GUI] ICON die 流程：按住 CPU 复位（srstcon0 bit10=0）-> 写 SRAM 双岛(%s 起，跳零洞) "
                      "-> %s -> 释放复位起跑（bit10=1）。"
                      % (addr, "回读校验 -> " if self.ck_icon_verify.isChecked() else "跳过校验 -> "))
            if not self.ck_icon_release.isChecked():
                self._log("[GUI] 提示：未勾「烧完复位启动」= 只写 SRAM 不重启，CPU 维持烧前状态。")

    def _atom_burn(self, release_only=False, probe_only=False):
        script = Path(atom_burn_script())
        if not script.exists():
            QMessageBox.warning(self, "bring-up",
                                "找不到自包含烧录脚本：\n%s\n（die-bringup 技能 windows\\atom_burn\\）" % script)
            return
        bin_path = self.atom_bin_edit.text().strip()
        addr = self.atom_addr_edit.text().strip() or "0xEC0000"
        vect = self.atom_vect_edit.text().strip()
        # 地址格式提前校验，别把一轮 SPI 浪费在打错的输入上
        for name, text in (("烧录地址", addr), ("reset vector 地址", vect)):
            if text:
                try:
                    int(text, 0)
                except ValueError:
                    QMessageBox.warning(self, "bring-up",
                                        "%s不是合法数值（支持 0x… / 十进制）：%s" % (name, text))
                    return
        if not release_only and not probe_only and bin_path and not Path(bin_path).exists():
            QMessageBox.warning(self, "bring-up", "ATOM die 镜像不存在：%s" % bin_path)
            return
        adapter = self.atom_iface_combo.currentText().lower()
        program, arguments = atom_burn_command(
            script,
            bin_path="" if (release_only or probe_only) else bin_path,
            addr=addr, vect=vect, die=self.atom_die_spin.value(),
            adapter=adapter,
            verify=self.ck_atom_verify.isChecked(),
            release=self.ck_atom_release.isChecked(),
            hold=self.ck_atom_hold.isChecked(),
            release_only=release_only, probe_only=probe_only)
        if probe_only:
            name, kind = "ATOM die 探测（只读）", "atom"
        elif release_only:
            name, kind = "ATOM die 仅设 VECT + 释放复位", "atom"
        else:
            name, kind = "ATOM die 烧录并启动", "atom"
        self._start(name, program, arguments, kind, workdir=script.parent)
        if not release_only and not probe_only:
            self._log("[GUI] ATOM die 流程：写 SRAM(%s) -> %s校验 -> 设 SYS_REG_VECT(%s) -> 释放 CPU 复位（SYS_REG_RST bit4）。"
                      % (addr, "回读" if self.ck_atom_verify.isChecked() else "跳过",
                         vect or addr))
            if self.ck_atom_hold.isChecked():
                self._log("[GUI] 提示：烧前按住复位适合 die 正在跑的板子；想看启动 banner 请断电冷态烧录。")

    def _gdb_window(self):
        repo = self._repo()
        if repo is None:
            return
        bat = Path(repo) / "tools" / "gdb_debug_window.bat"
        if not bat.exists():
            QMessageBox.warning(self, "bring-up", "找不到：%s（该 bat 属 ATOM02_ate 工程）" % bat)
            return
        if self.ck_dbg_bridge.isChecked():
            self._dbg_bridge_start(bat,
                                   note="JLink load+halt 路线（bat 会加载镜像并回读）；"
                                        "结束用 detach + quit，app 继续跑。")
            return
        QProcess.startDetached("cmd.exe", ["/c", "start", "", str(bat)])
        self._log("[GUI] 已在独立控制台窗口启动 gdb 交互调试（加载+回读+halt@0x54）。结束用 detach + quit，app 继续跑。")

    def _burn(self):
        repo = self._repo()
        if repo is None:
            return
        burn = Path(repo) / "ICON_DIE" / "validation" / "c" / "burn_flash" / "burn_flash.ps1"
        if not burn.exists():
            QMessageBox.warning(self, "bring-up", "找不到 burn_flash.ps1：%s" % burn)
            return
        image = self.flash_edit.text().strip()
        if not image:
            QMessageBox.warning(self, "bring-up", "请先选择 flash 镜像（.bin）。")
            return
        if not Path(image).exists():
            QMessageBox.warning(self, "bring-up", "镜像不存在：%s" % image)
            return
        size_kb = round(Path(image).stat().st_size / 1024)
        offset = self.flash_offset_edit.text().strip() or "0x0"
        try:
            off_val = int(offset, 0)
        except ValueError:
            QMessageBox.warning(self, "bring-up",
                                "flash 偏移不是合法数值（支持 0x… / 十进制）：%s" % offset)
            return
        if off_val < 0:
            QMessageBox.warning(self, "bring-up", "flash 偏移不能为负：%s" % offset)
            return
        box = QMessageBox(QMessageBox.Icon.Warning, "确认烧写",
                          "即将擦写 SPI flash：\n%s\n（%d KB @ 偏移 %s）\n\n擦除按扇区整块进行，确认继续？"
                          % (image, size_kb, hex(off_val)),
                          parent=self)
        yes = box.addButton("烧录", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(box.buttons()[-1])
        box.exec()
        if box.clickedButton() is not yes:
            return
        argline = "-Image '%s' -FlashOffset %d%s" % (
            image, off_val, " -NoBoot" if self.ck_no_boot.isChecked() else "")
        cmd = ps_command(str(burn), argline)
        self._start("烧录 flash", cmd[0], cmd[1], "burn", workdir=burn.parent)

    def _jedec(self):
        repo = self._repo()
        if repo is None:
            return
        burn = Path(repo) / "ICON_DIE" / "validation" / "c" / "burn_flash" / "burn_flash.ps1"
        if not burn.exists():
            QMessageBox.warning(self, "bring-up", "找不到 burn_flash.ps1：%s" % burn)
            return
        cmd = ps_command(str(burn), "-ProbeOnly")
        self._start("JEDEC 探测（只读）", cmd[0], cmd[1], "burn", workdir=burn.parent)

    def _build(self):
        repo = self._repo()
        if repo is None:
            return
        src = Path(repo) / "ICON_DIE" / "validation" / "c" / "compile_without_ide"
        if not src.exists():
            QMessageBox.warning(self, "bring-up", "找不到编译目录：%s" % src)
            return
        if not Path(CYGBASH).exists():
            QMessageBox.warning(self, "bring-up", "cygwin bash 不存在：%s" % CYGBASH)
            return
        mode = self.mode_combo.currentText()
        debug = self.ck_debug.isChecked()
        program, arguments = make_command(repo, mode, debug, self.ck_clean.isChecked())
        self._start("编译 MODE=%s DEBUG=%d" % (mode, 1 if debug else 0),
                    program, arguments, "build", workdir=src)
        if mode == "BURN":
            self._log("[GUI] 提示：BURN 会覆盖 out/ 里的 LOAD 产物 — 之后要走 SRAM 重载需切回 LOAD 重新编译。")

    def _atom_build(self):
        repo = self._repo()
        if repo is None:
            return
        src = Path(repo) / "ATOM_DIE" / "validation" / "c" / "compile_without_ide"
        if not src.exists():
            QMessageBox.warning(self, "bring-up", "找不到编译目录：%s" % src)
            return
        if not Path(CYGBASH).exists():
            QMessageBox.warning(self, "bring-up", "cygwin bash 不存在：%s" % CYGBASH)
            return
        mode = self.atom_mode_combo.currentText()
        debug = self.ck_atom_debug.isChecked()
        program, arguments = atom_make_command(repo, mode, debug, self.ck_atom_clean.isChecked())
        self._start("ATOM die 编译 MODE=%s DEBUG=%d" % (mode, 1 if debug else 0),
                    program, arguments, "build", workdir=src)
        if mode != "LOAD":
            self._log("[GUI] 提示：%s 产物面向 flash（.bootloader@0x300000 + 代码@0xEC0000）；"
                      "SRAM 直写烧录用 LOAD 产物。" % mode)

    def _atom_flash_burn(self):
        repo = self._repo()
        if repo is None:
            return
        algo_dir = Path(repo) / "ATOM_DIE" / "validation" / "c" / "Flash Algo"
        frontend = algo_dir / "target_burn_frontend.exe"
        if not frontend.exists():
            QMessageBox.warning(self, "bring-up", "找不到 target_burn_frontend.exe：%s" % frontend)
            return
        algorithm = algo_dir / "target_burn.bin"
        if not algorithm.exists():
            QMessageBox.warning(self, "bring-up",
                                "找不到 flash 算法 target_burn.bin：%s\n（同目录还有 evb_25M/evb_250M 变体）" % algorithm)
            return
        image = self.atom_flash_edit.text().strip()
        if not image:
            image = str(Path(repo) / "ATOM_DIE" / "validation" / "c" /
                        "compile_without_ide" / "out" / "atom_emulation.bin")
        if not Path(image).exists():
            QMessageBox.warning(self, "bring-up", "ATOM die flash 镜像不存在：%s" % image)
            return
        addr = self.atom_flash_addr_edit.text().strip() or "0x0"
        try:
            int(addr, 0)
        except ValueError:
            QMessageBox.warning(self, "bring-up",
                                "烧写地址不是合法数值（支持 0x… / 十进制）：%s" % addr)
            return
        # 后端可用性检查（尽力而为）：前端靠 ICEman/OpenOCD 的 telnet :4444 驱动 JTAG。
        if not bridge_online(host="127.0.0.1", port=4444):
            box = QMessageBox(QMessageBox.Icon.Warning, "后端不在线",
                              "ICEman/OpenOCD telnet (127.0.0.1:4444) 不在线。\n\n"
                              "ATOM die flash 烧写需要 JTAG 后端（本机未装）；且 ATOM 2.0 "
                              "die 本不走 flash 启动（1.0 支持）。\n"
                              "这是「不管能不能用」的尽力而为按钮 — 仍要尝试烧录吗？",
                              parent=self)
            yes = box.addButton("仍要尝试", QMessageBox.ButtonRole.AcceptRole)
            box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
            box.setDefaultButton(box.buttons()[-1])
            box.exec()
            if box.clickedButton() is not yes:
                return
            self._log("[GUI] WARN：JTAG 后端不在线，仍按用户要求尝试 — 前端大概率连不上。")
        program, arguments = atom_flash_command(
            frontend, image, addr=addr, algorithm=algorithm,
            verify=self.ck_atom_flash_verify.isChecked())
        self._start("ATOM die 烧写 flash", program, arguments, "atomflash",
                    workdir=algo_dir, prepend_path=atom_flash_env_path())
        self._log("[GUI] target_burn_frontend：算法 %s 先进目标，镜像写 flash @ %s（前端按 0x 十六进制解析）。"
                  % (algorithm.name, addr))

    def _browse_ch347_elf(self):
        d, _ = QFileDialog.getOpenFileName(self, "选择 ATOM die 固件 elf（gdb 调试加载）",
                                           self.repo_edit.text(),
                                           "固件镜像 (*.elf);;所有文件 (*)")
        if d:
            self.ch347_elf_edit.setText(d)

    def _ch347_probe(self):
        """CH347 JTAG 全链路连接测试（OpenOCD 单发命令，输出进日志窗）。"""
        oocd_home = Path(self.ch347_oocd_edit.text().strip() or CH347_OOCD_HOME)
        oocd = oocd_home / "openocd" / "bin" / "openocd.exe"
        if not oocd.exists():
            QMessageBox.warning(self, "bring-up",
                                "OpenOCD 未安装：%s\n（先跑 CH347_Tool\\install_openocd.bat，"
                                "或改下方 OpenOCD 目录）" % oocd)
            return
        repo = self._repo()
        if repo is None:
            return
        cfg = Path(repo) / "ATOM_DIE" / "validation" / "c" / "compile_without_ide" / \
            "v542" / "atom_ch347.cfg"
        if not cfg.exists():
            QMessageBox.warning(self, "bring-up", "找不到板级配置：%s" % cfg)
            return
        program, arguments = ch347_probe_command(oocd_home, cfg)
        self._start("CH347 JTAG 连接测试", program, arguments, "generic", workdir=str(oocd_home))
        self._log("[GUI] 判据：'JTAG tap: nds.cpu tap/device found: 0x1000563d' + "
                  "'Examination succeed' + 'pc (/32): 0x…' = 全链路通；启动到出结果约 15 秒属正常。")

    def _ch347_gdb(self):
        """独立控制台跑 gdb_wrapper_ch347.bat（交互 gdb，勿占 GUI 的 QProcess 槽）。"""
        repo = self._repo()
        if repo is None:
            return
        bat = Path(repo) / "ATOM_DIE" / "validation" / "c" / "compile_without_ide" / \
            "v542" / "gdb_wrapper_ch347.bat"
        if not bat.exists():
            QMessageBox.warning(self, "bring-up",
                                "找不到 gdb_wrapper_ch347.bat：%s\n（该 bat 属 ATOM_DIE "
                                "compile_without_ide\\v542）" % bat)
            return
        andes = self.ch347_andes_edit.text().strip() or CH347_ANDES_ROOT
        if not Path(andes).exists():
            QMessageBox.warning(self, "bring-up",
                                "ANDES_ROOT 不存在：%s\n（本机 AndeSight 装在 C:\\Andestech\\v532）" % andes)
            return
        elf = self.ch347_elf_edit.text().strip()
        if not elf:
            elf = str(Path(repo) / "ATOM_DIE" / "validation" / "c" / "compile_without_ide" /
                      "out" / "atom_emulation.elf")
        if elf and not Path(elf).exists():
            # elf 不存在不拦：裸连调试（看寄存器/内存/反汇编）也有效
            self._log("[GUI] WARN：elf 不存在（%s），按裸连调试启动（无符号）。" % elf)
            elf = ""
        cmdline, env = ch347_gdb_cmdline(bat, elf, andes)
        if self.ck_dbg_bridge.isChecked():
            self._dbg_bridge_start(bat, elf, andes, auto_release=True)
            return
        # CREATE_NEW_CONSOLE：独立控制台窗口跑交互 gdb（wrapper 退出自清 OpenOCD）；
        # 字符串命令行 + env 注入，绕开 QProcess.startDetached 的引号转义坑（见 builder docstring）
        subprocess.Popen(cmdline, creationflags=CREATE_NEW_CONSOLE, env=env,
                         cwd=str(bat.parent))
        self._log("[GUI] 已在独立控制台窗口启动 gdb 调试（wrapper 自动拉起 OpenOCD，启动到监听约 "
                  "12 秒属正常；gdb 退出后自动清理 OpenOCD）。")
        if not elf:
            self._log("[GUI] 提示：未加载符号 — 要带符号调试先编译并指定 out\\atom_emulation.elf。")

    # ---------------- JTAG 三路线：其余入口（ICON ②③ / ATOM ①③） ----------------

    def _browse_icon_ch347_elf(self):
        d, _ = QFileDialog.getOpenFileName(self, "选择 ICON die 固件 elf（gdb 调试）",
                                           self.repo_edit.text(),
                                           "固件镜像 (*.elf);;所有文件 (*)")
        if d:
            self.icon_ch347_elf_edit.setText(d)

    def _icon_ch347_probe(self):
        """ICON die CH347 连接测试（cfg 未带 expected-id：扫链打印实际 JTAG ID）。"""
        oocd_home = Path(self.ch347_oocd_edit.text().strip() or CH347_OOCD_HOME)
        oocd = oocd_home / "openocd" / "bin" / "openocd.exe"
        if not oocd.exists():
            QMessageBox.warning(self, "bring-up",
                                "OpenOCD 未安装：%s\n（复用 ATOM 页「OpenOCD 目录」设置，"
                                "先跑 CH347_Tool\\install_openocd.bat）" % oocd)
            return
        cfg = DIE_BRINGUP_WIN / "icon_ch347.cfg"
        if not cfg.exists():
            QMessageBox.warning(self, "bring-up", "找不到板级配置：%s" % cfg)
            return
        program, arguments = ch347_probe_command(oocd_home, cfg)
        self._start("ICON die CH347 连接测试", program, arguments, "generic",
                    workdir=str(oocd_home))
        self._log("[GUI] ICON cfg 未带 expected-id（未实测）：判据看 'JTAG tap: … "
                  "tap/device found: 0x…'——这就是实际 JTAG ID，确认后回填 icon_ch347.cfg。")

    def _icon_ch347_gdb(self):
        """独立控制台跑 die-bringup\\windows\\icon_gdb_ch347.bat（riscv64 gdb + OpenOCD 3333）。"""
        bat = DIE_BRINGUP_WIN / "icon_gdb_ch347.bat"
        if not bat.exists():
            QMessageBox.warning(self, "bring-up", "找不到 icon_gdb_ch347.bat：%s" % bat)
            return
        andes = self.ch347_andes_edit.text().strip() or CH347_ANDES_ROOT
        if not Path(andes).exists():
            QMessageBox.warning(self, "bring-up", "ANDES_ROOT 不存在：%s" % andes)
            return
        repo = self._repo()
        elf = self.icon_ch347_elf_edit.text().strip()
        if not elf and repo is not None:
            elf = str(Path(repo) / "ICON_DIE" / "validation" / "c" / "compile_without_ide" /
                      "out" / "atom_io_emulation.elf")
        if elf and not Path(elf).exists():
            self._log("[GUI] WARN：elf 不存在（%s），按裸连调试启动（无符号）。" % elf)
            elf = ""
        cmdline, env = ch347_gdb_cmdline(bat, elf, andes)
        if self.ck_dbg_bridge.isChecked():
            self._dbg_bridge_start(bat, elf, andes,
                                   note="ICON CH347 路线（JTAG ID 未确认前 examine 可能失败）。")
            return
        subprocess.Popen(cmdline, creationflags=CREATE_NEW_CONSOLE, env=env,
                         cwd=str(bat.parent))
        self._log("[GUI] 已在独立控制台窗口启动 ICON die gdb 调试（icon_gdb_ch347.bat；未实测路线，"
                  "JTAG ID 未确认前 examine 可能失败）。")

    def _atom_jlink_probe(self):
        """ATOM die JLink 一次性链路探测（临时服务端 + gdb batch 读 pc）。"""
        program, arguments = jlink_probe_command("atom")
        self._start("ATOM die JLink 连接测试", program, arguments, "generic")
        self._log("[GUI] 判据：gdb 输出 'pc' 寄存器值 = JLink 链路通；服务端为临时 "
                  "-singlerun 会自动退出。")

    def _atom_jlink_gdb(self):
        """独立控制台跑 atom_jlink_debug.bat（JLinkGDBServer RV32 :2331 + 交互 gdb，仅连接不装载）。"""
        bat = DIE_BRINGUP_WIN / "atom_jlink_debug.bat"
        if not bat.exists():
            QMessageBox.warning(self, "bring-up", "找不到 atom_jlink_debug.bat：%s" % bat)
            return
        elf = self.ch347_elf_edit.text().strip()   # 复用 CH347 区的 elf 路径
        if elf and not Path(elf).exists():
            self._log("[GUI] WARN：elf 不存在（%s），按裸连调试启动（无符号）。" % elf)
            elf = ""
        cmdline = jlink_gdb_cmdline(bat, elf)
        if self.ck_dbg_bridge.isChecked():
            self._dbg_bridge_start(bat, elf,
                                   note="JLink 路线（RV32 :2331，仅连接不装载）。")
            return
        subprocess.Popen(cmdline, creationflags=CREATE_NEW_CONSOLE)
        self._log("[GUI] 已在独立控制台窗口启动 JLink gdb 调试（RV32 :2331；仅连接不装载）。")

    def _iceman_start(self):
        """新控制台窗口启动 ICEman（两 die 同款参数；本机 USB 不可用时窗口会报 Can not open usb）。"""
        cmdline = iceman_cmdline()
        subprocess.Popen(cmdline, creationflags=CREATE_NEW_CONSOLE)
        self._log("[GUI] 已在新控制台启动 ICEman（-Z v5 -p 9901 -X -c 14）；gdb 连 "
                  "127.0.0.1:9901。注意：本机 ICEman/USB 绑定历史报 Can not open usb（未恢复前预期"
                  "失败）；常驻 ICEman 占 4444/6666，会挤掉 OpenOCD 的 tcl 绑定。")

    def _bridge_start(self):
        script = serial_console_ps1()
        if not Path(script).exists():
            QMessageBox.warning(self, "bring-up", "找不到 serial_console.ps1：%s" % script)
            return
        cmd = ps_command(script, "-Action Start")
        self._start("启动串口桥", cmd[0], cmd[1], "bridge", workdir=Path(script).parent)

    def _bridge_stop(self):
        script = serial_console_ps1()
        if not Path(script).exists():
            QMessageBox.warning(self, "bring-up", "找不到 serial_console.ps1：%s" % script)
            return
        cmd = ps_command(script, "-Action Stop")
        self._start("停止串口桥", cmd[0], cmd[1], "bridge", workdir=Path(script).parent)

    def _dbg_bridge_start(self, bat, elf=None, andes_root=None, note="",
                          auto_release=False):
        """dbg 桥模式启动交互 gdb：控制口在线直接接入，否则隐藏拉起共享桥。

        auto_release=True 时（ATOM die CH347 路线），拉起桥前先跑
        atom_die_burn --release-only 自动释放 CPU 复位——板子重新上电后
        CPU 回到复位里，OpenOCD examine 挂掉会让 gdb 秒被掐。
        返回 True = 桥就绪（或已在跑）；False = 拉起失败（细节在日志窗）。
        """
        host = BRIDGE_HOST
        if bridge_online(host, DBG_BRIDGE_CONTROL):
            state = dbg_bridge_status(host, DBG_BRIDGE_CONTROL)
            if state is not None and not state.get("connected"):
                # gdb 已退出（no_respawn 桥驻留）：接入只会得到空会话，先停旧桥再重拉。
                self._log("[GUI] dbg 桥在线但 gdb 会话已结束（上次 quit 后桥驻留）；"
                          "停旧桥并重新拉起 gdb。")
                if not dbg_bridge_stop(host, DBG_BRIDGE_CONTROL,
                                       str(state.get("instance") or "")):
                    self._log("[GUI] WARN：dbg 桥（控制口 %d）停止失败；可在 Workbench"
                              "『停止终端桥』控制口输 %d，或结束后重试。"
                              % (DBG_BRIDGE_CONTROL, DBG_BRIDGE_CONTROL))
                    return False
                deadline = time.monotonic() + 5
                while bridge_online(host, DBG_BRIDGE_CONTROL, timeout=0.2):
                    if time.monotonic() > deadline:
                        self._log("[GUI] WARN：旧 dbg 桥端口 %d 未释放，无法重新拉起；"
                                  "请结束后重试。" % DBG_BRIDGE_CONTROL)
                        return False
                    time.sleep(0.2)
            else:
                self._log("[GUI] dbg 桥已在线（%s:%d 控制 %d），直接接入现有 gdb 会话。"
                          % (host, DBG_BRIDGE_TCP, DBG_BRIDGE_CONTROL))
                self._log("[GUI]   查看/操作：Workbench『打开交互终端』端口填 %d；"
                          "agent 用 connect/send --tcp %d。%s"
                          % (DBG_BRIDGE_TCP, DBG_BRIDGE_TCP,
                             " " + note if note else ""))
                return True
        if auto_release:
            self._log("[GUI] 自动释放 CPU 复位（atom_die_burn --release-only）…")
            ok, output = atom_release_reset()
            tail = "\n".join("      " + line for line in output.splitlines()[-6:]) \
                if output else "      (无输出)"
            if not ok:
                self._log("[GUI] 释放失败，已中止 gdb 桥启动：\n%s" % tail)
                self._log("[GUI]   常见原因：CH347 未插或被其他程序占用。可到 "
                          "Bring-up 控制台 ATOM die 页手动『仅设 VECT+释放复位』后再试。")
                return False
            self._log("[GUI] 释放完成：\n%s" % tail)
        try:
            argv, env, log_path = dbg_bridge_command(bat, elf, andes_root)
        except ValueError as exc:
            QMessageBox.warning(self, "bring-up", str(exc))
            return False
        try:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with open(log_path, "ab") as log_handle:
                proc = subprocess.Popen(argv, stdout=log_handle,
                                        stderr=subprocess.STDOUT,
                                        creationflags=CREATE_NO_WINDOW, env=env,
                                        cwd=str(Path(bat).parent))
        except OSError as exc:
            QMessageBox.warning(self, "bring-up", "无法启动 dbg 桥进程：%s" % exc)
            return False
        try:
            runtime = app_dir() / ".runtime"
            runtime.mkdir(parents=True, exist_ok=True)
            (runtime / "bridge_dbg.pid").write_text(str(proc.pid), encoding="ascii")
        except OSError:
            pass
        ready = False
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            code = proc.poll()
            if code is not None:
                self._log("[GUI] dbg 桥进程已退出（退出码 %s）；日志：%s"
                          % (code, log_path))
                return False
            if bridge_online(host, DBG_BRIDGE_CONTROL, timeout=0.2):
                ready = True
                break
            time.sleep(0.2)
        if not ready:
            self._log("[GUI] WARN：dbg 桥已拉起（PID %d）但控制口 %d 迟迟未就绪；日志：%s"
                      % (proc.pid, DBG_BRIDGE_CONTROL, log_path))
            return False
        self._log("[GUI] dbg 桥已启动（PID %d，ConPTY）：gdb 会话人与 agent 共享。日志：%s"
                  % (proc.pid, log_path))
        self._log("[GUI]   接入：Workbench『打开交互终端』端口填 %d；agent 用 "
                  "connect/send --tcp %d。" % (DBG_BRIDGE_TCP, DBG_BRIDGE_TCP))
        self._log("[GUI]   结束：gdb 里 quit（回到 cmd 提示符，会话不自动结束）；"
                  "彻底停桥用『停止终端桥』控制口输 %d。%s" % (DBG_BRIDGE_CONTROL,
                  " " + note if note else ""))
        return True

    # ---------------- settings ----------------
    def _load_settings(self):
        data = dict(DEFAULT_SETTINGS)
        try:
            data.update(json.loads(self.settings_path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
        self.repo_edit.setText(data["repo"])
        self.image_edit.setText(data["image"])
        if not data["flash"]:
            hdr = Path(data["repo"]) / "ICON_DIE" / "validation" / "c" / "bin_header" / "atom_io_flash_hdr_20261022.bin"
            if hdr.exists():
                data["flash"] = str(hdr)
        self.flash_edit.setText(data["flash"])
        self.flash_offset_edit.setText(data["flash_offset"])
        self.mode_combo.setCurrentText("BURN" if data["mode"] == "BURN" else "LOAD")
        self.ck_debug.setChecked(bool(data["debug"]))
        self.ck_skip_probe.setChecked(bool(data["skip_probe"]))
        self.ck_no_cc.setChecked(bool(data["no_console_check"]))
        self.ck_no_retry.setChecked(bool(data["no_retry"]))
        self.ck_auto_bridge.setChecked(bool(data["auto_bridge"]))
        self.ck_no_boot.setChecked(bool(data["no_boot"]))
        self.ck_clean.setChecked(bool(data["make_clean"]))
        self.icon_bin_edit.setText(data["icon_bin"])
        self.icon_addr_edit.setText(data["icon_addr"])
        self.icon_iface_combo.setCurrentText("ft232" if data["icon_adapter"] == "ft232" else "ch347")
        self.ck_icon_verify.setChecked(bool(data["icon_verify"]))
        self.ck_icon_release.setChecked(bool(data["icon_release"]))
        self.atom_bin_edit.setText(data["atom_bin"])
        self.atom_addr_edit.setText(data["atom_addr"])
        self.atom_vect_edit.setText(data["atom_vect"])
        self.atom_die_spin.setValue(int(data["atom_die"]))
        self.atom_iface_combo.setCurrentText("ft232" if data["atom_adapter"] == "ft232" else "ch347")
        self.ck_atom_verify.setChecked(bool(data["atom_verify"]))
        self.ck_atom_release.setChecked(bool(data["atom_release"]))
        self.ck_atom_hold.setChecked(bool(data["atom_hold"]))
        self.atom_mode_combo.setCurrentText(data["atom_mode"] if data["atom_mode"] in ("LOAD", "BURN", "XIP") else "LOAD")
        self.ck_atom_debug.setChecked(bool(data["atom_debug"]))
        self.ck_atom_clean.setChecked(bool(data["atom_clean"]))
        self.atom_flash_edit.setText(data["atom_flash"])
        self.atom_flash_addr_edit.setText(data["atom_flash_addr"])
        self.ck_atom_flash_verify.setChecked(bool(data["atom_flash_verify"]))
        self.ch347_elf_edit.setText(data["ch347_elf"])
        self.ch347_andes_edit.setText(data["ch347_andes"])
        self.ch347_oocd_edit.setText(data["ch347_oocd"])
        self.icon_ch347_elf_edit.setText(data["icon_ch347_elf"])
        self.ck_dbg_bridge.setChecked(bool(data["dbg_bridge"]))

    def _save_settings(self):
        data = {
            "repo": self.repo_edit.text().strip(),
            "image": self.image_edit.text().strip(),
            "flash": self.flash_edit.text().strip(),
            "flash_offset": self.flash_offset_edit.text().strip() or "0x0",
            "mode": self.mode_combo.currentText(),
            "debug": self.ck_debug.isChecked(),
            "skip_probe": self.ck_skip_probe.isChecked(),
            "no_console_check": self.ck_no_cc.isChecked(),
            "no_retry": self.ck_no_retry.isChecked(),
            "auto_bridge": self.ck_auto_bridge.isChecked(),
            "no_boot": self.ck_no_boot.isChecked(),
            "make_clean": self.ck_clean.isChecked(),
            "icon_bin": self.icon_bin_edit.text().strip(),
            "icon_addr": self.icon_addr_edit.text().strip() or "0x0",
            "icon_adapter": self.icon_iface_combo.currentText().lower(),
            "icon_verify": self.ck_icon_verify.isChecked(),
            "icon_release": self.ck_icon_release.isChecked(),
            "atom_bin": self.atom_bin_edit.text().strip(),
            "atom_addr": self.atom_addr_edit.text().strip() or "0xEC0000",
            "atom_vect": self.atom_vect_edit.text().strip(),
            "atom_die": self.atom_die_spin.value(),
            "atom_adapter": self.atom_iface_combo.currentText().lower(),
            "atom_verify": self.ck_atom_verify.isChecked(),
            "atom_release": self.ck_atom_release.isChecked(),
            "atom_hold": self.ck_atom_hold.isChecked(),
            "atom_mode": self.atom_mode_combo.currentText(),
            "atom_debug": self.ck_atom_debug.isChecked(),
            "atom_clean": self.ck_atom_clean.isChecked(),
            "atom_flash": self.atom_flash_edit.text().strip(),
            "atom_flash_addr": self.atom_flash_addr_edit.text().strip() or "0x0",
            "atom_flash_verify": self.ck_atom_flash_verify.isChecked(),
            "ch347_elf": self.ch347_elf_edit.text().strip(),
            "ch347_andes": self.ch347_andes_edit.text().strip() or CH347_ANDES_ROOT,
            "ch347_oocd": self.ch347_oocd_edit.text().strip() or CH347_OOCD_HOME,
            "icon_ch347_elf": self.icon_ch347_elf_edit.text().strip(),
            "dbg_bridge": self.ck_dbg_bridge.isChecked(),
        }
        try:
            self.settings_path.write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass
