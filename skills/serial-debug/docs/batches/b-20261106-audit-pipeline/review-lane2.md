# review-lane2.md · 批次 b-20261106-audit-pipeline · 2026-11-06 · reviewer-b 独立取证评审 · 结论:APPROVE

> 只读评审:全程未运行 pytest、未修改/删除任何既有文件,仅新建本产出文件(contract.md:9)。锚点约定沿 report-lane2.md:3(锚点相对 serial-debug 根;本批目录内文件相对本目录)。本文所有行号均为本轮独立回读/grep/清点所得,非转抄。

## 1 头部

- 产出文件:review-lane2.md;批次:b-20261106-audit-pipeline;评审人:reviewer-b;日期:2026-11-06;对象:report-lane2.md(轨2 覆盖映射报告,REJECT)。
- 任务:① 自选 3 条与 verify 不同的映射独立核实——verify-lane2.md:9 随机抽样为映射 #1、#9、#20(verify-lane2.md:14、:21、:29),本评审从其余 17 条中定向选取 #7、#10、#14(选取理由见 §2);② 评审 report-lane2.md §3"无覆盖"结论的判定标准是否合理。
- 取证方式:【枚举】tests/、scripts/、windows/ 目录清单;【检索】模块名、`def test_` 计数、协议行为关键字(ripgrep / Select-String,tests/ 全目录);【行锚】逐文件回读 import、符号定义、用例体;【产物】成文后回读本文件核验锚点。
- 枚举基线复核:tests/ 20 个 test_*.py、无 conftest.py/__init__.py;scripts/ 16 个文件 = 14 个 .py + 2 个 .json——与 report-lane2.md:11、:49 的枚举一致(【枚举】)。

## 2 映射独立核实(3/3 属实)

