#!/usr/bin/env python3
"""verify_workbench.py - orchestration CLI for the serial-debug verification driver.

Drives the REAL Qt workbench (scripts/serial_gui_qt.py) and the shared serial
bridge (scripts/shared_serial_bridge.py) in an isolated run directory under
.agents/skills/verify/artifacts/<run-id>/. Everything is stdlib + the repo's
own CLIs + control-workbench.ps1 (Windows UI Automation).

Run from the project root with:
    .venv\\Scripts\\python.exe .agents\\skills\\verify\\verify_workbench.py <command> ...

Design rules:
  * Paths are derived from __file__ / cwd; no absolute machine paths.
  * Ports are chosen free on 127.0.0.1:0 and never assume the defaults
    (8888/8889/8890/8891/8893 are deliberately avoided when picking).
  * Only PIDs / windows recorded in run.json are ever targeted, closed or
    terminated. Cleanup never kills by process name and never deletes
    run-directory evidence.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

HERE = Path(__file__).resolve().parent
ARTIFACTS_DIR = HERE / 'artifacts'
CONTROL_PS1 = HERE / 'control-workbench.ps1'
SKILL_MD = HERE / 'SKILL.md'
FEATURES_DIR = HERE / 'features'
DEFAULT_PORTS = {8888, 8889, 8890, 8891, 8893}
WINDOW_BRAND = 'Serial Workbench'
DEFAULT_WINDOW_TITLE = 'Serial Workbench — Qt 串口工作台'
FEATURE_FILES = (
    'workbench-bridge-session.md',
    'terminal-bridge.md',
    'log-files.md',
    'agent-takeover.md',
)
FEATURE_H2 = (
    'Sub-features',
    'How to get to it (user POV)',
    'Driving it with control-workbench',
    'Gotchas',
)
SKILL_H2 = ('Launch', 'Doctor', 'Drive', 'Evidence', 'Cleanup', 'Helpers')


def find_repo_root() -> Path:
    for cand in [HERE, *HERE.parents]:
        if (cand / 'scripts' / 'serial_gui_qt.py').is_file():
            return cand
    cwd = Path.cwd()
    if (cwd / 'scripts' / 'serial_gui_qt.py').is_file():
        return cwd
    raise SystemExit(
        'verify_workbench.py: cannot locate the serial-debug project root '
        '(scripts/serial_gui_qt.py not found above this script or in cwd)')


REPO = find_repo_root()
SCRIPTS = REPO / 'scripts'
PY = sys.executable
PS = shutil.which('powershell.exe') or 'powershell.exe'


# ----------------------------------------------------------- Win32 helpers ----

_kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_TERMINATE = 0x0001
STILL_ACTIVE = 259
TH32CS_SNAPPROCESS = 0x00000002
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

_kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_kernel32.OpenProcess.restype = wintypes.HANDLE
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.CloseHandle.restype = wintypes.BOOL
_kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
_kernel32.GetExitCodeProcess.restype = wintypes.BOOL
_kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
_kernel32.TerminateProcess.restype = wintypes.BOOL
_kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
_kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ('dwSize', wintypes.DWORD),
        ('cntUsage', wintypes.DWORD),
        ('th32ProcessID', wintypes.DWORD),
        ('th32DefaultHeapID', ctypes.c_void_p),
        ('th32ModuleID', wintypes.DWORD),
        ('cntThreads', wintypes.DWORD),
        ('th32ParentProcessID', wintypes.DWORD),
        ('pcPriClassBase', ctypes.c_long),
        ('dwFlags', wintypes.DWORD),
        ('szExeFile', wintypes.WCHAR * 260),
    ]


_kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
_kernel32.Process32FirstW.restype = wintypes.BOOL
_kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
_kernel32.Process32NextW.restype = wintypes.BOOL


def process_alive(pid) -> bool:
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    handle = _kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return False
    try:
        code = wintypes.DWORD()
        if not _kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return False
        return code.value == STILL_ACTIVE
    finally:
        _kernel32.CloseHandle(handle)


def terminate_pid(pid) -> bool:
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    handle = _kernel32.OpenProcess(PROCESS_TERMINATE, False, pid)
    if not handle:
        return False
    try:
        return bool(_kernel32.TerminateProcess(handle, 1))
    finally:
        _kernel32.CloseHandle(handle)


def process_table() -> dict:
    table = {}
    snap = _kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == INVALID_HANDLE_VALUE:
        return table
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = _kernel32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            table[int(entry.th32ProcessID)] = (int(entry.th32ParentProcessID), entry.szExeFile)
            ok = _kernel32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        _kernel32.CloseHandle(snap)
    return table


def process_tree(root_pids) -> list:
    roots = {int(p) for p in root_pids if str(p).isdigit() and int(p) > 0}
    if not roots:
        return []
    table = process_table()
    children: dict = {}
    for pid, (ppid, _name) in table.items():
        children.setdefault(ppid, []).append(pid)
    seen = set()
    stack = list(roots)
    while stack:
        p = stack.pop()
        if p in seen:
            continue
        seen.add(p)
        stack.extend(children.get(p, []))
    return sorted(seen)


# ------------------------------------------------------------- command I/O ----

def child_env() -> dict:
    env = os.environ.copy()
    env.pop('SERIAL_WORKBENCH_COMMAND_PORT', None)
    env['PYTHONIOENCODING'] = 'utf-8'
    return env


def run_cmd(cmd, timeout=30, cwd=None):
    cmd = [str(c) for c in cmd]
    try:
        proc = subprocess.run(
            cmd, cwd=str(cwd or REPO), capture_output=True, timeout=timeout,
            env=child_env(), stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired as exc:
        out = (exc.stdout or b'').decode('utf-8', 'replace')
        err = (exc.stderr or b'').decode('utf-8', 'replace')
        return 124, out, err + f'\n[timeout after {timeout}s]'
    except OSError as exc:
        return 127, '', str(exc)
    return (proc.returncode,
            proc.stdout.decode('utf-8', 'replace'),
            proc.stderr.decode('utf-8', 'replace'))


def extract_json(text):
    text = (text or '').strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    for line in reversed(text.splitlines()):
        line = line.strip()
        if not line:
            continue
        try:
            return json.loads(line)
        except json.JSONDecodeError:
            continue
    return None


def emit(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def die(message: str, **extra):
    payload = {'ok': False, 'error': message}
    payload.update(extra)
    emit(payload)
    raise SystemExit(1)


def script_cmd(script: str, *args):
    return [PY, str(SCRIPTS / script), *[str(a) for a in args]]


def workbench_command(port, *args, timeout=30):
    rc, out, err = run_cmd(
        script_cmd('workbench_command.py', '--command-port', str(port), *args),
        timeout=timeout)
    return rc, extract_json(out), out, err


def serial_control(control, *args, timeout=20):
    rc, out, err = run_cmd(
        script_cmd('serial_control.py', '--control', str(control), *args),
        timeout=timeout)
    return rc, extract_json(out), out, err


def ps_control(args, timeout=60):
    cmd = [PS, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
           '-File', str(CONTROL_PS1)] + [str(a) for a in args]
    rc, out, err = run_cmd(cmd, timeout=timeout)
    data = extract_json(out)
    if data is None:
        data = {'ok': False,
                'error': err.strip() or out.strip() or f'control-workbench.ps1 exited {rc}'}
    return rc, data, out, err


def cim_processes(pids) -> dict:
    """Command lines of the given PIDs via CIM (used for identity checks only)."""
    pids = sorted({int(p) for p in pids if str(p).isdigit() and int(p) > 0})
    if not pids:
        return {}
    filt = ' or '.join(f'ProcessId={p}' for p in pids)
    script = (
        "$ErrorActionPreference='Stop'; "
        f"Get-CimInstance Win32_Process -Filter '{filt}' | "
        "Select-Object ProcessId,ParentProcessId,Name,CommandLine | "
        "ConvertTo-Json -Compress")
    rc, out, _err = run_cmd([PS, '-NoProfile', '-NonInteractive', '-Command', script], timeout=30)
    if rc != 0:
        return {}
    text = out.strip()
    if not text:
        return {}
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return {}
    if isinstance(data, dict):
        data = [data]
    result = {}
    for item in data if isinstance(data, list) else []:
        if isinstance(item, dict) and item.get('ProcessId') is not None:
            result[int(item['ProcessId'])] = item
    return result


# ------------------------------------------------------------------- ports ----

def netstat_rows() -> list:
    try:
        proc = subprocess.run(['netstat', '-ano', '-p', 'TCP'],
                              capture_output=True, timeout=30, stdin=subprocess.DEVNULL)
    except Exception:
        return []
    text = proc.stdout.decode('mbcs', 'replace')
    rows = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 5 or parts[0].upper() != 'TCP':
            continue
        m = re.match(r'^(.+):(\d+)$', parts[1])
        if not m:
            continue
        try:
            pid = int(parts[4])
        except ValueError:
            pid = None
        rows.append({'local': parts[1], 'host': m.group(1), 'port': int(m.group(2)),
                     'remote': parts[2], 'state': parts[3].upper(), 'pid': pid})
    return rows


def listening_pids(port) -> list:
    try:
        port = int(port)
    except (TypeError, ValueError):
        return []
    return sorted({r['pid'] for r in netstat_rows()
                   if r['port'] == port and r['state'] == 'LISTENING' and r['pid']})


def pick_free_port(exclude=()) -> int:
    excluded = {int(x) for x in exclude if str(x).isdigit()} | DEFAULT_PORTS
    for _ in range(100):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        finally:
            sock.close()
        if port in excluded:
            continue
        if listening_pids(port):
            continue
        return port
    raise RuntimeError('could not find a free non-default port on 127.0.0.1')


# ---------------------------------------------------------------- run state ----

def iso_now() -> str:
    return datetime.now().astimezone().isoformat(timespec='seconds')


def git_rev():
    rc, out, _err = run_cmd(['git', '-C', str(REPO), 'rev-parse', 'HEAD'], timeout=20)
    return out.strip() if rc == 0 and out.strip() else None


def load_run(run_dir):
    run_dir = Path(run_dir).resolve()
    path = run_dir / 'run.json'
    if not path.is_file():
        die(f'run.json not found in {run_dir}', run_dir=str(run_dir))
    try:
        run = json.loads(path.read_text('utf-8'))
    except (OSError, json.JSONDecodeError) as exc:
        die(f'run.json is not valid JSON: {exc}', run_dir=str(run_dir))
    if not isinstance(run, dict):
        die('run.json must contain a JSON object', run_dir=str(run_dir))
    return run_dir, run


def save_run(run_dir, run) -> None:
    run_dir = Path(run_dir)
    tmp = run_dir / 'run.json.tmp'
    tmp.write_text(json.dumps(run, ensure_ascii=False, indent=2), 'utf-8')
    os.replace(tmp, run_dir / 'run.json')


def write_evidence(path, obj) -> None:
    try:
        Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2), 'utf-8')
    except OSError:
        pass


def recorded_pids(run) -> list:
    out = []
    for p in run.get('pids', []) if isinstance(run.get('pids'), list) else []:
        try:
            out.append(int(p))
        except (TypeError, ValueError):
            pass
    return sorted(set(out))


def get_service(port, timeout=0.6):
    try:
        with socket.create_connection(('127.0.0.1', int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def wait_pids_gone(pids, timeout) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not [p for p in pids if process_alive(p)]:
            return True
        time.sleep(0.3)
    return not [p for p in pids if process_alive(p)]


def existing_workbench_windows() -> list:
    _rc, data, _out, _err = ps_control(['-Action', 'list-windows'], timeout=90)
    wins = data.get('windows') if isinstance(data, dict) else None
    if not isinstance(wins, list):
        return []
    return [w for w in wins
            if isinstance(w, dict)
            and WINDOW_BRAND.lower() in str(w.get('title', '')).lower()]


def sanitize_run_id(value) -> str:
    if not value:
        return 'run-' + datetime.now().strftime('%Y%m%d-%H%M%S')
    cleaned = re.sub(r'[^A-Za-z0-9._-]+', '-', str(value)).strip('.-')
    return cleaned or ('run-' + datetime.now().strftime('%Y%m%d-%H%M%S'))


# ------------------------------------------------------------------ launch ----

def cmd_launch(args) -> int:
    run_id = sanitize_run_id(args.run_id)
    run_dir = ARTIFACTS_DIR / run_id
    if (run_dir / 'run.json').exists():
        for i in range(1, 100):
            candidate = ARTIFACTS_DIR / f'{run_id}-{i}'
            if not (candidate / 'run.json').exists():
                run_dir = candidate
                run_id = candidate.name
                break
        else:
            die(f'run directory for run id {run_id!r} already has run.json; choose another --run-id')
    run_dir.mkdir(parents=True, exist_ok=True)
    logs_dir = run_dir / 'logs'
    logs_dir.mkdir(parents=True, exist_ok=True)

    preexisting = existing_workbench_windows()

    settings_path = run_dir / 'settings.json'
    seed = {
        'version': 1,
        'sessions': [{
            'name': f'verify-{run_id}',
            'port': '',
            'baud': '115200',
            'mode': 0,
            'options': {'log_directory': str(logs_dir)},
        }],
        'active': 0,
    }
    settings_path.write_text(json.dumps(seed, ensure_ascii=False, indent=2), 'utf-8')

    command_port = pick_free_port()

    # Snapshot the shared GUI terminal-bridge pid file so cleanup can restore
    # it if anything in this run (e.g. a GUI-dialog bridge) overwrote it.
    pid_file = REPO / 'windows' / '.runtime' / 'bridge_shell.pid'
    backup = {'path': str(pid_file), 'existed': pid_file.is_file(), 'saved_at': iso_now()}
    if backup['existed']:
        try:
            backup['content'] = pid_file.read_text('ascii', errors='replace')
        except OSError as exc:
            backup['error'] = str(exc)
    backup_path = run_dir / 'bridge_shell.pid.backup.json'
    write_evidence(backup_path, backup)

    gui_stdout_path = run_dir / 'gui-stdout.txt'
    creation = getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
    started_at = iso_now()
    gui_stdout = open(gui_stdout_path, 'wb')
    try:
        proc = subprocess.Popen(
            [PY, str(SCRIPTS / 'serial_gui_qt.py'),
             '--settings', str(settings_path),
             '--command-port', str(command_port)],
            cwd=str(REPO), stdin=subprocess.DEVNULL, stdout=gui_stdout,
            stderr=subprocess.STDOUT, creationflags=creation, env=child_env())
    finally:
        gui_stdout.close()

    pids = {proc.pid} | set(process_tree([proc.pid]))
    run = {
        'run_id': run_id,
        'run_dir': str(run_dir),
        'artifacts_dir': str(run_dir),
        'logs_dir': str(logs_dir),
        'window_title': DEFAULT_WINDOW_TITLE,
        'command_port': command_port,
        'pids': sorted(pids),
        'gui_launcher_pid': proc.pid,
        'settings_path': str(settings_path),
        'gui_stdout': str(gui_stdout_path),
        'repo_root': str(REPO),
        'repo_git_rev': git_rev(),
        'started_at': started_at,
        'bridges': [],
        'pid_file_backup': str(backup_path),
        'preexisting_workbench_windows': preexisting,
    }
    save_run(run_dir, run)

    ping = None
    deadline = time.monotonic() + args.timeout
    while time.monotonic() < deadline:
        pids |= set(process_tree([proc.pid]))
        rc, reply, _out, _err = workbench_command(command_port, 'ping', timeout=10)
        if isinstance(reply, dict) and reply.get('ok'):
            ping = reply
            break
        alive = [p for p in pids if process_alive(p)]
        if not alive:
            break
        time.sleep(0.5)

    if ping is None:
        tail = ''
        try:
            tail = gui_stdout_path.read_text('utf-8', 'replace')[-2000:]
        except OSError:
            pass
        run['pids'] = sorted(pids)
        run['error'] = 'workbench command port did not answer ping'
        save_run(run_dir, run)
        for p in sorted(pids, reverse=True):
            if process_alive(p):
                terminate_pid(p)
        emit({'ok': False, 'error': 'workbench command port did not answer ping',
              'run_dir': str(run_dir), 'command_port': command_port,
              'pids': sorted(pids), 'gui_stdout_tail': tail})
        return 1

    run['ping'] = ping
    run['pids'] = sorted(pids | set(process_tree([proc.pid])))
    save_run(run_dir, run)

    rc, wdata, _wout, _werr = ps_control(
        ['-Action', 'wait', '-RunDir', str(run_dir),
         '-TimeoutSec', str(args.timeout), '-Json'],
        timeout=args.timeout + 90)
    if not (isinstance(wdata, dict) and wdata.get('ok')):
        run['error'] = 'workbench main window not found via UI Automation'
        run['pids'] = sorted(set(run['pids']) | set(process_tree([proc.pid])))
        save_run(run_dir, run)
        emit({'ok': False, 'error': 'workbench main window not found via UI Automation',
              'ps_result': wdata, 'run_dir': str(run_dir),
              'command_port': command_port, 'pids': run['pids']})
        return 1

    run['window'] = wdata.get('window')
    run['pids'] = sorted(set(run['pids']) | set(process_tree([proc.pid])))
    save_run(run_dir, run)

    emit({
        'ok': True,
        'run_id': run_id,
        'run_dir': str(run_dir),
        'run_json': str(run_dir / 'run.json'),
        'command_port': command_port,
        'pids': run['pids'],
        'window': run['window'],
        'settings_path': str(settings_path),
        'ping': ping,
        'preexisting_workbench_windows': preexisting,
        'warnings': (['pre-existing Serial Workbench window(s) found; they are recorded but never targeted or closed']
                     if preexisting else []),
    })
    return 0


# ------------------------------------------------------------------ doctor ----

def cmd_doctor(args) -> int:
    run_dir = Path(args.run_dir).resolve()
    checks = []
    reasons = []
    warnings = []

    def add(name, ok, detail, warning_only=False):
        checks.append({'check': name, 'ok': bool(ok), 'detail': detail})
        if not ok:
            (warnings if warning_only else reasons).append(f'{name}: {detail}')
        return bool(ok)

    run_path = run_dir / 'run.json'
    if not run_path.is_file():
        emit({'healthy': False, 'run_dir': str(run_dir), 'checks': [],
              'reasons': [f'run_json: {run_path} not found'], 'warnings': []})
        return 1
    try:
        run = json.loads(run_path.read_text('utf-8'))
        if not isinstance(run, dict):
            raise ValueError('run.json must contain a JSON object')
        add('run_json', True, str(run_path))
    except Exception as exc:
        emit({'healthy': False, 'run_dir': str(run_dir), 'checks': [],
              'reasons': [f'run_json: {exc}'], 'warnings': []})
        return 1

    pids = recorded_pids(run)
    alive = [p for p in pids if process_alive(p)]
    procs = cim_processes(alive) if alive else {}
    matching = []
    for p in alive:
        info = procs.get(p) or {}
        cmdline = str(info.get('CommandLine') or '')
        name = str(info.get('Name') or '').lower()
        if 'serial_gui_qt.py' in cmdline or (not cmdline and name.startswith('python')):
            matching.append(p)
    if alive:
        add('gui_process_tree', bool(matching),
            f'alive recorded pids={alive}; matching serial_gui_qt.py={matching}; '
            f'dead recorded pids={sorted(set(pids) - set(alive))}')
    else:
        add('gui_process_tree', False, f'no recorded GUI process is alive (recorded pids={pids})')

    rc, wdata, _out, _err = ps_control(
        ['-Action', 'list-windows', '-RunDir', str(run_dir), '-Json'], timeout=90)
    windows = wdata.get('windows') if isinstance(wdata, dict) else None
    if not isinstance(windows, list):
        windows = []
    main_windows = [w for w in windows
                    if isinstance(w, dict)
                    and WINDOW_BRAND.lower() in str(w.get('title', '')).lower()]
    add('window_found', bool(main_windows),
        f'main windows={[{"title": w.get("title"), "pid": w.get("pid"), "hwnd": w.get("hwnd")} for w in main_windows]}; '
        f'all recorded windows={len(windows)}')

    port = run.get('command_port')
    if port:
        rc, reply, _out, _err = workbench_command(port, 'ping', timeout=10)
    else:
        rc, reply = 1, None
    add('command_ping', isinstance(reply, dict) and bool(reply.get('ok')),
        f'reply={reply} rc={rc}')

    owners = listening_pids(port) if port else []
    allowed = set(alive) | set(process_tree(alive)) if alive else set()
    owned = bool(owners) and any(o in allowed for o in owners)
    add('command_port_owned_by_recorded_process', owned,
        f'command_port={port}; listening pids={owners}; recorded alive pids={alive}; allowed={sorted(allowed)}')

    settings = run.get('settings_path')
    try:
        spath = Path(settings).resolve() if settings else None
        inside = spath is not None and (spath == run_dir or run_dir in spath.parents)
        add('settings_inside_run_dir', inside, f'settings_path={spath}; run_dir={run_dir}')
    except Exception as exc:
        add('settings_inside_run_dir', False, str(exc))

    current_rev = git_rev()
    recorded_rev = run.get('repo_git_rev')
    if current_rev and current_rev == recorded_rev:
        add('repo_git_rev', True, str(recorded_rev))
    else:
        add('repo_git_rev', False,
            f'recorded={recorded_rev} current={current_rev}', warning_only=True)

    emit({'healthy': not reasons, 'run_dir': str(run_dir),
          'checks': checks, 'reasons': reasons, 'warnings': warnings})
    return 0 if not reasons else 1


# ------------------------------------------------------------------ bridge ----

def bridge_record(run, control):
    for b in run.get('bridges', []) if isinstance(run.get('bridges'), list) else []:
        try:
            if int(b.get('control', -1)) == int(control):
                return b
        except (TypeError, ValueError):
            continue
    return None


def cmd_start_bridge(args) -> int:
    run_dir, run = load_run(args.run_dir)
    endpoint = args.endpoint or 'proc://powershell'
    exclude = set()
    if run.get('command_port'):
        exclude.add(int(run['command_port']))
    for b in run.get('bridges', []) if isinstance(run.get('bridges'), list) else []:
        for key in ('tcp', 'control'):
            if b.get(key):
                exclude.add(int(b[key]))

    if args.control is not None:
        control = int(args.control)
        if control in exclude or control in DEFAULT_PORTS:
            emit({'ok': False, 'error': f'control port {control} is already recorded in this run or is a default workbench port'})
            return 1
        if listening_pids(control):
            emit({'ok': False, 'error': f'control port {control} is already in use'})
            return 1
        exclude.add(control)
    else:
        control = pick_free_port(exclude)
        exclude.add(control)

    if args.tcp is not None:
        tcp = int(args.tcp)
        if tcp == control or tcp in exclude or tcp in DEFAULT_PORTS:
            emit({'ok': False, 'error': f'tcp port {tcp} conflicts with another recorded port or a default'})
            return 1
        if listening_pids(tcp):
            emit({'ok': False, 'error': f'tcp port {tcp} is already in use'})
            return 1
    else:
        tcp = pick_free_port(exclude)

    log_path = run_dir / 'bridge.log'
    stdout_path = run_dir / f'bridge-{control}-stdout.txt'
    cmd = [PY, str(SCRIPTS / 'shared_serial_bridge.py'), 'bridge',
           '--port', endpoint, '--tcp', str(tcp), '--control', str(control),
           '--log', str(log_path)]
    if args.conpty and args.conpty != 'auto':
        cmd += ['--proc-conpty', args.conpty]

    creation = getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
    out_file = open(stdout_path, 'wb')
    try:
        proc = subprocess.Popen(cmd, cwd=str(REPO), stdin=subprocess.DEVNULL,
                                stdout=out_file, stderr=subprocess.STDOUT,
                                creationflags=creation, env=child_env())
    finally:
        out_file.close()

    reply = None
    deadline = time.monotonic() + args.timeout
    while time.monotonic() < deadline:
        rc, r, _out, _err = serial_control(control, 'status', timeout=10)
        if isinstance(r, dict) and r.get('ok'):
            reply = r
            result = r.get('result') or {}
            if result.get('connected'):
                break
        if proc.poll() is not None and not process_alive(proc.pid):
            reply = reply or {'ok': False, 'error': 'bridge process exited before becoming ready'}
            break
        time.sleep(0.4)

    status = (reply or {}).get('result') if isinstance(reply, dict) else None
    ready = bool(isinstance(reply, dict) and reply.get('ok')
                 and isinstance(status, dict) and status.get('connected'))
    if not ready:
        tail = ''
        try:
            tail = stdout_path.read_text('utf-8', 'replace')[-2000:]
        except OSError:
            pass
        pids = sorted({proc.pid} | set(process_tree([proc.pid])))
        for p in reversed(pids):
            if process_alive(p):
                terminate_pid(p)
        emit({'ok': False, 'error': 'bridge did not become connected before timeout',
              'endpoint': endpoint, 'tcp': tcp, 'control': control,
              'reply': reply, 'bridge_stdout_tail': tail})
        return 1

    status_path = run_dir / f'status-bridge-{control}.json'
    write_evidence(status_path, {'reply': reply, 'endpoint': endpoint, 'tcp': tcp,
                                 'control': control, 'saved_at': iso_now()})
    owner_pid = int(status.get('pid') or proc.pid)
    pids = sorted({proc.pid, owner_pid} | set(process_tree([proc.pid])))
    record = {
        'endpoint': endpoint,
        'tcp': tcp,
        'control': control,
        'pid': owner_pid,
        'launcher_pid': proc.pid,
        'pids': pids,
        'log': str(log_path),
        'stdout': str(stdout_path),
        'status_file': str(status_path),
        'conpty': args.conpty or 'auto',
        'started_at': iso_now(),
    }
    run.setdefault('bridges', [])
    run['bridges'].append(record)
    save_run(run_dir, run)
    emit({'ok': True, 'run_dir': str(run_dir), 'bridge': record, 'status': status})
    return 0


def cmd_attach(args) -> int:
    run_dir, run = load_run(args.run_dir)
    control = int(args.control)
    bridge = bridge_record(run, control)
    if bridge is None:
        emit({'ok': False,
              'error': f'control port {control} is not recorded in run.json bridges; '
                       'start it with start-bridge first so cleanup stops only recorded bridges'})
        return 1
    endpoint = args.endpoint or bridge.get('endpoint') or 'proc://powershell'
    command_port = run.get('command_port')
    if not command_port:
        emit({'ok': False, 'error': 'run.json has no command_port'})
        return 1
    rc, reply, out, err = workbench_command(
        command_port, 'open-bridge', '--endpoint', endpoint, '--control', str(control),
        timeout=120)
    if not isinstance(reply, dict):
        reply = {'ok': False, 'error': 'no_json_reply', 'returncode': rc,
                 'stdout': out[-1000:], 'stderr': err[-1000:]}
    write_evidence(run_dir / f'attach-{control}.json',
                   {'reply': reply, 'command_port': command_port,
                    'endpoint': endpoint, 'control': control, 'saved_at': iso_now()})
    emit(reply)
    return 0 if reply.get('ok') else 1


def stop_bridge_internal(run_dir, run, control, timeout=20) -> dict:
    control = int(control)
    bridge = bridge_record(run, control)
    result = {'control': control, 'stopped': False, 'forced': False}

    if bridge is None:
        listening = listening_pids(control)
        result.update(already_stopped=True, stopped=not listening, pid=None,
                      port_closed=not listening,
                      note='control port not recorded in run.json')
        return result

    pid = int(bridge.get('pid') or 0)
    reply = None
    if listening_pids(control):
        rc, reply, _out, _err = serial_control(
            control, 'service.stop', '--expect-pid', str(pid), timeout=20)
        result['stop_reply'] = reply
        result['stop_returncode'] = rc
    else:
        reply = {'ok': True, 'note': 'control port already closed before service.stop'}
        result['stop_reply'] = reply
    write_evidence(run_dir / f'stop-bridge-{control}.json',
                   {'control': control, 'pid': pid, 'reply': reply, 'saved_at': iso_now()})

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not listening_pids(control) and (pid <= 0 or not process_alive(pid)):
            break
        time.sleep(0.4)
    port_closed = not listening_pids(control)
    exited = pid <= 0 or not process_alive(pid)

    if not (port_closed and exited):
        tree = set(bridge.get('pids', []) or []) | {pid} | set(process_tree([pid] if pid else []))
        for p in sorted(tree, reverse=True):
            if p > 0 and process_alive(p):
                terminate_pid(p)
        result['forced'] = True
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if not listening_pids(control) and (pid <= 0 or not process_alive(pid)):
                break
            time.sleep(0.3)
        port_closed = not listening_pids(control)
        exited = pid <= 0 or not process_alive(pid)

    result.update(pid=pid, port_closed=bool(port_closed), process_exited=bool(exited),
                  stopped=bool(port_closed and exited))
    if not result['stopped']:
        result['error'] = f'recorded bridge pid {pid} / control port {control} did not stop'

    if result['stopped']:
        run['bridges'] = [b for b in run.get('bridges', []) if int(b.get('control', -1)) != control]
        history = run.setdefault('bridge_history', [])
        history.append({
            'control': control,
            'tcp': bridge.get('tcp'),
            'pid': pid,
            'endpoint': bridge.get('endpoint'),
            'log': bridge.get('log'),
            'forced': bool(result['forced']),
            'stopped_at': iso_now(),
        })
        save_run(run_dir, run)
    return result


def cmd_stop_bridge(args) -> int:
    run_dir, run = load_run(args.run_dir)
    result = stop_bridge_internal(run_dir, run, int(args.control), timeout=args.timeout)
    result['ok'] = bool(result.get('stopped'))
    emit(result)
    return 0 if result['ok'] else 1


# ----------------------------------------------------------------- cleanup ----

def cmd_cleanup(args) -> int:
    run_dir, run = load_run(args.run_dir)
    artifacts_before = sorted(p.name for p in run_dir.iterdir())
    report = {'run_dir': str(run_dir), 'bridges': [], 'gui': {}, 'pid_file': {},
              'artifacts_before': artifacts_before}
    original_bridges = [b for b in (run.get('bridges') or []) if isinstance(b, dict)]
    recorded = recorded_pids(run)

    # 1) Stop every bridge recorded in run.json through its control port.
    for bridge in original_bridges:
        control = bridge.get('control')
        if control is None:
            continue
        try:
            res = stop_bridge_internal(run_dir, run, int(control), timeout=args.timeout)
        except Exception as exc:  # keep cleaning the rest
            res = {'control': control, 'stopped': False, 'error': str(exc)}
        report['bridges'].append(res)

    # 2) Close the run's recorded workbench window; terminate recorded PIDs
    #    (and their descendants) only if they are stuck after the UIA close.
    alive = [p for p in recorded if process_alive(p)]
    if alive:
        rc, wdata, _out, _err = ps_control(
            ['-Action', 'close', '-RunDir', str(run_dir),
             '-TimeoutSec', str(min(args.timeout, 15)), '-Json'],
            timeout=args.timeout + 90)
        report['gui']['close_window'] = wdata
        gone = wait_pids_gone(recorded, timeout=args.timeout)
        if not gone:
            remaining = [p for p in recorded if process_alive(p)]
            tree = set(recorded) | set(process_tree(remaining))
            procs = cim_processes([p for p in tree if process_alive(p)])
            killed = []
            for p in sorted(tree, reverse=True):
                if not process_alive(p):
                    continue
                info = procs.get(p) or {}
                name = str(info.get('Name') or '').lower()
                if name and not name.startswith('python'):
                    continue  # never terminate non-python helpers
                if terminate_pid(p):
                    killed.append(p)
            report['gui']['terminated'] = killed
            wait_pids_gone(recorded, timeout=10)
        report['gui']['recorded_pids_alive_after_close'] = [p for p in recorded if process_alive(p)]
    else:
        report['gui']['close_window'] = {'ok': True, 'note': 'no recorded GUI process is alive'}

    # 3) Restore windows/.runtime/bridge_shell.pid if this run snapshotted it.
    pid_file = REPO / 'windows' / '.runtime' / 'bridge_shell.pid'
    pid_info = {'path': str(pid_file), 'backup': run.get('pid_file_backup')}
    backup_path = run.get('pid_file_backup')
    if backup_path and Path(backup_path).is_file():
        try:
            backup = json.loads(Path(backup_path).read_text('utf-8'))
            existed = bool(backup.get('existed'))
            expected = backup.get('content')
            current_exists = pid_file.is_file()
            current = pid_file.read_text('ascii', errors='replace') if current_exists else None
            try:
                current_pid = int((current or '').strip())
            except ValueError:
                current_pid = 0
            guarded = (current_pid > 0 and process_alive(current_pid)
                       and current_pid not in recorded)
            if existed and current != expected:
                if guarded:
                    pid_info['skipped'] = f'current pid file points to live non-recorded pid {current_pid}'
                else:
                    pid_file.parent.mkdir(parents=True, exist_ok=True)
                    pid_file.write_text(str(expected), 'ascii')
                    pid_info['restored'] = True
            elif not existed and current_exists:
                if guarded:
                    pid_info['skipped'] = f'current pid file points to live non-recorded pid {current_pid}'
                else:
                    pid_file.unlink()
                    pid_info['removed'] = True
            else:
                pid_info['unchanged'] = True
        except Exception as exc:
            pid_info['error'] = str(exc)
    else:
        pid_info['note'] = 'no bridge pid-file backup recorded'
    report['pid_file'] = pid_info

    # 4) Verify recorded processes are gone and recorded ports are not ours.
    #    bridge_history keeps bridges stopped earlier (stop-bridge removes them
    #    from run.bridges), so their ports/pids are still checked here.
    history = [b for b in (run.get('bridge_history') or []) if isinstance(b, dict)]
    bridge_pids = set()
    for b in original_bridges + history:
        try:
            if b.get('pid'):
                bridge_pids.add(int(b['pid']))
        except (TypeError, ValueError):
            pass
    all_recorded = set(recorded) | bridge_pids
    still_alive = sorted(p for p in all_recorded if process_alive(p))

    ports = []
    if run.get('command_port'):
        ports.append(('command', int(run['command_port'])))
    seen_ports = set()
    for b in original_bridges + history:
        for key, label in (('tcp', 'bridge_tcp'), ('control', 'bridge_control')):
            if b.get(key):
                port = int(b[key])
                if port in seen_ports:
                    continue
                seen_ports.add(port)
                ports.append((label, port))
    port_report = []
    for name, port in ports:
        lp = listening_pids(port)
        ours = [p for p in lp if p in all_recorded]
        port_report.append({'name': name, 'port': port, 'listening': bool(lp),
                            'pids': lp, 'free': not lp, 'owned_by_recorded': bool(ours)})

    processes_gone = not still_alive
    ports_clear = not any(p['owned_by_recorded'] for p in port_report)
    artifacts_after = sorted(p.name for p in run_dir.iterdir())
    missing = [n for n in artifacts_before if n not in artifacts_after]
    report['checks'] = {
        'processes_gone': processes_gone,
        'still_alive_pids': still_alive,
        'ports_clear_of_recorded_processes': ports_clear,
        'ports': port_report,
        'artifacts_preserved': not missing and bool(artifacts_after),
        'missing_artifacts': missing,
        'artifact_count': len(artifacts_after),
    }

    run['cleanup'] = {
        'at': iso_now(),
        'gui': report['gui'],
        'pid_file': report['pid_file'],
        'bridges': report['bridges'],
        'checks': report['checks'],
    }
    if not run.get('cleaned_up_at'):
        run['cleaned_up_at'] = run['cleanup']['at']
    save_run(run_dir, run)

    ok = processes_gone and ports_clear and not missing
    report['ok'] = ok
    emit(report)
    return 0 if ok else 1


# -------------------------------------------------------------- check-skill ----

def parse_frontmatter(text):
    lines = text.splitlines()
    if not lines or lines[0].strip() != '---':
        return None
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == '---':
            end = i
            break
    if end is None:
        return None
    fm = {}
    i = 1
    while i < end:
        line = lines[i]
        m = re.match(r'^([A-Za-z0-9_-]+):\s*(.*)$', line)
        if not m:
            i += 1
            continue
        key, value = m.group(1), m.group(2).strip()
        if value in ('>', '|', '>-', '|-', '>+', '|+'):
            block = []
            j = i + 1
            while j < end and (lines[j].startswith((' ', '\t')) or not lines[j].strip()):
                block.append(lines[j].strip())
                j += 1
            value = ' '.join(x for x in block if x).strip()
            i = j
        else:
            if len(value) >= 2 and value[0] == value[-1] and value[0] in '"\'':
                value = value[1:-1]
            i += 1
        fm[key] = value
    return fm


def h2_headings(text):
    out = []
    in_fence = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith('```') or stripped.startswith('~~~'):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = re.match(r'^##\s+(.*?)\s*$', line)
        if m:
            heading = re.sub(r'\s+#+\s*$', '', m.group(1)).strip()
            if heading:
                out.append(heading)
    return out


def cmd_check_skill(args) -> int:
    findings = []
    checks = []

    def finding(file, problem):
        findings.append({'file': file, 'problem': problem})

    def check(name, ok, detail=''):
        checks.append({'check': name, 'ok': bool(ok), 'detail': detail})
        return bool(ok)

    # SKILL.md: frontmatter + required H2 sections
    if not SKILL_MD.is_file():
        check('skill_md_exists', False, str(SKILL_MD))
        finding('SKILL.md', 'file not found')
    else:
        check('skill_md_exists', True)
        text = SKILL_MD.read_text('utf-8')
        fm = parse_frontmatter(text)
        if fm is None:
            check('frontmatter', False)
            finding('SKILL.md', 'missing YAML frontmatter delimited by --- lines')
        else:
            name_value = str(fm.get('name', '')).strip()
            desc_value = str(fm.get('description', '')).strip()
            name_ok = name_value == 'verify'
            desc_ok = bool(desc_value)
            check('frontmatter_name', name_ok, f'name={name_value!r}')
            check('frontmatter_description', desc_ok, 'description present' if desc_ok else 'description missing or empty')
            if not name_ok:
                finding('SKILL.md', f"frontmatter name must be 'verify' (got {name_value!r})")
            if not desc_ok:
                finding('SKILL.md', 'frontmatter description is missing or empty')
        headings = h2_headings(text)
        lower = {h.lower() for h in headings}
        missing = [r for r in SKILL_H2 if r.lower() not in lower]
        check('skill_sections', not missing, f'H2={headings}; missing={missing}')
        for r in missing:
            finding('SKILL.md', f'missing required H2 section: {r}')

    # features/README.md
    readme = FEATURES_DIR / 'README.md'
    if check('features_readme', readme.is_file(), str(readme)):
        pass
    else:
        finding('features/README.md', 'file not found')

    # Feature docs: exactly the four required H2s
    expected_lower = {e.lower() for e in FEATURE_H2}
    for fname in FEATURE_FILES:
        rel = f'features/{fname}'
        path = FEATURES_DIR / fname
        if not path.is_file():
            check(f'feature:{fname}', False)
            finding(rel, 'file not found')
            continue
        headings = h2_headings(path.read_text('utf-8'))
        headings_lower = [h.lower() for h in headings]
        missing = [e for e in FEATURE_H2 if e.lower() not in headings_lower]
        extra = [h for h in headings if h.lower() not in expected_lower]
        duplicates = sorted({h for h in headings if headings_lower.count(h.lower()) > 1})
        ok = len(headings) == 4 and not missing and not extra and not duplicates
        check(f'feature:{fname}', ok, f'H2={headings}')
        if not ok:
            parts = []
            if missing:
                parts.append(f'missing={missing}')
            if extra:
                parts.append(f'unexpected={extra}')
            if duplicates:
                parts.append(f'duplicate={duplicates}')
            if not parts:
                parts.append(f'found {len(headings)} H2 headings, expected exactly 4')
            finding(rel, 'H2 headings must be exactly the four required sections '
                         '(Sub-features; How to get to it (user POV); '
                         'Driving it with control-workbench; Gotchas): ' + '; '.join(parts))

    ok = not findings
    emit({'ok': ok, 'skill_dir': str(HERE), 'checks': checks, 'findings': findings})
    return 0 if ok else 1


# --------------------------------------------------------------------- CLI ----

EPILOG = """\
subcommands:
  launch        create an isolated run dir, launch the real Qt workbench, wait for ping + window
  doctor        read-only health check of a run dir
  start-bridge  start scripts/shared_serial_bridge.py bridge and record it in run.json
  attach        call workbench_command open-bridge so the GUI sessions attach to the bridge
  stop-bridge   service.stop the recorded bridge (with --expect-pid) and forget it
  cleanup       close the run's window/processes, stop recorded bridges, verify, keep evidence
  check-skill   validate SKILL.md and features/*.md structure

typical self-check:
  .venv\\Scripts\\python.exe .agents\\skills\\verify\\verify_workbench.py launch --run-id demo
  .venv\\Scripts\\python.exe .agents\\skills\\verify\\verify_workbench.py doctor --run-dir .agents\\skills\\verify\\artifacts\\demo
  .venv\\Scripts\\python.exe .agents\\skills\\verify\\verify_workbench.py start-bridge --run-dir .agents\\skills\\verify\\artifacts\\demo
  .venv\\Scripts\\python.exe .agents\\skills\\verify\\verify_workbench.py attach --run-dir .agents\\skills\\verify\\artifacts\\demo --control <c>
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File .agents\\skills\\verify\\control-workbench.ps1 -Action select -RunDir <run> -Name <combo> -Item <item>
  .venv\\Scripts\\python.exe .agents\\skills\\verify\\verify_workbench.py stop-bridge --run-dir .agents\\skills\\verify\\artifacts\\demo --control <c>
  .venv\\Scripts\\python.exe .agents\\skills\\verify\\verify_workbench.py cleanup --run-dir .agents\\skills\\verify\\artifacts\\demo

All commands print JSON. Evidence stays in the run directory after cleanup.
"""


def build_parser():
    parser = argparse.ArgumentParser(
        prog='verify_workbench.py',
        description='Verification driver for the serial-debug Qt workbench and shared serial bridge.',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=EPILOG)
    sub = parser.add_subparsers(dest='command', required=True, metavar='<command>')

    p = sub.add_parser('launch', help='launch the real Qt workbench in an isolated run dir',
                       description='Create .agents/skills/verify/artifacts/<run-id>/, seed settings.json '
                                   'with an isolated log_directory, start scripts/serial_gui_qt.py on a free '
                                   'command port, wait for ping ok and the main window via UIA.')
    p.add_argument('--run-id', default=None, help='run id; default is a timestamp')
    p.add_argument('--timeout', type=float, default=60.0, help='seconds to wait for ping/window (default 60)')
    p.set_defaults(func=cmd_launch)

    p = sub.add_parser('doctor', help='read-only health check for a run dir',
                       description='Check run.json, recorded GUI process tree, window, command ping, command-port '
                                   'ownership, settings path, and repo commit. Exit 0 healthy, 1 with reasons.')
    p.add_argument('--run-dir', required=True, help='run directory containing run.json')
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser('start-bridge', help='start and record a shared serial bridge',
                       description='Start scripts/shared_serial_bridge.py bridge with free TCP/control ports '
                                   '(or explicit --tcp/--control), wait for serial_control.py status ok, '
                                   'record PID/ports/endpoint in run.json.')
    p.add_argument('--run-dir', required=True, help='run directory containing run.json')
    p.add_argument('--endpoint', default='proc://powershell', help='bridge --port endpoint (default proc://powershell)')
    p.add_argument('--conpty', choices=('auto', 'on', 'off'), default='auto',
                   help='proc terminal mode; passed as --proc-conpty only when not auto')
    p.add_argument('--tcp', type=int, default=None, help='shared TCP port (default: free non-default port)')
    p.add_argument('--control', type=int, default=None, help='control port (default: free non-default port)')
    p.add_argument('--timeout', type=float, default=30.0, help='seconds to wait for connected status (default 30)')
    p.set_defaults(func=cmd_start_bridge)

    p = sub.add_parser('attach', help='attach the workbench GUI to a recorded bridge via its command port',
                       description='Run workbench_command.py open-bridge against run.json command_port; '
                                   'print the reply JSON and exit nonzero when ok=false.')
    p.add_argument('--run-dir', required=True, help='run directory containing run.json')
    p.add_argument('--control', type=int, required=True, help='control port of a bridge recorded in run.json')
    p.add_argument('--endpoint', default=None, help='override endpoint (default: bridge endpoint or proc://powershell)')
    p.set_defaults(func=cmd_attach)

    p = sub.add_parser('stop-bridge', help='stop a recorded bridge via service.stop and forget it',
                       description='Send service.stop with --expect-pid <recorded pid> through serial_control.py, '
                                   'wait for the control port to close and the process to exit, remove the bridge '
                                   'from run.json.')
    p.add_argument('--run-dir', required=True, help='run directory containing run.json')
    p.add_argument('--control', type=int, required=True, help='control port of the bridge to stop')
    p.add_argument('--timeout', type=float, default=20.0, help='seconds to wait for exit (default 20)')
    p.set_defaults(func=cmd_stop_bridge)

    p = sub.add_parser('cleanup', help='close only this run\'s window/processes and stop recorded bridges',
                       description='Stop recorded bridges, close the run\'s recorded workbench window (UIA close, '
                                   'then recorded PIDs/descendants only if stuck), restore bridge_shell.pid if '
                                   'backed up, verify recorded ports/processes are gone. Idempotent; never deletes '
                                   'run-dir evidence.')
    p.add_argument('--run-dir', required=True, help='run directory containing run.json')
    p.add_argument('--timeout', type=float, default=20.0, help='seconds to wait at each shutdown step (default 20)')
    p.set_defaults(func=cmd_cleanup)

    p = sub.add_parser('check-skill', help='validate SKILL.md and feature doc structure',
                       description='Validate SKILL.md frontmatter (name: verify + description) and H2 sections '
                                   '(Launch, Doctor, Drive, Evidence, Cleanup, Helpers), features/README.md, and '
                                   'each feature doc having exactly the four required H2s. Exit 0/1 with findings.')
    p.set_defaults(func=cmd_check_skill)

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except SystemExit:
        raise
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        emit({'ok': False, 'error': f'{type(exc).__name__}: {exc}'})
        return 1


if __name__ == '__main__':
    sys.exit(main())
