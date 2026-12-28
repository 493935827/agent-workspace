---
name: verify
description: "Drive and verify the serial-debug Qt workbench (Serial Workbench — Qt 串口工作台) and its shared serial/terminal bridge, workbench command port, and serial_control CLI through Windows UI Automation and the real protocol surfaces. Use when you need to prove a change in this repo works end to end, reproduce a user-facing feature from features/, capture screenshots/logs/status proof, or verify behavior after touching scripts/serial_gui_qt.py, shared_serial_bridge.py, serial_control.py, or workbench_command.py."
---

# Verify serial-debug

The primary surface is the Qt workbench (`scripts/serial_gui_qt.py`, window `Serial Workbench — Qt 串口工作台`). Companion surfaces are the shared serial bridge (`scripts/shared_serial_bridge.py`: raw TCP plus control port), the workbench command port (`scripts/workbench_command.py`: `ping` / `open-bridge`), and the agent control CLI (`scripts/serial_control.py`: status, send, lease, service.stop). All commands run from the repo root (`.venv\Scripts\python.exe`). Each run keeps its state and proof in `.agents/skills/verify/artifacts/<run-id>/`.

## Launch

```powershell
.venv\Scripts\python.exe .agents\skills\verify\verify_workbench.py launch --run-id <run-id>
```

This creates `.agents\skills\verify\artifacts\<run-id>\` (a colliding run id gets a `-1` suffix, printed as `run_id`), seeds `<run>\settings.json` with one session `verify-<run-id>` in `命令模式` (mode 0) and `options.log_directory = <run>\logs`, picks a free non-default command port (never 8888/8889/8890/8891/8893), and starts the real app:

```powershell
.venv\Scripts\python.exe scripts\serial_gui_qt.py --settings <run>\settings.json --command-port <command_port>
```

Ready means both of these, which `launch` waits for (`--timeout`, default 60 s):

- `scripts/workbench_command.py --command-port <command_port> ping` returns `{"ok": true, "protocol": 1, "workbench": "serial_gui_qt", "sessions": 1}`;
- UI Automation finds the main window whose title contains `Serial Workbench` for a recorded PID.

`launch` prints one JSON object: `ok`, `run_id`, `run_dir`, `run_json`, `command_port`, `pids`, `window`, `settings_path`, `ping`, `preexisting_workbench_windows`, `warnings`; exit 0 on success, 1 on failure. `run.json` is the run's authoritative record: `run_id`, `run_dir`, `logs_dir`, `command_port`, `pids` (launcher plus child python tree), `settings_path`, `repo_git_rev`, `window`, `bridges`, `pid_file_backup`, `preexisting_workbench_windows`.

Isolation: the app's own `scripts/serial_qt_settings.json` is not used; the seeded `settings.json` keeps settings, macros, and GUI logs out of `scripts/`. Pre-existing `Serial Workbench` windows are recorded in `preexisting_workbench_windows` and never targeted, closed, or reported as this run's window. The launch snapshots `windows/.runtime/bridge_shell.pid` to `<run>\bridge_shell.pid.backup.json`. GUI stdout/stderr go to `<run>\gui-stdout.txt`. This is not a server-only app: the Qt workbench is the primary surface; the bridge/CLI/protocol surfaces are recorded in `run.json` and driven through the same run (see Drive and features/).

Teardown is `cleanup` (see Cleanup). Never drive or close a workbench this run did not launch.

## Doctor

```powershell
.venv\Scripts\python.exe .agents\skills\verify\verify_workbench.py doctor --run-dir .agents\skills\verify\artifacts\<run-id>
```

Read-only. Prints `{healthy, checks, reasons, warnings}` and exits 0 when healthy, 1 with any `reasons`. Checks:

- `run_json` — `run.json` exists and is a JSON object;
- `gui_process_tree` — recorded PIDs are alive and one carries `serial_gui_qt.py` in its command line;
- `window_found` — a visible window of a recorded PID has a title containing `Serial Workbench`;
- `command_ping` — `workbench_command.py --command-port <command_port> ping` returns `ok: true`;
- `command_port_owned_by_recorded_process` — a TCP listener on the command port belongs to the recorded GUI process tree;
- `settings_inside_run_dir` — the recorded settings path lies inside the run directory;
- `repo_git_rev` — recorded commit equals current `HEAD` (warning only, not a failure).

Run doctor first whenever anything looks off or a drive action fails. Do not drive a run whose doctor reports unhealthy; report the `reasons` instead.

## Drive

UI Automation helper, targeting only windows of PIDs recorded in `run.json`:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .agents\skills\verify\control-workbench.ps1 -Action <action> -RunDir .agents\skills\verify\artifacts\<run-id> [-Window <title fragment>] [-Name <accessible name>] [-Type <Button|Edit|ComboBox|TabItem|CheckBox|ListItem|Text|MenuItem|...>] [-Value <text>] [-Item <combo item text>] [-Index <n>] [-Out <png>] [-TimeoutSec <n>] [-Json]
```

