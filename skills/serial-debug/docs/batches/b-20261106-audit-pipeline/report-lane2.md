# report-lane2.md · 批次 b-20261106-audit-pipeline · 2026-11-06 · 轨2 覆盖映射 · 结论:REJECT

> 只读静态审计:全程未运行 pytest(contract.md:9 禁一切写盘命令)。"用例数"为各文件 `def test_` 的静态计数(【检索】),非实测通过数。锚点相对 serial-debug 根;本批目录内文件相对本目录(contract.md:37)。warmup-lane2.md 仅作线索,本文全部事实均已当轮独立回读原文件核实(contract.md:38)。

## 1 头部

- 产出文件:report-lane2.md;批次:b-20261106-audit-pipeline;日期:2026-11-06;轨:lane2(tests/ ↔ 被测模块静态映射与缺口);结论:REJECT(判定依据见 §6)。
- 规格依据:contract.md:21-23(轨2 产出规格)、requirements.md:8 与 requirements.md:14(范围与验收标准)。
- 审计对象:2026-11-05 更新后的 serial-debug 技能 live 树(requirements.md:4)。
- 取证方式:【枚举】tests/、scripts/、windows/ 目录清单;【检索】`def test_` 计数、import 行、模块名引用、skip/平台标记;【行锚】逐文件回读 import、类与符号定义行。
- tests/ 枚举结果:20 个 test_*.py,无 conftest.py、__init__.py 等其他文件(【枚举】)。

## 2 映射表(tests/ 全部 20 个 .py,合计 172 个用例)

| # | 测试文件 | 用例数 | 被测模块 | 依据锚点(import/符号) |
|---|---|---|---|---|
| 1 | tests/test_detect_serial_baud.py | 12 | windows/detect_serial_baud.py | tests/test_detect_serial_baud.py:8-12(importlib 装载)↔ windows/detect_serial_baud.py:95(detect_baud) |
| 2 | tests/test_detect_serial_port.py | 6 | windows/detect_serial_port.py | tests/test_detect_serial_port.py:7-11(importlib 装载)↔ windows/detect_serial_port.py:41(pick_attached_port) |
| 3 | tests/test_process_terminal.py | 16 | scripts/process_terminal.py | tests/test_process_terminal.py:9-11(sys.path + import)↔ scripts/process_terminal.py:78(ProcessTerminal)、:25(SpecError)、:49(resolve_spec)、:252(open_endpoint) |
| 4 | tests/test_serial_baud_scan.py | 11 | scripts/serial_baud_scan.py | tests/test_serial_baud_scan.py:6-7 ↔ scripts/serial_baud_scan.py:36(readability)、:68(rank_samples)、:126(scan_open_device) |
| 5 | tests/test_serial_commands.py | 2 | scripts/serial_commands.py | tests/test_serial_commands.py:5-6 ↔ scripts/serial_commands.py:16(parse_command)、:26(format_command)、:30(StreamBuffer) |
| 6 | tests/test_serial_gui.py | 2 | scripts/serial_gui_qt.py | tests/test_serial_gui.py:12-17(try import Workbench)、:25(skipUnless HAVE_QT)↔ scripts/serial_gui_qt.py:528(class Workbench) |
| 7 | tests/test_serial_service.py | 34 | scripts/serial_service.py(主)+ scripts/serial_control.py | tests/test_serial_service.py:16-18 ↔ scripts/serial_service.py:61(class SerialService);serial_control 直驱点 :526-528(mock argv 调 serial_control.main(),定义 scripts/serial_control.py:13),专属用例 :537、:553 |
| 8 | tests/test_shared_serial_bridge.py | 12 | scripts/shared_serial_bridge.py | tests/test_shared_serial_bridge.py:16(SCRIPT 路径)、:22-24(importlib 装载)↔ scripts/shared_serial_bridge.py:436(main) |
| 9 | tests/test_ui_autobaud.py | 4 | scripts/serial_gui_qt.py | tests/test_ui_autobaud.py:12-17(try import Workbench)、:23(skipUnless)↔ scripts/serial_gui_qt.py:528 |
| 10 | tests/test_ui_bringup.py | 8 | scripts/serial_bringup.py(主;另覆盖 serial_gui_qt.py 入口) | tests/test_ui_bringup.py:18-19(import BringupDialog/cygwin_path/make_command/ps_command/recover_argline)↔ scripts/serial_bringup.py:135、:89、:96、:103、:118;Workbench 入口 tests/test_ui_bringup.py:130 |
| 11 | tests/test_ui_detect.py | 4 | scripts/serial_gui_qt.py | tests/test_ui_detect.py:17-24(import serial_gui_qt;Workbench, is_usb_serial, usb_serial_rank)、:82(skipUnless)↔ scripts/serial_gui_qt.py:522、:514 |
| 12 | tests/test_ui_direct_arrows.py | 4 | scripts/serial_gui_qt.py | tests/test_ui_direct_arrows.py:20-27(try import Workbench)、:45(skipUnless) |
| 13 | tests/test_ui_log_noise.py | 8 | scripts/serial_gui_qt.py | tests/test_ui_log_noise.py:22-28(try import Workbench)、:51(skipUnless) |
| 14 | tests/test_ui_open_log.py | 17 | scripts/serial_gui_qt.py | tests/test_ui_open_log.py:18-24(import Workbench, decode_log_bytes, match_log_stamp, parse_log_text)、:27、:92(skipUnless)↔ scripts/serial_gui_qt.py:70、:94、:122 |
| 15 | tests/test_ui_rerender_find_perf.py | 4 | scripts/serial_gui_qt.py | tests/test_ui_rerender_find_perf.py:29-35(try import Workbench)、:53(skipUnless) |
| 16 | tests/test_ui_service_controls.py | 5 | scripts/serial_gui_qt.py | tests/test_ui_service_controls.py:19-24(try import Workbench)、:75(skipUnless) |
| 17 | tests/test_ui_service_worker.py | 8 | scripts/serial_gui_qt.py | tests/test_ui_service_worker.py:22-27(import ServiceWorker, Workbench)、:93、:152、:202(skipUnless)↔ scripts/serial_gui_qt.py:298(class ServiceWorker) |
| 18 | tests/test_ui_settings_layout.py | 5 | scripts/serial_gui_qt.py | tests/test_ui_settings_layout.py:12-16(try import Workbench)、:19(skipUnless);注意 :8 顶层无守卫 import PySide6 |
| 19 | tests/test_ui_style.py | 8 | scripts/serial_gui_qt.py | tests/test_ui_style.py:16-22(try import Workbench)、:38(skipUnless) |
| 20 | tests/test_ui_tokens.py | 2 | scripts/qt-preview-tokens.json | tests/test_ui_tokens.py:12(json.loads 读 aliases.colors)↔ scripts/qt-preview-tokens.json:30-31 |

