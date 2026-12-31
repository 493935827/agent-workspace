# verify-lane1.md · 批次 b-20261106-audit-pipeline · 2026-11-06 · qa-1 独立抽查(report-lane1.md 复核)

## 1 头部

| 项 | 值 |
|---|---|
| 产出文件 | verify-lane1.md(本文件) |
| 批次号 | b-20261106-audit-pipeline |
| 日期 | 2026-11-06 |
| 角色 | qa-1(测试工程师,独立复核,不采信 report-lane1.md 既有结论) |
| 抽查对象 | report-lane1.md(轨1 模块清单) |
| 总判定 | **抽查条目 3/3 PASS;依赖图检查 6 项中 5 PASS、1 FAIL**(边总数计数与图及源码自相矛盾,见 §5.6) |

- 任务依据:contract.md:5(只读硬约束)、contract.md:37-38(锚点格式与独立取证纪律)、requirements.md:12(抽查条目附锚点)。
- 抽样方法(可复现):【枚举】对 report-lane1.md:26-41 清单 16 个条目执行 PowerShell `Get-Random -InputObject <16 文件名> -Count 3 -SetSeed 20261106`,得 **qt-preview-tokens.json、serial_gui_qt_prototype.py、serial_service_client.py**;种子固定,重跑同命令得同样 3 个文件。
- 行数核验方法(规避本机工具坑):【枚举】16 个源文件实测均无 UTF-8 BOM;行尾混合——12 个纯 CRLF(qt-preview-tokens.json、serial_bringup_settings.json、serial_client.py、serial_commands.py、serial_common.py、serial_control.py、serial_gui_qt.py、serial_gui_qt_prototype.py、serial_protocol.py、serial_service.py、serial_service_cli.py、shared_serial_bridge.py,实测 CR 字节数=LF 字节数),4 个纯 LF(process_terminal.py、serial_baud_scan.py、serial_bringup.py、serial_service_client.py,实测 CR=0)。本文件所有行数=LF(0x0A)字节计数(15 个文件以换行结尾故 LF 数=行数;serial_bringup_settings.json 末行无换行,12 LF+1=13 行)。注意:本机 PowerShell Get-Content 对无 BOM UTF-8 会按 ANSI/GBK 误解码,serial_bringup.py 曾被少计 4 行(得 594,乱码特征"鈥?/涓€閿?"即 UTF-8 被 GBK 吞字节),真实 598(§6 附带复核);行数结论一律以 LF 字节计数为准,不受该坑影响。
- 只读声明:本轨未改动、未删除任何既有文件,未运行任何写盘命令;scripts/ 下文件仅在枚举与读取中被触碰;唯一写入为本文件(批次目录内)。

## 2 抽查条目 1:scripts/serial_gui_qt_prototype.py(清单行 report-lane1.md:27)— **PASS**

| 核验点 | 报告声称 | 独立实测 | 判定 |
|---|---|---|---|
| 规模 | 2290 行/112 KB | LF 计数 2290;114667 B=112.0 KiB【枚举】 | PASS |
| 入口 main():2244 | 清单行 :27 | scripts/serial_gui_qt_prototype.py:2244 `def main():`【行锚】 | PASS |
| 入口 `__main__`:2289 | 清单行 :27 | scripts/serial_gui_qt_prototype.py:2289-2290 `if __name__ == '__main__':`【行锚】 | PASS |
| 类名 | 类 Preview:726 | scripts/serial_gui_qt_prototype.py:726 `class Preview(WindowsSnapLayoutWindowMixin, QMainWindow):`【行锚】 | PASS |
| 职责:内存模拟数据的视觉预览 | 清单行 :27 | :1 docstring "Standalone Qt visual preview ... In-memory simulated data only"【行锚】 | PASS |
| 职责:无边框 Qt 界面框架 | 清单行 :27 | :734 `Qt.WindowType.FramelessWindowHint`【行锚】 | PASS |
| 职责:Fluent 2 风格 | 清单行 :27 | :738 运行时加载 token;scripts/qt-preview-tokens.json:3("light from Fluent 2 web tokens")、:5-7(@fluentui/react-theme 9.2.1)【行锚】 | PASS |
| 职责:Workbench 的生产基类 | 清单行 :27 | scripts/serial_gui_qt.py:528 `class Workbench(Preview):`、scripts/serial_gui_qt.py:30 `from serial_gui_qt_prototype import Preview, ...`【行锚】 | PASS |
| 依赖:无脚本内依赖;PySide6 | 清单行 :27 | 【检索】全文件 import 仅标准库(:12-18)与 PySide6(:20-27、:376-381),无 scripts 内模块 | PASS |