Actions: `help`, `list`, `click`, `set`, `read`, `select`, `screenshot`, `close`, `wait`, `list-windows`. Every action prints JSON (except `help` and `read` without `-Json`) and exits 0 on success, 1 on failure.

- `-Window` defaults to `main` (title contains `Serial Workbench`). A dialog title fragment also resolves Qt dialogs that UI Automation exposes as child Window elements of the main window (observed: `打开交互终端`, `当前会话 · 时间戳与日志文件`, `打开日志文件（自动识别时间戳与编码）`). Scope dialog actions with the dialog's title fragment.
- `-Name` matches the accessible name exactly first, then prefix/contains (case-insensitive); add `-Type` when known. `-Action list` prints name, type, 0-based `index`, `enabled`, `offscreen`, `value`, and patterns for every control, including unnamed edits — use it to discover handles.
- `-Index <n>` is used only when `-Name` is omitted: it selects the 0-based Nth control of `-Type` under the target window (visible first, tree order), the same `index` that `-Action list` prints. Use it for unnamed fields (the `日志目录` edit in `当前会话 · 时间戳与日志文件`).
- `-Action select` expands the ComboBox and commits the item with a real popup click, then re-finds and reports the selected `value` (`selected_by: popup_postmessage`). ValuePattern on a ComboBox is a silent no-op.
- `-Action set` uses ValuePattern on an Edit and reads it back; it fails on disabled edits. `-Action click` invokes Buttons/Tabs/CheckBoxes (`Invoke` / `SelectionItem` / `Toggle`).
- `-Action screenshot -Out <png>` captures the target window with PrintWindow (not the occluded screen). `-Action wait` polls for the target window or a named enabled control.
- The 设置 page sections are collapsed. Click the `设置` TabItem, then click the CheckBox whose accessible name is `共享串口桥分区`, `共享终端桥分区`, or `日志文件分区`; their buttons are not exposed before the section is expanded. Sections: 显示, 日志文件, 波特率, 提醒, 共享串口桥, 共享终端桥.

Stable accessible names observed in the real app (with `-Type`):

- Tabs: `设备信息`, `命令宏`, `设置` (TabItem).
- Input row: `输入模式` (ComboBox: `命令模式`, `直接发送`), `命令输入` (Edit), `发送 (Enter)` (Button), `发送行尾` (ComboBox, default `CR`), `发送编码` (ComboBox, default `UTF-8`).
- Log view: Edit named `串口接收日志；直接发送模式下输入串口按键` (sessions created after launch) or `串口接收日志；直接发送模式下可输入模拟按键` (the seeded first session). `-Name "串口接收日志"` picks the visible one.
- 共享串口桥: `连接共享服务…`, `终止 Agent 并接管`, `停止桥并释放端口` (Buttons).
- 共享终端桥: `启动终端桥…`, `打开交互终端`, `停止终端桥` (Buttons).
- 日志文件: `开始持续日志…` / `停止持续日志`, `打开日志文件…`, `时间戳与文件设置…` (Buttons), `日志保存策略` (ComboBox), toolbar `保存日志` (Button).
- Dialogs: `连接共享串口服务` — `服务地址（仅限本机）`, `控制端口` (Edits), `目标串口 / proc:// 终端`, `波特率` (ComboBoxes), `OK` / `Cancel`; `启动共享终端桥` — `终端预设`, `共享 TCP 端口`, `控制端口`, `工作目录`, `终端模式`, `OK` / `Cancel`; `当前会话 · 时间戳与日志文件` — checkboxes `显示时间戳`, `文件时间戳`, `追加到已有文件`, `连接后自动持续记录`, combos `显示时间格式`, `文件时间格式`, `文件编码`, `文件行尾`, unnamed `日志目录` Edit (use `-Type Edit -Index 0`), `OK` / `Cancel`; `打开交互终端` — Edit `终端桥共享端口：` (or `-Type Edit -Index 0`), `OK` / `Cancel`; `停止终端桥` — Edit `控制端口：` (or Index 0), then a Yes/No question; `停止共享串口桥` / `停止共享终端桥` — `停止桥并释放端口` / `取消`; native open dialog `打开日志文件（自动识别时间戳与编码）` — Edit `文件名(N):`, `打开(O)`, `取消`.

