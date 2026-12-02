# 契约全文：终端输入缺陷修复（b-20261202-connect-input-tests）

冻结：依 requirements.md（PO#1–#5）+ t5 骨架 + 队长核对（无仲裁项，2026-12-02）展开。行号锚点为契约撰写时工作区状态；若代码先有变更，按符号名+邻近代码定位。本文为四轨 fan-out 唯一权威接口来源。

## 0. 轨道与文件归属（权威表，骨架 §2 展开）

| 轨 | 任务 | 文件 | 改动 |
|---|---|---|---|
| T1 connect/桥 | t11 | scripts/shared_serial_bridge.py；references/shared-bridge.md | VT 启停、尺寸测量与上报、translate_windows_key 提升模块级；文档 |
| T2 控制面 | t11 | scripts/serial_service.py；scripts/process_terminal.py | terminal.resize 分发；status 尺寸字段；ConPtyTerminal cols/rows 状态 |
| T3 GUI | t9 | scripts/serial_gui_qt.py；scripts/serial_common.py | 差分流检测标记+擦除守卫；proc:// 引导；入口 --control 透传 |
| T4 测试/文档 | t8/t9/t10 | tests/console_user_driver.py、tests/test_connect_console.py（t8）；tests/test_ui_conpty_render.py（t9）；tests/test_shared_serial_bridge.py、test_serial_service.py、test_process_terminal.py、test_ui_shell_bridge.py、docs/test-plan.md（t10） | 按第 5 节 |

prototype（serial_gui_qt_prototype.py）不动。t9 新增 tests/test_ui_conpty_render.py 为 GUI 测试落点（t9 契约 inScope）。

## 1. terminal.resize 控制动作（T2）

1.1 协议（JSON 行协议 v1，serial_protocol.py:17-21；serial_service_client.py:67-89）：请求 `{"version":1,"id":"<uuid>","action":"terminal.resize","params":{"cols":<int>,"rows":<int>},"token":null}`；`Client.call('terminal.resize', cols=..., rows=...)`（token=None）。
1.2 分发位次 [骨架新增裁决，队长批准]：serial_service.py `action()`（:326-394）中，置于 transition busy 检查（:346-347）**之后**、occupied 检查（:348-349）**之前**——connect/其他无 token 客户端可调；agent 持租不受影响；transition 期间返回 `busy`。
1.3 参数校验：cols/rows 必须为 int（bool 拒绝）且 1 ≤ 值 ≤ 9999；缺失/类型错/越界 → `ActionError('invalid_input', ...)`。
1.4 端点语义（PO#4）：device 为 None → `disconnected`（先例 send :373-375）；端点不支持（COM/loop:///管道 ProcessTerminal；判定=`hasattr(device,'resize')`，与 echo_hook/apply_settings duck-type 先例 :518-521 一致）→ `unsupported`（消息风格随 serial.baud 先例 :531-533）。
1.5 转发：锁内调用 `device.resize(cols, rows)`（process_terminal.py:821-827 既有）；不设 transition、不取消发送作业；返回 False（hpc None 或 HRESULT≠0）→ `device_error`。
1.6 成功：返回 `self.status()` 并 `_emit('state', state=self.status())`（先例 :579-580）；`status()`（:268-282）新增 `pty_cols`/`pty_rows` 字段（device 为 ConPtyTerminal 时取其 cols/rows，否则 None）。
1.7 last-writer-wins（PO#1）：任意客户端连续调用，最后一次生效；GUI 不调用（§4.4）。
1.8 ConPtyTerminal（process_terminal.py）：`__init__`（:538-561）存储 `self.cols`/`self.rows`（初值=spawn 值）；`resize` 返回 True 时更新二者；`resize()` 其余语义与返回值不变。

## 2. connect 客户端行为（T1，shared_serial_bridge.py run_connect :201-306）

