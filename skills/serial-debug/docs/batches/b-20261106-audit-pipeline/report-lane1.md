# report-lane1.md · 批次 b-20261106-audit-pipeline · 2026-11-06 · 轨1 模块清单(lane1-eng)· 结论:APPROVE

## 1 头部

| 项 | 值 |
|---|---|
| 产出文件 | report-lane1.md(本文件) |
| 批次号 | b-20261106-audit-pipeline |
| 日期 | 2026-11-06 |
| 轨名 | 轨1 scripts/ 模块清单(lane1-eng,实现轨) |
| 结论 | **APPROVE**(判定依据见 §5) |

- 任务依据:contract.md:17-19(轨1 产出规格)、requirements.md:7(范围=scripts/ 全部 .py/.json 的职责/入口/依赖)、requirements.md:13(验收标准)。
- 线索来源:warmup-lane1.md 全文仅作线索,本报告每条事实均已当轮独立回读原文件补锚(contract.md:38 独立取证纪律)。
- 只读声明:本轨未改动、未删除、未运行任何写盘命令;scripts/ 下 22 个文件(14 .py + 2 .json + 14 .pyc)仅在枚举与读取中被触碰。
- 锚点约定:相对 serial-debug 根(如 scripts/serial_protocol.py:17);本批目录内文件相对本目录(如 warmup-lane1.md:9)。

## 2 模块清单表

### 2.1 清单(与 scripts/ 枚举全量一致)

枚举结果【枚举】:scripts/ 递归共 22 个文件 = 14 个 .py + 2 个 .json + `__pycache__/` 下 14 个 .pyc;.ps1 为 0 个(warmup-lane1.md:3 称"14 个 .py、0 个 .ps1",独立枚举一致)。.json 按 requirements.md:7 纳入清单;.pyc 为 Python 编译产物,非源码,不入清单(见发现 4)。14 个 .py 合计 8031 行,行数已逐文件独立复核,与 warmup-lane1.md:9-22 全部一致。

