# verify-lane3.md — b-20261106-audit-pipeline qa-1 独立抽查 report-lane3.md

## 1 头部

| 项 | 值 |
| --- | --- |
| 文件名 | verify-lane3.md |
| 批次号 | b-20261106-audit-pipeline |
| 日期 | 2026-11-06 |
| 角色 | qa-1(测试工程师),对轨3报告做独立抽查 |
| 对象 | report-lane3.md(245 行;轨3 入口文档相对路径引用存活性,报告自评 REJECT) |
| 抽查结论 | **PASS**(3/3 抽中引用实测与报告一致;统计数对账全项相符,未见臆测) |

## 2 只读声明与抽查口径

- 只读:本次抽查未改/删任何既有代码/配置/文档;所用命令均为只读(随机数、Get-Content、Test-Path、内容检索),唯一写入为本文件,位于批次目录内,符合 contract.md:9。产出 UTF-8 无 BOM(写毕回读核验,见 §6)。
- 抽查口径(每条抽中引用两步实测,任一步不成立即记「与报告不符」):
  1. 源锚点回读:报告所称「来源锚点」行确实逐字含该「引用写法」【行锚】;
  2. 目标实际访问:`Test-Path -LiteralPath`,根 = `C:\Users\E0465\agent-workspace\workspace\skills\serial-debug`。
- 判定规则:3 条抽中引用全部与报告主张一致,且统计对账(引用总数 = 存活 + 坏锚点)成立 → PASS;任一不成立 → FAIL。
- 独立取证:全部证据为 qa-1 当轮亲自读取/实测/检索取得(contract.md:38);证据类型标注依 requirements.md:16。

## 3 随机抽样方法(固定种子,可复现)

- 抽样框:report-lane3.md §2.1–§2.3 引用清单按文档顺序拼接为 68 条——§2.1 #1–#19 = 序号 1–19,§2.2 #1–#31 = 序号 20–50,§2.3 #1–#18 = 序号 51–68(分节数见 report-lane3.md:111、:135、:171),与报告「引用总数 68」同口径(report-lane3.md:13)。
- 随机命令(2026-11-06 执行;固定种子保证第三方可复现同一抽签):

```powershell
[void](Get-Random -SetSeed 20261106); $sel = Get-Random -InputObject (1..68) -Count 3; ($sel | Sort-Object) -join ', '
```

- 实测输出(逐字):`18, 24, 37`
- 映射结果:序号 18 → §2.1 #18(report-lane3.md:132);序号 24 → §2.2 #5(report-lane3.md:143);序号 37 → §2.2 #18(report-lane3.md:156)。

## 4 三条抽中引用实测(3/3 与报告一致)

| 抽中序号 | 报告条目(报告行锚) | 报告主张 | 源锚点回读(引用写法在位) | 目标实测 | 判定 |
| --- | --- | --- | --- | --- | --- |
| 18 | SKILL.md:123 → `references/hardware-safety.md`(report-lane3.md:132) | 活 | SKILL.md:123 逐字含「Read `references/hardware-safety.md` before changing baud, wiring, voltage levels, RTS, DTR, reset/boot lines…」【行锚】 | True | 一致 |
| 24 | README.md:20 → `windows/serial_gui.cmd`(report-lane3.md:143) | 活 | README.md:20 逐字含「`windows/serial_gui.cmd` 会自动优先使用 `.venv` 中的 Python…」【行锚】 | True | 一致 |
| 37 | README.md:59 → `windows/detect_serial_port.py`(report-lane3.md:156) | 活 | README.md:59 逐字含「执行 `python windows/detect_serial_port.py --list-json`…」【行锚】 | True | 一致 |

目标实测命令(逐字,2026-11-06):

```powershell
$root = 'C:\Users\E0465\agent-workspace\workspace\skills\serial-debug'
foreach ($t in @('references\hardware-safety.md','windows\serial_gui.cmd','windows\detect_serial_port.py','dist\SerialWorkbench.exe','dist')) {
  '{0} => {1}' -f $t, (Test-Path -LiteralPath (Join-Path $root $t))
}
```

实测输出(逐字):

```text
references\hardware-safety.md => True
windows\serial_gui.cmd => True
windows\detect_serial_port.py => True
dist\SerialWorkbench.exe => False
dist => False
```

### 4.1 附带交叉:报告唯一「死」条目独立复测(非抽中条目,补充覆盖)

- 对象:§2.2 #13(report-lane3.md:151,README.md:33 → `dist\SerialWorkbench.exe`,报告主张**死**;明细 report-lane3.md:198-202)。
- 源锚点回读:README.md:33 逐字含「免安装单文件版:`dist\SerialWorkbench.exe`(PyInstaller 打包…)」;同句另含 `windows\build_exe.cmd` 与 `.venv`,与 report-lane3.md:151-153 三条目一一对应【行锚】。
- 目标实测:`dist\SerialWorkbench.exe => False`、`dist => False`(§4 输出末两行)——报告主张「死」属实。
- 定性复核:.gitignore:9 逐字为 `dist/`,佐证 report-lane3.md:200 的「gitignore 构建产物」定性【行锚】。

