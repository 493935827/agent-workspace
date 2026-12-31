# report-lane3.md — b-20261106-audit-pipeline 轨3 锚点存活性

## 1 头部

| 项 | 值 |
| --- | --- |
| 文件名 | report-lane3.md |
| 批次号 | b-20261106-audit-pipeline |
| 日期 | 2026-11-06 |
| 轨名 | lane3(轨3:入口文档相对路径引用存活性) |
| 结论 | **REJECT**(68 条引用中 1 条死链;判定标准见 §5) |

**核心数字**:引用总数 **68**(SKILL.md 19 + README.md 31 + windows/README.md 18);存活 **67**;死 **1**;坏锚点 1 条:**README.md:33 → dist\SerialWorkbench.exe**(§3.1)。去重目标 26 个:活 25 / 死 1。

### 1.1 范围与只读声明

- 对象:三份入口文档全文——SKILL.md(132 行)、README.md(78 行,技能根)、windows/README.md(148 行)。warmup-lane3.md:5-7 仅为线索,三文档均由本轨当轮全文逐行独立读取。requirements.md:9 另提的 AGENTS.md、docs/、references/ 内部引用不在本轨任务范围(本轨任务指令限定三份入口文档)。
- 只读声明:本轨未改/删任何既有代码/配置/文档,未跑任何写盘命令(contract.md:9);唯一写入为本报告,位于批次目录内。

### 1.2 方法与证据类型

- 【行锚】全文读取三文档,逐行提取指向仓库内文件/目录的相对路径(含代码块内命令行中的路径)。
- 【枚举】全树枚举 1264 个文件(含隐藏/忽略文件,2026-11-06),建立存活目标底册;scripts/ 16 文件、references/ 6 文件、windows/ 12 文件、根级 4 文件(SKILL.md、README.md、AGENTS.md、.gitignore)。
- 实测:对 26 个去重目标逐一 `Test-Path -LiteralPath` 实际访问(2026-11-06,命令与逐字输出见 §2.0)。
- 【检索】章节引用回读目标文件核对标题;L1–L4 相关文件内容交叉核对(§4)。

### 1.3 计数与解析规则