| 文件 | 规模 | 入口 | 职责(一句话) | 关键依赖 |
|---|---|---|---|---|
| scripts/serial_gui_qt.py | 2441 行/116 KB | main():2427、`__main__`:2440;类 Workbench(Preview):528、SerialWorker:161、ServiceWorker:298、ServiceStopWorker:472 | Qt 串口工作台(真实 I/O):直连串口与服务托管两种会话,含日志/宏/告警/自动波特率/bring-up 入口 | serial_common(:27)、serial_baud_scan(:28-29)、serial_gui_qt_prototype(:30)、serial_service_client(:31);惰性 serial_bringup(:1836);PySide6、pyserial |
| scripts/serial_gui_qt_prototype.py | 2290 行/112 KB | main():2244、`__main__`:2289;类 Preview:726 | Fluent 2 风格无边框 Qt 界面框架+内存模拟数据的视觉预览,同时是 Workbench 的生产基类 | 无脚本内依赖;PySide6;运行时读数据文件 qt-preview-tokens.json(:738) |
| scripts/serial_service.py | 1067 行/52 KB | 类 SerialService:61 | 共享端口托管服务:独占物理 COM,raw 8888 + 控制 8889 双 TCP 通道,agent 租约、事件流、日志与在线波特率重扫 | serial_protocol(:18)、serial_baud_scan(:19-20);pyserial(:16-17) |
| scripts/serial_bringup.py | 598 行/26 KB | 类 BringupDialog(QDialog):135 | ATOM02 bring-up 非模态对话框:组装参数、经 QProcess 封装外部 PS 脚本(编译/烧写/SRAM 重载/起桥)并流式显示输出 | serial_gui_qt_prototype(:31)、serial_common(:32);PySide6;读写数据文件 serial_bringup_settings.json(:146) |
| scripts/shared_serial_bridge.py | 450 行/19 KB | main():436、`__main__`:449;子命令 run_bridge:44、run_send:148、run_connect:183、run_autobaud:291 | 串口共享桥 CLI:起桥(委托 SerialService)、终端接入、发码、在线波特率检测四个子命令 | 顶层 serial_baud_scan(:17);惰性 process_terminal(:40)、serial_service(:49)、serial_service_client(:293);pyserial(:15) |
| scripts/process_terminal.py | 257 行/9 KB | open_endpoint:252、resolve_spec:49、split_args:29;类 ProcessTerminal:78、SpecError:25 | proc:// 进程终端适配:把本地子进程(cmd/PowerShell/python)包装成 pyserial 鸭子类型设备供桥使用,含行规整与回显钩子 | 无脚本内依赖;open_endpoint 内惰性 import pyserial(:256) |
| scripts/serial_common.py | 252 行/10 KB | app_dir:8、parse_macro_line:229;类 AnsiLogParser:19、AlertMonitor:162 | UI 无关公共规则:ANSI SGR 增量解析、一次性条件告警、宏行文法(port/delay)、用户数据目录定位 | 无(仅标准库,:2-5) |
| scripts/serial_baud_scan.py | 189 行/7 KB | scan_open_device:126、rank_samples:68、score_sample:50、readability:36 | 波特率评分与在线重扫:可读率打分+候选扫描+漂移监视常量,离线检测器与桥/GUI 共用同一套规则 | 无脚本内依赖;pyserial(:12) |
| scripts/serial_service_client.py | 155 行/5 KB | 类 Client:49 | 服务端 Qt-free 控制客户端:call/subscribe 双连接、断线自动重建渠道(协议实现为自带副本,非 import) | 无脚本内依赖(复制 serial_protocol 的 encode/read_message,:27-46) |
| scripts/serial_client.py | 118 行/4 KB | 类 Client:14、RemoteError:10 | 控制通道 Qt-free 客户端:序列化调用+独立事件订阅连接,渠道死亡时重建而非重发 | serial_protocol(:7) |
| scripts/serial_control.py | 71 行/4 KB | main():13、`__main__`:70 | 机读 CLI 入口:把 action/参数发往控制端口并输出 JSON 结果,支持租约/身份校验/发送等待 | serial_client(:8)、serial_commands(:9)、serial_protocol(:10) |
| scripts/serial_commands.py | 76 行/3 KB | parse_command:16、format_command:26;类 StreamBuffer:30 | 命令文法(action+可选 JSON 对象,HELP 文档:6-13)与有界字节流缓冲的文本/十六进制渲染 | 无(仅标准库,:2-4) |
| scripts/serial_protocol.py | 60 行/2 KB | encode:17、read_message:24、payload:39;类 ActionError:11 | 换行分界 JSON 协议 v1:单条消息 256 KiB/载荷 64 KiB 上限,hex/base64/编码+换行载荷编码 | 无(仅标准库,:2-4) |
| scripts/serial_service_cli.py | 7 行/575 B | 顶层直接执行(:4-7,无 main/`__main__` 守卫) | 服务最简启动器:解析 --port/--baud/--tcp/--control/--log 启动 SerialService 并阻塞等待 | serial_service(:3) |
| scripts/qt-preview-tokens.json | 1007 行/34 KB | 数据文件(无代码入口) | Qt 主题语义色 token 唯一事实源:浅色取自 Fluent 2 web token,深色重定基于 VS Code Dark Modern(:2-29) | 被 serial_gui_qt_prototype.py:738 运行时加载(`aliases.colors`) |
| scripts/serial_bringup_settings.json | 13 行/353 B | 数据文件(无代码入口) | bring-up 对话框持久化设置(repo/image/flash/mode 等,含本机绝对路径 :2、:4) | 被 serial_bringup.py:146 读写(app_dir() 下同名文件) |

### 2.2 模块间依赖关系文本图(谁 import 谁)

箭头 `→` = "import(箭头方向为被依赖方)";`⇢` = 运行时读写数据文件;`(lazy)` = 函数内惰性导入。

```text
serial_gui_qt.py(2441 行,GUI 工作台,入口 :2427)
 ├→ serial_gui_qt_prototype.py(:30,Preview/icon/parse_hex/row/set_role)
 │     ⇢ qt-preview-tokens.json(prototype:738 读 aliases.colors)
 ├→ serial_common.py(:27)
 ├→ serial_baud_scan.py(:28-29)
 ├→ serial_service_client.py(:31)
 └→ (lazy:1836) serial_bringup.py
        ├→ serial_gui_qt_prototype.py(:31)
        ├→ serial_common.py(:32)
        └⇢ serial_bringup_settings.json(serial_bringup.py:146 读写)

shared_serial_bridge.py(450 行,桥 CLI,入口 :436)
 ├→ serial_baud_scan.py(:17,顶层)
 ├→ (lazy:40) process_terminal.py(open_serial→open_endpoint)
 ├→ (lazy:49) serial_service.py(run_bridge)
 └→ (lazy:293) serial_service_client.py(run_autobaud)

serial_service.py(1067 行,共享服务)
 ├→ serial_protocol.py(:18)
 └→ serial_baud_scan.py(:19-20)

serial_service_cli.py(7 行,启动器)
 └→ serial_service.py(:3)

serial_control.py(71 行,机读 CLI)
 ├→ serial_client.py(:8)
 │     └→ serial_protocol.py(serial_client.py:7)
 ├→ serial_commands.py(:9)
 └→ serial_protocol.py(:10)

叶模块(不 import 任何 scripts 内模块,仅标准库/外部库):
 serial_protocol.py、serial_commands.py、serial_common.py、serial_baud_scan.py、
 process_terminal.py、serial_service_client.py、serial_gui_qt_prototype.py

外部库依赖:pyserial(serial_baud_scan.py:12、serial_service.py:16-17、
 shared_serial_bridge.py:15、serial_gui_qt.py:18-19、process_terminal.py:256);
 PySide6(serial_gui_qt.py:20-25、serial_gui_qt_prototype.py:20-27、serial_bringup.py:26-29)
```

