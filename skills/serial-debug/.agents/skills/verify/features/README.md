# serial-debug verification map

This directory is the maintained source for verifying the user-facing behavior of serial-debug: the Qt workbench (`Serial Workbench — Qt 串口工作台`) and its shared serial/terminal bridge, workbench command port, and agent control CLI. Read this index before driving the app, then use the matching feature file as the recipe. The harness is `verify_workbench.py` (orchestration) plus `control-workbench.ps1` (Windows UI Automation); baseline instructions are in [SKILL.md](../SKILL.md).

## Baseline preconditions

- Run from the serial-debug repo root (the directory containing `scripts/serial_gui_qt.py`) with the isolated interpreter `.venv\Scripts\python.exe` (PySide6 and pyserial installed). The UI Automation helper needs an interactive Windows desktop session (not a locked or disconnected session).
- One run has one workbench: create it with `verify_workbench.py launch --run-id <run-id>`. Never drive, close, or report a workbench that this run did not launch; any pre-existing workbench window is recorded in `run.json` as `preexisting_workbench_windows` and left untouched.
- Use a fresh run id per attempt. The run directory is `.agents\skills\verify\artifacts\<run-id>\`; `launch` seeds `<run>\settings.json` (single session `verify-<run-id>` in `命令模式`, `options.log_directory = <run>\logs`) so the app's checked-in `scripts\serial_qt_settings.json` and `scripts\logs\` are not used.
- Ports must be free and non-default: the helpers avoid 8888, 8889 (service raw/control), 8890, 8891 (terminal bridge TCP/control), and 8893 (workbench command port), and pick free loopback ports for the command port and every bridge. Do not point a dialog at a default port unless you first prove that port is the run's recorded bridge.
- No hardware is needed: shared bridges run on `proc://powershell` (the default), `proc://cmd`, `proc://python`, or `loop://`. Real COM round trips, control-line/reset behavior, plug/unplug detection, and online baud scanning against a board are manual and must be labelled so.
- `windows/.runtime/bridge_shell.pid` is shared with the real Windows menu. `launch` snapshots it to `<run>\bridge_shell.pid.backup.json`; never edit or delete the pid file by hand, and stop a GUI-spawned terminal bridge from the GUI before cleanup.
- `verify_workbench.py doctor --run-dir <run>` must report `healthy: true` before driving; run it first whenever anything looks off.

## Driving conventions

- Start every recipe from the baseline state unless its Preconditions say otherwise. Substitute only the run id and the ports/PIDs printed by `launch` / `start-bridge` / `attach` and stored in `<run>\run.json`; treat every other flag, label, and command literally.
- UI actions run through `control-workbench.ps1 -RunDir <run>`. Prefer `-Name` (accessible name) plus `-Type` over coordinates; use `-Index` only for unnamed controls (the `日志目录` edit) after `-Action list` confirms the index.
- The 设置 page sections are collapsed: click the `设置` TabItem, then click the CheckBox `共享串口桥分区`, `共享终端桥分区`, or `日志文件分区` before using buttons inside that section.
- Qt dialogs are child Window elements of the main window; scope dialog actions with `-Window "<dialog title fragment>"` (for example `连接共享串口服务`, `启动共享终端桥`, `当前会话 · 时间戳与日志文件`, `打开日志文件`). The native `开始持续日志` save dialog is reachable with `-Window "开始持续日志"` while it is open (Edit `文件名:`, Buttons `保存(S)` / `取消`) — complete it in one short sequence immediately after opening; the toolbar `保存日志` save dialog (`保存会话日志（不受过滤、暂停或 HEX 显示影响）`) stalls UI Automation and is manual; the `文件(F)` menu and Ctrl+O are manual. See [log-files.md](./log-files.md).
- Bridge, command-port, and agent actions run through `verify_workbench.py` (start-bridge / attach / stop-bridge), `scripts/workbench_command.py`, and `scripts/serial_control.py` against the recorded ports. Do not use internal setters or test-only endpoints.
- Pair every mutating action with a second read of the resulting state: the log view text, the bridge `status` JSON, the settings/log file, or process/port state. Save action output and screenshots in the run directory (`| Out-File -Encoding utf8 <run>\<name>.json`, `-Out <run>\<name>.png`).
- Never weaken a journey to make it pass. A missing seed or precondition belongs in the feature's Gotchas; an unmet precondition is reported as a failed or skipped step with the attempted command, not routed around.
- Clean up with `verify_workbench.py cleanup --run-dir <run>` after the proof (and after every failed attempt). Cleanup preserves the run directory.

## Proof and skip reporting

- Each artifact records the feature ID and entry point used (e.g. `log-after-send.json`, `screenshot-after-takeover.png`).
- UI proof is the action's JSON result plus the resulting state: the log view text with the expected tag/lines, a PrintWindow screenshot, and the side effect (bridge status, file content, process/port state).
- CLI proof is the command, stdout JSON, stderr, and exit code. Bridge proof includes `serial_control.py status --control <control>` (`connected`, `owner`, `tx_bytes_total`, `rx_bytes_total`) alongside the visible log and `bridge.log`.
- `TX` means the driver accepted bytes; it does not prove the device executed the command. RX counts newlines; TX counts bytes.
- A proof that drives one entry point does not cover the other entry points listed in the feature. Report an unreachable or skipped entry point with the attempted command and the unmet precondition; never report it as verified through another path.
- Hardware-only paths (real COM round trip, control lines, plug/unplug, board baud scan) are manual. Mocks are allowed only at the production hardware boundary (`loop://`, `proc://`, fake serial in the repository's own tests) and must be labelled as such.

## Feature entry contract

Each feature file starts with an H1 title and one paragraph describing the user-visible behavior. By convention it then uses exactly four H2 sections in this order; `verify_workbench.py check-skill` validates that a feature file has exactly these four required sections (no missing, extra, or duplicate H2 headings), not their order:

1. `Sub-features` lists short IDs with one line for each behavior.
2. `How to get to it (user POV)` lists every user entry point.
3. `Driving it with control-workbench` starts with `Preconditions:` and uses labeled bullets pairing each user action with an exact command and observable result.
4. `Gotchas` lists traps that can waste or invalidate a verification run.

Keep implementation details out of the map. Name only user paths, stable handles, required state, commands, and observable proof.

## Features

- [Workbench bridge session](./workbench-bridge-session.md) covers attaching the workbench to a shared serial/terminal bridge from the settings dialog or the command port, the service-session status, sending a command, and stopping the bridge.
- [Shared terminal bridge](./terminal-bridge.md) covers starting or attaching a `proc://` terminal bridge from 共享终端桥, opening the interactive terminal, and stopping the bridge.
- [Log files](./log-files.md) covers opening and recognizing saved logs, saving a snapshot, continuous logging, and the timestamp/file settings.
- [Agent lease and human takeover](./agent-takeover.md) covers the agent lease, the Agent control state, human takeover, token invalidation, and stopping the bridge while leased.
