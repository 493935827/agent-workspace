# integration-report.md · 批次 b-20261106-audit-pipeline · 2026-11-06 · integrator 集成报告

## 1 头部

| 项 | 值 |
|---|---|
| 产出文件 | integration-report.md(本文件) |
| 批次号 | b-20261106-audit-pipeline |
| 日期 | 2026-11-06 |
| 角色 | integrator(集成工程师,多智能体团队 audit-pipeline-20261106) |
| 任务 | 读本批目录全部 verify-*.md 与 review-*.md,产出:①四轨结论汇总表 ②评审结论对账 ③本批 changedPaths 与 contract §1 范围对账 ④遗留事项与建议 |

- 输入(均当轮全文读取【产物】):verify-lane1.md、verify-lane2.md、verify-lane3.md、verify-tests.md、review-lane1.md、review-lane2.md、review-lane3.md、review-tests.md;为取一手锚点另读 report-lane1.md、report-lane2.md、report-lane3.md、test-evidence.md、contract.md、requirements.md。
- 只读声明:撰写过程中未修改、未删除任何既有代码/配置/文档;所用命令均为只读(目录/字节枚举、git status);唯一写入为本文件,位于批次目录内,符合 contract.md:9。
- 锚点约定:同 contract.md:37——serial-debug 仓库文件相对仓库根,本批目录内文件相对本目录;证据类型标注依 requirements.md:16。
- 本文件为集成汇总,不设 APPROVE/REJECT(判定归各轨报告,contract.md:31 同旨)。

## 2 ① 四轨结论汇总表

| 轨(报告) | verify 抽查结果 | review verdict | 一句话 |
|---|---|---|---|
| 轨1 scripts/ 模块清单(report-lane1.md) | 抽查条目 3/3 PASS;依赖图 6 项中 5 PASS、1 FAIL——边总数"13"与报告自身图及源码(实为 18)矛盾(verify-lane1.md:12、:99-104) | **APPROVE**,附 2 项强制修正(review-lane1.md:12、:115、:106-111) | 16 文件清单、锚点与规模事实核实可信(verify-lane1.md:108、:112;review-lane1.md:119-121),仅 2 处汇总计数错误待修正(report-lane1.md:87、:15、:22),对技能的 APPROVE 予以维持(review-lane1.md:124)。 |
| 轨2 tests 覆盖映射(report-lane2.md) | **PASS**:3/3 映射 + 3 项"无覆盖"核实全部一致(verify-lane2.md:63、:65-67) | **APPROVE**(review-lane2.md:73) | 映射与缺口事实可信(verify-lane2.md:65-66;review-lane2.md:75-76),技能测试覆盖现状按其标准判 **REJECT**(F1–F4:基线漂移/零引用/共用核心缺位/缺库行为不一致,report-lane2.md:108-115)。 |
| 轨3 文档锚点存活性(report-lane3.md) | **PASS**:3/3 抽中引用实测一致,统计对账全项相符——68 = 67 活 + 1 死,26 目标 = 25 + 1(verify-lane3.md:12、:120) | **APPROVE**(review-lane3.md:12、:93) | 68 条引用 67 活 1 死(report-lane3.md:13),唯一死链 README.md:33 → dist\SerialWorkbench.exe(report-lane3.md:198-202),**REJECT** 成立且修复成本极低(report-lane3.md:239)。 |
| 测试证据(test-evidence.md) | 可复现:6/6 命令 PASS、配套实测声明 7/7 一致(verify-tests.md:10、:190) | **APPROVE**(review-tests.md:9、:137) | "powershell 预设失败=环境差异非代码回归"(test-evidence.md:169)的判定链经源码逐行重推(review-tests.md:22-48)与命令级复跑(verify-tests.md:27-34)双重成立。 |

口径注:verify 的 PASS/FAIL 表征"被查报告所载事实是否与独立实测一致",review 的 APPROVE 表征"报告取证质量与结论推导是否可信",二者与各轨报告对技能自身的二值结论(见 §3)是三个不同层面,互不矛盾(verify-lane2.md:67、verify-lane3.md:121、review-lane3.md:98 同边界逻辑)。

