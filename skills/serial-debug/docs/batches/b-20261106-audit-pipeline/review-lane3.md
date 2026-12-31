# review-lane3.md — b-20261106-audit-pipeline reviewer-c 独立取证评审 report-lane3.md

## 1 头部

| 项 | 值 |
| --- | --- |
| 文件名 | review-lane3.md |
| 批次号 | b-20261106-audit-pipeline |
| 日期 | 2026-11-06 |
| 角色 | reviewer-c(评审员),对轨3报告做独立取证评审 |
| 对象 | report-lane3.md(245 行;轨3 入口文档相对路径引用存活性,报告自评 REJECT) |
| 评审结论 | **APPROVE**(3/3 自选引用实测与报告一致;抽样覆盖三份文档成立;批次/源文件锚点抽核全部属实;观察项见 §7) |

## 2 只读声明与评审口径

- 只读:本次评审未改/删任何既有代码/配置/文档;所用命令均为只读(Test-Path、Get-ChildItem、Get-Content/文件读取),唯一写入为本文件,位于批次目录内,符合 contract.md:9。产出 UTF-8 无 BOM(写毕回读核验,见 §8)。
- 评审口径(依任务指令):
  1. 自选 3 条与 verify 不同的引用独立核实——每条三步:源锚点回读(该行逐字含引用写法)【行锚】、目标实际访问(`Test-Path -LiteralPath`,根 = `C:\Users\E0465\agent-workspace\workspace\skills\serial-debug`)、涉章节/解析依据的附加核对;
  2. 评审抽样是否覆盖三份文档(SKILL.md、README.md、windows/README.md);
  3. 判定:3/3 一致、三份文档覆盖成立、无反证 → APPROVE;任一不成立 → REJECT。
- 独立取证:全部证据为 reviewer-c 当轮亲自读取/实测/清点取得(contract.md:38);证据类型标注依 requirements.md:16。

## 3 与 verify 的差异化选样(零重叠)

- verify(qa-1)已核实条目(本轮全部避开):
  - 固定种子抽中全局序号 18/24/37(verify-lane3.md:29-33)→ §2.1 #18(SKILL.md:123 → references/hardware-safety.md,verify-lane3.md:39)、§2.2 #5(README.md:20 → windows/serial_gui.cmd,verify-lane3.md:40)、§2.2 #18(README.md:59 → windows/detect_serial_port.py,verify-lane3.md:41);
  - 附带复测唯一死链 §2.2 #13 全局序号 32(README.md:33 → dist\SerialWorkbench.exe,verify-lane3.md:64-66)。
- 本轮自选 3 条(全局序号 6/41/64,与上述 4 条零重叠),刻意分布于三份文档各 1 条,补上 verify 抽签未覆盖的 windows/README.md(见 §5):

| 全局序号 | 报告条目(报告行锚) | 来源文档 | 选取理由 |
| --- | --- | --- | --- |
| 6 | §2.1 #6:SKILL.md:44 → `references/shared-bridge.md` → Process Terminal Bridges,主张 活+章节匹配(report-lane3.md:120) | SKILL.md | 文件+章节双引用,可同时核对 §3.2 章节主张(report-lane3.md:208) |
| 41 | §2.2 #22:README.md:68 → `scripts/serial_service_client.py`,主张 活(report-lane3.md:160) | README.md | 报告计数规则下同一行含两条引用(#21/#22)之一,英文段落区引用 |
| 64 | §2.3 #14:windows/README.md:128 → `.runtime` 目录,主张 活(report-lane3.md:188) | windows/README.md | 裸名目录引用,依赖解析规则(按 windows\ 解析),可顺带核对解析依据锚点 serial_console.ps1:18 |

## 4 三条自选引用独立取证(3/3 与报告一致)

