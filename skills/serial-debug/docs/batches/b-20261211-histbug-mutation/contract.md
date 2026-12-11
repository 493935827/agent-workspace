# 批次契约 b-20261211-histbug-mutation — 历史 bug 基线测试套件

状态：v1 冻结（队长兼架构师，2026-12-11 晚）。唯一事实源：本文件；任务文本只引用 §节号，修订以 §9 追加节记录。
用户目标原话：针对 serial-debug 构建一套测试，用历史上的 bug 做为基准，确定测试能找到这些 bug。

## §1 目标与非目标

目标：把 serial-debug 历史 bug 逐条编码为「可逆突变配方」（HEAD 修复态代码 ↔ 历史缺陷态代码），构建/复用回归测试并验证：**突变态至少 1 项测试红、HEAD 态全绿（= 测试找到该 bug）**；杀伤缺口补新回归；产出可复跑的突变基线报告。
非目标：不改产品行为（`scripts/`、`windows/` 只读，突变仅由 runner 临时施加并字节级恢复）；不做实机 L3 验收；不追求覆盖率数字；不重构既有测试；不发布 GitHub issue（gh 此前缺失，如可用由队长决定）。

## §2 基准：历史 bug seed 清单

cataloger 用 `git show <commit>` 逐条核实（行号以修复 diff 为准），确定无法无头复现的标 DROPPED 并给理由；鼓励从 `progress/progress.md`、`git log --oneline --all -- skills/serial-debug` 补充 seed（ID 续编）。