## 3 ② 评审结论对账

**4/4 全部 APPROVE,无 REJECT**,故无需列 REJECT finding:

| 评审文件 | verdict(锚点) | 附带修正/建议(非 REJECT) |
|---|---|---|
| review-lane1.md | **APPROVE**(review-lane1.md:12、:115) | 2 项强制修正(review-lane1.md:108-109):report-lane1.md:87 import 边总数"13"应为 18(14 顶层 + 4 惰性);report-lane1.md:15、:22 文件总数"22"应为 30(14 .py + 2 .json + 14 .pyc)。review-lane1.md:111 依 contract.md:12 认为应修正后方可归档。 |
| review-lane2.md | **APPROVE**(review-lane2.md:73) | 2 条改进建议(review-lane2.md:78):F2 论证锚点由 docs/test-plan.md:10 升级为 :61;补记 serial_protocol 尺寸上限分支连间接行使亦无的事实。 |
| review-lane3.md | **APPROVE**(review-lane3.md:12、:93) | 3 条观察项(review-lane3.md:87-89):轨3 范围收窄已透明声明;全树枚举数 1264 vs 1273 差异部分未归因;verify 抽签未覆盖 windows/README.md(本轮已补)。 |
| review-tests.md | **APPROVE**(review-tests.md:9、:137) | F1–F3 非阻塞观察(review-tests.md:129-133):基线数字口径(passed vs passed/total)、E1 记录表述方式、可选旁证补强。 |

**防误读说明(两层结论区分)**:review verdict 的评审对象是"各轨报告的取证质量与结论推导",不是技能本身。各轨报告对技能自身的二值结论为:轨1 **APPROVE**(report-lane1.md:11、:124)、轨2 **REJECT**(report-lane2.md:108;finding = F1 基线漂移 :112、F2 零引用模块 :113、F3 共用核心缺位 :114、F4 缺库行为不一致 :115)、轨3 **REJECT**(report-lane3.md:238;finding = 唯一死链 README.md:33 → dist\SerialWorkbench.exe,:198-202)、测试证据按契约不设结论(test-evidence.md:9;contract.md:31)。因此"评审全 APPROVE"不能读作"技能无问题"——技能侧现有 2 个 REJECT 待整改,整改方向见 report-lane2.md:118 与 report-lane3.md:202。

## 4 ③ 本批 changedPaths 与 contract §1 范围对账

### 4.1 现存全部文件实测枚举(【枚举】,2026-11-06,本文件写入前)

命令(逐字):

```powershell
$dir = 'C:\Users\E0465\agent-workspace\workspace\skills\serial-debug\docs\batches\b-20261106-audit-pipeline'
Get-ChildItem -LiteralPath $dir -File | Sort-Object Name | ForEach-Object {
  $b = [System.IO.File]::ReadAllBytes($_.FullName)
  $bom = ($b.Length -ge 3 -and $b[0] -eq 239 -and $b[1] -eq 187 -and $b[2] -eq 191)
  '{0} | BOM={1} | {2}' -f $_.Name, $bom, $b.Length
}
```

实测输出(逐字):18 个文件、0 个子目录;父目录 docs\batches\ 下仅 b-20261106-audit-pipeline 一个子目录(【枚举】),故批次目录内全部文件即本批 changedPaths。

```text
contract.md | BOM=False | 3553
report-lane1.md | BOM=False | 14876
report-lane2.md | BOM=False | 14961
report-lane3.md | BOM=False | 20707
requirements.md | BOM=False | 1800
review-lane1.md | BOM=False | 17541
review-lane2.md | BOM=False | 11995
review-lane3.md | BOM=False | 10733
review-tests.md | BOM=False | 12204
test-evidence.md | BOM=False | 14969
verify-lane1.md | BOM=False | 12680
verify-lane2.md | BOM=False | 7145
verify-lane3.md | BOM=False | 7925
verify-tests.md | BOM=False | 15247
warmup-lane1.md | BOM=False | 1981
warmup-lane2.md | BOM=False | 1149
warmup-lane3.md | BOM=False | 1385
warmup-qa.md | BOM=False | 1521
```

