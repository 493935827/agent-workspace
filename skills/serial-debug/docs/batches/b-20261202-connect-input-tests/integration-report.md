# 集成报告：终端输入缺陷修复（b-20261202-connect-input-tests）

状态：**定稿**（t16 attempt 3，最终门禁于 t17–t22 全部 completed 后执行）。契约：本目录 contract.md（含 §9 仲裁）；需求：requirements.md。作者：integrator2。

## 1. 结论摘要

全套门禁绿：`$env:QT_QPA_PLATFORM='offscreen'; .venv\Scripts\python.exe -m pytest tests -q` → **242 passed, 2 skipped, 11 subtests passed（exit 0，1918.33s ≈ 31:58；2 skip 为 ProcTerminalModeTests 既有非 Windows ConPTY 守卫，244 项全数入账）**。批次交付 244 项测试（先红转绿链条完整），t14 全部 7 条 findings 经 t20/t21/t22 关闭、t15 两条 findings 经 t11/t17/t16 关闭，均有树内证据（§5）。t16 门禁期发现并修复自属测试文件的时序竞态一处（§4 R1 行），生产代码零改动。

## 2. 全量门禁

- 命令：`$env:QT_QPA_PLATFORM='offscreen'; .venv\Scripts\python.exe -m pytest tests -q`（仓库根目录）。
- **最终轮（定稿依据，t17–t22 全部 completed 后的树）**：**242 passed, 2 skipped, 11 subtests passed, exit 0，1918.33s（≈31:58）**。2 skipped = test_process_terminal.py ProcTerminalModeTests 的非 Windows ConPTY 守卫（Windows 上既有 skip，非本批次改动）；11 subtests = test_serial_service.py terminal.resize 组。全套 244 项全数入账。耗时说明：两轮全量均 ≈32 分钟，高于 t4 勘察的 15-20 分钟预算——244 项（+46）且 L1-C 真实控制台层（约 70s）与 GUI 套件占大头，整机负载亦有放大；通过与否不受影响。
- 门禁过程记录（三轮）：
  1. 全量第 1 轮（t20/t21/t22 完成后的树）：1 failed / 241 passed / 2 skipped / 11 subtests passed，1935.47s（整机负载偏高，远超 15-20min 预算）。失败项 = `tests/test_connect_control_launch.py::test_r1_connect_control_launch_and_size_sync`（t16 自属文件）：15s 窗口内 status pty 停在 (120,30)，connect 尺寸上报未到达。
  2. 隔离复跑按 test-plan §3 规则执行：该文件单独跑 2 passed；继而又 8 轮（文件单跑 ×3、与 test_connect_console 成对 ×5）全绿；复现实验（控制台文件先行 + 诊断插桩）未能再现。定位：**测试侧时序竞态**——R1 fixture 在 spawn 期（ConPTY/shell 初始化窗口内）改子控制台几何，宿主偶发复位致 connect 侧测得尺寸停在 120x30；生产同步路径无恙（S3 同机制全程稳定、同文件 test 2 全程稳定、t20 退避行为有专测）。
  3. 修复（仅 t16 自属文件 tests/test_connect_control_launch.py，生产代码零改动）：几何改定移到提示符就绪之后（与 S3 同款稳定次序），模块 docstring 记录时序注记；修复后文件单跑 ×3 + 成对 ×2 全绿，随后执行最终轮全量门禁（见上）。
- flaky 名单内用例（RunAutoBaudExitCodeTests、test_serial_close_drops_pending_scan_request、ConPtyEndToEndBridgeTests）：最终轮全部随套通过（dots，无隔离复跑需求）。

## 3. 基线对比与新增用例清单

- 基线：契约核定 **196 项**（t4 勘察约数）；实测核对：对 HEAD（b3f3ff3）建临时 worktree 跑 `pytest --collect-only` 得 **198 项**（无 parametrize，def 数=项数）。本报告以实测 198 为准，契约 196 为其约数来源，一并记录。
- 全套收集：**244 项**（`pytest tests --collect-only -q`，0.38s）。净增 **+46**，逐文件归属闭合（46 = 5+12+20+2+4+3）：