## 3 抽查条目 2:scripts/serial_service_client.py(清单行 report-lane1.md:34)— **PASS**

| 核验点 | 报告声称 | 独立实测 | 判定 |
|---|---|---|---|
| 规模 | 155 行/5 KB | LF 计数 155;5439 B=5.3 KiB【枚举】 | PASS |
| 类名 | 类 Client:49 | scripts/serial_service_client.py:49 `class Client:`【行锚】 | PASS |
| 职责:Qt-free 控制客户端 | 清单行 :34 | :1 docstring "Qt-free client for the managed serial service";:7-11 仅标准库 import(json/queue/socket/threading/uuid)【行锚】 | PASS |
| 职责:call/subscribe 双连接 | 清单行 :34 | :50 "Calls are serialized on one socket; events stream on a second connection";call 走主 socket(:67-89),subscribe 另建 event_socket 第二连接(:108-120)【行锚】 | PASS |
| 职责:断线自动重建渠道 | 清单行 :34 | :91-106 `_rebuild_channel`,调用于 :79、:84【行锚】 | PASS |
| 职责:协议为自带副本,非 import | 复制 serial_protocol 的 encode/read_message,:27-46 | :27-31 encode、:34-46 read_message 与 scripts/serial_protocol.py:17-21、:24-36 逐字一致;自带 VERSION(:13)、MAX_MESSAGE(:14)、ActionError(:17-20)、RemoteError(:23);:3-4 docstring "Protocol-compatible with ... serial_protocol.py";【检索】无 import serial_protocol | PASS |

## 4 抽查条目 3:scripts/qt-preview-tokens.json(清单行 report-lane1.md:40)— **PASS**

| 核验点 | 报告声称 | 独立实测 | 判定 |
|---|---|---|---|
| 规模 | 1007 行/34 KB | LF 计数 1007;34609 B=33.8 KiB【枚举】 | PASS |
| 定性 | 数据文件(无代码入口) | 纯 JSON 数据文件(schema_version/source/usage/aliases 结构,scripts/qt-preview-tokens.json:1-35)【行锚】 | PASS |
| 职责:浅色取自 Fluent 2 web token,深色重定基于 VS Code Dark Modern(:2-29) | 清单行 :40 | :3 title "light from Fluent 2 web tokens, dark re-based on VS Code Dark Modern";:4-17 source=@fluentui/react-theme;:18 note;:19-27 darkThemeSource="VS Code Dark Modern"【行锚】 | PASS |
| 职责:唯一事实源 | 清单行 :40 | :29 usage "Consume semantic aliases ... Do not copy resolved values into widgets."【行锚】 | PASS |
| 依赖:被运行时加载 | serial_gui_qt_prototype.py:738(aliases.colors) | scripts/serial_gui_qt_prototype.py:738 `json.loads(Path(__file__).with_name('qt-preview-tokens.json')...)['aliases']['colors']`【行锚】 | PASS |

## 5 依赖图核查(report-lane1.md:43-87)

### 5.1 import 边逐一核验 — **PASS**

