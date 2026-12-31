# test-evidence.md — 测试证据

| 项 | 值 |
| --- | --- |
| 文件 | test-evidence.md |
| 批次 | b-20261106-audit-pipeline |
| 日期 | 2026-11-06 |
| 轨名 | 测试证据(qa-2 · 实现轨) |
| 结论 | 不适用——证据文件不设 APPROVE/REJECT,判定归各轨报告(contract.md:31) |

规格依据:contract.md:29-31(§2 test-evidence 章节与条目)、contract.md:36-39(§4 证据纪律);锚点格式按 contract.md:37(仓库文件相对 serial-debug 根,本批目录内文件相对本目录)。本文件聚焦:powershell 预设失败用例的完整证据链、判定,与内网机复跑最小命令。

## 2 只读声明

- **未跑 pytest**:contract.md:9(§1 硬约束 1)禁跑一切写盘命令(含 pytest;requirements.md:8、:12 同旨)。pytest 会在 rootdir 生成 `.pytest_cache/` 与 `__pycache__`(写盘),故本审计内一律不执行;代码级验证全部以 `python -B -c` 内存执行完成(`-B` 禁止写 .pyc/`__pycache__`,见 §4.2 E3/E5)。
- **未修改/未删除任何既有代码、配置、文档**;唯一写入为本文件(位于本批次目录 docs/batches/b-20261106-audit-pipeline/ 内,UTF-8 无 BOM)。
- 实测手段(全部无落盘副作用):
  - 只读探测:`Test-Path`、`$env:Path` 读取、`Get-ItemProperty`(注册表读取)、目录/文件枚举;
  - 代码执行:技能 venv Python 以 `python -B -c` 内存执行,仅调用纯函数 `resolve_spec`(scripts/process_terminal.py:49)与 `shutil.which`,不 spawn 子进程(resolve_spec 只构造 argv,不启动进程;子进程启动在 ProcessTerminal.__init__ 的 Popen,scripts/process_terminal.py:107-110,本次未调用)、不触碰串口/网络;
  - 会话内 `$env:Path` 前置修正仅作用于当前 pwsh 进程及其子进程,进程退出即失效,不改注册表/任何持久配置。
- 实测时间与环境:2026-11-06,本机 DSH 会话派生的 pwsh 进程;命令与输出在 §4 原文摘录。

## 3 基线静态核对(【行锚】)

| 项 | 记录原文(节选) | 锚点 |
| --- | --- | --- |
| test-plan.md 基线 | "当前基线:101 项全部通过(2026-10-20 本机 offscreen 实测约 530 秒……上一记录 77 项已过期——其后并行会话新增了测试,未同步更新基线)" | docs/test-plan.md:49 |
| progress.md 记录 | 2026-11-05:"全套 171 项测试绿(1 项 powershell 预设失败为本机 PATH 精简找不到 powershell.exe,环境问题非代码回归)" | progress/progress.md:24 |
| warmup 线索 | "2026-11-05 全量 171 passed / 1 failed,唯一失败即本用例" | warmup-qa.md:9 |

静态核对结论:

1. 两处基线数字不一致(101 @2026-10-20 vs 171 @2026-11-05)。docs/test-plan.md:49 自述基线更新滞后机制("并行会话新增了测试,未同步更新基线"),101→171 差异形态与该机制一致;本审计未跑 pytest(contract.md:9),无法实测复核当前通过数,该差异按 contract.md:23 归轨2 列为发现,本文件仅记录核对事实。
2. 复跑前提的环境事实(实测,详见 §4.2 E4 与 §4.4 说明):docs/test-plan.md:46 规定的运行方式 `.venv\Scripts\python.exe -m pytest tests -q` 所指的技能自带 `.venv` 当前无 pytest(实测 `ModuleNotFoundError: No module named 'pytest'`;`.venv/pyvenv.cfg:2` include-system-site-packages = false);父级 venv(`C:\Users\E0465\agent-workspace\.venv`,其 pyvenv.cfg include-system-site-packages = true)与系统 Python 3.10 均实测可 `import pytest`(版本 9.0.3)。复跑命令据此选父级 venv(§4.4)。

## 4 环境差异:powershell 预设失败完整证据链

### 4.1 现象与记录来源