**本批 changedPaths = 19 个文件(上述 18 个 + 本文件)**,按产出阶段分类:

| 阶段 | 文件 |
|---|---|
| 规格与契约 | requirements.md、contract.md |
| warmup 线索 | warmup-lane1.md、warmup-lane2.md、warmup-lane3.md、warmup-qa.md |
| 轨报告(contract §2 规格产出) | report-lane1.md、report-lane2.md、report-lane3.md |
| 测试证据(contract §2 规格产出) | test-evidence.md |
| verify 抽查 | verify-lane1.md、verify-lane2.md、verify-lane3.md、verify-tests.md |
| review 评审 | review-lane1.md、review-lane2.md、review-lane3.md、review-tests.md |
| 集成 | integration-report.md(本文件) |

### 4.2 与 contract §1 对账

【实测】git status(live 工作区根,只读,本文件写入前,2026-11-06):`& 'C:\Program Files\Git\cmd\git.exe' -C 'C:\Users\E0465\agent-workspace\workspace' status --porcelain=v1` 输出仅一行 `?? skills/serial-debug/docs/batches/`(exit 0)——批次目录整体未跟踪,即本批 changedPaths 全部为新增文件,无任何已跟踪文件被修改/删除(与 review-tests.md:127 的旁证一致)。

| # | 对账项 | contract §1 要求(锚点) | 实测 | 结论 |
|---|---|---|---|---|
| 1 | 写入位置 | 仅可写本批次目录(contract.md:9) | 19 个文件全部位于 docs/batches/b-20261106-audit-pipeline/ 内;git status 唯一变动即该目录(§4.2 实测) | 符合 |
| 2 | 禁改/删既有文件 | contract.md:9 | git status 无任何已跟踪文件处于修改/删除状态(§4.2 实测) | 符合 |
| 3 | UTF-8 无 BOM | contract.md:10 | 18 个既有文件首 3 字节实测均非 EF BB BF(§4.1);本文件写毕回读复验(§6) | 符合 |
| 4 | 结论二值 | 每轨结论仅 APPROVE/REJECT(contract.md:11) | 三轨报告均给出二值结论:APPROVE / REJECT / REJECT(report-lane1.md:11、report-lane2.md:108、report-lane3.md:238);test-evidence 按契约不设(contract.md:31、test-evidence.md:9) | 符合 |
| 5 | 锚点纪律 | 引用事实必须带锚点,不得臆测(contract.md:12) | 经 verify + review 双轮独立抽查/评审,各报告锚点可回读;唯一例外为 report-lane1.md 两处无锚点汇总计数且与自身内容矛盾,已被列为强制修正(review-lane1.md:108-111) | 基本符合,2 处待修 |
| 6 | 三轨范围 | 轨1 scripts/ 清单、轨2 tests/ 映射不跑 pytest、轨3 六处入口文档(contract.md:7,引 requirements.md:9) | 轨1 覆盖 scripts/ 16 个源文件(report-lane1.md:26-41);轨2 覆盖 tests/ 20 个文件且未跑 pytest(report-lane2.md:13-38、:3);轨3 仅审三份入口文档(SKILL.md、README.md、windows/README.md),AGENTS.md、docs/、references/ 内部引用未审——report-lane3.md:17 透明声明按任务指令收窄,review-lane3.md:87 列为观察项 | 轨1/轨2 符合;轨3 范围收窄(已声明的偏差,是否补审由上游裁量) |
| 7 | 禁跑 pytest | 禁跑一切写盘命令,含 pytest(contract.md:9) | test-evidence.md 未跑 pytest(test-evidence.md:15);但 verify-tests.md 复核轮实跑了 pytest 单节点(C5/C6,verify-tests.md:33-34、:113-156),追加 `-p no:cacheprovider` 与 `PYTHONDONTWRITEBYTECODE=1`(verify-tests.md:19-23),并以复跑前后目录快照一致证明零落盘(verify-tests.md:181-186) | 与"含 pytest"字面条款存在张力;实际落盘为零,是否构成违约由上游裁定(不臆测) |
| 8 | 产出数量 | contract §2:"产出 4 份,均在本批次目录"(contract.md:15) | 4 份规格产出(report-lane1/2/3.md、test-evidence.md)全部在位;另有规格/契约 2 份、warmup 4 份、verify 4 份、review 4 份、集成 1 份,共 15 份流水线阶段产物,均在 §1 允许的批次目录内 | 规格产出齐备;阶段产物超出"4 份"字面清单,但写入位置未违 §1 硬约束(contract.md:9) |