合计:20 个文件、172 个 `def test_`(【检索】)。progress/progress.md:24 记录 2026-11-05 实测「全套 171 项测试绿(1 项 powershell 预设失败…)」,171+1=172,与静态计数自洽。

映射补充(【行锚】):

- 桩跨文件复用:FakeSerial(tests/test_serial_service.py:21)被 tests/test_serial_gui.py:19、tests/test_ui_service_controls.py:26 导入;DriftSerial(tests/test_serial_service.py:298)被 tests/test_ui_autobaud.py:19 导入。
- tests/test_shared_serial_bridge.py:17-19 注释自述 sys.path 依赖字母序在前的 test_detect_serial_baud 注入,但 :19 已自带 insert,可独立运行。
- serial_gui_qt.py 共被 12 个测试文件 import:tests/test_serial_gui.py:14、tests/test_ui_detect.py:20-21、tests/test_ui_rerender_find_perf.py:32、tests/test_ui_autobaud.py:14、tests/test_ui_bringup.py:130、tests/test_ui_direct_arrows.py:24、tests/test_ui_open_log.py:21、tests/test_ui_log_noise.py:25、tests/test_ui_style.py:19、tests/test_ui_settings_layout.py:13、tests/test_ui_service_worker.py:24、tests/test_ui_service_controls.py:21。
- serial_client.py / serial_service_client.py 作为驱动或打桩依赖出现在多个文件(归类见 §3.2)。

## 3 缺口清单(无任何测试文件直接覆盖的 scripts/ 模块)