- 失败用例:`ProcessSpecTests.test_powershell_preset_uses_command_dash`(tests/test_process_terminal.py:134;类定义 tests/test_process_terminal.py:125)——:135 调 `resolve_spec('proc://powershell')`,:136 断言 argv 含 `'-Command'`,:137 断言 `'-Command'` 的下一个参数为 `'-'`,:138 断言 init 含 `b'OutputEncoding'`。该类与该方法(:125-138)无 skipUnless/skipIf 环境守卫(全文件唯一的 skip 在 :154,属 CmdPresetSmokeTests)。
- 记录(静态读取):progress/progress.md:24(2026-11-05,全套 171 项,1 项 powershell 预设失败,归因本机 PATH 精简找不到 powershell.exe,环境问题非代码回归);warmup-qa.md:9(线索:171 passed / 1 failed,唯一失败即本用例,单跑 FAILED (errors=1))。
- 按 contract.md:31 与 contract.md:38(独立取证:warmup 仅作线索,须回读原文件/亲测复核),下述 E1–E5 均为本轮(2026-11-06)亲自读取/实测取得。

### 4.2 证据链

**E1【实测】shutil.which 探测输出**

命令(代表形式;对技能自带 venv、父级 venv、系统 Python 三个解释器各执行一次):

```powershell
& 'C:\Users\E0465\agent-workspace\workspace\skills\serial-debug\.venv\Scripts\python.exe' -B -c "import shutil,sys; print(sys.version.split()[0], shutil.which('pwsh'), shutil.which('powershell'))"
```

实际输出(三个解释器一致,均为 Python 3.10.0rc1):

```text
[which] skill-venv  py 3.10.0rc1 | pwsh = None | powershell = None
[which] parent-venv py 3.10.0rc1 | pwsh = None | powershell = None
[which] system-py    3.10.0rc1 | pwsh = None | powershell = None
```

即 `shutil.which('pwsh')` 与 `shutil.which('powershell')` 均返回 `None`——scripts/process_terminal.py:63 的两个探测目标全部落空。

**E2【行锚】resolve_spec 的 fail-closed 设计依据(scripts/process_terminal.py)**

| 锚点 | 事实 |
| --- | --- |
| scripts/process_terminal.py:25-26 | `SpecError(ValueError)`:proc:// 规格无法解析时抛出的专用异常 |
| scripts/process_terminal.py:52 | resolve_spec 文档串明示预设集合与解析顺序:"Presets: proc://cmd, proc://powershell (prefers pwsh), proc://python. Anything else after the scheme is resolved as an executable on PATH." |
| scripts/process_terminal.py:57-58 | 空 spec → SpecError(fail-closed) |
| scripts/process_terminal.py:62-65 | powershell/pwsh 预设:`exe = shutil.which('pwsh') or shutil.which('powershell')`(:63);`if exe is None: raise SpecError('未找到 PowerShell（powershell.exe / pwsh.exe）')`(:64-65) |
| scripts/process_terminal.py:71-74 | 通用可执行名同样 which 落空即 SpecError(fail-closed 同构;:71 允许 isfile 全路径直供) |
| scripts/process_terminal.py:107-112 | 子进程 Popen 失败包装为 OSError 上抛,不静默吞错 |

配套设计测试(证明"找不到即抛错"是既定行为而非本次更新引入的回归):

- tests/test_process_terminal.py:126-128 `test_unknown_preset_fails_closed`:未知可执行名必须抛 SpecError;
- tests/test_process_terminal.py:130-132 `test_empty_spec_fails_closed`:空 spec 必须抛 SpecError。

**E3【实测】SpecError 复现(未跑 pytest,`python -B -c` 内存执行)**

```python
import sys
sys.path.insert(0, r'C:\Users\E0465\agent-workspace\workspace\skills\serial-debug\scripts')
import process_terminal as pt
import shutil
print('  which(pwsh)       =', shutil.which('pwsh'))
print('  which(powershell) =', shutil.which('powershell'))
try:
    pt.resolve_spec('proc://powershell')
    print('  resolve_spec returned without error')
except pt.SpecError as exc:
    print('  SpecError raised :', ascii(str(exc)))
```

输出:

```text
which(pwsh)       = None
which(powershell) = None
SpecError raised : '\u672a\u627e\u5230 PowerShell\uff08powershell.exe / pwsh.exe\uff09'
```

ascii 解码即 `未找到 PowerShell（powershell.exe / pwsh.exe）`,与 scripts/process_terminal.py:65 的消息逐字一致。tests/test_process_terminal.py:135 的调用在同一环境命中同一条 raise,用例必以 error 结束(与 warmup-qa.md:9 记录的 errors=1 现象吻合)。

