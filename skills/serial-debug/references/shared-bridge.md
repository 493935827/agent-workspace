# Shared Bridge Workflow

Use the bundled bridge when a human and agent need the same local serial port at the same time.

The bridge process owns the physical port. Human terminals and agent senders connect to `127.0.0.1:<tcp>`.

The bridge keeps its TCP listener alive across transient serial-port failures. It closes stale TCP clients, retries the physical port once per second, and resumes broadcasting after the port reopens. The interactive client reconnects automatically; commands typed while disconnected are discarded and must be entered again after the reconnect message.

## Manual Windows Menu

For a persistent bridge that the human can start and stop without an agent, double-click:

```powershell
windows\serial_console.cmd
```

The Chinese menu exposes release and detect/connect as separate operations. Menu item `4` only stops its managed bridge and releases the current COM handle. Menu item `5` requires that release first, then detects the next attached or reattached port, persists it in the ignored `windows/serial_config.local.psd1`, starts the bridge, and opens pySerial `miniterm` through the bridge's `socket://` endpoint. It does not terminate unrelated applications that may own a COM port.

## Start The Bridge

```bash
python scripts/shared_serial_bridge.py bridge --port COM10 --baud 57600 --tcp 8888 --chardelay 0.005
```

On Windows, launch the bridge hidden or in a separate terminal so it keeps running.

Append `--autobaud` to monitor the receive stream for sustained garbled output and re-scan the baud rate automatically (passive: no bytes are ever sent). Add `--autobaud-probe` to allow the re-scan to send Enter probes (for devices that go quiet after switching baud). `--autobaud-bauds 115200,921600` narrows the candidate list. While a scan runs, forwarding pauses for a few seconds and every terminal sees a Chinese status line; when a winner is found the bridge switches baud immediately and announces it.

## Process Terminal Bridges (proc://)

The same bridge can share a local Windows console process instead of a COM port. `--port proc://<preset>` spawns the child inside a real pseudo console (ConPTY) and owns its transport; human terminals and agent senders connect exactly as they do for serial, so a human and an agent share one live CMD/PowerShell/REPL session.

```bash
python scripts/shared_serial_bridge.py bridge --port proc://powershell --tcp 8890
```

Presets:

| Endpoint | Child process | Notes |
| --- | --- | --- |
| `proc://cmd` | `cmd.exe /Q /K` | Console codepage stays ANSI (GBK on zh-CN), so use `--encoding gbk` on `connect`/`send` for Chinese output. |
| `proc://powershell` | `pwsh` if installed, else `powershell` | Interactive (`-NoProfile -NoLogo -NoExit`); output encoding forced to UTF-8 by an init line. |
| `proc://python` | The bridge's own interpreter REPL (`-u -i`, UTF-8) | Frozen-exe bridges use the system `python` from PATH instead (the packaged exe is not an interpreter); fails closed with guidance when none is found. |
| `proc://<exe>` | Any executable found on PATH (or an absolute path) | Combine with `--proc-args "..."` and `--proc-cwd <dir>`. |

ConPTY mode (the default on Windows 10 1809+ when a backend is available):

