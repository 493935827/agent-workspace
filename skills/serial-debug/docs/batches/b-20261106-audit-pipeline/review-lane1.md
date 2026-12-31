# review-lane1.md · 批次 b-20261106-audit-pipeline · 2026-11-06 · reviewer-a 独立取证评审(report-lane1.md)· 结论:APPROVE

## 1 头部

| 项 | 值 |
|---|---|
| 产出文件 | review-lane1.md(本文件) |
| 批次号 | b-20261106-audit-pipeline |
| 日期 | 2026-11-06 |
| 角色 | reviewer-a(评审员;评审对象 report-lane1.md 由 lane1-eng 产出,评审员 ≠ 实现者) |
| 评审对象 | report-lane1.md(轨1 scripts/ 模块清单;其自报结论为 APPROVE,report-lane1.md:11) |
| 结论 | **APPROVE**(附 2 项强制修正,见 §5;理由见 §6) |

- 任务依据:contract.md:8-12(只读、UTF-8 无 BOM、二值结论、锚点纪律)、contract.md:36-40(证据纪律与回读)、requirements.md:12-13(通用与轨1 验收标准)。
- 取样纪律(为何是这 3 条):verify-lane1.md 的抽查对象为 qt-preview-tokens.json、serial_gui_qt_prototype.py、serial_service_client.py(verify-lane1.md:15),另做依赖图与行数核查(verify-lane1.md:54-108);本文自选 3 条与之互不重叠、补 verify 盲区——A. scripts/serial_protocol.py、C. scripts/serial_commands.py(test-plan.md:29 四个共用核心模块中 verify 一个未抽,requirements.md:13 第 4 项此前仅有报告自证)、B. scripts/serial_bringup.py + scripts/serial_bringup_settings.json(报告 §4 发现 3 的机器耦合证据链)。
- 独立性声明:本文全部事实为当轮亲自读取/枚举/检索所得(contract.md:38);verify-lane1.md 的结论不作为本文事实来源,仅在交叉印证处显式标注。
- 只读声明:本轨未改动、未删除任何既有文件,未运行任何写盘命令;scripts/、windows/、docs/ 下文件仅在枚举、读取、检索中被触碰;唯一写入为本文件(批次目录内)。
- 锚点约定:同 report-lane1.md:16——仓库文件相对 serial-debug 根(如 scripts/serial_protocol.py:6),本批目录内文件相对本目录(如 verify-lane1.md:15)。

## 2 独立取证 3 条(与 verify 抽查不同;3/3 PASS)

### 2.1 条目 A:scripts/serial_protocol.py(核 report-lane1.md:101 §3 条目 1 + 清单行 report-lane1.md:38)— **PASS**

| 核验点 | 报告声称 | 独立实测 | 判定 |
|---|---|---|---|
| VERSION=1 | scripts/serial_protocol.py:6 | :6 `VERSION = 1`【行锚】 | PASS |
| 单条消息上限 256 KiB | :7,encode 处检查 | :7 `MAX_MESSAGE = 262144`;:19-20 超限抛 ActionError('too_large', 'Message exceeds 256 KiB')【行锚】 | PASS |
| 载荷上限 64 KiB | :8,:58-59 检查 | :8 `MAX_PAYLOAD = 65536`;:58-59 超限抛 'Send exceeds 64 KiB'【行锚】 | PASS |
| 二进制 base64 | :48-49 | :48-49 format=='base64' 时 base64.b64decode(data, validate=True)【行锚】 | PASS |
| hex/编码+换行载荷 | 清单行 :38 | :44-47(send.hex 校验字节对后 bytes.fromhex)、:51-55(utf-8/ascii 编码 + newline cr/lf/crlf 追加)【行锚】 | PASS |
| 入口锚点 | encode:17、read_message:24、payload:39、ActionError:11 | 逐一命中【行锚】 | PASS |
| 引文一致 | docs/test-plan.md:29 称"VERSION=1,单条消息上限 256 KiB、载荷 64 KiB、二进制 base64" | docs/test-plan.md:29 原文逐字一致,且同句列出全部四个共用核心模块【行锚】 | PASS |
| 依赖"仅标准库" | :2-4 | :2-4 import base64/json/re,无其他 import【行锚】 | PASS |

