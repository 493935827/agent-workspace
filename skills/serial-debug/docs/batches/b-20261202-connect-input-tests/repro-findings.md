# 终端输入回显/退格缺陷：队长诊断证据（b-20261202-connect-input-tests）

作者：队长（主会话）。日期：2026-12-02 17:00~17:20。
状态：字节级与真实控制台复现已完成；修复设计待契约冻结。
本文档是各轨的**输入材料**，不是契约；契约以本目录 `contract.md` 为准。

## 0. 用户报告

「现在在终端的输入有明显问题：输入一个字符会出现多个回显，并且无法按回格删除。」
对应场景：proc:// 终端桥（ConPTY PowerShell）+ 交互终端（connect 客户端）/ GUI 日志视图直发。
进度背景：`progress/progress.md` 中 ConPTY 完整化（c8e6f3b）与 GUI 终端桥集成（6e15c30）的**实机人工验收待做项**，用户本次验收即报障。

## 1. 复现脚本（本目录 repro/）

- `repro_conpty.py` — 起 proc://powershell ConPTY 桥（TCP 18890），裸 socket 逐键发送，抓原始回显字节流。
- `console_user_sim.py` — **真实用户层复现**：spawn 真 connect 客户端（CREATE_NEW_CONSOLE），Win32 `WriteConsoleInput` 注入真实按键，`ReadConsoleOutput` 读回用户实际看到的屏幕单元格。

## 2. 字节级事实（repro_conpty.py 输出，ConPTY on，PS 5.1 + PSReadLine）

1. **回显不是"单字符回显"，是整行屏幕差分**。输入 `b` 时桥回传：
   `ESC[?25l ESC[2;48H ESC[93m ab ESC[39;49m ESC[0m ESC[2;50H ESC[?25h`
   —— 绝对坐标定位到行首、**重写整行已输入内容**（"ab"）、再定位光标。每个后续按键都会把之前的字符再发一遍。
2. **一次退格（0x08）删除两个字符**：行 "ab" 收到单个 `\x08`，回传
   `ESC[2;48H "  " ESC[2;48H`（两个空格覆盖 2 个单元格）；随后输入 `z` 落在第 48 列、回车执行的命令是 `z`（无 "ab"/"a" 残留）——逻辑行已被清空。
3. `\x7f`（DEL）在该控制台状态下无任何回应（不是 PSReadLine 的退格键）。
4. 回车执行、提示符返回、错误输出渲染均正常。

## 3. 真实控制台事实（console_user_sim.py，120x30 默认控制台，VT 可用）

- 逐字回显在**尺寸匹配 + VT 解释正常**的窗口里渲染是干净的：`a`→1 个 `a`；`b`→"ab"（重绘覆盖，视觉单一）；无乱码。
- **一次退格把 "ab" 整行清空**（第 2 条字节级事实的用户视角确认）；回车后为空命令（无报错、直接新提示符）。
- 推论：即使用户控制台环境"理想"，退格行为也已损坏；用户报告的「多个回显」在以下两类场景必然出现：
  - **GUI 日志视图（追加式渲染）**：ConPTY 每键整行重绘被逐条追加 → 每键重复回显；退格是"坐标+空格覆盖"而非退格字符 → 永远删不掉（与用户描述 100% 吻合）。
  - **控制台几何/VT 不匹配**：用户控制台宽度≠pty 宽度（默认 120）或 VT 未启用（经典 conhost）时，绝对坐标定位失效 → 重绘落到错误位置形成可见重复、退格覆盖落空。
- connect 客户端现状（scripts/shared_serial_bridge.py:274-275）：`sys.stdout.write` 裸写、**未启用 VT 处理**、**不同步控制台尺寸**；ConPTY 桥默认 `--proc-cols 120 --proc-rows 30`（scripts/shared_serial_bridge.py:406-409）。

## 4. 代码锚点

- `scripts/shared_serial_bridge.py:201-306` run_connect（键位翻译/读线程/裸写 stdout）
- `scripts/serial_service.py:640-680` _broadcast_raw / _echo_raw / _raw_notice
- `scripts/serial_service.py:911-952` _reader（设备 RX → 全体 raw 客户端 + 日志）
- `scripts/serial_service.py:972-997` _raw（raw 客户端输入 → send 动作）
- `scripts/process_terminal.py:521-536` ConPtyTerminal（echo_tx=False，子进程自回显；resize() 已存在但"无控制面接线"——:821-827）
- `scripts/process_terminal.py:110-246` ProcessTerminal 管道模式（echo_tx=True，按行回显，本缺陷不涉及）
- `scripts/serial_gui_qt.py:1324-1352` open_shell_terminal_window（GUI 拉起 connect）
- GUI 追加式渲染与直发退格擦除历史：`progress/progress.md` 2026-10-23 行（←/→ 修复）

## 5. 待契约裁决的问题

1. connect 修复方案：启用 stdout VT 处理（恢复原模式）+ 控制台尺寸→pty 尺寸同步（新增控制动作 `terminal.resize`，ConPtyTerminal.resize 已有实现）+ 尺寸变化再同步；多客户端 last-writer-wins。
2. 退格双删根因（PSReadLine/conhost 字节→键事件翻译 vs 其他）需 impl 轨微实验定案（"abc"+BS 残留、"ab"+BS+BS、空行 BS、\x08 vs \x7f 对照）；验收标准定为"真实控制台一次退格恰好删除一个字符"。
3. GUI 追加式渲染对 ConPTY 差分流的处理（候选：a 提示引导交互终端〔本批次推荐〕；b 尾行差分渲染；c 完整 VT 屏幕模型〔大特性，范围外〕）。
4. `terminal.resize` 对非 ConPTY 端点（COM/管道模式）的语义（unsupported 拒绝 or no-op）。
5. 测试分层与 docs/test-plan.md 的映射（L0 单元/契约、L2 offscreen GUI、新增"真实控制台"层归属 L1/L3 之间的自动化层、L3 实机清单增补）。

## 6. 复现环境备注

- Windows 11，默认终端解释 VT；PS 5.1 + PSReadLine（ConPTY 子进程）。
- 复现一律用 `.venv\Scripts\python.exe`；pytest 用 `.venv\Scripts\python.exe -m pytest`（root testpaths 已收敛）。
- 桥测试端口用 18890/18891 等非默认端口，避免与真实桥冲突。