2.1 VT 启用（仅 Windows）：进入 run_connect 时 `GetStdHandle(-11)` → `GetConsoleMode` → `SetConsoleMode(mode | 0x0004 ENABLE_VIRTUAL_TERMINAL_PROCESSING)`；原模式保存局部；`finally`（:303-306）恢复。任一步失败（无控制台/重定向/旧系统）→ 打印一次提示并继续（降级=现状行为）。仅输出 VT，不动输入模式。
2.2 尺寸测量：`GetConsoleScreenBufferInfo(stdout)` 取 **srWindow** 宽高（勿用 dwSize 缓冲区尺寸）；测量失败→尺寸同步整体跳过。
2.3 上报时机：①每次 TCP 建连成功（reader :252-261）后上报一次（幂等，覆盖桥重启后 pty 复位）；②键盘循环（:282-288）内每 0.25s 复查控制台尺寸，**仅变化时**上报。
2.4 上报通道：connect 子命令新增 `--control` 参数，默认 = tcp+1（先例 bridge :89/:398、autobaud :424）；用 `serial_service_client.Client` 短连接（run_autobaud 模式 :311-368：`Client(host, control, timeout=5)` → `call` → `close()`；Client 初始化自带 hello :62）。启动同步失败重试至多 3 次（间隔 1s）；任何失败（OSError/RemoteError）打印一条 `[串口桥]` 提示，不重试风暴、不退出。控制端口不可达 → 跳过尺寸同步，其余功能不受影响。
2.5 非读路径不动：reader（:262-275）裸写 stdout 语义保持（VT 启用后差分帧由用户控制台正确解释）。
2.6 键位翻译（PO#2 载体）：`translate_windows_key`（:232-245）**行为零变化**（\r→行尾、\b/\x7f→BACKSPACES[bs]=`\x08` :21、\x00/\xe0 二字节→ESC 序列）；提升为模块级函数（run_connect 调用点 :287 同语义）以便 L0 单测。

## 3. 退格双删微实验（T1 交付项，PO#2）

3.1 矩阵：`abc`+BS 残留、`ab`+BS+BS、空行 BS、`\x08` vs `\x7f` 对照；环境=真实 ConPTY（t8 驱动或 repro 手工）。
3.2 判定：connect 侧可控（键字节选择等）→ 修 T1；属 PSReadLine/conhost 固有 → t11 任务输出记录结论+缓解建议（供 PO 回填 issue）。
3.3 验收固定为 AC2「真实控制台一次退格恰删一字符」，与根因结论解耦。

## 4. GUI 行为（T3，PO#3 方案 a）

4.1 差分流检测标记：AnsiLogParser（serial_common.py）新增属性 `positioning_seen`——`feed()` CSI 终结符处理（:111-116）中非 `'m'` 终结符 → 置 True（粘性）；`reset()`（:15-19）清零。spans 输出与 Tk/parse_log_text 导入路径行为不变（仅新增标记，追加式渲染不动）。
4.2 擦除守卫：receive_text（serial_gui_qt.py:1559-1574）在 `positioning_seen` 为真时：跳过 erase_received（:1578-1603）/erase_record_char（:1605-1621）/erase_view（:1633-1646），不改既有 records/视图；ERASE_CHARS（:1576）标记仍从渲染文本剔除（不显示控制字符）；HEX 模式 raw 字节呈现不变（:1570-1571）。
4.3 引导提示：`'opened'` 事件处理（:1457-1462）中，若 `s['port']` 以 `proc://` 开头（大小写不敏感）→ `append(index, 'SYS', 文案)`；每次连接成功追加一次。文案（冻结）：`proc:// 会话提示：日志视图为追加式记录，进程终端整行重绘会逐条叠加；请使用「打开交互终端」进行交互输入（单次回显、退格可删）。`
4.4 交互终端入口：既有 `open_shell_terminal_window`（:1324-1352）保留；增强——活动会话为服务会话且 control 端口已知时，connect 子进程命令追加 `--control <control>`，否则不传（connect 默认 tcp+1）。GUI 自身不调用 terminal.resize [骨架裁决，队长批准]。
4.5 直发路径不动：eventFilter（:1708-1741，BS→`\x08`@1734）与 append_record（:1841）不改。

## 5. 测试契约