### 2.2 条目 B:scripts/serial_bringup.py + scripts/serial_bringup_settings.json(核 report-lane1.md:107 §3 条目 7 + 清单行 :29/:41 + §4 发现 3 report-lane1.md:117)— **PASS**

| 核验点 | 报告声称 | 独立实测 | 判定 |
|---|---|---|---|
| 机器耦合注释 | serial_bringup.py:34 | :34 `# ---------- machine-specific defaults (换机器改这里,与 bringup_gui.ps1 保持一致) ----------`【行锚】 | PASS |
| 4 个本机常量 | :35-38 | :35 DEFAULT_REPO=r"C:\QUAN\Code\ATOM02_ate"、:36 CYGBASH=C:\Andestech\AndeSight_STD_v532\cygwin\bin\bash.exe、:37 TOOLCHAIN_CYG=/cygdrive/c/Andestech\AndeSight_STD_v532\toolchains\…、:38 DIE_BRINGUP_WIN=C:\Users\E0465\.agents\skills\die-bringup\windows【行锚】 | PASS |
| settings 本机路径 | serial_bringup_settings.json:2、:4 | :2 "repo"="C:\QUAN\Code\ATOM02_ate";:4 "flash"="C:\QUAN\Code\ATOM02_ate\ICON_DIE\validation\c\bin_header\atom_io_flash_hdr_20261022.bin";全文件 13 行【行锚】 | PASS |
| 类入口 | BringupDialog(QDialog):135 | :135 `class BringupDialog(QDialog):`;:142 setModal(False)(非模态)【行锚】 | PASS |
| 依赖锚点 | serial_gui_qt_prototype(:31)、serial_common(:32)、PySide6(:26-29) | :31 `from serial_gui_qt_prototype import button, label, row, set_role`;:32 `from serial_common import app_dir`;:26-29 PySide6 QtCore/QtGui/QtWidgets【行锚】 | PASS |
| settings 读写定位 | serial_bringup.py:146 | :145-146 `app_dir() / "serial_bringup_settings.json"`【行锚】 | PASS |
| 职责描述 | 组装参数、经 QProcess 封装外部 PS 脚本(编译/烧写/SRAM 重载/起桥)并流式显示输出 | docstring :1-15:非模态 bring-up 控制台、"spawns hidden QProcesses and streams their output"、SRAM 重载→recover_icon_sram.ps1(:7)、烧写→burn_flash.ps1(:8)、编译(:9-10)、起桥→serial_console.ps1(:11);QProcess import :26【行锚】 | PASS |

### 2.3 条目 C:scripts/serial_commands.py(核 report-lane1.md:102 §3 条目 2 + 清单行 :37)— **PASS**

| 核验点 | 报告声称 | 独立实测 | 判定 |
|---|---|---|---|
| HELP 文档 | :6-13 | :6-13 三引号 HELP 常量,含动作清单与文法说明(:12 "Grammar: action followed by an optional JSON object")【行锚】 | PASS |
| parse_command | :16 | :16 `def parse_command(text):`;:17-23 拆 action + 可选 JSON 对象,非 dict 报错【行锚】 | PASS |
| format_command | :26 | :26 `def format_command(action, params)`【行锚】 | PASS |
| StreamBuffer 有界缓冲 | :30-51,容量 262144 | :30 `class StreamBuffer:`;:31 capacity=262144;:39-51 append 增量解码 + 超限淘汰旧块(:44-50)【行锚】 | PASS |
| 文本/十六进制渲染 | 清单行 :37 | :58-76 render(mode='text'/'hex');:69-70 hex 大写空格分隔;:71-73 文本按方向分组解码【行锚】 | PASS |
| 依赖"仅标准库" | :2-4 | :2-4 import codecs/collections.deque/json【行锚】 | PASS |
| test-plan 引用 | docs/test-plan.md:29 列为共用核心 | docs/test-plan.md:29 原文含 serial_commands.py【行锚】 | PASS |

## 3 范围外附加独立复核(不计入 3 条抽查,用于判定)

### 3.1 枚举总数 — **FAIL(本文新发现,verify 未覆盖)**