Bridge/command orchestration in the same helper:

```powershell
.venv\Scripts\python.exe .agents\skills\verify\verify_workbench.py start-bridge --run-dir .agents\skills\verify\artifacts\<run-id> [--endpoint proc://powershell] [--conpty auto|on|off] [--tcp <n>] [--control <n>]
.venv\Scripts\python.exe .agents\skills\verify\verify_workbench.py attach --run-dir .agents\skills\verify\artifacts\<run-id> --control <control> [--endpoint <endpoint>]
.venv\Scripts\python.exe .agents\skills\verify\verify_workbench.py stop-bridge --run-dir .agents\skills\verify\artifacts\<run-id> --control <control>
```

`start-bridge` chooses free non-default TCP/control ports (or accepts explicit non-default ones), starts `scripts/shared_serial_bridge.py bridge --port <endpoint> --tcp <tcp> --control <control> --log <run>\bridge.log` (plus `--proc-conpty <mode>` only when not `auto`), waits for `scripts/serial_control.py status --control <control>` to report `connected: true`, writes `status-bridge-<control>.json`, and records the bridge (`endpoint`, `tcp`, `control`, `pid`, `pids`, `log`, `stdout`, `status_file`) in `run.json`. `attach` only accepts a control port recorded in `run.json` and runs `workbench_command.py --command-port <command_port> open-bridge --endpoint <endpoint> --control <control>`; it saves `attach-<control>.json` and exits nonzero on `ok: false`. `stop-bridge` sends `service.stop --expect-pid <recorded pid>`, waits for the control port to close and the process to exit, and removes the bridge from `run.json`.

Drive through the real user path: UI actions through `control-workbench.ps1` against the real workbench window, bridge actions through the real bridge/control ports and `workbench_command.py`/`serial_control.py`. Recipes for each feature, with exact commands and expected observable results, are in `features/`.

Not reliably drivable with this harness (say so in the report instead of forcing a path):

- Keyboard shortcuts (Ctrl+O, Ctrl+S, Enter key in a field): the helper has no keyboard action; click the equivalent button (`发送 (Enter)`, `保存日志`, `打开日志文件…`).
- The `文件(F)` menu popup: menu-bar items are exposed as MenuItem (`文件(F)`, `编辑(E)`, `查看(V)`, `工具(T)`, `窗口(W)`, `帮助(H)`), but invoking or clicking `文件(F)` exposed no popup MenuItems in UI Automation and Ctrl+O has no keyboard action. Use the settings-page buttons (or the toolbar `保存日志`) and verify the menu/shortcut route manually.
- The console spawned by `打开交互终端` is a separate process, not a recorded one; the dialog can be driven, the console session itself is manual.
- Native save dialogs: the `开始持续日志…` dialog (caption `开始持续日志`) is drivable while open via `-Window "开始持续日志"` (Edit index 0 `文件名:`, prefilled `serial_*.log`; Buttons `保存(S)` / `取消`) — run the steps in one short sequence immediately after opening, because in separate calls the dialog was gone by the next command (once the main window was minimized externally). The toolbar `保存日志` save dialog (`保存会话日志（不受过滤、暂停或 HEX 显示影响）`) is manual: the toolbar button's UIA Invoke can time out (~60 s, COM `0x80131505`) while the dialog opens, and UIA queries on that dialog stall (`-Window` targeting timed out); complete it manually and report it. The native open dialog `打开日志文件（自动识别时间戳与编码）` is reachable via `-Window "打开日志文件"` with `文件名(N):`, `打开(O)`, `取消`.
- Real COM hardware paths (device round trip, control-line/reset behavior, online baud scanning against a board, plug/unplug detection): manual.