- **True terminal.** The child believes it is attached to a console: it prints its own prompt, echoes every keystroke, and line editing / history (PSReadLine) work as in a real window. `send`-typed commands are echoed like on a serial device.
- **Ctrl+C interrupts.** A `\x03` byte reaches the console host, so a running command (e.g. a long build) can actually be aborted — pipe mode could only clear the pending line.
- VT sequences appear in the stream and in the session log; they are normal ConPTY output. Terminals render them natively and the Qt workbench parses them.
- Console size defaults to 120×30; override with `--proc-cols/--proc-rows`.
- The bridge prefers the bundled `scripts/conpty/conpty.dll` + `OpenConsole.exe` console host (pinned, mirrors pywinpty) and falls back to the in-box `kernel32.CreatePseudoConsole`; both are verified. The startup line prints the chosen backend.
- **Live size sync.** Any client may call `terminal.resize` on the control port with `{"cols": <int>, "rows": <int>}` — no lease required, the last caller wins. The `connect` client does this automatically (see Human Terminal). `status` reports the current size as `pty_cols` / `pty_rows` (`null` for non-ConPTY endpoints) and a `state` event follows every change. Errors: `invalid_input` (non-integer or outside 1..9999), `unsupported` (COM / loop:// / pipe-mode endpoints), `disconnected` (child exited), `device_error` (console resize failed). Resizability is duck-typed: the service treats a device as resizable when `hasattr(device, 'resize')`, the same convention as the `echo_hook` / `apply_settings` optional hooks, so any endpoint type that grows a `resize(cols, rows)` method is picked up without protocol changes.

Mode selection with `--proc-conpty`:

- `auto` (default): ConPTY when available, otherwise the legacy pipe mode.
- `on`: force ConPTY; fail loudly when no backend exists.
- `off`: force the legacy pipe mode (raw pipes + bridge-side line discipline: backspace edits the pending line, Ctrl+C clears it, escape bytes are dropped, a piped shell echoes nothing until Enter). Use it when a child program misbehaves under a pseudo console.
- In `auto` mode a ConPTY creation failure degrades to pipe mode with a notice; `status.error` still reports child exits the same way in both modes.
- No baud rate in either mode. `--autobaud` is ignored at startup, and `serial.baud` / `serial.autobaud` control calls are refused with `unsupported`.
- When the child exits (including a typed `exit`), `status.error` reports the exit code and the bridge stays up in the released state — it never silently respawns a different shell session. `serial.open` (or a GUI reconnect) pulls the endpoint back up with a fresh child.
- The Qt workbench attaches to a `proc://` bridge like a serial one: pick the `proc://` endpoint in the service dialog (baud is ignored). Attaching never reopens the child, so the shared session survives GUI connects and disconnects.

### Windows menu (terminal bridge)

`windows\serial_console.cmd` → menu item `11` manages a **shell** bridge alongside (not instead of) a serial bridge, with its own TCP/control ports and pid file:

1. 启动终端桥（预设取自 `ShellPreset`，默认 powershell）
2. 更换预设并启动（powershell / cmd / python / 任意可执行文件）
3. 打开终端（`connect` 客户端；Ctrl+C 退出终端而不停桥）
4. 发送单条命令（返回 send 退出码）
5. 停止终端桥

Defaults live in `windows/serial_config.psd1` (`ShellPreset`, `ShellTcpPort` 8890, `ShellControlPort` 8891, `ShellProcArgs`, `ShellProcCwd`). For agents: `-Action ShellStart [-ShellPreset powershell]`, `-Action ShellSend -Command "..."`, `-Action ShellStatus`, `-Action ShellStop`.

### Qt workbench (terminal bridge)

The Qt workbench manages a shell bridge without any command line: the settings tab has a 「共享终端桥」 section next to 「共享串口桥」.

- **启动终端桥…** — pick a preset (`powershell` / `cmd` / `python` / any executable), TCP and control ports (default 8890/8891), an optional working directory, and the terminal mode (ConPTY 真终端 vs 管道行模式, i.e. `--proc-conpty auto/off`). The workbench spawns the bridge subprocess, waits for its control port, records the pid file (`windows/.runtime/bridge_shell.pid`, shared with the Windows menu so either frontend can stop the bridge), and opens a workbench session attached to `proc://<preset>`. If a bridge is already listening on the control port it attaches instead of spawning a second one.
- **打开交互终端** — opens a real console window running the `connect` client against the shared TCP port (per-character echo, history, Ctrl+C interrupts a running command; Ctrl+C again exits the terminal, the bridge keeps running). The packaged exe opens this console through `cmd` because the exe itself is a windowed GUI-subsystem process.
- **停止终端桥** — asks for the control port, confirms, reclaims an agent lease if needed, and calls `service.stop`; matching workbench sessions are retired.

Terminal sessions behave like the menu-11 flow: sending commands from the workbench or an agent shares the same live shell, and the session log (including VT sequences in ConPTY mode) is written under the logs directory like a serial bridge.

## Agent Opens The Workbench Bridge (Command Port)

While the Qt workbench is running it also listens on a loopback **command port** (default `8893`; override at launch with `--command-port`, persisted in the workbench settings; the client side reads `SERIAL_WORKBENCH_COMMAND_PORT`). An agent — or any local process — can ask the workbench to open the corresponding bridge, so the session appears in the GUI the human is already watching:

```bash
python scripts/workbench_command.py ping
python scripts/workbench_command.py open-bridge --endpoint COM10 --control 8889 --baud 57600
python scripts/workbench_command.py open-bridge --endpoint proc://powershell --control 8891 --tcp 8890
```

`open-bridge` behavior mirrors the workbench's own 「共享串口桥 / 共享终端桥」 flows:

- **Bridge already running** on the control port → the workbench attaches a session to it (serial and `proc://` alike) and replies with `already_open: true` for repeat requests.
- **`proc://` endpoint not running** and `--tcp` given → the workbench spawns the bridge itself (same path as 启动终端桥: pid file, log directory, ConPTY mode) and replies `spawned: true`. Extra knobs: `--proc-cwd`, `--proc-conpty auto|on|off`.
- **Serial endpoint not running** → refused with `bridge_unreachable` and the exact bridge command to start first: the workbench never opens hardware serial ports on its own.
- Errors reply `{"ok": false, "error": ...}` with codes `bad_request`, `unknown_action`, `bridge_unreachable`, `spawn_failed`. CLI exit codes: `0` ok, `1` the workbench replied with a failure, `2` command port unreachable or a protocol error (e.g. workbench not running).

Protocol details live in the `scripts/workbench_command.py` module docstring: one JSON line per TCP connection on `127.0.0.1`, requests capped at 8 KiB, `ping` and `open_bridge` actions. Trust model is the same as the bridge control port: loopback only, any local process may call it — do not expose the command port beyond the loopback.

## Online Baud Detection (bridge keeps running)

```bash
python scripts/shared_serial_bridge.py autobaud --control 8889 --mode passive
python scripts/shared_serial_bridge.py autobaud --control 8889 --mode active   # sends Enter probes
```

Runs the same scan on demand against a running bridge (`--control` defaults to raw TCP + 1). Exit codes: `0` detected or confirmed, `2` no signal, `3` ambiguous, `4` bridge unreachable/disconnected, `5` wait timeout, `6` busy or agent-owned. A final `autobaud_result:` line is printed for scripted use.

## Bridge Health (data-plane status fields)

A control-port `status` call reports the data plane, not just the control plane:

- `rx_bytes_total` / `tx_bytes_total`: bytes actually forwarded in each direction. A frozen `rx_bytes_total` while the device demonstrably transmits means the bridge read path is dead — do not trust `connected:true` alone.
- `last_rx_timestamp`: epoch seconds of the last forwarded RX byte (`null` until the first byte arrives).
- `pty_cols` / `pty_rows`: current ConPTY pseudo-console size (`null` for other endpoints); `terminal.resize` updates them and emits a `state` event.
- `error`: serial/device errors and worker-thread deaths. A reader thread that dies or wedges sets `error` immediately and the bridge then stops itself loudly within a few seconds — it never lingers as a healthy-looking half-dead shell. Restart the bridge to recover.
- Log files open with a `=== bridge session start <timestamp> pid=<pid> ===` line, so bytes left in the file from an earlier session can never masquerade as new output.

Baud scans never overlap the bridge reader: a scan waits for the reader to park outside its read loop before touching the port, and a scan that cannot get that acknowledgment aborts with `reason: reader_unavailable` in `autobaud.status`. This protects the Windows overlapped-I/O path, where a concurrent read from the scan thread and the reader thread (one shared OVERLAPPED per port object) could otherwise wedge the reader permanently.

## Human Terminal

```bash
python scripts/shared_serial_bridge.py connect --tcp 8888
```

The human can watch live output and type commands here.
By default, pressing Enter sends `CR` only. This matches many embedded shells better than `CRLF`.
If the bridge restarts or drops the connection, leave this client open. It prints a short status message and reconnects without a Python traceback.

On Windows the client enables VT processing on its own stdout (original console mode restored on exit) so ConPTY differential frames render correctly, and it keeps the pty sized to the real console: the measured window size (`srWindow`) is pushed once per (re)connect and again whenever the window is resized, via a short `terminal.resize` call on the control port (`--control`, default raw TCP + 1). If the console lacks VT support or the control port is unreachable, the client prints one notice and keeps working as a raw passthrough terminal.

## Agent Command

```bash
python scripts/shared_serial_bridge.py send "misc md 0x00000000 4" --tcp 8888 --newline
```

Use `--newline` for command shells that execute on Enter. The agent's command and device response are visible to other clients connected to the bridge.
If a device expects a different line ending, use `--line-ending crlf` or `--line-ending lf`.

Exit codes: `0` a response arrived (or `--expect` matched), `2` the connection dropped before the response settled (unknown outcome — inspect the bridge log and target prompt before retrying), `3` sent but nothing came back inside the response window, `4` output arrived but `--expect` never matched.

Empty output with exit 3 is not "device dead": the command was delivered, but slow boot chains (25s+ before the first banner) or a swallowed first byte can leave the 0.8s idle window empty. Verify the link by connecting a bare socket to the shared endpoint, draining ~1s, sending a bare CR, and waiting for the prompt. For scripted calls that must confirm an actual answer, add `--expect <pattern>` (substring match on the decoded stream; `--expect-timeout` caps the wait, default 10s) — with `--expect` a quiet gap no longer ends the read early, only the pattern, the deadline, or a disconnect does.

When the agent must hold the port exclusively, use the Windows controller's `-Exclusive` send or the managed `agent.acquire` / `agent.heartbeat` / `agent.release` lease (see SKILL.md → Agent Connection); tokenless control actions and raw writes are rejected with `occupied` while a lease is held.

## Coordination Rules

- Do not kill the human terminal to let the agent send a command.
- Do not open the physical COM port directly while the bridge owns it.
- If a command changes state, announce it first.
- Keep commands small and read the response before sending the next command.
- Use the bridge log when reconstructing what happened.

## Known Good Example

For `COM10` at `57600`:

```bash
python scripts/shared_serial_bridge.py bridge --port COM10 --baud 57600 --tcp 8888 --chardelay 0.005
python scripts/shared_serial_bridge.py connect --tcp 8888
python scripts/shared_serial_bridge.py send "misc md 0x00000000 4" --tcp 8888 --newline
```

Expected style of output:

```text
misc md 0x00000000 4
I/misc_TEST ... 0x00000000 :  0x342022f3
atom_io>>
```