- 计数单位 = (来源文档, 行, 解析后目标)。同一行内同一目标多次提及(含被更具体路径包含的祖先目录,如 `.venv` 并入 `.venv\Scripts\python.exe`)计 1 条;命令清单代码块中同一目标连续多行合并为 1 条(锚点用行区间并注明合并处数);不同位置分别计条。占位符路径(`<path>`、`<skill-dir>`)按其确定的文件名部分解析计入。
- 解析基准:SKILL.md / README.md 中带目录前缀的路径相对技能根;windows/README.md 中不带目录前缀的文件名(serial_console.cmd、serial_config.psd1、serial_config.local.psd1、serial_console.ps1、serial_gui.cmd、requirements.txt、logs、.runtime)按工具目录 windows\ 解析——依据 windows/serial_console.ps1:11(`$ToolDir = Split-Path -Parent $PSCommandPath`,即脚本所在 windows\ 目录)与 serial_console.ps1:12-13、:18、:22(默认配置/本地配置/.runtime/logs 均挂 $ToolDir 下),且全树枚举显示这些文件名仅存在于 windows\ 下;带 scripts\、references\、.venv\、dist\ 前缀的相对技能根解析(serial_console.ps1:14-15 以 `..\scripts\` 引用 scripts,佐证 windows/README.md 的 `scripts\` 前缀以技能根为基准)。根 README.md 中的裸名 serial_console.ps1、serial_config.local.psd1、serial_service_cli.py、serial_control.py 同规则解析(全树枚举显示各自唯一存在位置)。
- 排除项(不计入 68 条):外部 URL(SKILL.md:132 的 GitHub 仓库地址;windows/README.md:5 两处 pyserial 链接)、环境变量绝对路径 `%APPDATA%\SerialWorkbench`(README.md:33)、示例绝对路径 `D:\path\to\serial-debug\.venv\Scripts\python.exe`(windows/README.md:75)、配置键名/命令名/GUI 分区名。另实测 windows\.gitignore 不存在(Test-Path=False),但三文档均未引用该路径,不构成死链。

### 1.4 与 warmup 线索互证(独立回读后转引)

warmup-lane3.md:13-15 的引用密度统计(SKILL.md:118-124 = 7 条、README.md:70 = 6 条、README.md:20 = 5 条)与本清单口径一致;warmup-lane3.md:9 的引用拓扑(SKILL.md:119 单向链 windows/README.md;根 README.md 不引用另两份文档;windows/README.md:101 唯一回链 references/shared-bridge.md)经三文档全文逐行核对属实。

## 2 引用清单(全量 68 条;requirements.md:15 的 ≥10 条抽样要求已超额满足)

### 2.0 目标核验表(去重 26 目标,实测 Test-Path,2026-11-06)

| 编号 | 目标(相对技能根) | 实测 | 备注 |
| --- | --- | --- | --- |
| T1 | windows\serial_console.cmd | True | 【枚举】在册 |
| T2 | windows\serial_config.psd1 | True | 【枚举】在册 |
| T3 | scripts\shared_serial_bridge.py | True | 【枚举】在册 |
| T4 | references\shared-bridge.md | True | 【枚举】在册 |
| T5 | windows\serial_console.ps1 | True | 【枚举】在册 |
| T6 | scripts\serial_control.py | True | 【枚举】在册 |
| T7 | windows\README.md | True | 【枚举】在册 |
| T8 | references\conserver.md | True | 【枚举】在册 |
| T9 | references\console-client.md | True | 【枚举】在册 |
| T10 | references\mcp.md | True | 【枚举】在册 |
| T11 | references\hardware-safety.md | True | 【枚举】在册 |
| T12 | references\troubleshooting.md | True | 【枚举】在册 |
| T13 | windows\requirements.txt | True | 【枚举】在册 |
| T14 | .venv(目录) | True | 【枚举】内含 Lib\site-packages 等 |
| T15 | .venv\Scripts\python.exe | True | 【枚举】在册 |
| T16 | scripts\serial_gui_qt.py | True | 【枚举】在册 |
| T17 | windows\serial_gui.cmd | True | 【枚举】在册 |
| T18 | scripts\serial_service_cli.py | True | 【枚举】在册 |
| T19 | dist\SerialWorkbench.exe | **False** | 【枚举】全树 1264 文件无任何 dist\ 路径;`dist` 目录本身 Test-Path=False |
| T20 | windows\build_exe.cmd | True | 【枚举】在册 |
| T21 | scripts\serial_service_client.py | True | 【枚举】在册 |
| T22 | windows\detect_serial_port.py | True | 【枚举】在册 |
| T23 | windows\serial_config.local.psd1 | True | 【枚举】在册;gitignore 本地文件(.gitignore:5) |
| T24 | .gitignore | True | 【枚举】在册 |
| T25 | windows\logs(目录) | True | 【枚举】内含 29 个 .log 文件 |
| T26 | windows\.runtime(目录) | True | 【枚举】内含 bridge.pid 等 3 个文件 |

实测命令(逐字,根 = 技能根,`$targets` 为上表 26 目标加 `dist` 与 `windows\.gitignore` 两项对照):

```powershell
$root = 'C:\Users\E0465\agent-workspace\workspace\skills\serial-debug'
$targets = @( …26 目标 + 'dist' + 'windows\.gitignore'… )
foreach ($t in $targets) { '{0} => {1}' -f $t, (Test-Path -LiteralPath (Join-Path $root $t)) }
```

实测输出(逐字):

```text
windows\serial_console.cmd => True
windows\serial_config.psd1 => True
scripts\shared_serial_bridge.py => True
references\shared-bridge.md => True
windows\serial_console.ps1 => True
scripts\serial_control.py => True
windows\README.md => True
references\conserver.md => True
references\console-client.md => True
references\mcp.md => True
references\hardware-safety.md => True
references\troubleshooting.md => True
windows\requirements.txt => True
.venv => True
.venv\Scripts\python.exe => True
scripts\serial_gui_qt.py => True
windows\serial_gui.cmd => True
scripts\serial_service_cli.py => True
dist\SerialWorkbench.exe => False
dist => False
windows\build_exe.cmd => True
scripts\serial_service_client.py => True
windows\detect_serial_port.py => True
windows\serial_config.local.psd1 => True
.gitignore => True
windows\.gitignore => False
windows\logs => True
windows\.runtime => True
```

### 2.1 SKILL.md(19 条:19 活 / 0 死)

| # | 来源锚点 | 引用写法 | 解析目标 | 结果 | 核验锚点 |
| --- | --- | --- | --- | --- | --- |
| 1 | SKILL.md:19 | `windows\serial_console.cmd` | 同左 | 活 | T1 实测 |
| 2 | SKILL.md:22 | `windows/serial_config.psd1` | 同左 | 活 | T2 实测 |
| 3 | SKILL.md:27 | `scripts/shared_serial_bridge.py` | 同左 | 活 | T3 实测 |
| 4 | SKILL.md:33 | `scripts/shared_serial_bridge.py` | 同左 | 活 | T3 实测 |
| 5 | SKILL.md:41 | `scripts/shared_serial_bridge.py` | 同左 | 活 | T3 实测 |
| 6 | SKILL.md:44 | `references/shared-bridge.md` → Process Terminal Bridges | 文件+章节 | 活 | T4 实测;章节标题 references/shared-bridge.md:29 |
| 7 | SKILL.md:69 | `serial_console.ps1`(rg -g 检索名) | windows\serial_console.ps1 | 活 | T5 实测 |
| 8 | SKILL.md:72 | `<path>\serial_console.ps1`(占位符) | windows\serial_console.ps1 | 活 | T5 实测 |
| 9 | SKILL.md:80 | `<path>\serial_console.ps1`(占位符) | windows\serial_console.ps1 | 活 | T5 实测 |
| 10 | SKILL.md:86 | `<skill-dir>/scripts/shared_serial_bridge.py`(占位符) | scripts\shared_serial_bridge.py | 活 | T3 实测 |
| 11 | SKILL.md:109 | `<path>\serial_console.ps1`(占位符) | windows\serial_console.ps1 | 活 | T5 实测 |
| 12 | SKILL.md:112 | `scripts/serial_control.py` | 同左 | 活 | T6 实测 |
| 13 | SKILL.md:118 | `references/shared-bridge.md` | 同左 | 活 | T4 实测 |
| 14 | SKILL.md:119 | `windows/README.md` | 同左 | 活 | T7 实测 |
| 15 | SKILL.md:120 | `references/conserver.md` | 同左 | 活 | T8 实测 |
| 16 | SKILL.md:121 | `references/console-client.md` | 同左 | 活 | T9 实测 |
| 17 | SKILL.md:122 | `references/mcp.md` | 同左 | 活 | T10 实测 |
| 18 | SKILL.md:123 | `references/hardware-safety.md` | 同左 | 活 | T11 实测 |
| 19 | SKILL.md:124 | `references/troubleshooting.md` | 同左 | 活 | T12 实测 |

### 2.2 README.md(31 条:30 活 / 1 死)

| # | 来源锚点 | 引用写法 | 解析目标 | 结果 | 核验锚点 |
| --- | --- | --- | --- | --- | --- |
| 1 | README.md:10 | `windows/requirements.txt` | 同左 | 活 | T13 实测 |
| 2 | README.md:16 | `.venv` | .venv\ | 活 | T14 实测 |
| 3 | README.md:17 | `.venv\Scripts\python.exe` | 同左 | 活 | T15 实测 |
| 4 | README.md:17 | `windows/requirements.txt` | 同左 | 活 | T13 实测 |
| 5 | README.md:20 | `windows/serial_gui.cmd` | 同左 | 活 | T17 实测 |
| 6 | README.md:20 | `.venv` 与 `.venv\Scripts\python.exe` | .venv\Scripts\python.exe | 活 | T15 实测(祖先并入) |
| 7 | README.md:20 | `scripts\serial_gui_qt.py` | scripts\serial_gui_qt.py | 活 | T16 实测 |
| 8 | README.md:20 | `serial_console.ps1`(裸名) | windows\serial_console.ps1 | 活 | T5 实测 |
| 9 | README.md:20 | `serial_config.local.psd1`(裸名) | windows\serial_config.local.psd1 | 活 | T23 实测 |
| 10 | README.md:27 | `scripts/serial_service_cli.py` | 同左 | 活 | T18 实测 |
| 11 | README.md:28 | `scripts/serial_gui_qt.py` | 同左 | 活 | T16 实测 |
| 12 | README.md:31 | `windows/serial_gui.cmd` | 同左 | 活 | T17 实测 |
| 13 | README.md:33 | `dist\SerialWorkbench.exe` | 同左 | **死** | T19 实测 False;明细见 §3.1 |
| 14 | README.md:33 | `windows\build_exe.cmd` | 同左 | 活 | T20 实测 |
| 15 | README.md:33 | `.venv` | .venv\ | 活 | T14 实测 |
| 16 | README.md:40 | `serial_service_cli.py`(裸名) | scripts\serial_service_cli.py | 活 | T18 实测 |
| 17 | README.md:40 | `serial_control.py`(裸名) | scripts\serial_control.py | 活 | T6 实测 |
| 18 | README.md:59 | `windows/detect_serial_port.py` | 同左 | 活 | T22 实测 |
| 19 | README.md:62 | `serial_control.py`(裸名) | scripts\serial_control.py | 活 | T6 实测 |
| 20 | README.md:65 | `scripts/serial_control.py` | 同左 | 活 | T6 实测 |
| 21 | README.md:68 | `scripts/serial_gui_qt.py` | 同左 | 活 | T16 实测 |
| 22 | README.md:68 | `scripts/serial_service_client.py` | 同左 | 活 | T21 实测 |
| 23 | README.md:70 | `windows/requirements.txt`(同行 2 处提及) | 同左 | 活 | T13 实测 |
| 24 | README.md:70 | `.venv` 与 `.venv\Scripts\python.exe` | .venv\Scripts\python.exe | 活 | T15 实测(祖先并入) |
| 25 | README.md:70 | `windows/serial_gui.cmd` | 同左 | 活 | T17 实测 |
| 26 | README.md:70 | `scripts/serial_service_cli.py` | 同左 | 活 | T18 实测 |
| 27 | README.md:70 | `scripts/serial_gui_qt.py` | 同左 | 活 | T16 实测 |
| 28 | README.md:70 | `scripts/serial_control.py`(含裸名 `serial_control.py`,同行 3 处提及) | scripts\serial_control.py | 活 | T6 实测 |
| 29 | README.md:78 | `windows/serial_console.ps1` | 同左 | 活 | T5 实测 |
| 30 | README.md:78 | `windows/serial_gui.cmd` | 同左 | 活 | T17 实测 |
| 31 | README.md:78 | `serial_config.local.psd1`(裸名) | windows\serial_config.local.psd1 | 活 | T23 实测 |

### 2.3 windows/README.md(18 条:18 活 / 0 死)

| # | 来源锚点 | 引用写法 | 解析目标 | 结果 | 核验锚点 |
| --- | --- | --- | --- | --- | --- |
| 1 | windows/README.md:9 | `serial_console.cmd` | windows\serial_console.cmd | 活 | T1 实测 |
| 2 | windows/README.md:32 | `serial_config.local.psd1` | windows\serial_config.local.psd1 | 活 | T23 实测 |
| 3 | windows/README.md:35 | `.gitignore` | .gitignore(技能根) | 活 | T24 实测;内容佐证 .gitignore:5(`windows/serial_config.local.psd1`)与正文陈述一致 |
| 4 | windows/README.md:48-49 | `scripts\shared_serial_bridge.py`(相邻 2 行合并) | scripts\shared_serial_bridge.py | 活 | T3 实测 |
| 5 | windows/README.md:61 | `serial_gui.cmd` | windows\serial_gui.cmd | 活 | T17 实测 |
| 6 | windows/README.md:65 | `serial_config.psd1` | windows\serial_config.psd1 | 活 | T2 实测 |
| 7 | windows/README.md:65 | `serial_config.local.psd1` | windows\serial_config.local.psd1 | 活 | T23 实测 |
| 8 | windows/README.md:95 | `.venv\Scripts\python.exe` | 同左 | 活 | T15 实测 |
| 9 | windows/README.md:95 | `scripts\shared_serial_bridge.py` | 同左 | 活 | T3 实测 |
| 10 | windows/README.md:101 | `references/shared-bridge.md`「Process Terminal Bridges」一节 | 文件+章节 | 活 | T4 实测;章节标题 references/shared-bridge.md:29 |
| 11 | windows/README.md:108-118 | `.\serial_console.ps1`(命令清单 11 行合并) | windows\serial_console.ps1 | 活 | T5 实测 |
| 12 | windows/README.md:123 | `scripts/serial_control.py` | 同左 | 活 | T6 实测 |
| 13 | windows/README.md:127 | `logs` 目录 | windows\logs | 活 | T25 实测;解析依据 serial_console.ps1:22(`$LogDir = Join-Path $ToolDir "logs"`) |
| 14 | windows/README.md:128 | `.runtime` 目录 | windows\.runtime | 活 | T26 实测;解析依据 serial_console.ps1:18(`$RuntimeDir = Join-Path $ToolDir ".runtime"`) |
| 15 | windows/README.md:132 | `requirements.txt` | windows\requirements.txt | 活 | T13 实测 |
| 16 | windows/README.md:138 | `.venv` | .venv\ | 活 | T14 实测 |
| 17 | windows/README.md:139 | `.venv\Scripts\python.exe` | 同左 | 活 | T15 实测 |
| 18 | windows/README.md:139 | `requirements.txt` | windows\requirements.txt | 活 | T13 实测 |

## 3 死链/章节不匹配明细

### 3.1 死链(1 条)

- **README.md:33 → dist\SerialWorkbench.exe**
  - 实测:Test-Path=False;`dist` 目录本身 Test-Path=False;全树 1264 文件枚举中无任何 `dist\` 路径(含 windows\ 下亦无)【枚举+实测】。
  - 定性:gitignore 构建产物——.gitignore:9 为 `dist/`;README.md:33 同句给出再生成入口 `windows\build_exe.cmd`(实测存在,T20),即该文件应由 PyInstaller 打包产生、不入版本库。live 树当前从未构建或产物已被清理。
  - 影响:README.md:33 以现存成品口吻表述「免安装单文件版:`dist\SerialWorkbench.exe`(PyInstaller 打包,无需 Python 环境,可直接拷到其他 Windows 电脑)」,在新鲜检出/未构建环境下该相对路径失效,读者按文档直达即扑空。
  - 修复建议(供上游裁量;本轨只读不改):将 README.md:33 改为「运行 windows\build_exe.cmd 构建后生成 dist\SerialWorkbench.exe」之类的条件表述,或移除对成品的现存性断言。

### 3.2 章节引用核对(2 处,均匹配;无不匹配项)

| 来源锚点 | 引用章节 | 目标标题(行锚) | 结果 |
| --- | --- | --- | --- |
| SKILL.md:44 | Process Terminal Bridges | references/shared-bridge.md:29 `## Process Terminal Bridges (proc://)` | 匹配(活) |
| windows/README.md:101 | 「Process Terminal Bridges」一节 | references/shared-bridge.md:29(同上) | 匹配(活) |

## 4 与 test-plan.md:172-175 L1–L4 交叉核对

本轨为只读锚点存活性审计:以下逐项确认 L1–L4 检查点所涉文件全部实际存在、文档层锚点互证一致;与代码实现/实机行为的一致性属轨1 与 L5 人工比对,本轨不越界判定。

- **L1(test-plan.md:172,references/shared-bridge.md 的 autobaud exit codes 0/2/3/4/5/6、默认端口 8888/8889 与实现一致)**
  - 文件存在:references/shared-bridge.md 实测 True(T4;SKILL.md:118 引用活)。
  - exit codes:shared-bridge.md:60 逐项列出 `0` detected or confirmed、`2` no signal、`3` ambiguous、`4` bridge unreachable/disconnected、`5` wait timeout、`6` busy or agent-owned,与 test-plan.md:172 所列 0/2/3/4/5/6 完全对应【行锚】。
  - 默认端口:shared-bridge.md:22(`--tcp 8888`)、:56(`--control 8889`)、:60(`--control defaults to raw TCP + 1`),与 windows/serial_config.psd1:19-20(TcpPort=8888、ControlPort=8889)、README.md:72(Raw TCP defaults to 8888 / management defaults to 8889)互证一致【行锚】。
- **L2(test-plan.md:173,windows/README.md 配置键与 serial_config.psd1、脚本读取逻辑一致)**
  - 两文件均存在(windows/README.md T7、serial_config.psd1 T2,实测 True)。
  - windows/README.md 列举的配置键全部见于 serial_config.psd1:Port(windows/README.md:67 ↔ psd1:4)、Baud(:68 ↔ psd1:5)、AutoBaudMonitor(:69 ↔ psd1:12)、AutoBaudProbe(:70 ↔ psd1:13)、AutoBaudSeconds/AutoBaudRounds(:71 ↔ psd1:14-15)、LineEnding(:72 ↔ psd1:23)、CharDelay(:73 ↔ psd1:25)、TcpPort(:74 ↔ psd1:19)、Python(:75 ↔ psd1:26)、BaudCandidates/BaudSampleSeconds/BaudRounds(:59 ↔ psd1:8-10)【行锚】。
  - 默认值抽核:候选波特率表 windows/README.md:52 与 psd1:8 同列表同序(115200…921600);AutoBaudSeconds/AutoBaudRounds 默认 0.5/1(windows/README.md:71 ↔ psd1:14-15);TcpPort 默认 8888(windows/README.md:74 ↔ psd1:19)【行锚】。
  - 观察项(非死链):psd1 中存在而 windows/README.md 未逐一列出的键——Host(psd1:18)、ControlPort(psd1:20)、Encoding(psd1:24);其中 Host/ControlPort 在正文以语义方式提及(windows/README.md:77「默认监听 127.0.0.1」、:123「管理端口(默认 8889)」)。
- **L3(test-plan.md:174,SKILL.md 工作流命令可直接复制执行)**
  - SKILL.md 工作流命令中出现的全部文件路径实测存在:windows\serial_console.cmd(SKILL.md:19,T1)、scripts/shared_serial_bridge.py(SKILL.md:27、:33、:41、:86,T3)、serial_console.ps1(SKILL.md:72、:80、:109,T5)、scripts/serial_control.py(SKILL.md:112,T6)、references/shared-bridge.md(SKILL.md:44,T4)——路径层面命令可落地。
  - loop:// 冒烟与命令语义执行属 L3 实机/执行验证;本轨只读未执行(contract.md:9 禁跑写盘命令)。
- **L4(test-plan.md:175,references/hardware-safety.md 与实际控制线行为一致,默认不动 DTR/RTS)**
  - 文件存在:references/hardware-safety.md 实测 True(T11;SKILL.md:123 引用活)。
  - 文档层互证:hardware-safety.md:10(自动波特率检测默认被动,不发送探测、不 toggle break/DTR/RTS)、:13-16(「RTS and DTR」章节:线翻转可能复位或改启动模式,操作前先告知)【行锚】,与 windows/README.md:77(「工具不会主动切换 DTR/RTS,因此不会故意触发复位或 Boot 模式」)、windows/README.md:43(被动检测「DTR/RTS 保持为低」)互证一致。
  - 与实际控制线硬件行为的一致性需实机验证(L5 人工项),本轨不判定。

**交叉小结**:L1–L4 涉及的 5 个文件(references/shared-bridge.md、windows/README.md、windows/serial_config.psd1、SKILL.md、references/hardware-safety.md)全部实际存在,检查点所引文档层锚点互证一致;本轨唯一死链(README.md:33 → dist\SerialWorkbench.exe)不在 L1–L4 任一检查点范围内。

## 5 结论

- 判定标准(本轨口径,依任务指令「逐一检查存在性(实际访问)」):三份入口文档全部相对路径引用在 live 树实际访问均存在 → APPROVE;任一失效 → REJECT。
- 实测:68 条引用,67 活,1 死(README.md:33 → dist\SerialWorkbench.exe;`dist` 目录整体不存在)。
- 结论:**REJECT**。
- 上下文(不改二值判定,供上游裁量):唯一死链为 gitignore 构建产物路径(.gitignore:9),且同句已给出存在的再生成入口 windows\build_exe.cmd(T20);版本库管理的 25 个去重目标 100% 存活,2 处章节引用均匹配,L1–L4 交叉核对文档层一致。修复成本极低(改写 README.md:33 一句表述),建议随下次文档改动一并处理。

---

### 附:回读核验(【产物】)

本报告写毕后已回读全文核验:引用行数与三文档原文行号一致;§2.0 实测输出与本轨当轮 Test-Path 逐字一致;锚点(文件名:行)均可回溯到当轮亲自读取的源文件。产出编码 UTF-8 无 BOM。