选取方法:与 verify 的随机抽样(#1/#9/#20)完全错开,按审计风险定向选 3 条:#7(全表唯一"主+副"双模块映射、34 例为全表最多,含 serial_control 直驱主张)、#10(单行锚点最多:5 个符号 + 双模块入口)、#14(3 个被测符号均为纯函数且 17 例,同时是 §3.2 serial_common 引用论断的交叉点)。

### 2.1 映射 #7(report-lane2.md:23):tests/test_serial_service.py → scripts/serial_service.py(主)+ scripts/serial_control.py — 属实

- import 证据:tests/test_serial_service.py:15 sys.path 注入 scripts/,:16 `import serial_control`、:17 `from serial_service import SerialService`、:18 `from serial_client import Client, RemoteError`——与 report-lane2.md:23 所引锚点 :16-18 一致。
- 被测符号定义:scripts/serial_service.py:61 `class SerialService:`;scripts/serial_control.py:13 `def main():`——与 report-lane2.md:23 所引一致。
- serial_control 直驱证据:tests/test_serial_service.py:522-529 `run_cli()` 以 `mock.patch.object(serial_control.sys, 'argv', args)` + `serial_control.main()` 直调 CLI 入口(report 所引 :526-528 落在其中);专属用例 :537 `test_exclusive_controller_path_round_trip`(:538、:543、:549 三次 run_cli)与 :553 `test_lease_blocks_tokenless_cli_send`(:554、:556、:560)——与 report-lane2.md:23 的"直驱点 :526-528、专属用例 :537、:553"逐项吻合。
- 用例数:【检索】`def test_` 34 处,与 report-lane2.md:23 记 34 一致。
- 评注:该行是全表最复杂的映射(双模块 + 寄生断言 + 桩输出),report 的表述粒度(主/副、直驱点、专属用例)与源码事实完全对应。

### 2.2 映射 #10(report-lane2.md:26):tests/test_ui_bringup.py → scripts/serial_bringup.py(主;另覆盖 serial_gui_qt.py 入口)— 属实

- import 证据:tests/test_ui_bringup.py:18-19 `from serial_bringup import (BringupDialog, cygwin_path, make_command, ps_command, recover_argline)`——与 report-lane2.md:26 所引锚点 :18-19 一致。
- 5 个符号逐一回读定义行:scripts/serial_bringup.py:89 `def cygwin_path`、:96 `def ps_command`、:103 `def recover_argline`、:118 `def make_command`、:135 `class BringupDialog(QDialog)`——与 report-lane2.md:26 所引 ":89、:96、:103、:118、:135" 逐项吻合。
- serial_gui_qt 入口:tests/test_ui_bringup.py:126 `WorkbenchEntryPoints` 类 setUpClass 内 :130 `from serial_gui_qt import Workbench`,驱动 :133 `test_menu_action_and_settings_button_open_dialog`——"另覆盖 serial_gui_qt.py 入口"表述准确。
- 用例数:【检索】`def test_` 8 处,与 report-lane2.md:26 记 8 一致。
- 附带核实:tests/test_ui_bringup.py:16 顶层无守卫 `from PySide6.QtWidgets import ...`(try 守卫不存在,文件头 :5-14 无 try),支持 report-lane2.md:89 第 3 点与 F4 对该文件的指认。

### 2.3 映射 #14(report-lane2.md:30):tests/test_ui_open_log.py → scripts/serial_gui_qt.py — 属实

- import 证据:tests/test_ui_open_log.py:18-24 try/except 块,:21 `from serial_gui_qt import Workbench, decode_log_bytes, match_log_stamp, parse_log_text`、:22/:24 HAVE_QT 标志;:27 与 :92 两处 `@unittest.skipUnless(HAVE_QT, ...)`——与 report-lane2.md:30 所引锚点 :18-24、:27、:92 一致。
- 被测符号定义:scripts/serial_gui_qt.py:70 `def match_log_stamp`、:94 `def decode_log_bytes`、:122 `def parse_log_text`——与 report-lane2.md:30 所引 ":70、:94、:122" 逐项吻合。
- 行为驱动证据(不止 import,确有调用断言):match_log_stamp 于 tests/test_ui_open_log.py:33、:41、:47、:52、:57-59 被直接调用断言;decode_log_bytes 于 :62-64;parse_log_text 于 :69、:76、:85。
- 用例数:【检索】`def test_` 17 处,与 report-lane2.md:30 记 17 一致。

## 3 "无覆盖"结论的判定标准评审

### 3.1 标准复述(依 report-lane2.md:49-74 原文归纳)

1. 零引用:逐模块名在 tests/*.py 全文检索,0 命中 → 判"无任何测试文件直接覆盖",但显式列出间接行使路径(report-lane2.md:51-58);
2. 有引用、无被测对象用例:引用仅作驱动/打桩/断言辅助 → 单列,不算直接覆盖(report-lane2.md:62-66);
3. windows/ 组件有专属测试 → 无缺口(report-lane2.md:68-70);
4. 与 docs/test-plan.md:29 共用核心四模块对照,统计缺位比例(report-lane2.md:72-74)。

### 3.2 合理性分析:标准成立

- **透明可复现**:检索式标准任何第三方可重放。本评审独立重放其未被执行过的两条零引用主张:tests/ 全目录检索 `serial_gui_qt_prototype`、`serial_bringup_settings` 均 0 命中(【检索】);间接路径锚点回读属实——scripts/serial_gui_qt.py:30 `from serial_gui_qt_prototype import Preview, icon, parse_hex, row, set_role`、scripts/serial_bringup.py:31 `from serial_gui_qt_prototype import button, label, row, set_role`、tests/test_ui_bringup.py:76 与 :93 设置回环均走 `self.tmp / 'bringup.json'` 临时路径不触碰捆绑 JSON——与 report-lane2.md:57-58 记载逐项一致。
- **正确区分直接覆盖与间接行使**:§3.1 专设"间接行使路径(非直接覆盖)"列,§3.2 区分"被测对象"与"驱动/打桩依赖",避免了"被 import 即算覆盖"(假阳性)与"零引用即完全无覆盖"(过度声称)两个方向的错误。措辞克制:F3 写"无直接用例"(report-lane2.md:114)而非"无任何覆盖"。
- **锚定技能自身声称而非外部标准**:缺口结论对照 docs/test-plan.md:10(范围内含 `scripts/` 全部组件)、:29(共用核心四模块)——两处原文本评审已回读确认。
- **行为级深挖证实标准未夸大缺口(本评审新增证据)**:serial_protocol.py 的 `payload()` HEX/编码校验分支确实被间接行使(tests/test_serial_service.py:151-157 `test_invalid_hex_and_ascii_are_rejected_before_any_write` 断言非法输入写入前被拒)——这说明"零引用"代理指标存在理论限度(见 3.3a);但 report-lane2.md:55 已如实披露该间接路径。更关键的是:docs/test-plan.md:61(A2 消息边界,标注"自动")声称的三项行为——256 KiB/64 KiB 上限拒绝、非 JSON 行不至服务崩溃——本评审以 `too_large|exceeds|MAX_MESSAGE|MAX_PAYLOAD|262144|65536|64 KiB|256 KiB|invalid_message` 等关键字全目录检索 tests/ 均 0 命中(【检索】);唯一向裸 socket 写非 JSON 数据的 tests/test_serial_service.py:117 `raw.sendall(b'BAD')` 打的是 8888 桥口(:121 断言桥横幅),不经过 8889 控制口的 read_message。即:**"零引用"代理在此并未高估缺口,反而低估——test-plan 标"自动"的消息边界行为连间接行使都没有**。REJECT 的 F2/F3 方向由此获得比原报告更强的支撑。

### 3.3 限度与指摘(4 点,均不推翻结论)

a) **"零引用"是模块名文本检索,非行为覆盖度量**:模块行为完全可能经引用方用例行使而无直接引用(serial_protocol 的 payload 校验分支即部分反例,见 3.2)。报告靠"间接行使路径"列与限定措辞规避了误判,标准本身作为"直接覆盖缺口"的判据成立,但读者须知其度量对象是"直接覆盖"而非"行为覆盖"。
b) **F2 锚点选择偏弱(建议性修正)**:report-lane2.md:113 用 docs/test-plan.md:10 支撑 F2,但 :10 是"范围"声明;覆盖现状承诺在矩阵"覆盖"列(定义于 docs/test-plan.md:54:自动/部分/手动/待补)。对本评审所核的 serial_protocol,矩阵 A2(docs/test-plan.md:61)标"自动"而实际无任何用例行使,才是"声称 vs 实际"的强对照锚点。引用 :10 不算错误(其确将 scripts/ 全部组件划入范围),但论证力弱于 :61。
c) **serial_bringup_settings.json 列为缺口属判断题**:它是 353 字节捆绑数据文件(【枚举】scripts/ 清单),设置回环逻辑已由临时路径用例行使(tests/test_ui_bringup.py:76、:93)。数据文件是否需要直接测试无客观标准,报告已注明间接路径,处理透明、可接受。
d) **§3.2 "无被测对象用例"归类含判断成分**:如 serial_client 的 call 通道死亡重建断言寄生于 tests/test_serial_service.py:159-174(注释 :160-163 明言针对 client 自愈),行为上确是 client 的回归用例。report-lane2.md:65 两面证据均已摆出,归类口径(是否存在以该模块为被测对象的用例)全表一致,判定可复现。

### 3.4 小结

判定标准 = "直接覆盖缺口"(检索式、透明、可复现)+ 与技能自身文档声称对照,且对间接行使如实披露、不混同。该标准与其 REJECT 结论之间存在成立推理链:F1(基线 101 vs 171,docs/test-plan.md:49、progress/progress.md:24 均已回读确认)、F2/F3(缺口 + 技能文档声称)、F4(缺库行为不一致)。二值判定与 contract.md:11 相符。

## 4 顺带佐证(超出 3 条映射的独立清点)

- **全 20 文件用例数逐行复核**:【检索】逐文件统计 `def test_`:12/6/16/11/2/2/34/12/4/8/4/4/8/17/4/5/8/5/8/2,总计 172——与 report-lane2.md §2 表格 20 行的用例数逐项一致,总数与 report-lane2.md:38 记 172 一致。
- **F4 第二文件复核**:tests/test_ui_settings_layout.py:8 顶层 `from PySide6.QtWidgets import ...` 无守卫(try 守卫在 :12-16,仅护 serial_gui_qt import;:19 skipUnless 亦在之后)——缺 PySide6 时该文件在 :8 收集失败而非 skip,与 report-lane2.md:115 对 F4 的表述一致。此为 report 自述超出 warmup 线索的独立发现(report-lane2.md:89),本评审确认属实。

## 5 结论

**APPROVE**

- 映射事实核验:自选 3 条与 verify 错开的映射(#7、#10、#14)全部属实——import/符号/直驱点/专属用例锚点逐项有效,用例数 34/8/17 吻合;另全表 20 行用例数与总数 172 独立清点吻合(§2、§4)。
- "无覆盖"判定标准评审:合理(§3.2)——透明可复现、正确区分直接/间接覆盖、锚定技能自身文档声称;4 点限度(§3.3)均属表述精度或论证锚点强弱问题,不动摇结论;本评审的行为级深挖(docs/test-plan.md:61 A2 三项"自动"行为在 tests/ 无任何用例行使)反而强化了 REJECT 的 F2/F3 依据。
- 结论链:report-lane2.md 的 REJECT 从其所述标准与核实事实逻辑推出,F1-F4 锚点经本评审抽核均有效。reviewer-b 对 report-lane2.md 的取证质量与结论予以 APPROVE。
- 附改进建议(供报告作者后续修订,不影响本次判定):① F2 论证锚点可由 docs/test-plan.md:10 升级为 docs/test-plan.md:61(矩阵 A2 标"自动"而实际无行使);② 可补记"serial_protocol 尺寸上限与非法 JSON 分支连间接行使亦无"这一更强事实(本评审 §3.2 已给出检索证据)。
