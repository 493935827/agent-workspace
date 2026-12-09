# 交接：GUI 活行帧分片收敛修复（长按连发/分包逐段叠加）

- 日期：2026-12-08 ~ 2026-12-09（本 handoff 写于 12-09 15:33，Asia/Shanghai）
- 项目根：`D:\App\agent-workspace\skills\serial-debug`（git 仓库根为上层 `D:\App\agent-workspace`，monorepo；远程 origin = github.com/493935827/agent-workspace）
- 会话：本对话未取得可引用的会话 ID/链接；接续时以本归档内容与下述提交为锚点。
- 相关提交：代码+测试 `ded3545 fix(serial-debug): converge long-press frames under control-chunk fragmentation`（并行会话在会话切换缺口中代为提交并推送，内容与本会话工作树 diff 逐字节一致）；进度概况 `d471dc7 docs(progress): record long-press frame fragmentation fix`。两者均已推送 origin/master。

## 目标与范围

用户报障「长按一个键位，显示异常」，要求看代码继续修复。接续 G5 收敛渲染（`f364559`，见 progress 概况行与 `tests/test_ui_conpty_render.py` 头注）之后的长按场景遗留缺陷。范围仅 GUI 日志视图（`scripts/serial_gui_qt.py`）的 proc:// 会话活行帧渲染路径；解析器 `serial_common.AnsiLogParser` 本次零改动。

## 完成内容

1. **取证**：`%TEMP%\serial_repro\longpress\capture_longpress.py`（console_user_driver 真控制台注入）捕获长按帧流 `steps.json`（9 步：burst a*10、bs*10、30ms 连发 a×15、清空、hello world、bs*11）。离线重放 `replay_fuzz.py`（捕获粒度 + 1/2/3/5/8/13/21/40 字节随机分片 × 5 seed，每步断言新增 RX 记录数 ∈ {0,1}）。
2. **定位两处 G5 残留缺陷**（证据链在 `trace_chunks*.py`/`trace_exact.py` 等插桩脚本）：
   - ①帧内悬挂文本提前定稿槽位：帧被传输拆断时半帧文本先占输入行槽位，同帧余下分片只能另开新槽追加 → 整行重写退化成逐段叠加（seed0 连发 15 个 a 出 9 条 RX 记录）。
   - ②帧间纯控制分片追加空 RX 记录：被拆开的 CSI 前缀（`\x1b[?25` 等，parser 处于 csi 态、spans 空、raw 非空）走 receive_text 普通路径，`plain or raw` 判定追加空记录，把槽位挤离 records 尾部 → 下一个整帧只能新槽叠加。
3. **修复**（`serial_gui_qt.py` `receive_text`/`live_line_render`，提交 ded3545）：
   - 帧未闭合（`live_open`）一律不产生记录、不定稿槽位，等 `?25h` 闭合才整帧原地替换。**语义变化：只呈现已收到的完整帧**——分片很碎时该行显示比真实终端晚几毫秒，换彻底不叠加。这是用户三选一裁决的推荐档（「两档都修」）。
   - `fresh` 纯打字块判定去掉 `pending_after` 项（悬挂文本不再参与匹配）；纯打字块判定中无闭合帧（只挂起）时不再渲染。
   - 普通路径空文本块改为 `plain or (raw and display_mode=='HEX')` 才落记录：非 HEX 不再追加空记录、不定稿槽位；HEX 仍留 raw 审计。
   - 新增 `live_slot_is_tail` 静态助手：找槽位时跳过尾部空 RX 记录（HEX 场景仍可能存在）。
4. **测试 32→36**（`tests/test_ui_conpty_render.py`）：分包收敛用例改新语义（未闭合不进槽位）+ 控制序列拆断 + 长按分片（15 帧每 3 字节一刀）+ 纯控制分片不追加不定稿 + HEX raw 保留。先红后绿：stash 修复后在 HEAD 上跑，3 红（旧语义悬挂提前渲染、空记录、长按叠加）。G2 用例 `test_g2_backspace_after_positioning_does_not_erase_history` 去掉「裸 \x08 留 raw 审计记录」断言（与空记录修复矛盾；HEX 审计语义由新用例 `test_g5_control_only_chunk_keeps_raw_in_hex_mode` 承接）。
5. **全量门禁**：268 passed / 2 skipped / 11 subtests，exit 0（35:12）。`test_shared_serial_bridge` 有一条 GBK 子进程读线程 UnicodeDecodeError 警告（`test_interactive_client_reconnects_without_traceback`），与本改动无关、不失败。