## 5 ④ 遗留事项与建议

### 5.1 报告侧(本批产物待办,均因只读硬约束未改)

1. **report-lane1.md 两处汇总计数修正**(review-lane1.md:108-109 强制修正项)::87 import 边总数"13"→"18(14 顶层 + 4 惰性)"(verify-lane1.md:99-104 与 review-lane1.md:68-72 双重独立证实);:15、:22 文件总数"22"→"30"(review-lane1.md:61-66)。
2. **轨3 范围补审**:requirements.md:9 与 contract.md:7 定义轨3 为六处入口文档,report-lane3.md:17 收窄为三份;AGENTS.md、docs/、references/ 内部引用存活性未经核验(review-lane3.md:87)。
3. **verify-tests.md pytest 复跑的契约裁定**:见 §4 对账项 7;建议未来批次契约对"零落盘参数化 pytest 复跑是否属禁跑范围"显式写明例外条款。
4. **全树枚举数差异**:report-lane3.md:23 记 1264,review-lane3.md:88 实测 1273(其写入前);差 5 可由批次产出解释,其余 3–4 个差异未归因(不臆测),不影响死链判定与 26 目标核验结论(review-lane3.md:88)。
5. **review-lane2.md:78 两条报告修订建议**(F2 锚点升级至 docs/test-plan.md:61、补记 serial_protocol 上限分支连间接行使亦无)。

### 5.2 技能侧(审计发现,本批只读未改)

6. **死链**:README.md:33 → dist\SerialWorkbench.exe(`dist` 目录整体不存在;report-lane3.md:198-202;修复建议见 :202——改为条件表述或移除现存性断言)。
7. **测试覆盖缺口**(report-lane2.md:108-115):F1 基线漂移(docs/test-plan.md:49 的 101 vs progress/progress.md:24 的 171);F2 serial_protocol.py、serial_service_cli.py、serial_gui_qt_prototype.py、serial_bringup_settings.json 在 tests/ 零引用;F3 共用核心四模块中 serial_protocol.py、serial_common.py 无直接用例;F4 tests/test_ui_bringup.py:16、tests/test_ui_settings_layout.py:8 顶层无守卫 import PySide6。
8. **本机 PATH 环境问题**:powershell 预设用例失败为环境差异、非代码回归(test-evidence.md:169);治本三选项见 test-evidence.md:190(持久 PATH / 代码层 %SystemRoot% 兜底 / 测试层 skipUnless)。

### 5.3 建议(按成本与收益排序)

- 解除只读后的整改顺序:① README.md:33 表述修复(一句改写,report-lane3.md:239);② docs/test-plan.md:49 基线同步(F1);③ serial_protocol.py、serial_common.py 补直接用例(F3);④ 2 个 UI 测试文件补 HAVE_QT 守卫(F4);⑤ report-lane1.md 两处数字修正(§5.1-1)。轨2/轨3 整改后可复审转 APPROVE(report-lane2.md:118)。
- 契约流程:后续批次若沿用 verify 复跑环节,先裁定 pytest 例外条款(§5.1-3);轨3 若需完整覆盖 requirements.md:9,补审 AGENTS.md、docs/、references/(§5.1-2)。

## 6 回读声明(【产物】)

本文件写毕后已回读全文核验:所引 verify/review/report/contract/requirements 各锚点与当轮读取一致;§4.1/§4.2 实测输出与本轮命令逐字一致;编码 UTF-8 无 BOM(写毕实测本文件首 3 字节非 EF BB BF)。