5.1 L1-C 真实控制台（t8：tests/console_user_driver.py + tests/test_connect_console.py；marker `console` + 非 Windows/无控制台 skip；驱动=repro/console_user_sim.py:28-122 抽取参数化：ctypes 结构体 :28-60、open_con :63-68、attach :71-75（finally FreeConsole）、read_screen :78-98→{width,height,cursor,rows}、type_keys :101-122；ROOT/PY/BRIDGE/TCP 参数化、free_port() 临时口、固定 sleep→轮询断言、桥自起自停无残留）：
- S1 逐键单回显（AC1）：注入标记键（建议 `zq`，避开路径字母）→ 轮询至提示符行 rstrip() 以 `zq` 结尾且该行 `zq` 恰出现一次；光标列==行尾列+1。
- S2 退格单删（AC2）：S1 后注入 `\b` → 轮询至行尾恰为 `z`（`zq` 不再现）。当前缺陷下必红（双删→行清空）。
- S3 尺寸不匹配（AC3/AC5）：attach 后先 `SetConsoleWindowInfo` 缩窗至 90x24、再 `SetConsoleScreenBufferSize(90,24)`（顺序错会失败）→ 轮询 `Client(status).pty_cols/pty_rows == 90/24` → 注入标记键断言单次回显、无跨行错位。
- S4 回车提交：注入 `echo zq`+`\r` → 轮询屏幕含输出与新提示符；提交行与所键一致。
- S5 驱动 sanity：read_screen 形状完整（rows 数==height）、type_keys 往返、句柄/子进程清理无残留。
- t8 验收命令：`.venv\Scripts\python.exe -m pytest tests/test_connect_console.py --collect-only -q`；t12 转绿命令：`.venv\Scripts\python.exe -m pytest tests/test_connect_console.py tests/test_shared_serial_bridge.py tests/test_serial_service.py tests/test_process_terminal.py -q`。

5.2 L0 单元/契约（t10）：
- RunConnectContractTests（tests/test_shared_serial_bridge.py）：VT 启用/恢复（monkeypatch T1 模块级 console 函数，不起真控制台）；键位翻译回归（CR/\b/\x7f/方向键/CJK）；尺寸→pty 同步触发（建连后一次+变化时一次，fake Client 记录调用）；`--control` 默认 tcp+1（parser 断言）。
- ProcessEndpointTests（tests/test_serial_service.py:749 起，FakeProc :712-747）增 terminal.resize 组：假 ConPTY 设备（增 resize 记录调用的变体）生效+status 尺寸；invalid_input（bool/越界/缺失）；COM/管道 `unsupported`（断言 code，先例 :821-824）；agent 持租无 token 成功；transition busy；device None disconnected；resize False→device_error；连续两次调用 last-writer-wins。
- test_process_terminal.py（ConPtyTerminalTests :185-250）增：cols/rows 初值与 resize 后更新（@needs_conpty，先例 :246-250）；echo_tx=False 差分直通（写键→read 原样返回 VT 差分字节，不做任何加工）。
- test_ui_shell_bridge.py 增：open_shell_terminal_window 生成命令行——服务会话含 `--control`、否则不含（monkeypatch subprocess.Popen）。
- t10 验收命令：`.venv\Scripts\python.exe -m pytest tests/test_shared_serial_bridge.py tests/test_serial_service.py tests/test_process_terminal.py tests/test_ui_shell_bridge.py --collect-only -q`；t11 转绿：同三文件（不含 ui）`-q`。

5.3 L2 GUI（t9：tests/test_ui_conpty_render.py 新文件；offscreen；模式=tests/test_ui_ansi_legibility.py：Workbench(persist=False, port_provider)+window.receive(0, bytes)+document 断言；全程 patch serial_gui_qt._shell_runtime_dir）：
- G1 引导：proc:// 会话连接成功后存在 §4.3 文案 SYS 记录，且交互终端入口可达。
- G2 守卫：先喂 repro-findings §2 差分帧（CUP+整行重写）→ 再喂含 `\x08` 的后续流 → 断言 records/视图不被擦除（先红：现状会擦历史）。
- G3 COM 回归：喂含 `\x08` 的回显型流（无定位序列）→ erase 行为与现状一致（不回归）。
- G4 降级：非打字类多行 CUP/ED 流不崩溃、按现状追加。
- t9 验收命令：`.venv\Scripts\python.exe -m pytest tests/test_ui_conpty_render.py tests/test_ui_ansi_legibility.py -q`；t13 回归：`.venv\Scripts\python.exe -m pytest tests/test_ui_conpty_render.py tests/test_ui_ansi_legibility.py tests/test_ui_shell_bridge.py tests/test_ui_settings_layout.py tests/test_ui_log_noise.py -q`。
- 层界注记：「单次回显、退格可删」字面验收属 L1-C（AC1/AC2，见 5.1）；GUI 层验收=AC4（引导+守卫+无回归）——t9/t13 任务文本中该括注以本契约为准。

