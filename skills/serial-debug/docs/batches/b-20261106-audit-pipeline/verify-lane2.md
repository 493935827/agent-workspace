# verify-lane2.md · 批次 b-20261106-audit-pipeline · 2026-11-06 · qa-2 独立抽查 · 结论:PASS

> 只读复核:全程未运行 pytest、未修改/删除任何被审计文件,仅新建本产出文件。锚点约定沿 report-lane2.md:3(锚点相对 serial-debug 根;本批目录内文件相对本目录)。本文所有行号均为本轮独立回读/grep 所得,非转抄。

## 1 头部

- 产出文件:verify-lane2.md;批次:b-20261106-audit-pipeline;复核人:qa-2(测试工程师);日期:2026-11-06;对象:report-lane2.md(轨2 覆盖映射报告)。
- 任务:① 随机抽 3 条映射,核实测试文件确实测试所列模块(看 import/monkeypatch 对象);② 核实"无覆盖"清单至少 2 项确实无直接测试。
- 抽样方法:PowerShell `Get-Random -InputObject (1..20) -Count 3`(2026-11-06 本机会话执行),得编号 1、9、20 → 对应 report-lane2.md:17、:25、:36。
- 取证方式:【枚举】tests/*.py(glob,20 个);【检索】模块名、`def test_` 计数(ripgrep,tests/ 全目录);【行锚】逐文件回读 import / monkeypatch / 符号定义行。

## 2 映射抽查(3/3 PASS)

### 2.1 映射 #1(report-lane2.md:17):tests/test_detect_serial_baud.py → windows/detect_serial_baud.py — PASS

- import 证据:tests/test_detect_serial_baud.py:8 将 SCRIPT 指向 `windows/detect_serial_baud.py`,:9-12 以 importlib 装载该文件(spec_from_file_location → module_from_spec → sys.modules 注册 → exec_module)——与 report-lane2.md:17 所引锚点 :8-12 一致。
- 被测符号:windows/detect_serial_baud.py:95 定义 `detect_baud(port, bauds, seconds, rounds, min_bytes, sampler=sample_baud)`;:104 定义 `detect_baud_active`。
- 测试驱动方式(不打真实串口,以 sampler/prober 回调注入假采样):调用 `MODULE.detect_baud`(tests/test_detect_serial_baud.py:26、:33、:45、:53)、`MODULE.detect_baud_active`(:76、:83、:91、:105),并直测 `MODULE.parse_bauds`(:63)、`MODULE.parse_probe`(:114-116)。
- 用例数:【检索】`def test_` 共 12 处(:16、:32、:40、:52、:62、:65、:82、:90、:98、:113、:118、:124),与 report-lane2.md:17 记 12 一致。

### 2.2 映射 #9(report-lane2.md:25):tests/test_ui_autobaud.py → scripts/serial_gui_qt.py — PASS

- import 证据:tests/test_ui_autobaud.py:12-17 `try:` 块内 `from serial_gui_qt import Workbench`(:14,连同 PySide6)→ HAVE_QT 标志;:23 `@unittest.skipUnless(HAVE_QT, ...)`——与 report-lane2.md:25 所引锚点 :12-17、:23 一致。
- 被测符号:scripts/serial_gui_qt.py:528 `class Workbench(Preview):`;测试经 make_window 工厂(tests/test_ui_autobaud.py:49-56)构造 `Workbench(**kwargs)` 实例(:56)。
- monkeypatch 对象:tests/test_ui_autobaud.py:33 `mock.patch('serial_gui_qt.SCAN_SECONDS', 0.02)`——patch 目标即 serial_gui_qt 模块属性,直接坐实被测模块为 serial_gui_qt。
- 桩跨文件复用:tests/test_ui_autobaud.py:19 `from test_serial_service import DriftSerial`(定义于 tests/test_serial_service.py:298),与 report-lane2.md:42 的桩复用记录一致。
- 用例数:【检索】`def test_` 共 4 处(:65、:85、:114、:120),与 report-lane2.md:25 记 4 一致。

### 2.3 映射 #20(report-lane2.md:36):tests/test_ui_tokens.py → scripts/qt-preview-tokens.json — PASS

- 读取证据:tests/test_ui_tokens.py:12 `TOKENS = json.loads((Path(__file__).resolve().parents[1] / 'scripts' / 'qt-preview-tokens.json').read_text('utf-8'))['aliases']['colors']`——与 report-lane2.md:36 所引锚点 :12 一致。
- 被测对象存在:scripts/qt-preview-tokens.json:30-31 为 `"aliases": {` / `"colors": {`——与 report-lane2.md:36 所引锚点 :30-31 一致。
- 断言驱动:tests/test_ui_tokens.py:54 `test_normal_text_meets_aa`、:60 `test_disabled_text_stays_legible` 以 `TOKENS[fg][theme]` / `TOKENS[bg][theme]` 计算 WCAG 对比度并断言阈值(:58、:64),确实把该 JSON 的 token 值当作被测对象。
- 用例数:【检索】`def test_` 共 2 处(:54、:60),与 report-lane2.md:36 记 2 一致。

## 3 "无覆盖"清单核实(抽 3 项,超出任务要求的 2 项;3/3 PASS)

### 3.1 scripts/serial_protocol.py — PASS(确无直接测试;对应 report-lane2.md:55)

- 【检索】tests/ 全目录(20 个 test_*.py)检索 `serial_protocol`:0 命中。
- 文件存在且为实质模块:scripts/serial_protocol.py:1-20(全文 60 行;:11 `class ActionError(Exception)`、:17 `def encode`)。
- 间接行使路径与 report-lane2.md:55 记载一致:scripts/serial_client.py:7、scripts/serial_control.py:10、scripts/serial_service.py:18 均 `from serial_protocol import ...`;另 scripts/serial_service_client.py:3 仅 docstring 提及(非 import)。

### 3.2 scripts/serial_service_cli.py — PASS(确无直接测试;对应 report-lane2.md:56)

- 【检索】tests/ 全目录以词边界正则 `\bserial_service_cli\b` 检索:0 命中。
- 检索有效性佐证(区分前缀同名模块):不带词边界检索 `serial_service_client` 在 tests/ 命中 6 处(tests/test_serial_gui.py:22;tests/test_shared_serial_bridge.py:20、:390、:413、:433;tests/test_ui_service_worker.py:29),词边界检索均未误计——与 report-lane2.md:60 "两模块须区分"的提示吻合。
- 文件存在:scripts/serial_service_cli.py 为 7 行启动器,:3 `from serial_service import SerialService`——与 report-lane2.md:56 表述一致。

### 3.3 scripts/serial_common.py — PASS(确无以之为被测对象的用例;对应 report-lane2.md:64)

- 【检索】tests/ 全目录检索 `serial_common`:仅 1 命中——tests/test_ui_open_log.py:82(函数内 `from serial_common import AnsiLogParser`)。
- 引用性质核实:所在用例 tests/test_ui_open_log.py:81 `test_parse_normalizes_crlf_and_keeps_ansi_colors` 的被测对象是 serial_gui_qt.parse_log_text(import 见 tests/test_ui_open_log.py:21,调用 :85);AnsiLogParser.DEFAULT 仅在 :89 充当断言期望值的对照常量——不是对 serial_common 行为的用例,与 report-lane2.md:64 表述一致。
- AnsiLogParser 定义锚点:scripts/serial_common.py:19 `class AnsiLogParser:`——与 report-lane2.md:64 所引一致。

## 4 顺带佐证(不计入抽查项)

- 【枚举】tests/ 目录 glob 得 20 个 test_*.py、无 conftest.py / __init__.py,与 report-lane2.md:11 的枚举结果一致。
- 抽中 3 条映射的用例数 12 / 4 / 2 与 report-lane2.md §2 表格(report-lane2.md:17、:25、:36)逐项一致。

## 5 结论

**PASS**

- 随机抽取的 3 条映射(#1、#9、#20;抽样方法与结果见 §1)全部核实:测试文件确以 report-lane2.md 所列模块/文件为被测对象,import / monkeypatch / 断言驱动证据齐全,用例数逐项吻合。
- "无覆盖"清单抽 3 项(scripts/serial_protocol.py、scripts/serial_service_cli.py、scripts/serial_common.py;任务要求 ≥2)全部核实为无直接测试(或无以之为被测对象的用例),检索命中数与 report-lane2.md §3 记载一致。
- 本轮抽查未发现 report-lane2.md 的映射事实或缺口事实存在错误。注:本 PASS 仅针对 report-lane2.md 所载映射/缺口事实的抽查复核,不改变该报告对技能测试覆盖现状的 REJECT 判定(report-lane2.md:108)。