## 5 统计数对账(引用总数 = 存活 + 坏锚点)

方法 A(pwsh 程序化逐行解析;环境注:本机 pwsh 的 `Get-Content` 默认按 ANSI/GBK 解码,会把 UTF-8 中文读成乱码——实测「同左 | 活 | T1 实测」被读作「鍚屽乏 | 娲?| T9 瀹炴祴」——致中文匹配落空,必须显式 `-Encoding UTF8`):

```powershell
$p = 'C:\Users\E0465\agent-workspace\workspace\skills\serial-debug\docs\batches\b-20261106-audit-pipeline\report-lane3.md'
$huo = [string][char]0x6D3B; $si = [string][char]0x6B7B   # 活 / 死
$alivePat = '\|\s*' + $huo + '\s*\|'; $deadPat = '\*\*' + $si + '\*\*'
$lines = Get-Content -LiteralPath $p -Encoding UTF8
"total-lines=$($lines.Count)"; "idx114=[$($lines[114])]"
$sec = ''; $rows = @{}; $a = @{}; $d = @{}
foreach ($l in $lines) {
  if ($l -match '^### (2\.[123]) ') { $sec = $Matches[1]; continue }
  if ($l -match '^## 3\.') { $sec = ''; continue }
  if ($sec) {
    if ($l -match '^\|\s*\d+\s*\|') { $rows[$sec] = 1 + $rows[$sec] }
    if ($l -match $alivePat) { $a[$sec] = 1 + $a[$sec] }
    if ($l -match $deadPat) { $d[$sec] = 1 + $d[$sec] }
  }
}
foreach ($k in '2.1','2.2','2.3') { "{0} rows={1} huo={2} si={3}" -f $k, $rows[$k], $a[$k], $d[$k] }
"total rows={0} huo={1} si={2}" -f (($rows['2.1'])+($rows['2.2'])+($rows['2.3'])), (($a['2.1'])+($a['2.2'])+($a['2.3'])), (($d['2.1'])+($d['2.2'])+($d['2.3']))
```

实测输出(逐字;`si=` 为空即该节 0 死;idx114 即报告第 115 行,回读成功佐证编码正确、共 245 行):

```text
total-lines=245
idx114=[| 1 | SKILL.md:19 | `windows\serial_console.cmd` | 同左 | 活 | T1 实测 |]
2.1 rows=19 huo=19 si=
2.2 rows=31 huo=30 si=1
2.3 rows=18 huo=18 si=
total rows=68 huo=67 si=1
```

方法 B(独立第二法,ripgrep 内容检索):结果列为「活」的行命中 67 行(行号 115–133、139–150、152–169、175–192,全落 §2.1–§2.3 表内);「**死**」唯一命中 report-lane3.md:151;§2.0 目标核验表(T 表)`| True |` 25 行 + `| **False** |` 1 行(report-lane3.md:61,T19)合计 26 行。两法合计数逐项一致【检索】。

对账表:

| 对账项 | 报告主张(锚点) | 本抽查实测(A/B 两法一致) | 对账 |
| --- | --- | --- | --- |
| §2.1 引用数 | 19 条:19 活 / 0 死(report-lane3.md:111) | rows=19;活 19;死 0 | 相符 |
| §2.2 引用数 | 31 条:30 活 / 1 死(report-lane3.md:135) | rows=31;活 30;死 1 | 相符 |
| §2.3 引用数 | 18 条:18 活 / 0 死(report-lane3.md:171) | rows=18;活 18;死 0 | 相符 |
| 引用总数 | 68 = 19+31+18(report-lane3.md:11、:13) | 68 | 相符 |
| 存活 + 坏锚点 | 67 + 1(report-lane3.md:13) | 67 + 1 | 相符 |
| 对账等式 | 引用总数 = 存活 + 坏锚点(report-lane3.md:237) | 68 = 67 + 1 | 相符 |
| 去重目标 | 26 个:活 25 / 死 1(report-lane3.md:13) | T 表 26 行 = True 25 + False 1 | 相符 |

## 6 结论

- **PASS**:固定种子随机抽出 3 条引用(序号 18/24/37,§4),源锚点与目标实测全部与 report-lane3.md 主张一致;统计数对账全项相符——引用总数 68 = 存活 67 + 坏锚点 1,去重目标 26 = 25 + 1;报告唯一死链(README.md:33 → dist\SerialWorkbench.exe)经独立复测确为死(§4.1),其 gitignore 定性有 .gitignore:9 佐证。
- 边界说明:本 PASS 表征「report-lane3.md 的抽查数据与统计可信」;该报告对技能文档自身给出的 REJECT(report-lane3.md:238)系按其声明的判定标准(report-lane3.md:236,任一失效即 REJECT)得出,与本 PASS 不矛盾。
- 回读核验(【产物】):本文件写毕后已回读全文核对锚点与数字;编码 UTF-8 无 BOM(实测文件首 3 字节非 EF BB BF)。