5.4 文档（t10+t11）：
- docs/test-plan.md：§3 分层表（:33-40）新增「L1-C 真实控制台（自动化，marker console，Windows 默认含/非 Win skip）」行；E 表（:98-105）末增 E5「connect VT 镜像/尺寸同步」、E6「退格单删」；H 表（:129-140）末增 H9「GUI proc:// 差分流处理（引导+擦除守卫）」；§4.L 表（:168-175）末增 L5 行「terminal.resize/VT 镜像文档一致性：references/shared-bridge.md（必查）+SKILL.md（核对）」；§6 清单（:184-194）末增 L3-8「真交互终端验收：单回显/退格单删/行编辑/中文/Ctrl+C/拖动重同步」、L3-9「GUI 起桥→交互终端→ps1 互停」。编号与覆盖列随节内递增规则（§4 表头 L51-54）。
- references/shared-bridge.md（t11）：「Process Terminal Bridges」(:29) 增 terminal.resize 请求/错误码；「Bridge Health」(:95) 增 pty_cols/pty_rows；「Human Terminal」(:106) 增 VT/尺寸同步与 --control 说明。

## 6. AC 映射

AC1→S1（L1-C）；AC2→S2（L1-C/L3-8）；AC3→S3+拖动重同步（L1-C/L3-8）；AC4→G1–G3（L2）；AC5→resize 组（L0）+S3 status 断言；AC6→t12/t13 全量回归（flaky 规则 test-plan.md:49）。

## 7. 范围外（不动清单）

SKILL.md 正文（仅 L5 核对）；serial_gui_qt_prototype.py；管道模式 ProcessTerminal 行编辑；VT 屏幕模型/尾行差分渲染（PO#3 否决 b/c）；ps1 菜单代码；ConPTY/PSReadLine 自身；Conserver；固件；GUI/agent 触发的 resize。

## 8. 交接注记

- t9/t13 文本「单次回显、退格可删」为 b 方案时期措辞：契约裁定方案 a（PO#3+队长批准），GUI 断言=AC4 组（§5.3），验收以契约与任务 acceptance 交集为准。
- SKILL.md:112「tokenless control actions rejected with occupied」对 terminal.resize 构成例外；一句级补充建议由集成阶段（t16）或队长决定，不在本批次 inScope。
- 微实验（§3）结论若推翻「connect 仅发单 \x08」现状，须回本契约走仲裁修订，不得静默改行为。

## 9. 仲裁记录：退格键字节（方案 B，队长裁决 2026-12-02）

- 触发：§8 第三条——微实验推翻「connect 仅发单 \x08」现状，按约定回本契约仲裁修订。
- 依据：t11 退格微实验（脚本/输出：%TEMP%\serial_repro\backspace_matrix\，exp_byte_matrix.py、out_byte.txt、out_cmd_del.txt）。\x08 被 ConPTY 输入侧译为带 Ctrl 修饰的 Backspace（Ctrl+H 遗产）→ 删词：PSReadLine B1（ab+BS 擦 2 格）、B3（abc+BS 整词清）、B4/B5；cmd cooked B7/B8（均整词擦除）。\x7f 两侧恰删一字符：B2、B12、B13（各擦 1 格；推翻 repro §2.3「\x7f 无回应」旧记录）。win32-input-mode 不能经 pty 输入 DECSET 9001 启用（B9 字面回显、B10/B11 VK_BACK 探测无效），缓解路线排除。
- 裁决（方案 B）：connect --backspace-mode 增 auto 并设为默认。建连后经 status 判定 endpoint_kind==process → 发 \x7f（BACKSPACES['del']）；否则保持 \x08（BACKSPACES['bs']）；控制口不可达/查询失败回退 \x08（现状行为）。§3.2 判定成立：键字节 connect 侧可控，属「修 T1」。§2.6「行为零变化」据此修订：translate_windows_key 映射表不变，仅 backspace 字节解析增 auto 默认。
- 影响面：GUI（t9）、t8 驱动、ps1 菜单零改动；AC2 验收不变，由 S2（L1-C）转绿证明；t12/t14 以本节为评审基线。