对照范围:scripts/ 枚举 = 14 个 .py + 2 个 .json(【枚举】,与轨1 范围 requirements.md:7 一致;warmup-lane1.md:3 同为 14 个 .py,已自行复核)。逐模块在 tests/*.py 全文检索模块名(【检索】):

### 3.1 零引用(检索 0 命中)

| 模块 | 检索结论 | 间接行使路径(非直接覆盖) |
|---|---|---|
| scripts/serial_protocol.py | 0 命中 | 经 scripts/serial_service.py:18、scripts/serial_client.py:7、scripts/serial_control.py:10 的 import 传递行使 |
| scripts/serial_service_cli.py | 0 命中 | 自身仅 `from serial_service import SerialService`(scripts/serial_service_cli.py:3),启动器无专测 |
| scripts/serial_gui_qt_prototype.py | 0 命中 | scripts/serial_gui_qt.py:30 import 其 Preview 等,Workbench(Preview) 继承于 scripts/serial_gui_qt.py:528;scripts/serial_bringup.py:31 亦引用 |
| scripts/serial_bringup_settings.json | 0 命中 | tests/test_ui_bringup.py:76、:93 的设置回环走临时路径 bringup.json,不触碰该捆绑文件 |

注:serial_service_cli 与 serial_service_client 是两个不同模块,检索时须区分;后者(serial_service_client.py)在 3 个测试文件被引用(tests/test_serial_gui.py:22、tests/test_shared_serial_bridge.py:20、tests/test_ui_service_worker.py:29)。

### 3.2 有引用、但无以之为被测对象的用例

- scripts/serial_common.py:全文唯一引用 tests/test_ui_open_log.py:82(`from serial_common import AnsiLogParser`),仅用于构造断言期望值(:89;定义 scripts/serial_common.py:19);无任何针对其行为的用例。
- scripts/serial_client.py:无专属测试文件;行为断言寄生于 tests/test_serial_service.py(如 :159-174 call 通道死亡重建,注释 :160-163 明言针对 client 自愈),另被 tests/test_serial_gui.py:21、tests/test_ui_service_controls.py:28 作为驱动客户端导入。
- scripts/serial_service_client.py:无专属测试文件;被 tests/test_shared_serial_bridge.py:20 导入并在 :390、:413、:433 打桩其 Client 以测桥侧行为;tests/test_ui_service_worker.py:29 导入其 RemoteError。

### 3.3 windows/ 组件

windows/detect_serial_baud.py、windows/detect_serial_port.py 均有专属测试(映射表 #1、#2),无缺口。

### 3.4 对照共用核心(docs/test-plan.md:29)

共用核心四模块中:serial_commands.py(2 例)、serial_baud_scan.py(11 例)有专属测试文件;serial_protocol.py 零引用、serial_common.py 仅 1 处辅助引用 → 4 个中 2 个无直接用例。

## 4 基线差异

### 4.1 用例数基线(发现 F1)

- docs/test-plan.md:49:「当前基线:101 项全部通过(2026-10-20 本机 offscreen 实测…)」;同段自述上一记录 77 项已过期(并行会话新增测试未同步更新基线)。
- progress/progress.md:24(2026-11-05):「全套 171 项测试绿(1 项 powershell 预设失败为本机 PATH 精简找不到 powershell.exe,环境问题非代码回归)」。
- 本轨静态计数:172(§2)。
- 差异:docs/test-plan.md:49 的 101(2026-10-20)vs progress/progress.md:24 的 171(2026-11-05),落后 70 项;171 绿 + 1 环境失败 = 172,与静态计数自洽。「新增测试未同步基线」的失败模式在 docs/test-plan.md:49 已发生过一次(77→101),本次再现(101→171)。

### 4.2 已知环境差异用例标注

1. tests/test_process_terminal.py:134 `test_powershell_preset_uses_command_dash`:调用 resolve_spec('proc://powershell')(:135);scripts/process_terminal.py:63 依 shutil.which('pwsh'/'powershell') 查找,:64-65 落空即抛 SpecError(fail-closed)。PATH 缺 WindowsPowerShell\v1.0 的机器该用例必失败——progress/progress.md:24 记录其为 2026-11-05 全量唯一失败项,判定「环境问题非代码回归」。对照:scripts/serial_bringup.py:64-66 的 powershell_exe() 以 %SystemRoot% 拼全路径,故 tests/test_ui_bringup.py:107-123 的真实 QProcess powershell 往返不受 PATH 精简影响(与 progress/progress.md:24 仅 1 项失败的记录相符)。
2. tests/test_process_terminal.py:154-156 CmdPresetSmokeTests:`@unittest.skipUnless(os.name == 'nt', 'cmd.exe preset needs Windows')`,拉起真实 cmd.exe,非 Windows 整类跳过。
3. PySide6 依赖(12 个文件,即映射表 #6、#9-#19):10 个采用 try/except ImportError → HAVE_QT + @unittest.skipUnless(HAVE_QT)(如 tests/test_serial_gui.py:12-17、:25),缺库时整类 skip;2 个在模块顶层无守卫 import(tests/test_ui_bringup.py:16、tests/test_ui_settings_layout.py:8),缺库时收集失败而非 skip(warmup-lane2.md:20 仅指认前者,本轨独立复核发现后者同样无守卫)。12 个文件均在模块顶部自设 `QT_QPA_PLATFORM=offscreen`(如 tests/test_serial_gui.py:2;运行约定见 docs/test-plan.md:45)。
4. tests/test_ui_bringup.py 无 os.name 守卫,内嵌 Windows 专属假设:tearDown 用 taskkill 杀进程树(:80)、make_command 断言 bash.exe --login -c(:56-57)、:107-123 真实 powershell 往返。
5. 套件按无硬件设计(fake serial、loop://、offscreen Qt,docs/test-plan.md:35 L0 层);如 tests/test_process_terminal.py:148 的 open_endpoint('loop://') 依赖 pyserial loop:// 协议。

## 5 抽查记录(8 条,均当轮独立回读核验)

| # | 文件 | 核验点 | 锚点 |
|---|---|---|---|
| 1 | tests/test_process_terminal.py | import 的 4 个符号均在被测模块定义 | tests/test_process_terminal.py:11 ↔ scripts/process_terminal.py:25、:49、:78、:252 |
| 2 | tests/test_serial_service.py | SerialService 存在;serial_control 经 main() 直驱 | tests/test_serial_service.py:17、:526-528 ↔ scripts/serial_service.py:61、scripts/serial_control.py:13 |
| 3 | tests/test_ui_bringup.py | 5 个符号均在 serial_bringup.py 定义 | tests/test_ui_bringup.py:18-19 ↔ scripts/serial_bringup.py:89、:96、:103、:118、:135 |
| 4 | tests/test_ui_tokens.py | 被测 JSON 存在且含 aliases.colors | tests/test_ui_tokens.py:12 ↔ scripts/qt-preview-tokens.json:30-31 |
| 5 | tests/test_detect_serial_port.py | importlib 装载 windows 组件;pick_attached_port 定义 | tests/test_detect_serial_port.py:7-11 ↔ windows/detect_serial_port.py:41 |
| 6 | tests/test_ui_detect.py | is_usb_serial/usb_serial_rank 定义于 serial_gui_qt | tests/test_ui_detect.py:21 ↔ scripts/serial_gui_qt.py:514、:522 |
| 7 | tests/ 零引用复核 | serial_protocol、serial_service_cli、serial_gui_qt_prototype、serial_bringup_settings 检索 0 命中;serial_service_client(不同模块)3 处引用 | 【检索】tests/*.py;tests/test_serial_gui.py:22、tests/test_shared_serial_bridge.py:20、tests/test_ui_service_worker.py:29 |
| 8 | 环境差异机制 | powershell 预设 fail-closed 链路 | tests/test_process_terminal.py:134-135 ↔ scripts/process_terminal.py:63-65 |

## 6 结论

**REJECT**

映射本体合格:tests/ 20 个文件全覆盖、172 用例可静态计数、每行映射均有 import/符号锚点、缺口已显式列出(§2、§3),满足 requirements.md:14 对产出本身的要求。但覆盖现状与技能自身文档声称存在实质偏差,按二值判定给 REJECT:

- F1(基线漂移):docs/test-plan.md:49 基线 101(2026-10-20)vs progress/progress.md:24 实测 171 绿(2026-11-05),差 70 项;「新增测试未同步基线」失败模式已两次发生(docs/test-plan.md:49 自述 77→101,本次 101→171)。
- F2(零引用模块):scripts/serial_protocol.py、scripts/serial_service_cli.py、scripts/serial_gui_qt_prototype.py、scripts/serial_bringup_settings.json 在 tests/ 检索 0 命中;docs/test-plan.md:10 声称测试范围含「scripts/ 全部组件」。
- F3(共用核心缺位):docs/test-plan.md:29 四个共用核心模块中,serial_protocol.py(零引用)与 serial_common.py(仅 1 处断言辅助引用,tests/test_ui_open_log.py:82)无直接用例,2/4 缺位。
- F4(缺库行为不一致):缺 PySide6 时 10 个文件整类 skip,但 tests/test_ui_bringup.py:16 与 tests/test_ui_settings_layout.py:8 顶层无守卫 import,收集失败而非 skip。
- 环境差异项(tests/test_process_terminal.py:134,progress/progress.md:24 判「环境问题非代码回归」)仅作标注(§4.2),不计入 REJECT 依据。

整改方向(供决策,本次未改任何文件):同步 docs/test-plan.md:49 基线至当前用例数;为 serial_protocol.py、serial_common.py 补直接用例;为上述 2 个 UI 测试文件补 HAVE_QT 守卫。整改后可复审转 APPROVE。