要点:依赖图共 13 条脚本内 import 边,其中 4 条为惰性边(scripts/shared_serial_bridge.py:40、:49、:293;scripts/serial_gui_qt.py:1836)——只看顶层 import 的静态分析会漏掉这 4 条边。

### 2.3 无 docstring 文件清单

- 14 个 .py 中,**仅 scripts/serial_service_cli.py 无模块 docstring**(首行为 shebang :1,随后即 import,全文件 7 行无三引号字符串,【行锚】scripts/serial_service_cli.py:1-7)。
- 其余 13 个 .py 均有模块 docstring:serial_gui_qt.py:1、serial_gui_qt_prototype.py:1-9、serial_service.py:1、serial_bringup.py:1-15、shared_serial_bridge.py:2、process_terminal.py:2-10、serial_common.py:1、serial_baud_scan.py:1-7、serial_service_client.py:1-6、serial_client.py:1、serial_control.py:2、serial_commands.py:1、serial_protocol.py:1。
- 2 个 .json 为数据文件,docstring 概念不适用。

## 3 抽查记录

每条 = 文件|核验点|锚点;warmup 线索逐条回读原文件核实。

| # | 文件 | 核验点 | 锚点 |
|---|---|---|---|
| 1 | scripts/serial_protocol.py | 四核心职责之一:docs/test-plan.md:29 称"VERSION=1、单条消息上限 256 KiB、载荷 64 KiB、二进制 base64"——源码逐项一致 | scripts/serial_protocol.py:6(VERSION=1)、:7(MAX_MESSAGE=262144)、:8(MAX_PAYLOAD=65536)、:48-49(base64 解码)、:58-59(64 KiB 检查) |
| 2 | scripts/serial_commands.py | 四核心职责之二:命令文法+流缓冲(HELP 清单、parse_command、有界 StreamBuffer) | scripts/serial_commands.py:6-13(HELP)、:16(parse_command)、:30-51(StreamBuffer,容量 262144) |
| 3 | scripts/serial_common.py | 四核心职责之三:ANSI/告警/宏规则与 UI 无关 | scripts/serial_common.py:19(AnsiLogParser)、:162(AlertMonitor)、:229(parse_macro_line)、:8(app_dir) |
| 4 | scripts/serial_baud_scan.py | 四核心职责之四:离线/在线共用评分(docstring 自述离线检测器与桥共用,且被 service/bridge/gui 三方 import) | scripts/serial_baud_scan.py:1-7(docstring)、:50(score_sample)、:126(scan_open_device);scripts/serial_service.py:19-20;scripts/shared_serial_bridge.py:17;scripts/serial_gui_qt.py:28-29 |
| 5 | scripts/serial_gui_qt.py | warmup-lane1.md:26 称"prototype 实为生产基类":Workbench 确实继承 Preview | scripts/serial_gui_qt.py:528(class Workbench(Preview))、:30(Preview 导入自 prototype) |
| 6 | scripts/serial_service_client.py | warmup-lane1.md:27 称"复制而非复用 serial_protocol":encode/read_message 逐字复制,且自带 ActionError/VERSION/MAX_MESSAGE | scripts/serial_service_client.py:27-46 vs scripts/serial_protocol.py:17-36;scripts/serial_service_client.py:13、:14、:17 |
| 7 | scripts/serial_bringup.py | warmup-lane1.md:28 称"硬编码本机绝对路径":4 个机器相关常量 + 注释自认 | scripts/serial_bringup.py:34(注释"machine-specific defaults 换机器改这里")、:35(DEFAULT_REPO=C:\QUAN\Code\ATOM02_ate)、:36(CYGBASH)、:37(TOOLCHAIN_CYG)、:38(DIE_BRINGUP_WIN) |
| 8 | scripts/shared_serial_bridge.py | 桥的三个子命令实际委托关系:起桥=SerialService、autobaud=控制客户端、proc://=process_terminal(均为惰性导入) | scripts/shared_serial_bridge.py:40、:49、:293;:44(run_bridge)、:291(run_autobaud) |
| 9 | scripts/serial_gui_qt_prototype.py | prototype 运行时加载设计 token 数据文件(而非仅静态预览) | scripts/serial_gui_qt_prototype.py:738(json.loads qt-preview-tokens.json 取 aliases.colors) |
| 10 | scripts/serial_service_cli.py | 无 docstring、无 `__main__` 守卫、顶层直接执行 | scripts/serial_service_cli.py:1-7 |
| 11 | 全部 14 个 .py | 行数独立复核:与 warmup-lane1.md:9-22 清单逐文件一致(2441/2290/1067/598/450/257/252/189/155/118/76/71/60/7) | 【枚举】本轮 Get-Content 逐文件计数;warmup-lane1.md:9-22 |