- 报告声称:report-lane1.md:15 "scripts/ 下 22 个文件(14 .py + 2 .json + 14 .pyc)";report-lane1.md:22 "scripts/ 递归共 22 个文件 = 14 个 .py + 2 个 .json + `__pycache__/` 下 14 个 .pyc"。
- 独立实测:【枚举】scripts/ 递归共 **30** 个文件 = 14 .py + 2 .json + 14 .pyc(`__pycache__/` 下,均为 cpython-310);.ps1 为 0。组件三项计数与报告一致;总数 14+2+14=30,与报告写的"22"矛盾。
- 判定:**FAIL**——"22"同时与报告自身组件加和(30)及实测(30)矛盾,错在总数、不在组件数;warmup-lane1.md:3 仅称"14 个 .py、0 个 .ps1"未给总数,该数字来源无法追溯,属无锚点计数。
- 影响面:仅 report-lane1.md:15(只读声明)与 :22(§2.1 引言)两处汇总句;16 个源文件清单(=14 .py + 2 .json)与实测全量一致,requirements.md:13"清单与 scripts/ 枚举全量一致"不受影响;报告其余聚合数(14 .py 合计 8031 行、两 GUI 合计 4731 行、约 59%)经本文独立加和复核均正确。

### 3.2 import 边总数(独立复核 verify-lane1.md §5.6 的 FAIL,结论一致)