| 序号 | 报告主张 | 源锚点回读(逐字在位)【行锚】 | 目标实测 | 附加核对 | 判定 |
| --- | --- | --- | --- | --- | --- |
| 6 | 活;章节标题位于 references/shared-bridge.md:29(report-lane3.md:120、:208) | SKILL.md:44 句末逐字含「See `references/shared-bridge.md` → Process Terminal Bridges.」 | `references\shared-bridge.md => True` | references/shared-bridge.md:29 逐字为「## Process Terminal Bridges (proc://)」,章节匹配主张属实 | 一致 |
| 41 | 活(report-lane3.md:160) | README.md:68 逐字含「…as a shared client with the same protocol as `scripts/serial_service_client.py` (protocol version 1).」 | `scripts\serial_service_client.py => True` | 同行另有 `scripts/serial_gui_qt.py`(报告 §2.2 #21,report-lane3.md:159),两条并列计数与报告行锚一一对应 | 一致 |
| 64 | 活;解析目标 windows\.runtime,解析依据 serial_console.ps1:18(report-lane3.md:188) | windows/README.md:128 逐字为「- 串口桥启动诊断保存在 `.runtime` 目录。」 | `windows\.runtime => True` | 解析依据亲读:serial_console.ps1:11 逐字 `$ToolDir = Split-Path -Parent $PSCommandPath`、:18 逐字 `$RuntimeDir = Join-Path $ToolDir ".runtime"`【行锚】;目录内含 bridge.pid、bridge_diagnostic.log、bridge_error.log 共 3 个文件,与 report-lane3.md:68(T26 备注「内含 bridge.pid 等 3 个文件」)一致 | 一致 |

实测命令(逐字,2026-11-06;`windows\logs` 为 §2.3 #13 目标的附带对照,非本轮 3 条之一):

```powershell
$root = 'C:\Users\E0465\agent-workspace\workspace\skills\serial-debug'
foreach ($t in @('references\shared-bridge.md','scripts\serial_service_client.py','windows\.runtime','windows\logs')) {
  '{0} => {1}' -f $t, (Test-Path -LiteralPath (Join-Path $root $t))
}
'--- .runtime contents ---'
Get-ChildItem -LiteralPath (Join-Path $root 'windows\.runtime') -Force | ForEach-Object { $_.Name }
```

实测输出(逐字):

```text
references\shared-bridge.md => True
scripts\serial_service_client.py => True
windows\.runtime => True
windows\logs => True
--- .runtime contents ---
bridge.pid
bridge_diagnostic.log
bridge_error.log
```

(.runtime 目录共 3 个文件,与 report-lane3.md:68 的「内含 bridge.pid 等 3 个文件」表述一致。)

## 5 抽样覆盖三份文档评审

- 报告清单结构:§2.1 SKILL.md 19 条(report-lane3.md:111)、§2.2 README.md 31 条(report-lane3.md:135)、§2.3 windows/README.md 18 条(report-lane3.md:171),合计 68(report-lane3.md:13)——三份文档均有专节、全量清点,超出 requirements.md:15 的「抽 ≥10 条」要求(68 条)。
- 本轮独立重清点:对三份文档全文逐行重新提取指向仓库内文件的相对路径,计数 19/31/18 与报告一致,未发现报告遗漏或多计的仓库内路径引用;排除项与 report-lane3.md:31 的排除规则逐项吻合(外部 URL:SKILL.md:132、windows/README.md:5 两处 pyserial 链接;环境变量绝对路径 `%APPDATA%\SerialWorkbench`:README.md:33;示例绝对路径 `D:\path\to\serial-debug\.venv\Scripts\python.exe`:windows/README.md:75;GUI 分区名/菜单项/命令名)【行锚】。
- 三份文档行数复核:SKILL.md 132 行、README.md 78 行、windows/README.md 148 行,与 report-lane3.md:17 一致【枚举】。
- verify 抽签的覆盖缺口:3 条(全局序号 18/24/37)仅落在 SKILL.md 与 README.md,未覆盖 windows/README.md(映射见 verify-lane3.md:33)——固定种子随机抽样(verify-lane3.md:29)不保证分层覆盖,属方法局限而非报告缺陷;本轮 3 条(6/41/64)分布于三份文档各 1 条,已补上该缺口。verify+review 两轮合计 6 条独立核实条目,覆盖全部三份文档。
- 评审结论:抽样覆盖三份文档**成立**(报告清单为全量覆盖;独立核实条目经两轮补位后亦覆盖三份)。

## 6 附加核对(增信,非 3 条之列)

- 报告引用的批次锚点逐字属实:requirements.md:15(轨3 ≥10 条、死链逐条、L1–L4 交叉核对)、requirements.md:16(证据来源类型)、contract.md:9(只读硬约束,含「禁跑一切写盘命令」)、test-plan.md:172-175(L1–L4 检查点原文:autobaud exit codes 0/2/3/4/5/6 与默认端口 8888/8889、配置键、SKILL.md 工作流命令、DTR/RTS)【行锚】。
- 报告 §4 交叉引用抽核(逐字属实)【行锚】:shared-bridge.md:60(exit codes `0`/`2`/`3`/`4`/`5`/`6`)、:22(`--tcp 8888`)、:56(`--control 8889`)、:29(章节标题);hardware-safety.md:10(被动默认、不 toggle break/DTR/RTS)、:13-16(「RTS and DTR」章节);windows/README.md:43(「DTR/RTS 保持为低」)、:77(「工具不会主动切换 DTR/RTS」)。
- 结构枚举复核(实测 Get-ChildItem -Force)【枚举】:scripts 16、references 6、windows 12、根级 4(.gitignore、AGENTS.md、README.md、SKILL.md)、windows\logs 29 个文件(全部 .log)、windows\.runtime 3 个文件——与 report-lane3.md:23、:67、:68 逐项一致。
- 死链定性佐证亲读:.gitignore:9 逐字为 `dist/`、.gitignore:5 逐字为 `windows/serial_config.local.psd1`,分别支撑 report-lane3.md:200(dist 构建产物定性)与 report-lane3.md:65、:177(T23 备注「gitignore 本地文件(.gitignore:5)」及 §2.3 #3 的内容佐证)【行锚】。本轮未对 dist\SerialWorkbench.exe 重复实测(避免与 verify-lane3.md:58-59 的复测重叠),采信该已回读来源。

## 7 观察项(不构成否决,供上游裁量)

1. 范围收窄(已透明声明):requirements.md:9 定义的轨3范围为六处入口文档(含 AGENTS.md、docs/、references/ 的内部引用),report-lane3.md:17 显式声明按本轨任务指令收窄为三份入口文档并说明理由,且与本评审环节口径(三份文档)一致。AGENTS.md、docs/、references/ 内部引用的存活性未经轨3核验,是否补审由上游裁量。
2. 全树枚举数差异:report-lane3.md:23 称 1264 个文件(2026-11-06);本轮实测 1273(Get-ChildItem -Recurse -Force -File 与文件枚举工具两法一致;系本文件写入前测得,本文件落盘后为 1274)。本文件写入前批次目录实测 15 个文件,其中 5 个(verify-lane1.md、verify-lane2.md、verify-tests.md、review-lane2.md、verify-lane3.md)按修改序与内容依赖可确证产生于 report-lane3.md 落盘之后,可解释 5 个差值;其余 3–4 个差异无法从现有证据归因(不排除枚举时点/方法差异,不臆测)。该差异不改变:死链判定(dist 的 Test-Path=False 为直接证据,且经 verify 复测)与 §2.0 的 26 目标核验表结论(本轮 3 目标 + 结构枚举复核均一致)。
3. verify 抽签未覆盖 windows/README.md(§5),本轮已补。

## 8 结论

- **APPROVE**(认可 report-lane3.md 的审计质量):
  - 3/3 自选引用(全局序号 6/41/64,与 verify 核实条目零重叠)的源锚点、目标实测、章节/解析依据核对全部与报告主张一致(§4);
  - 报告 68 条清单覆盖三份文档且计数(19/31/18)经本轮独立重清点相符(§5);
  - 报告引用的批次锚点与源文件交叉锚点抽核全部逐字属实,结构枚举数全部复核一致(§6);
  - 唯一死链(README.md:33 → dist\SerialWorkbench.exe)的判定有 Test-Path 直接证据、.gitignore:9 定性佐证并经 verify 独立复测,报告的 REJECT 推导(任一失效即 REJECT,report-lane3.md:236→238)成立。
- 边界说明:本 APPROVE 表征「report-lane3.md 的审计数据、清单覆盖与结论推导可信」;该报告对技能文档自身给出的 REJECT(report-lane3.md:238)系按其声明的判定标准得出,与本 APPROVE 不矛盾(同 verify-lane3.md:121 的边界逻辑)。
- 回读核验(【产物】):本文件写毕后已回读全文核对锚点与数字;编码 UTF-8 无 BOM(实测文件首 3 字节非 EF BB BF)。