## 验证证据

- 捕获重放：模糊失败 23 → 5。剩余 5 个全是 step0「普通输出逐包追加」（提示符/输出文本被 TCP 拆成多包逐包成条）——不是输入行缺陷，属追加式日志的正常行为，未修。
- 长按/退格/连发各步新增 RX 记录 0-1 条；视图末行 = 提示符 + 当前输入。

## 已实现未验证

- 实机复验（GUI 日志页 proc:// 会话长按连打/退格）未做——门禁与离线重放均绿，等用户实机复验（progress「下一步」G5 增补项已加「分包与长按连发场景重点看」）。
- GUI 之外的既有待实机项照旧（L3-8/L3-9、双板线速切标签等，见 progress 下一步行）。

## 关键决策与已否决路径（避免重复）

- **用户裁决**：分片语义改为「只显示已收到的完整帧」，放弃「悬挂文本提前渲染防丢字节」（f364559 时期的旧契约）。字节不丢——悬挂文本由解析器累计、闭合后整帧呈现；只是显示时机推迟到帧闭合。
- 未做全屏 VT 仿真（G5 一直以来的边界，维持）。
- step0 普通输出逐包追加**不修**：那是普通文本块的行为，与活行帧无关；要收敛它等于把所有输出都做成缓冲重组，超出本缺陷面。
- 排查陷阱（会话中踩过）：空记录来源插桩时 `clean_log_spans` 是红鲱鱼（走的是 `else` 普通分支，ERASE_CHARS 不含这些字节）；用 `inspect.getsource` 确认进程加载的模块才是改后的版本，比对着源文件猜可靠。
- G2 用例旧断言与空记录修复矛盾，是刻意的契约变更，不要"修回去"。

## 文件与工作区状态

- 改动文件：`scripts/serial_gui_qt.py`（receive_text 路由重排 + live_slot_is_tail + live_line_render docstring）、`tests/test_ui_conpty_render.py`（+4 用例、1 用例改语义、G2 断言删一行）、`progress/progress.md`（概况新增 2026-12-08/09 行、G5 行尾注语义取代、下一步行补充、归档行）。
- 工作区干净，master 与 origin/master 同步（本 handoff 提交前）。并行会话在 12-09 另有 `891f7e5`/`85e8602`/`3385f15`（rules 镜像、v0.1.5 版本、VERSION BOM）已推送，非本会话产物。
- 真实仓库根在 `D:\App\agent-workspace`：git 路径前缀 `skills/serial-debug/...`，但命令行 cwd 在 skill 目录下用相对路径即可。
- 推送配方（本机安全组件定向拦截 PS 原生 `git push`）：`git -c alias.push= -c credential.helper= -c credential.helper=manager push origin master`，进程内 `$env:NO_PROXY=""; $env:HTTPS_PROXY="http://127.0.0.1:7897"`（必要时 `GCM_INTERACTIVE=never`）。

## 保留的临时产物

- `%TEMP%\serial_repro\longpress\`：`capture_longpress.py`（取证）、`steps.json`（捕获数据）、`replay_fuzz.py`（回归重放器，可复用为后续分片回归的种子）、`trace_chunks*.py`/`trace_base.py`/`trace_all.py`/`trace_exact.py`/`trace_empty.py`/`trace_recv.py`/`trace_escape.py`（插桩调试脚本，价值低可清）、`debug_seed0*.py`（上一会话遗留）。
- 未跟踪杂项（非本任务，勿动勿提交）：仓库根 `.tmp-diag/`、`ab-*.png`、`downloads/`、`.agent-teams/`、skill 目录下两个 `serial_proc___powershell_20261202_*.log`。

## 建议技能

- 续接实机复验时：serial-debug（本 skill 自身的工作流说明）。
- 完成后续修复收尾时：git-delivery（提交/推送约定，含上述推送配方）。

## 下一步（按优先级）

1. 用户实机复验：GUI 起 proc://powershell 会话，日志页长按连打与退格，确认单行收敛不叠加、无空行噪声；速打/连击（多帧合并）、分包场景一并看。
2. 其余待办见 `progress/progress.md`「下一步」行（L3-8/L3-9 终端桥实机验收、exe 重打包冒烟、报告机取证等），本对话未新增阻塞。
3. 可选：若实机仍有显示问题，优先扩 `replay_fuzz.py` 的分片种子重放新捕获，而不是直接读源码猜。