【检索】对 scripts/*.py 全量检索 import 语句;另检索 `__import__|importlib` 仅命中注释(scripts/shared_serial_bridge.py:45、:65),无动态导入,静态边穷尽。scripts 内 import 边共 **18 条**,与 report-lane1.md:48-76 图中画出的 18 条边一一对应,锚点全部命中:

| # | 边(导入方→被依赖方) | 图锚点(报告行) | 实测锚点 | 判定 |
|---|---|---|---|---|
| 1 | serial_gui_qt→serial_gui_qt_prototype | report-lane1.md:49(:30) | scripts/serial_gui_qt.py:30 | PASS |
| 2 | serial_gui_qt→serial_common | report-lane1.md:51(:27) | scripts/serial_gui_qt.py:27 | PASS |
| 3 | serial_gui_qt→serial_baud_scan | report-lane1.md:52(:28-29) | scripts/serial_gui_qt.py:28-29 | PASS |
| 4 | serial_gui_qt→serial_service_client | report-lane1.md:53(:31) | scripts/serial_gui_qt.py:31 | PASS |
| 5 | serial_gui_qt→serial_bringup(惰性) | report-lane1.md:54(lazy:1836) | scripts/serial_gui_qt.py:1836 | PASS |
| 6 | serial_bringup→serial_gui_qt_prototype | report-lane1.md:55(:31) | scripts/serial_bringup.py:31 | PASS |
| 7 | serial_bringup→serial_common | report-lane1.md:56(:32) | scripts/serial_bringup.py:32 | PASS |
| 8 | shared_serial_bridge→serial_baud_scan | report-lane1.md:60(:17 顶层) | scripts/shared_serial_bridge.py:17 | PASS |
| 9 | shared_serial_bridge→process_terminal(惰性) | report-lane1.md:61(lazy:40) | scripts/shared_serial_bridge.py:40 | PASS |
| 10 | shared_serial_bridge→serial_service(惰性) | report-lane1.md:62(lazy:49) | scripts/shared_serial_bridge.py:49 | PASS |
| 11 | shared_serial_bridge→serial_service_client(惰性) | report-lane1.md:63(lazy:293) | scripts/shared_serial_bridge.py:293 | PASS |
| 12 | serial_service→serial_protocol | report-lane1.md:66(:18) | scripts/serial_service.py:18 | PASS |
| 13 | serial_service→serial_baud_scan | report-lane1.md:67(:19-20) | scripts/serial_service.py:19-20 | PASS |
| 14 | serial_service_cli→serial_service | report-lane1.md:70(:3) | scripts/serial_service_cli.py:3 | PASS |
| 15 | serial_control→serial_client | report-lane1.md:73(:8) | scripts/serial_control.py:8 | PASS |
| 16 | serial_client→serial_protocol | report-lane1.md:74(:7) | scripts/serial_client.py:7 | PASS |
| 17 | serial_control→serial_commands | report-lane1.md:75(:9) | scripts/serial_control.py:9 | PASS |
| 18 | serial_control→serial_protocol | report-lane1.md:76(:10) | scripts/serial_control.py:10 | PASS |

图节点头声称的入口/规模锚点亦核验属实:serial_gui_qt.py 入口 main():2427(scripts/serial_gui_qt.py:2427)、`__main__`:2440(:2440)、2441 行;shared_serial_bridge.py 入口 main():436(scripts/shared_serial_bridge.py:436)、`__main__`:449(:449)、450 行、子命令 run_bridge:44/run_send:148/run_connect:183/run_autobaud:291(scripts/shared_serial_bridge.py:44、:148、:183、:291)【行锚】。

### 5.2 惰性边定位 — **PASS**

4 条惰性边均为函数/方法体内导入,锚点属实:scripts/shared_serial_bridge.py:40(open_serial 函数内,:37-41)、:49(run_bridge 内,:44-49)、:293(run_autobaud 内,:291-293);scripts/serial_gui_qt.py:1836(show_bringup_console 方法内,:1829-1836)【行锚】。与 report-lane1.md:87、:120 的"4 条惰性边"表述一致。

### 5.3 叶模块声明 — **PASS**

report-lane1.md:78-80 列 7 个叶模块(serial_protocol、serial_commands、serial_common、serial_baud_scan、process_terminal、serial_service_client、serial_gui_qt_prototype)。【检索】实测该 7 文件均无任何 scripts 内 import(仅标准库/外部库);serial_client.py 有 scripts/serial_client.py:7 故非叶,报告未将其列入叶模块,处理正确。

### 5.4 外部库锚点 — **PASS**

report-lane1.md:82-84 声称的锚点全部命中【检索+行锚】:pyserial 5 处(scripts/serial_baud_scan.py:12、scripts/serial_service.py:16-17、scripts/shared_serial_bridge.py:15、scripts/serial_gui_qt.py:18-19、scripts/process_terminal.py:256——后者位于 open_endpoint 内,scripts/process_terminal.py:252-256);PySide6 3 处(scripts/serial_gui_qt.py:20-25、scripts/serial_gui_qt_prototype.py:20-27、scripts/serial_bringup.py:26-29)。

### 5.5 §2.1 表与 §2.2 图交叉一致 — **PASS**

report-lane1.md:26-41 各行"关键依赖"列与 §2.2 图逐模块比对无矛盾;2 条数据文件边(⇢)亦属实:serial_gui_qt_prototype⇢qt-preview-tokens.json(scripts/serial_gui_qt_prototype.py:738 读);serial_bringup⇢serial_bringup_settings.json(scripts/serial_bringup.py:145-146 定位 app_dir() 下同名文件,:560 读、:595-596 写,"读写"属实)【行锚】。

### 5.6 边总数计数 — **FAIL**

- 报告声称(report-lane1.md:87):"依赖图共 **13 条**脚本内 import 边,其中 4 条为惰性边"。
- 独立实测:源码 scripts 内 import 边共 **18 条**(14 条顶层 + 4 条惰性,逐条列表见 §5.1);且 report-lane1.md 自身的依赖图(:48-76)恰好画出这 **18 条**边(5.1 表 18 行与图 18 条边一一对应)。
- 判定:**FAIL**——13 ≠ 18,该计数与报告自己的图以及源码均矛盾,属报告内自相矛盾。
- 附注:"其中 4 条为惰性边"子句及其锚点正确(§5.2);错误仅限边总数"13"。建议 lane1-eng 将 report-lane1.md:87 修正为"18 条(14 顶层 + 4 惰性)"。

## 6 附带复核(抽样范围外的旁证,不计入 3 条抽查)

- report-lane1.md:111(§3 条目 11)称 14 个 .py 行数复核一致。【枚举】本轮以 LF 字节计数独立复核全部 16 个源文件:2441/2290/1067/598/450/257/252/189/155/118/76/71/60/7(.py)+ 1007/13(.json),与 report-lane1.md:26-41 规模列全部一致 → **PASS**。其中 scripts/serial_bringup.py=598 与报告一致(本机 Get-Content 误解码曾得 594,见 §1 方法学,系测量工具假象而非报告错误)。

## 7 结论

1. 随机抽查 3 个文件职责条目(qt-preview-tokens.json、serial_gui_qt_prototype.py、serial_service_client.py,种子 20261106):**3/3 PASS**——行数、类名/入口行锚、职责描述、依赖列全部与实际文件一致。
2. 依赖图检查:**6 项中 5 项 PASS、1 项 FAIL**。唯一 FAIL 为 report-lane1.md:87 的边总数计数(称 13,实际 18;报告自己的图已画全 18 条),属报告内自相矛盾;图本身的边集合、全部边锚点、叶模块、外部库、数据文件边经逐条核验均属实。
3. 处置建议:修正 report-lane1.md:87 的"13 条"为"18 条(14 顶层+4 惰性)"即可消除该矛盾;本次抽查未发现其他事实错误,report-lane1.md 的 APPROVE 结论所依据的锚点事实未被动摇,是否维持 APPROVE 由 lane-lead 裁定。