| 层 | 文件 | 归属任务 | 新增用例 |
|---|---|---|---|
| L1-C 真实控制台 | tests/test_connect_console.py | t8 | S1–S5 共 5（marker `console`，非 Windows/无控制台 skip） |
| L2 GUI | tests/test_ui_conpty_render.py（新文件） | t9 + t17 | PositioningSeen 4 + G1×3 + G2×2 + G3×1 + G4×1 = 11；t17 R2 伴随用例 +1 = **12** |
| L0 单元/契约 | tests/test_shared_serial_bridge.py | t10 + t19 + t20 | RunConnectContractTests：t10 7 + t19 仲裁 4 + t20 退避 3 = **14** |
| L0 单元/契约 | tests/test_serial_service.py | t10 | ProcessEndpointTests terminal.resize 组 **9**（FakeConPty duck-type，契约 §1 全语义，含 11 subtests） |
| L0 单元/契约 | tests/test_process_terminal.py | t10 | cols/rows spawn/resize 跟踪 + ConPTY 差分直通守卫 = **2** |
| L2 GUI | tests/test_ui_shell_bridge.py | t10 | --control 透传正/反 **2**（15→17） |
| L1-C 集成实测 | tests/test_connect_control_launch.py（新文件） | t16（R1 增补） | **2**：connect --control 真子进程拉起（argparse 接受+尺寸同步上报+status 字段）、terminal.resize 无 token 生效+不被回写覆盖 |

- 配套交付（非测试项）：tests/console_user_driver.py（真实控制台驱动，t8 建、t21 加固）；docs/test-plan.md §3 L1-C 行、E5/E6、H9、§4.L L5、§6 L3-8/L3-9（t10/t20）；references/shared-bridge.md terminal.resize/pty 字段/VT/尺寸同步/duck-type 注记（t11/t20）；contract.md §9 仲裁记录（t18）。

## 4. 先红转绿对照

| 用例组 | 先红证据 | 转绿证据 |
|---|---|---|
| t9 G2（差分流 \x08 守卫） | 评审独立复演旧代码路径 erased=1、view 'ab'→'a'（t15 commandsRun） | t13 回归 47 passed → t17 后重绑定 50 passed in 302.52s |
| t17 R2 伴随用例 | R2：repro §2.2 退格帧无钉住（评审探针证实现状正确） | t9 验收命令 19+1=20 passed（t17 交付 13.12s；integrator 复跑 10.95s） |
| S2 退格单删（L1-C，AC2） | t8 交付实测：一次 BS 整行清空（双删） | t19 方案 B（§9 仲裁：auto→process 发 \x7f）后 t12 终验全绿；t14 独立复跑 L1-C 5 passed/39.11s；本次全量门禁 S2 亦绿 |
| S3 尺寸同步（L1-C，AC3+AC5） | t8 交付实测：status 无 pty_cols/pty_rows 字段 | t11 terminal.resize+尺寸同步落地后 t12 终验全绿（S3=全链路端到端实证） |
| t10 各先红用例（L0） | t10 交付红基线 26 failed+5 passed（15 测试级+11 子测试级） | t11 落地后全绿；t14 stash 复核：19 测试级红精确复现（=t10 15 + t19 4），pop 后逐字节一致 |
| t19 auto 仲裁用例（L0） | t19 交付：实现前 -k backspace 4 failed（KeyError 'auto'+parser 默认断言） | 实现后 verify 命令 28 passed（含 S2） |
| t20 尺寸同步退避用例（L0，F1） | t20 交付：基线 64 项→新增 3 项先红（退避/放弃/恢复） | verify 67 passed + 11 subtests exit 0；3 轮复跑无 flake |
| R1 test 1（L1-C，t16 门禁期） | 门禁第 1 轮 1 failed：15s 窗口 pty 停 (120,30)（上表过程记录 §2） | 定位为 spawn 期改几何的宿主复位竞态（测试侧）；移至提示符后改几何（S3 同款次序）后：文件单跑 ×3 + 成对 ×2 绿 + 最终轮全量门禁绿 |