| ID | 组件 | 历史 bug 一句话 | 修复提交 | 主战场文件 |
| --- | --- | --- | --- | --- |
| HB-01 | gui | G5：PSReadLine 活行帧逐帧叠加不收敛（应整行原地替换） | f364559 | scripts/serial_common.py（AnsiLogParser 帧识别）、scripts/serial_gui_qt.py（live_line_render/纯打字块判定） |
| HB-02 | gui | 长按/分包：未闭合帧提前定稿槽位 + 纯控制分片追加空 RX 记录 | ded3545 | scripts/serial_gui_qt.py、scripts/serial_common.py |
| HB-03 | gui | 输入行软换行：基行容量公式/折行点拆分/擦除量对账 | 769e49c | scripts/serial_common.py、scripts/serial_gui_qt.py |
| HB-04 | gui | 直发退格未按端点分发（proc:// 会话应发 \x7f 单删） | 9089186 | scripts/serial_gui_qt.py（键位表） |
| HB-05 | gui | ANSI 内容色浅色主题不可读（legible_foreground 按实际背景保底） | ca690e4 | scripts/serial_gui_qt.py |
| HB-06 | gui | 直发 ←/→ 把 ESC[D/C 发给设备致回显输入行被擦（应仅本地移动光标） | 476f765 | scripts/serial_gui_qt.py、scripts/serial_gui_qt_prototype.py |
| HB-07 | gui | 标题栏拖拽死区（QMenuBar MinimumExpanding 铺宽 + 标签行空白；DragMenuBar/DragStrip） | 998c023 | scripts/serial_gui_qt_prototype.py |
| HB-08 | gui | rerender 按渲染选项指纹跳过未变化会话 + find 防抖 200ms（性能回归） | 1ea8473 | scripts/serial_gui_qt.py |
| HB-09 | bridge | connect ConPTY 镜像：stdout VT 启用/尺寸经 terminal.resize 同步/退格 auto（proc→\x7f） | fe65ff1 | scripts/shared_serial_bridge.py、scripts/process_terminal.py、scripts/serial_service.py |
| HB-10 | service | 读侧静默死亡：被动扫描与 _reader 并发 read（扫描须等 reader 停车）、线程死亡上浮 status.error、rx/tx_bytes_total | 403cb92 | scripts/serial_service.py |
| HB-11 | service | 30s 空闲呼叫通道被服务端掐断致会话假在线（服务端去空闲超时 + Client.call 通道自愈重建） | c6c3afa | scripts/serial_client.py、scripts/serial_service_client.py、scripts/serial_service.py |
| HB-12 | bridge | send 空回应应 exit 3、--expect 命中 0/未命中 4（勿谎报 exit 0） | 184abcd | scripts/shared_serial_bridge.py、scripts/serial_control.py |
| HB-13 | service | takeover×扫描竞态（协作式中止）、桥死亡假在线（1s 探活两振判死）、raw 拒发不断连、raw_clients 锁 | 367aed4 | scripts/serial_service.py |
| HB-14 | service | autobaud 请求须锁内赋值+断连清挂起；退出码 4/5 语义；被动检测 DTR/RTS 拉低 | 5bd9670 | scripts/serial_service.py、scripts/shared_serial_bridge.py |
| HB-15 | bridge | 乱码监视自动重扫：滑窗累计乱码触发重扫切换 | af63f9c | scripts/shared_serial_bridge.py、scripts/serial_baud_scan.py |
| HB-16 | bridge | proc:// 端点泛化：行纪律（CR→CRLF、待发行退格编辑、完成的行回显广播） | a60480c | scripts/shared_serial_bridge.py |
| HB-17 | controller | serial_gui.cmd 旧拷贝无 .venv/无 PySide6 时静默闪退（应先验证再 start、英文可读指引） | 0308d3f | windows/serial_gui.cmd |

## §3 突变配方 schema 与硬性要求

- 位置与组织：`tests/mutation/recipes_gui.py`（HB-01..08）、`tests/mutation/recipes_service.py`（HB-09..17），各自暴露 `MUTANTS = [...]`；`tests/mutation/registry.py` 聚合两者（`from ... import` 拼合 + PILOT 自测突变体）。**模块 import 必须无副作用**（import 不得读写文件/起进程/连端口）。
- 条目 schema（Python dict，字段全部必填，另允许 `notes`）：

```python
dict(
    id="HB-04",                       # 全局唯一
    title="直发退格未按端点分发",        # 历史 bug 一句话
    component="gui",                  # gui|bridge|service|controller|release
    fix_commit="9089186",             # 修复提交（短 hash）
    symptom="proc:// 会话退格删词",     # 用户可见症状 ≤2 句
    root_cause="键位表恒发 \\x08",      # 根因 ≤2 句
    files=[dict(
        path="scripts/serial_gui_qt.py",        # 相对 skills/serial-debug
        find="<HEAD 修复态代码片段>",             # 必须在当前 HEAD 文件内容中恰好出现 1 次
        replace="<历史缺陷态代码片段>",           # 取自修复 diff 的旧代码，忠实复刻缺陷
    )],
    target_tests=["tests/test_ui_direct_arrows.py::DirectBackspaceEndpointTests"],  # 定向子集，HEAD 全绿
    known_cover="tests/test_ui_direct_arrows.py::DirectBackspaceEndpointTests::test_xxx",  # 已知命中回归，可空串→gap
)
```

- `find` 唯一性由 runner 强制（count==1 才 apply）；`replace` 必须引自 `git show <fix_commit>` 的旧代码语义，禁止「随手改坏」；配方内注释注明 diff 出处（commit + 文件 + 大致 hunk）。
- 每个 mutant 的 `target_tests` 在 HEAD 必须全绿（cataloger 交付前自跑验证并记录）。
- 突变语义统一为：apply = 把 `find` 替换为 `replace`（修复态→缺陷态）；restore = 写回原字节并 sha256 复核。

## §4 突变基建接口（runner）

- `tests/mutation/run_mutation.py`，用 `skills\serial-debug\.venv\Scripts\python.exe` 运行。CLI：`--list` / `--bug <ID>`（可多次）/ `--all` / `--component <c>` / `--timeout <秒，默认300>` / `--pytest-args "<透传>"` / `--results <json路径>`。
- 判定语义：基线=全部涉及 target_tests 在 HEAD 一次跑绿（记录在案）；mutant 态 ≥1 target 红 → **killed**；全绿 → **survivor**；pytest 超时/进程崩溃 → **timeout/blocked**（不算 killed，配方须改造成快速失败）。
- 安全协议：开跑前 `git status --porcelain` 非空即拒绝（exit 2）；apply 前留存原字节，restore 后 sha256 复核；任何异常路径（含 Ctrl+C/超时）都必须恢复；全部结束后树必须回到干净。
- 结果落盘：`docs/batches/b-20261211-histbug-mutation/mutation-results.json`（机器可读）+ `mutation-report.md`（人读：每 mutant 判定/命中测试/耗时/survivor 处置）。
- self-test：内置 `PILOT-01` 突变体只作用于 `tests/mutation/selftest/` 脚手架（目标文件 + 显式传给 pytest 的用例文件，文件名不得匹配 `test_*.py` 通配以免被常规套件收集），验证 apply→red→restore→干净 全链路，不触碰产品码。

## §5 分工与 DAG

| 轨 | 成员 | 人设 | 产出 |
| --- | --- | --- | --- |
| GUI 配方 | gui-cataloger | quinn（测试） | tests/mutation/recipes_gui.py |
| 服务/桥配方 | sys-cataloger | quinn（测试） | tests/mutation/recipes_service.py |
| 突变基建 | mutation-runner | mason（实现） | tests/mutation/run_mutation.py + registry.py + README.md |
| 跑批验证 | mutation-runner | — | mutation-results.json + mutation-report.md + survivor 清单 |
| gap 补齐 | gap-tester | quinn（测试） | survivor 杀伤回归 + 配方 target_tests 更新 |
| 终审 | reviewer | luna（评审） | findings（配方忠实性/报告真实性/树干净） |
| 集成 | mutation-runner | — | 报告定稿 + docs/test-plan.md §7 增补 + 全量门禁 |

DAG（依赖边只声明真实前置）：

```text
W1 runner预热 ─→ T3 harness ─┐
W2 gap预热                  ├─→ T4 跑批(verification,绑T3) ─→ T5 gap回归 ─→ T6 评审(绑T5) ─→ T7 集成
T1 gui配方 ─────────────────┤
T2 service配方 ─────────────┘
```

- 评审绑定单轨：T6 只依赖 T5（含其 verify），不依赖全局验证门。
- 任务文本 ≤1.5K，锚点引用本契约 §节号。

## §6 执行环境约定

- git 仓库根 `D:\App\agent-workspace`；技能目录 `skills/serial-debug`（所有契约内相对路径以此为基准）。
- Python 一律 `skills\serial-debug\.venv\Scripts\python.exe`；pytest 需 `QT_QPA_PLATFORM=offscreen`；工作目录 `skills/serial-debug`。
- `scripts/`、`windows/` 产品码只读（runner 的临时突变与恢复除外）；测试码改动仅限任务 inScope；任何成员不做 git commit（队长统一提交）。
- 已知坑：编辑 `windows/*.psd1`、`*.ps1` 会丢 UTF-8 BOM（本批预期不碰）；定时类用例高负载偶发超时，隔离复跑即绿。
- 突变跑批期间其他成员不得读取被突变文件的工作区状态（以 `git show HEAD:<path>` / 修复 diff 为准）。

## §7 质量门

- T4 kind=verification（reviewedTaskId=T3，objective/acceptance 见任务）；T5 kind=implementation（inScope/verify 见任务）；T6 kind=review（reviewedTaskId=T5）；T7 kind=integration。
- needs_revision 必须附 findings（id/severity/problem/requiredFix）。

## §8 验收定义（合流条件）

1. registry ≥12 条有效配方，跨 ≥3 个组件；seed 删减均有书面理由。
2. 终态突变复跑 killed 率 100%（确不可无头复现的条目经队长仲裁留档为 DROPPED/Manual）。
3. 全部 target_tests + 受影响测试文件在 HEAD 绿；T7 全量 pytest 门禁绿。
4. 产品码零漂移：`git status --porcelain` 干净（交付物仅 tests/mutation/**、新回归、docs/batches/**、docs/test-plan.md §7）。

## §9 仲裁与修订记录

### 2026-12-11 深夜 · 队长仲裁：全量门禁 L1-C 失败与本批无关（t9 failed 终态保留）

t9 四项交付 passed（test-plan §7.1 小节 / 报告定稿 / README 终校 / 树收敛），全量门禁 272 passed / 2 skipped + 7 项 L1-C 真控制台用例失败（1 failed + 6 errors）。队长独立复核：

- 隔离复跑 `tests/test_connect_console.py` + `tests/test_connect_control_launch.py` 同样 1F+6E（258.70s）；
- 所涉跟踪文件（scripts/、windows/、两测试文件）对 HEAD 字节零改动（`git status --porcelain` 对应路径为空）；
- 错误点全部在 `console_user_driver.py:564 _wait_prompt`（30s 内屏幕无提示符）——connect 晚于 PowerShell 冷启动接入，`serial_service.py:998 _broadcast_raw` 无重放缓冲，晚接入的 raw 客户端错过 init+prompt（成员取证：桥日志有完整 PS init+prompt，晚连 raw 口 0 字节 / 早连 1337 字节）。

裁决：属 HEAD 既有基建竞速（12-08 门禁全绿之后的环境态漂移触发），非本批回归，不违反 §8.4 产品码零漂移。t9 终态 failed 如实保留（门禁验收项未过），本批交付物按其余验收放行合流。后续修复候选（桥侧 raw 客户端接入时有界重放缓冲 / driver 侧等 proc 首帧再 spawn connect）另立批次——不在本批范围（§1 非目标：不改产品行为）。