## Evidence

Everything lives under `.agents/skills/verify/artifacts/<run-id>/`, created by `launch` and never deleted by `cleanup`. The verification helpers write: `run.json`, `settings.json`, `settings_macros.json`, `logs/`, `gui-stdout.txt`, `bridge.log`, `bridge-<control>-stdout.txt`, `status-bridge-<control>.json`, `attach-<control>.json`, `stop-bridge-<control>.json`, `bridge_shell.pid.backup.json`. UI action JSON and screenshots are printed to stdout or written by `-Out`; save them into the run directory, for example:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .agents\skills\verify\control-workbench.ps1 -Action read -RunDir .agents\skills\verify\artifacts\<run-id> -Name "串口接收日志" -Type Edit -Json | Out-File -Encoding utf8 .agents\skills\verify\artifacts\<run-id>\log-after-send.json
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .agents\skills\verify\control-workbench.ps1 -Action screenshot -RunDir .agents\skills\verify\artifacts\<run-id> -Out .agents\skills\verify\artifacts\<run-id>\screenshot-after-send.png
```

Proof standards:

- Exercise the real user path through the real process: the Qt workbench launched by this run, real windows and controls, the real bridge and command/control ports. Do not use internal setters, test-only endpoints, or patched app code. Mock only at a production boundary (the service/bridge is the hardware boundary; `loop://` or `proc://` replace a physical serial device only when the claim is about the workbench/bridge/protocol, never when the claim names a COM round trip).
- Capture the action and the resulting state: the action's JSON result (`click`/`select`/`set`/`read`), the log view text containing the expected tags/lines (`SYS`, `TX`, `RX`, `WARN`, `ERROR`, `LOG`), a PrintWindow screenshot, and the side effect.
- Verify side effects alongside the visible log: bridge `status` (`serial_control.py status --control <control>`) showing `connected`, `owner`, `tx_bytes_total`, `rx_bytes_total`; the bridge log file growing; the settings/log files written in the run dir; after a stop, the control port closed and the bridge process exited. A `TX` line means the driver accepted bytes, not that the device executed the command. Status-bar counts: RX counts newline characters, TX counts written bytes.
- Record the feature ID and entry point with each artifact (file names like `log-after-send.json`, `screenshot-after-takeover.png`).
- Report an unreachable or skipped entry point with the attempted command and the unmet precondition. Do not report a skipped entry point as verified through a different path.
- Label hardware-only behavior as manual (real COM port round trip, control-line/reset behavior, plug/unplug recovery, online baud scan against a board). A proc:// or loop:// run does not verify those.
- `/maintain-verification-skill` keeps this skill and the feature map honest as the app changes.

## Cleanup

```powershell
.venv\Scripts\python.exe .agents\skills\verify\verify_workbench.py cleanup --run-dir .agents\skills\verify\artifacts\<run-id>
```

Idempotent. Prints a JSON report (`bridges`, `gui`, `pid_file`, `checks`) and exits 0 when `processes_gone`, `ports_clear_of_recorded_processes`, and `artifacts_preserved` are all true.

- Stops every bridge recorded in `run.json` through its control port (`service.stop` with the recorded PID; recorded bridge PIDs are terminated only if stuck).
- Closes only the run's recorded workbench window (UI Automation close); terminates recorded PIDs and their descendants (python processes only) only if stuck after the close.
- Restores `windows/.runtime/bridge_shell.pid` from the launch snapshot if this run overwrote it; it skips the restore when the current pid file points at a live non-recorded process. That pid file is shared with the real Windows menu — never edit or delete it by hand.
- Verifies recorded processes are gone and recorded ports are free of recorded processes; never deletes any run-directory artifact (evidence survives teardown).