**E4【实测】环境事实:为什么 which 落空**

当前进程 PATH 实测快照(共 7 条):

```text
C:\Users\E0465\AppData\Local\Programs\Python\Python310
C:\Users\E0465\AppData\Local\Programs\Python\Python310\Scripts
C:\QUAN\App\vscode
C:\Windows\System32
C:\QUAN\App\node_modules\.bin
C:\Users\E0465\AppData\Local\Microsoft\WindowsApps
C:\QUAN\App\docling-offline-portable-py311-win64
```

四项探测结果:

```text
[exist] C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe : True
[exist] C:\Program Files\PowerShell\7\pwsh.exe                     : False
[path ] process PATH contains C:\Windows\System32                  : True
[path ] process PATH contains any WindowsPowerShell entry          : False
[reg  ] HKCU persisted PATH contains WindowsPowerShell\v1.0        : True
[reg  ] HKLM persisted PATH contains WindowsPowerShell\v1.0        : False
```

解读(仅陈述实测事实):进程 PATH 含 `C:\Windows\System32` 但不含任何 WindowsPowerShell 目录;`powershell.exe` 实体存在、仅当前进程 PATH 不可达,`pwsh.exe`(PowerShell 7)未安装;注册表持久用户 PATH(HKCU\Environment\Path)已含 `WindowsPowerShell\v1.0` 而当前进程环境未取得该目录——二者不一致,故复跑须在进程内显式修正 PATH(§4.4)。该不一致由哪条进程链造成不在本审计范围(不臆测)。

**E5【实测】PATH 修正后按用例断言逐条等价复算(仍不跑 pytest)**

```powershell
$env:Path = 'C:\Windows\System32\WindowsPowerShell\v1.0;' + $env:Path   # 仅当前 pwsh 进程
& 'C:\Users\E0465\agent-workspace\workspace\skills\serial-debug\.venv\Scripts\python.exe' -B -c <下述代码>
```

```python
import sys
sys.path.insert(0, r'C:\Users\E0465\agent-workspace\workspace\skills\serial-debug\scripts')
import process_terminal as pt
import shutil
print('  which(pwsh)       =', shutil.which('pwsh'))
print('  which(powershell) =', shutil.which('powershell'))
argv, env, init, cwd = pt.resolve_spec('proc://powershell')
print('  argv              =', argv)
print('  assert1 -Command in argv         :', '-Command' in argv)                 # 对应 tests/test_process_terminal.py:136
print('  assert2 argv[after -Command]==-  :', argv[argv.index('-Command') + 1] == '-')  # 对应 :137
print('  assert3 OutputEncoding in init   :', b'OutputEncoding' in init)           # 对应 :138
```

输出:

```text
which(pwsh)       = None
which(powershell) = C:\Windows\System32\WindowsPowerShell\v1.0\powershell.EXE
argv              = ['C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.EXE', '-NoProfile', '-NoLogo', '-Command', '-']
assert1 -Command in argv         : True
assert2 argv[after -Command]==-  : True
assert3 OutputEncoding in init   : True
```

即 tests/test_process_terminal.py:136-138 三条断言在 PATH 修正后全部成立:argv 构成与 scripts/process_terminal.py:66-67 的预设(`[exe, '-NoProfile', '-NoLogo', '-Command', '-']`)一致;init 的 `OutputEncoding` 字节串来自 POWERSHELL_INIT(scripts/process_terminal.py:22,:67 传入)。注:`powershell.EXE` 大写扩展名是 `shutil.which` 在 Windows 按 PATHEXT 命中的返回原样,非笔误。

### 4.3 判定

**判定:powershell 预设失败为环境差异,非代码回归。**依据:

1. 失败直接原因 = E1 的 which 双落空,触发 scripts/process_terminal.py:64-65 的显式 SpecError;"找不到即抛错"是既定 fail-closed 设计且有配套测试锁定(E2:tests/test_process_terminal.py:126-128、:130-132),行为与设计一致;
2. `powershell.exe` 实体存在、仅当前进程 PATH 不可达(E4),属机器环境状态,代码输入与逻辑未变化;
3. 不改任何代码、仅在进程内前置 PATH 目录,用例三条断言即全部成立(E5);
4. 与 progress/progress.md:24 的记录归因一致("本机 PATH 精简找不到 powershell.exe,环境问题非代码回归")。