## 4 发现与风险

1. **文件名与职责不符**:`serial_gui_qt_prototype.py` 名为"原型/预览"(docstring 自述"visual preview ... simulated data only",scripts/serial_gui_qt_prototype.py:1),实际是生产 UI 基类——Workbench 继承其 Preview(scripts/serial_gui_qt.py:528),主题 token、无边框窗口、组件工厂均在此文件(scripts/serial_gui_qt_prototype.py:726、:738)。两 GUI 文件合计 4731 行,占 scripts/ .py 总量 8031 行的约 59%(约六成,与 warmup-lane1.md:26 一致),审计与维护入口易被文件名误导。
2. **协议双实现漂移风险**:`serial_service_client.py:27-46` 复制 `serial_protocol.py:17-36` 的 encode/read_message,并自带 ActionError/VERSION/MAX_MESSAGE(scripts/serial_service_client.py:13-14、:17-20);其 docstring 自述"Protocol-compatible with ... serial_protocol.py"(scripts/serial_service_client.py:3-4)。协议任何改动须同步两处,漏改即静默漂移。
3. **环境硬耦合**:`serial_bringup.py` 顶部 4 个本机绝对路径(仓库/Cygwin 工具链/die-bringup 目录,scripts/serial_bringup.py:35-38),跨机不可用;持久化设置 `serial_bringup_settings.json` 亦含本机路径(scripts/serial_bringup_settings.json:2、:4)。注释已自认"换机器改这里"(scripts/serial_bringup.py:34),属已知设计取舍而非缺陷。
4. **scripts/ 混入非源码产物**:`__pycache__/` 下 14 个 .pyc 为编译产物;`serial_bringup_settings.json` 为运行期用户设置(源码运行时 app_dir()=scripts/,由 scripts/serial_bringup.py:146 写入)。枚举、打包、git 管理时须与源码区分(Windows exe 打包已单独携带 qt-preview-tokens.json,windows/build_exe.cmd:14)。
5. **顶层副作用**:`serial_service_cli.py` 无 `__main__` 守卫,被 import 即启动服务并阻塞(scripts/serial_service_cli.py:4-7);作为"最简启动器"可用,但不可被安全导入。
6. **依赖图含 4 条惰性边**:scripts/shared_serial_bridge.py:40、:49、:293 与 scripts/serial_gui_qt.py:1836。任何只解析顶层 import 的依赖分析/打包工具都会漏边;本报告 §2.2 已全部纳入。

## 5 结论

**APPROVE**

判定依据(对照 requirements.md:13 逐项):

1. 清单与 scripts/ 枚举全量一致:16 个源文件(14 .py + 2 .json)全部在列,.pyc/.ps1 情况显式说明【枚举】。
2. 每条含职责:§2.1 表 16 行均有一句话职责,均附入口与行内锚点。
3. 抽查 ≥5 条带锚点:§3 共 11 条,含对 warmup-lane1.md:26-28 三条风险注记的逐条独立复核。
4. docs/test-plan.md:29 四个共用核心模块均在列且职责与源码一致:serial_protocol(scripts/serial_protocol.py:6-8、:48-49)、serial_commands(scripts/serial_commands.py:6-13、:16、:30)、serial_common(scripts/serial_common.py:19、:162、:229)、serial_baud_scan(scripts/serial_baud_scan.py:1-7、:50、:126),详见 §3 抽查 1-4。

§4 六项发现均为风险记录(命名误导/复制实现/环境耦合/目录混入/顶层副作用/惰性导入),不构成 requirements.md:13 验收标准的阻断项,故轨1 结论为 APPROVE。