Never kill by process name; act only on PIDs/windows recorded in `run.json`. Bridges and the workbench are separate: closing the workbench does not stop a bridge, and a bridge started through the GUI's `启动终端桥…` / dialog spawn is not recorded in `run.json` — stop it from the GUI (`停止终端桥` or `停止桥并释放端口`) before cleanup. Run cleanup after every failed iteration so no processes or ports are stranded, then fix and rerun.

## Helpers

Both helpers are executable; run them from the repo root.

```powershell
.venv\Scripts\python.exe .agents\skills\verify\verify_workbench.py --help
.venv\Scripts\python.exe .agents\skills\verify\verify_workbench.py launch --run-id <run-id>
.venv\Scripts\python.exe .agents\skills\verify\verify_workbench.py doctor --run-dir .agents\skills\verify\artifacts\<run-id>
.venv\Scripts\python.exe .agents\skills\verify\verify_workbench.py start-bridge --run-dir .agents\skills\verify\artifacts\<run-id> --endpoint proc://powershell
.venv\Scripts\python.exe .agents\skills\verify\verify_workbench.py attach --run-dir .agents\skills\verify\artifacts\<run-id> --control <control>
.venv\Scripts\python.exe .agents\skills\verify\verify_workbench.py stop-bridge --run-dir .agents\skills\verify\artifacts\<run-id> --control <control>
.venv\Scripts\python.exe .agents\skills\verify\verify_workbench.py cleanup --run-dir .agents\skills\verify\artifacts\<run-id>
.venv\Scripts\python.exe .agents\skills\verify\verify_workbench.py check-skill
```

`check-skill` validates this file (frontmatter `name: verify` + description, the six H2 sections) and the feature files (README present; each feature has exactly the four H2 sections). It exits 0 with `"ok": true`.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .agents\skills\verify\control-workbench.ps1 -Action help
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .agents\skills\verify\control-workbench.ps1 -Action list -RunDir .agents\skills\verify\artifacts\<run-id>
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .agents\skills\verify\control-workbench.ps1 -Action click -RunDir .agents\skills\verify\artifacts\<run-id> -Name "发送 (Enter)" -Type Button
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .agents\skills\verify\control-workbench.ps1 -Action set -RunDir .agents\skills\verify\artifacts\<run-id> -Name "命令输入" -Type Edit -Value "echo verify-ok"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .agents\skills\verify\control-workbench.ps1 -Action read -RunDir .agents\skills\verify\artifacts\<run-id> -Name "串口接收日志" -Type Edit -Json
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .agents\skills\verify\control-workbench.ps1 -Action select -RunDir .agents\skills\verify\artifacts\<run-id> -Name "输入模式" -Item "命令模式"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .agents\skills\verify\control-workbench.ps1 -Action screenshot -RunDir .agents\skills\verify\artifacts\<run-id> -Out .agents\skills\verify\artifacts\<run-id>\screenshot-main.png
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .agents\skills\verify\control-workbench.ps1 -Action wait -RunDir .agents\skills\verify\artifacts\<run-id> -Name "命令输入" -Type Edit -TimeoutSec 10
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .agents\skills\verify\control-workbench.ps1 -Action list-windows -RunDir .agents\skills\verify\artifacts\<run-id>
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .agents\skills\verify\control-workbench.ps1 -Action close -RunDir .agents\skills\verify\artifacts\<run-id>
```

## Feature map

Features are the maintained verification source; a proof that drives one convenient entry point is incomplete when its file lists others. Read [features/README.md](features/README.md) for baseline preconditions, driving conventions, and proof/skip reporting, then the feature file:

- [Workbench bridge session](features/workbench-bridge-session.md) — attach the workbench to a shared bridge from the settings dialog or the command port, observe the service session, send a command, stop the bridge.
- [Shared terminal bridge](features/terminal-bridge.md) — start/attach a proc:// terminal bridge from 共享终端桥, open the interactive terminal, stop the bridge.
- [Log files](features/log-files.md) — open and recognize saved logs, save a snapshot, start/stop continuous logging, timestamp/file settings.
- [Agent lease and human takeover](features/agent-takeover.md) — acquire a lease, see the Agent control state, take over, invalidate the old token, stop the bridge while leased.

`/maintain-verification-skill` keeps this map honest as the app changes.