### 4.4 内网机复跑最小命令(含 PATH 修正变量)

```powershell
cd C:\Users\E0465\agent-workspace\workspace\skills\serial-debug
$env:Path = "$env:windir\System32\WindowsPowerShell\v1.0;$env:Path"     # PATH 修正变量:仅当前进程,不落盘
& C:\Users\E0465\agent-workspace\.venv\Scripts\python.exe -m pytest "tests\test_process_terminal.py::ProcessSpecTests::test_powershell_preset_uses_command_dash" -v
```

说明:

- 运行器取父级 venv Python(实测 `import pytest` → 9.0.3):技能自带 `.venv` 实测无 pytest(`ModuleNotFoundError: No module named 'pytest'`;`.venv/pyvenv.cfg:2` include-system-site-packages = false),docs/test-plan.md:46 的 `.venv\Scripts\python.exe -m pytest` 在当前树上无法直接执行;系统 Python(`C:\Users\E0465\AppData\Local\Programs\Python\Python310\python.exe`,实测 pytest 9.0.3)等价可用。
- 节点 ID 由 tests/test_process_terminal.py:125(类)+ :134(方法)构成;测试文件自置 `scripts/` 入 sys.path(tests/test_process_terminal.py:9-11),根目录与 tests/ 均无 conftest.py / pytest.ini / pyproject.toml / setup.cfg(实测枚举,五项全 False),单节点收集不涉 Qt,无需 `QT_QPA_PLATFORM=offscreen`(该变量是全套 L0–L2 跑法的要求,docs/test-plan.md:45-47)。
- 预期结果:带 PATH 修正行 → PASSED(§4.2 E5 已按断言等价复算);去掉修正行复跑 → 复现 errors=1(§4.2 E3;warmup-qa.md:9 记录的 2026-11-05 现象)。
- 该命令属审计后复验动作,本审计未执行(contract.md:9:pytest 写盘,禁跑);pytest 执行时会在 rootdir 生成 `.pytest_cache/` 与 `__pycache__`,属正常测试副产物。
- 治本参考(不在本审计改动范围,仅供决策):①持久层:HKCU 用户 PATH 已含该目录(E4 实测),由更新后的持久环境新起的进程可直接解析;②代码层:powershell 预设可仿 scripts/serial_bringup.py:64-66 的 `%SystemRoot%` 全路径兜底模式(warmup-qa.md:14 线索,行号已回读核实);③测试层:可为该用例加 which 探测的 skipUnless 并显式断言 SpecError 分支(warmup-qa.md:15 线索)。

## 5 证据小结

| # | 证据 | 来源 | 锚点/复现方式 |
| --- | --- | --- | --- |
| E1 | `shutil.which('pwsh')` / `shutil.which('powershell')` = None / None(三个解释器一致) | 实测 | §4.2 E1 命令+输出;对应 scripts/process_terminal.py:63 |
| E2 | resolve_spec 对 powershell 预设 which 落空即抛 SpecError;空 spec/未知名同构 fail-closed;有配套设计测试 | 静态读取 | scripts/process_terminal.py:25-26、:52、:57-58、:62-65、:71-74、:107-112;tests/test_process_terminal.py:126-128、:130-132 |
| E3 | 实测复现 SpecError,消息与源码 :65 逐字一致 | 实测 | §4.2 E3 命令+输出 |
| E4 | 进程 PATH 7 条无 WindowsPowerShell 目录;powershell.exe 实体存在;pwsh.exe 未安装;HKCU 持久 PATH 已含该目录而当前进程未取得 | 实测 | §4.2 E4 快照+探测输出 |
| E5 | PATH 前置修正后 which 命中全路径,用例 :136-138 三断言等价复算全 True | 实测 | §4.2 E5 命令+输出 |
| 判定 | powershell 预设失败 = 环境差异,非代码回归 | 综合上述 | §4.3;与 progress/progress.md:24 记录一致 |

- 未跑 pytest 及理由:contract.md:9(§1 硬约束 1,禁一切写盘命令含 pytest);代码级验证以 `python -B -c` 内存执行完成(E3/E5)。
- 基线静态核对:docs/test-plan.md:49(101)与 progress/progress.md:24(171)差异已记录(§3),归轨2 发现。
- 本文件不设 APPROVE/REJECT,判定归各轨报告(contract.md:31)。