- 报告声称:report-lane1.md:87 "依赖图共 13 条脚本内 import 边,其中 4 条为惰性边"。
- 独立实测:【检索】以 `^\s*(from|import)\s+(serial_|shared_|process_)` 全量检索 scripts/*.py(scripts 内 14 个模块名均以 serial_/shared_/process_ 开头,模式穷尽;另检索 `__import__|importlib` 仅命中注释 shared_serial_bridge.py:45、:65,无动态导入),命中 **18** 处:serial_control.py:8/:9/:10、serial_bringup.py:31/:32、serial_client.py:7、serial_gui_qt.py:27/:28/:30/:31/:1836、serial_service.py:18/:19、shared_serial_bridge.py:17/:40/:49/:293、serial_service_cli.py:3;其中惰性边 4 条(shared_serial_bridge.py:40、:49、:293 与 serial_gui_qt.py:1836),顶层 14 条。
- 判定:**FAIL(复核确认)**——13 ≠ 18;报告自身依赖图(report-lane1.md:48-76)恰好画出 18 条边且逐条与源码一致,错误仅在 :87 的总数;"其中 4 条为惰性边"子句正确。

### 3.3 其他锚点旁证 — PASS

- windows/build_exe.cmd:14(report-lane1.md:118 §4 发现 4 引用):实测 :14 `--add-data "scripts\qt-preview-tokens.json;."`,exe 打包确携带该 token 文件【行锚】。
- 清单规模列:【枚举】16 个源文件字节数实测与 report-lane1.md:26-41 全部一致(serial_gui_qt.py 118784 B、serial_gui_qt_prototype.py 114667 B、serial_service.py 53778 B、serial_bringup.py 26526 B、shared_serial_bridge.py 19106 B、process_terminal.py 9623 B、serial_common.py 10373 B、serial_baud_scan.py 7187 B、serial_service_client.py 5439 B、serial_client.py 4343 B、serial_control.py 4055 B、serial_commands.py 3056 B、serial_protocol.py 2271 B、serial_service_cli.py 575 B、qt-preview-tokens.json 34609 B、serial_bringup_settings.json 353 B);行数方面,本文亲读 12 个 .py 及 serial_bringup_settings.json 时取得的文件总行数(7/60/71/76/118/189/252/257/450/598/1067/2441 + 13)与报告规模列一致,serial_gui_qt_prototype.py/serial_service_client.py/qt-preview-tokens.json 三者与 verify-lane1.md:23、:37、:48 实测交叉印证一致。
- 入口锚点亲证:【检索】main()/`__main__` 八处(serial_gui_qt.py:2427/:2440、serial_gui_qt_prototype.py:2244/:2289、shared_serial_bridge.py:436/:449、serial_control.py:13/:70)与桥四子命令(shared_serial_bridge.py:44/:148/:183/:291)全部命中。

## 4 完整性评审(职责描述是否会误导新人)

对 report-lane1.md:26-41 全部 16 行职责描述逐行核对(verify 抽中的 3 行亦有本文独立证据或显式交叉印证):

| 清单行 | 职责描述要点 | 独立证据(锚点) | 误导性 |
|---|---|---|---|
| :26 serial_gui_qt.py | 真实 I/O 工作台;直连+服务托管两种会话;日志/宏/告警/自动波特率/bring-up 入口 | scripts/serial_gui_qt.py:1("Real I/O; the visual demo remains a separate entry point");类 SerialWorker:161/ServiceWorker:298/ServiceStopWorker:472/Workbench(Preview):528、main():2427/:2440【检索】;:27(告警/宏/日志解析)、:28-29(自动波特率)、:1836(bring-up)【行锚】;docs/test-plan.md:25(直连会话/服务会话) | 无误导 |
| :27 serial_gui_qt_prototype.py | 视觉预览 + 生产基类(双角色明示) | serial_gui_qt.py:30、:528(Workbench 继承 Preview,本文 §3.2 检索);main():2244/:2289(本文 §3.3);描述明示"同时是 Workbench 的生产基类",报告 §4 发现 1(report-lane1.md:115)再警示文件名误导 | 无误导(陷阱已披露) |
| :28 serial_service.py | 独占物理 COM;raw 8888 + 控制 8889;agent 租约/事件流/日志/在线重扫 | scripts/serial_service.py:1("Shared physical port owner and its local raw/control TCP transports")、:61(class)、:62-63(tcp=8888/control=8889)、:84-85/:337/:363-372(租约)、:76(subscribers 事件流)、:285(log_path 日志)、:29-33+:19-20(在线波特率重扫)、:16-17(pyserial)【行锚】 | 无误导 |
| :29 serial_bringup.py | 非模态对话框;QProcess 封装外部 PS 脚本 | 见 §2.2 条目 B(docstring :1-15、:135、:26) | 无误导 |
| :30 shared_serial_bridge.py | 四子命令:起桥/终端接入/发码/在线波特率 | scripts/shared_serial_bridge.py:2(docstring)、:44/:148/:183/:291(四子命令,本文 §3.3 检索)、:49(起桥委托 SerialService)、:37-41(proc:// 终端接入)、:17(serial_baud_scan)【行锚+检索】 | 无误导 |
| :31 process_terminal.py | proc:// 适配;子进程包装为 pyserial 鸭子类型设备;行规整+回显钩子 | scripts/process_terminal.py:2-10(docstring 自述 "Line discipline … echo_hook");SpecError:25/split_args:29/resolve_spec:49/ProcessTerminal:78/open_endpoint:252【检索】 | 无误导 |
| :32 serial_common.py | UI 无关;ANSI/告警/宏/用户数据目录 | scripts/serial_common.py:1("UI-independent … shared by Tk and Qt");app_dir:8/AnsiLogParser:19/AlertMonitor:162/parse_macro_line:229【检索】;:2-5 仅标准库【行锚】 | 无误导 |
| :33 serial_baud_scan.py | 评分+重扫;离线检测器与桥/GUI 共用同一套规则 | scripts/serial_baud_scan.py:1-7(docstring "shared by the offline detector and the bridge");readability:36/score_sample:50/rank_samples:68/scan_open_device:126【检索】;三方引用 serial_service.py:19-20/shared_serial_bridge.py:17/serial_gui_qt.py:28(MONITOR_* 等常量按名导入,本文 §3.2 检索)【行锚】 | 无误导 |
| :34 serial_service_client.py | Qt-free 控制客户端;协议实现为自带副本 | 本文 §3.2 检索:18 条 import 边中该文件不为导入方(无任何 scripts 内 import,与"非 import"一致);其余锚点采信 verify-lane1.md:37-42(逐项 PASS)交叉印证 | 无误导 |
| :35 serial_client.py | 序列化调用+独立事件订阅连接;渠道死亡时重建而非重发 | scripts/serial_client.py:1(docstring)、Client:14/RemoteError:10/:7(serial_protocol,本文 §3.2 检索);:40-42(注释 "rebuild the channel … Never resend")、:42/:47(调用)、:54(_rebuild_channel 定义)【行锚】 | 无误导 |
| :36 serial_control.py | 机读 CLI;发往控制端口并输出 JSON;租约/身份校验/发送等待 | scripts/serial_control.py:2("Machine-readable");main():13/`__main__`:70【行锚+检索】;--token:20、--expect-pid/--expect-script:21-22(校验 :45-50)、--wait:23(等待 :54-58)、JSON 输出 :42/:63/:66【行锚】 | 无误导 |
| :37 serial_commands.py | 命令文法+有界流缓冲;文本/十六进制渲染 | 见 §2.3 条目 C | 无误导 |
| :38 serial_protocol.py | 换行分界 JSON 协议 v1;双上限;hex/base64 | 见 §2.1 条目 A | 无误导 |
| :39 serial_service_cli.py | 服务最简启动器;五参数;阻塞等待 | scripts/serial_service_cli.py:2-4(--port/--baud/--tcp 默认 8888/--control 默认 8889/--log)、:5-7(阻塞等待)【行锚】;全文 7 行亲读,无 docstring、无 `__main__` 守卫;报告 §4 发现 5(report-lane1.md:119)显式警示"被 import 即启动服务并阻塞" | 无误导(陷阱已披露) |
| :40 qt-preview-tokens.json | 数据文件;主题 token 唯一事实源 | 采信 verify-lane1.md:48-52(逐项 PASS);本文 §3.3 字节数 34609 B 交叉印证 | 无误导 |
| :41 serial_bringup_settings.json | bring-up 持久化设置;含本机路径 | 见 §2.2 条目 B(:2/:4;serial_bringup.py:145-146 读写定位) | 无误导 |

- §2.3 无 docstring 清单(report-lane1.md:89-93)独立复核:本文亲读 12 个 .py 首部,serial_gui_qt.py:1、serial_service.py:1、serial_bringup.py:1-15、shared_serial_bridge.py:2、process_terminal.py:2-10、serial_common.py:1、serial_baud_scan.py:1-7、serial_client.py:1、serial_control.py:2、serial_commands.py:1、serial_protocol.py:1 共 11 个锚点全部命中,serial_service_cli.py 全 7 行确无三引号字符串;serial_gui_qt_prototype.py:1-9 与 serial_service_client.py:1-6 两处采信 verify-lane1.md:27、:39 的 PASS 核验交叉印证。
- 完整性结论:16 行职责描述与源码一致、锚点可回读;两个天然误导点(prototype 名为原型实为生产基类、service_cli 被 import 即启动服务并阻塞)报告均已行内说明 + §4 发现显式警示,新人按 §2.1 表 + §4 发现使用不会被误导;未发现漏列源文件或职责张冠李戴。

## 5 缺陷清单(需 lane1-eng 修正;不改变本文二值结论)

1. report-lane1.md:87:import 边总数"13 条"应为"18 条(14 顶层 + 4 惰性)"——verify-lane1.md:99-104 与本文 §3.2 双重独立证实;报告自身图(report-lane1.md:48-76)已画全 18 条,仅总数句错。
2. report-lane1.md:15、:22:文件总数"22 个"应为"30 个(14 .py + 2 .json + 14 .pyc)"——本文 §3.1 独立发现并实测,verify 未覆盖此点。

两处均为汇总句数字错误,与报告自身更详细内容(依赖图、清单表)自相矛盾,不影响 16 文件清单、行内锚点、规模列与 §5 判定依据;但依据 contract.md:12(引用事实必须带锚点,不得臆测),该两处无锚点计数应修正后方可归档。

## 6 最终结论

**APPROVE**

理由(对照 requirements.md:13 逐项,全部基于本文独立证据,verify 结果仅作交叉印证):

1. 清单与 scripts/ 枚举全量一致:【枚举】实测 16 个源文件(14 .py + 2 .json)与 report-lane1.md:26-41 一一对应、无遗漏无多列,.pyc/.ps1 情况说明属实(§3.1);规模列 16/16 一致(§3.3)。
2. 每条含职责:16 行均有一句话职责,经本文 §4 逐行核对与源码一致、不误导新人。
3. 抽查 ≥5 条带锚点:报告 §3 共 11 条;本文 3 条独立取证(§2,与 verify 的 3 条互不重叠)全 PASS,锚点全部可回读、无臆测。
4. docs/test-plan.md:29 四个共用核心模块在列且职责与源码一致:serial_protocol、serial_commands 经本文 §2.1/§2.3 深核;serial_common、serial_baud_scan 经本文 §4 核实(docstring + 入口锚点 + 三方引用)。

§5 两项数字缺陷属实,但不触及上述任何一项验收标准,亦不改变任何行内事实,故不足以翻转二值结论;列为强制修正项后,report-lane1.md 的 APPROVE(report-lane1.md:124)予以维持。

---

回读声明:本文件写毕后已回读核验锚点有效与格式(【产物】,contract.md:40)。