## 5. 评审 findings 关闭/降级对照

### 5.1 t15（review-gui，verdict=pass，2 条）

| Finding | 级别 | 关闭/降级 |
|---|---|---|
| R1：GUI 对服务会话追加 `--control`（serial_gui_qt.py）但 connect 子命令解析器尚无该参数，中间态「打开交互终端」spawn 即死于 argparse | medium | **已关闭**：①t11 落地 connect `--control`（默认 tcp+1，BridgeArgumentParser），与 t9 同批工作树、收尾提交同单元（§8）；②t19 追加 `--backspace-mode auto`（§9 仲裁）；③t16 R1 实测拉起路径（真桥临时口 + 真 `connect --control <port>` 子进程，非 monkeypatch）：argparse 接受（存活）、尺寸同步上报（100x26→pty 100/26）、terminal.resize 生效、status 含 pty_cols/pty_rows——tests/test_connect_control_launch.py 2 passed（最终轮全量门禁内复跑）。GUI→「打开交互终端」无头不可测余量列入 L3（§7）。 |
| R2：repro §2.2 真实退格帧（ESC[2;48H+两空格+ESC[2;48H）无测试钉住 | low | **已关闭（t17）**：tests/test_ui_conpty_render.py BACKSPACE_FRAME_AB + test_g2_repro_2_2_backspace_overwrite_frame_appends（integrator 树内核对该常量与用例在位；t9 验收命令 20 passed）。 |

### 5.2 t14（review-input，verdict=pass，7 条）——全部经 t20/t21/t22 关闭

| Finding | 级别 | 收口任务 | 状态（integrator 树内核验） |
|---|---|---|---|
| F1 尺寸同步失败路径 0.25s 无限静默重试（违反 §2.4） | medium | t20 | **已关闭**：shared_serial_bridge.py:30-31 `SIZE_SYNC_BACKOFF_SECONDS=5.0`/`SIZE_SYNC_MAX_FAILURES=3`，sync_console_size 退避/放弃/变化复位（:438-491）；tests/test_shared_serial_bridge.py 3 用例钉住（backs_off/abandons/resumes）。 |
| F2 console_session fixture 桥启动失败误转 skip（假绿向量） | medium | t21 | **已关闭**：console_user_driver.py `ConsoleUnavailableError`（skip 语义）与 `BridgeStartupError`（fail 语义+端口/退出码/日志诊断）；_wait_bridge_ready 增控制口 status 探测；fixture 仅环境不可用才 skip。 |
| F3 docs/test-plan.md:108 E6 与 §9 仲裁后行为矛盾 | medium | t20 | **已关闭**：E6 行已按 §9 改写（proc auto→\x7f、串口 \x08；实机核对口径 \x7f 单删、\x08 删词）。 |
| F4 S5 无控制台环境 error 而非 skip | low | t21 | **已关闭**：S5 对 ConsoleUnavailableError 走 pytest.skip（与 S1-S4/docstring 一致）。 |
| F5 close() rmtree 与桥日志句柄释放竞态 | low | t21 | **已关闭**：close() 短退避重试（0/0.1/0.25/0.5s）+ 兜底；四处表述改「进程级零残留、目录级尽力清理」；t21 实证 0 新增残留。 |
| F6 契约 §1.6 字面 ConPtyTerminal vs 实现 duck-type 判定 | low | t20 | **已关闭**：references/shared-bridge.md「Live size sync」补注记（hasattr(device,'resize')，与 echo_hook/apply_settings 同约定）。 |
| F7 §9 auto 用例 _QuietKeyboard 固定 quiet=0.3s 探针竞态 + 负断言固定窗口 | low | t22 | **已关闭**：_QuietKeyboard gate 化 + probe_done 事件回执 + _probe_gate 谓词（test_shared_serial_bridge.py）；test_process_terminal.py 差分负断言改 read_until（等新提示符）。 |

### 5.3 t8 观察项（队长裁决已接受，记入报告）

- **S3 驱动「缓冲高只增不减」**：接受。契约 S3 断言对象是 pty_cols/pty_rows==90/24（经 connect 读 srWindow 上报），缓冲高保持可滚动不影响该断言。
- **遗留桥进程**：tcp 63111（proc://cmd，@11-27）、tcp 8890/8891（proc://powershell，@12-02 16:42）不清理——后者疑似用户本人实机验收的活跃会话，杀掉可能打断用户；**由用户自行处理**。t13 全套 GUI 回归与本次全量门禁均证明现有测试对遗留桥不敏感（free_port + patch runtime dir）。仓库根 serial_proc___powershell_20261202_165840.log / _170521.log 两个日志文件（未跟踪）随用户处置。
- **console marker 未注册**：仓库无 pytest 配置文件为既定约定，本批次不加 conftest；测试文件内以 `warnings.catch_warnings` 抑制 PytestUnknownMarkWarning（test_connect_console.py / test_connect_control_launch.py 同款）。
- **ConsoleSession 修法 b**：桥不传 `--control`、靠桥缺省 control=tcp+1；t16 R1 用例（独立文件）采用显式 `--control` 真拉起路径，两者互补。

## 6. SKILL.md:112 terminal.resize 例外注记（一句级补充建议）

现文（SKILL.md:112）：「while the lease is held, tokenless control actions and raw TCP writes are rejected with `occupied`」。
terminal.resize 为无 token 客户端（connect）设计（契约 §1.2：分发置于 busy 守卫后、occupied 守卫前），构成该句的例外。

**建议回填一句**（供 PO/队长定夺；契约 §7 本批次不动 SKILL.md 正文）：

> terminal.resize is the one exception: it stays callable without a lease token so a human's connect client can keep the pty sized to their console (last writer wins).

## 7. L3 实机人工验收清单增补

- L3-8 真交互终端验收：单回显/退格单删/行编辑/中文/Ctrl+C/拖动重同步（t10 增补 docs/test-plan.md §6；E6 实机核对口径已由 t20 按 §9 改写：proc 端点 auto→\x7f、串口保持 \x08；不得用 \x08 核对 proc:// 退格）。
- L3-9 GUI 起桥→交互终端→ps1 互停（t10 增补）。
- **R1 增补：GUI→「打开交互终端」完整链路的无头不可测部分**（t15 R1 关闭的实机余量）：
  1. GUI 进程内真点击「打开交互终端」（QInputDialog 交互）→ CREATE_NEW_CONSOLE 新控制台真实呈现——headless 无法驱动 GUI 弹窗与新窗口显示；
  2. 服务会话 --control 透传后的实机效果：GUI 起的桥（默认口 8890/8891）下，从 GUI 入口拉起的 connect 在真控制台内自动同步尺寸（自动化已覆盖：驱动拉起的 connect --control 真子进程（t16 R1 文件）与 GUI 命令行含 --control（monkeypatch Popen，t10 两用例）；「GUI 自身发起」这一跳只能实机）；
  3. 打包 exe 形态（cmd /c 包装、--windowed GUI 子系统）的「打开交互终端」控制台可用性。

## 8. 遗留项（到责任轨）

- **退格双删根因（已定案，§9 仲裁）**：\x08 被 ConPTY 输入侧译为 Ctrl+修饰退格（删词，PSReadLine 与 cmd cooked 一致，B1/B3/B7/B8）；\x7f 恰删一字符（B2/B12/B13，推翻 repro §2.3 旧记录）；win32-input-mode 不能经 pty 输入启用（B9-B11）。裁决=方案 B：connect --backspace-mode 增 auto 且默认（endpoint_kind==process→\x7f，否则/查询失败→\x08）。证据：%TEMP%\serial_repro\backspace_matrix\。缓解建议供 PO 回填 issue。
- **批次改动全部未提交**：截至本报告，本批次所有代码/测试/文档改动均在工作树，无 commit。t15 R1 的「同一合并单元」条件（t9 GUI --control 透传与 t11 connect --control 同批提交）由收尾提交保证——提交/推送由队长按 git-delivery 流程统一收尾。
- **R1 时序竞态修复说明（t16 自属文件）**：门禁期将 tests/test_connect_control_launch.py 的几何改定移至提示符后（§2/§4 R1 行）。生产同步行为不变且有独立证据（S3、R1 test 2、t20 退避专测、t12/t14 全链路终验），非借测试放松掩盖缺陷；时序注记已写入该文件 docstring 供后续维护者理解。
- **仓库根未跟踪杂物**（不入库，收尾时清理或忽略）：.tmp-review-bs-dump.py（评审临时件）、serial_proc___powershell_20261202_165840.log / _170521.log（用户会话日志）。t16 排障临时件（tests/_tmp_r1_debug*.py、tests/_tmp_zz_r1_diag.py）已删除，工作树无残留。
- **GitHub issue 发布**：gh CLI 不可用，未按 issue-tracker 约定发布（requirements §5，PO 已声明；有 gh 后查重发布回填）。
- **progress/progress.md**：本批次行由队长更新（t16 不动 progress/）。

## 9. t16 执行清单（队长增补四项 + 时序指令）

- [x] ②确认 t17 已完成：completed；t9 验收命令 20 passed（t17 交付 13.12s + integrator 独立复跑 10.95s），用例计入全套（L2 12 项）。
- [x] ①R1 落实：tests/test_connect_control_launch.py 2 用例（真桥临时口 + 真 connect --control 子进程，非 monkeypatch）：argparse 接受、尺寸同步上报、terminal.resize 生效（含不被 connect 回写覆盖）、status 含 pty_cols/pty_rows；最终轮全量门禁内复跑绿；GUI 无头不可测部分列入 L3（§7）。
- [x] ③集成报告含：t14/t15 findings 关闭或降级对照（§5）、t8 缓冲高裁决（§5.3）、SKILL.md:112 例外注记（§6）、遗留桥 tcp 63111/8890/8891 由用户自行处理（§5.3/§8）、console marker 未注册（§5.3）。
- [x] ④新增用例数按最终全套收集数定稿：244 项（净增 +46，实测 HEAD 基线 198；§3 逐文件闭合）。
- [x] 最终门禁：t20/t21/t22 全部 completed 后重跑（见 §2 最终轮）。

## 10. 增补：G5 收敛渲染（2026-12-03/04 批次二，用户复验驱动，队长单会话）

用户复验本批次交付（fe65ff1）后报障「回格之后无法正常显示」。分层定位：真实控制台层已正确（S1-S5 复跑全绿），缺陷面在 **GUI 日志视图**——契约 §4 裁决的方案 a（追加式渲染 + 擦除守卫）对 PSReadLine 打字帧逐帧追加：每键整行重写叠一遍、退格后旧行残留。真机字节捕获（%TEMP%\serial_repro\bs_display\capture_three_views.py，proc://powershell + PSReadLine，--backspace-mode auto 发 \x7f）：打字帧与退格帧均以光标隐藏/显示（?25l..?25h）成对包裹，帧内为「CUP + SGR + 整行重写（退格帧 = 删除后的行 + 一个补位空格）+ CUP」；回车/输出/提示符帧无包裹。用户口径推翻方案 a，改**方案 b 最小落地**（放弃「不引入行编辑模型」的裁决边界，仍不做全屏 VT 仿真）：

- **解析器（scripts/serial_common.py AnsiLogParser）**：活行帧 = ?25l..?25h 成对包裹、含可打印文本、帧内无换行的整行重写。`line_frames` 为列表：一次 feed 可闭合多帧（连击/读合并），帧文本跨 feed 聚合（分包）；`pending_live_text/spans` 暴露未闭合悬挂文本；`discard_live` 清悬挂态。spans 文本输出契约不变（Tk/parse_log_text 与既有 G2-G4 用例零改动全绿，test_spans_output_unchanged_for_frames 钉住）。
- **GUI（scripts/serial_gui_qt.py receive_text → live_line_render）**：纯打字块判定 = 本块 spans 文本恰为本块新到达活行文本（闭合帧文本去掉块首遗留 + 悬挂文本）。命中则输入行槽位**原地替换**：records 与视图同步改写（erase_view + append_record 手术）；一块多帧取最后一帧（终态语义）；分包悬挂文本提前渲染（不丢字节）、闭合后收敛；提示符/输出/回车的普通记录定稿槽位（下一轮打字开新槽）；HEX/暂停/RX 隐藏只更新 records；持续日志按帧写入保留逐帧审计轨迹。混合块（帧 + 帧外文本）降级普通追加并 discard_live——防止之后的孤儿 ?25h 把已显示文本闭合成帧二次叠加。
- **已知降级（记录不修）**：帧与提示符/输出同块合并到达时仍按追加渲染（该输入行终态比真实终端多一个帧前缀，回车后下一行恢复；真实场景中提示符与首键帧间隔为人手时序，合并概率低）；Tk 薄客户端不做槽位渲染（维持批次一行为）。
- **测试（全套 244→264，净增 +20）**：tests/test_ui_conpty_render.py 12→32——LiveFrameTests 12（多帧一 feed/分包聚合/discard/空括号/帧内换行废弃/孤儿 ?25h/spans 契约不变）；G5 GUI 8（逐键收敛/退格残留消失/回车定稿开新行/分包收敛/合并帧取末帧/混合降级/HEX 只改 records/暂停重建收敛），视图断言双层：活渲染路径 endswith（时间戳原样）+ rx_view（仅 RX、无时间戳重放剥行首标签前缀）精确比对。tests/test_connect_console.py S2 残渣检查改**全屏画面基线比对**（打 z 后 / 清空后的画面逐行相等）——按字符全屏扫会误报：本机提示符路径 'skills' 含被测字符 'k'（本会话踩过，先红后修为基线比对）。
- **门禁**：`$env:QT_QPA_PLATFORM='offscreen'; .venv\Scripts\python.exe -m pytest -q` → **262 passed, 2 skipped, 11 subtests passed, exit 0（1810.87s ≈ 30:10；2 skip 仍为 ProcTerminalModeTests 既有非 Windows 守卫）**。
- **L3 增补**：实机验收加一条——proc:// 会话在 GUI 日志页打字/退格应单行收敛不叠加，速打与连击退格（多帧合并）重点看（已并入 progress 下一步）。

### 10.1 直发退格字节按端点分发（同日再验，用户报障「按空格后会删除多个」）

用户复验 G5 后再报「输入多个字符，按空格后会删除多个」。字节级复现（%TEMP%\serial_repro\space_delete\repro_x08.py，经桥控制口注入与 GUI direct_send 完全相同的原始字节）：'abc ' 后一个 `\x08` → 回显帧用**四个空格整词覆盖**（Ctrl+H=backward-kill-word）；`\x7f` 恰删一字符。空格帧本身仍是整行重写（G5 槽位渲染正确、忠实显示了删词结果）——渲染无辜，根因是 **Workbench.eventFilter 直发键位表把 Backspace 映射 `\x08`**：批次一 §9 仲裁（connect --backspace-mode auto）只修了 connect 客户端，漏了 GUI 直发路径（prototype LogView 自己的 \x7f 映射被应用级 eventFilter 短路成死代码）。修复：键位表按会话端点取退格字节——service device 前缀 `proc://` → `\x7f`（ConPTY 单删；管道模式 `--proc-conpty off` 的桥侧行纪律对 0x08/0x7F 一视同仁，process_terminal.py write()，同样安全），串口会话维持 `\x08`。+2 回归（tests/test_ui_direct_arrows.py DirectBackspaceEndpointTests：proc 会话发 \x7f / 串口会话发 \x08）；受影响 UI 集（direct_arrows+conpty_render+shell_bridge）55 passed。全量门禁未重跑（单键位行改动，针对性验证充分）。
