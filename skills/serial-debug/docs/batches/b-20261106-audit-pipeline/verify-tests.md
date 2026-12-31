# verify-tests.md — test-evidence.md 可复现性复核

| 项 | 值 |
| --- | --- |
| 文件 | verify-tests.md |
| 批次 | b-20261106-audit-pipeline |
| 日期 | 2026-11-06 |
| 复核人 | qa-2(测试工程师 · 复核轮) |
| 对象 | test-evidence.md 所载全部命令(含 PATH 修正版)及其"实测"声明 |
| 结论 | 可复现:6/6 命令 PASS,配套实测声明 7/7 一致;2 条注记与 4 条新观察(§3 注、§5)均不动摇判定 |

任务依据:批次协调方指令("逐条实跑其中的命令(含 PATH 修正版),核对输出与文中所记一致")。锚点格式沿用 contract.md:37:serial-debug 仓库内文件相对仓库根,本批目录内文件相对本目录,仓库之外文件以绝对路径标注。本文件为复核记录,不设 APPROVE/REJECT(判定归各轨报告,test-evidence.md:9、contract.md:31 同旨)。

## 2 复核方法与只读声明

- 逐条实跑 test-evidence.md 的命令:E1(test-evidence.md:50-52,对技能 venv、父级 venv、系统 Python 三个解释器各一次)、E3(:82-94)、E4 环境探测(:108-129)、E5 PATH 修正版(:135-152)、§4.4 复跑命令(:178-182)的"带 PATH 修正"与"去 PATH 修正"两个变体(预期见 :188);另复核文中以"实测"标注的配套事实(§4)。
- 环境:本机 DSH 会话派生的 pwsh 进程(每条命令独立新进程),2026-11-06;复核起始时进程 PATH 与 test-evidence.md:111-117 的 7 条快照逐条一致(§3 C3);末次时间戳探测 2026-11-06T14:03:06。
- E3/E5 代码块经 pwsh 单引号 here-string 原样传递,以技能 venv Python `python -B -c` 内存执行(E3 代码块自身未标注解释器,按 test-evidence.md:19 的声明取技能 venv)。
- **pytest 复跑的零落盘保障**(满足只读硬约束:仅可写本批次目录):在 §4.4 记录命令(test-evidence.md:178-182)之上仅追加两项不影响判定的参数——
  1. `-p no:cacheprovider`:不创建/不更新 .pytest_cache;
  2. `PYTHONDONTWRITEBYTECODE=1`:不写 .pyc。pytest 断言改写缓存的写入受 `sys.dont_write_bytecode` 守卫(实读系统 pytest 源码 C:\Users\E0465\AppData\Local\Programs\Python\Python310\Lib\site-packages\_pytest\assertion\rewrite.py:173 `write = not sys.dont_write_bytecode`)。
  被测用例所在类 ProcessSpecTests(tests/test_process_terminal.py:125-151)仅用 unittest 断言方法、无裸 assert、不用 cache 夹具,两项参数不改变通过/失败语义;其余要素(cwd=技能根、PATH 修正行原文、父级 venv 解释器、节点 ID、-v)与记录一致。零落盘经复跑前后目录快照比对证实(§6)。
- 未修改/未删除任何既有代码、配置、文档;未跑全量 pytest(仅上述单节点、零落盘方式);本次复核唯一写入为本文件(批次目录内,UTF-8 无 BOM)。

## 3 逐命令复核结果

| # | 命令(证据锚点) | 判定 | 实测输出摘要 |
| --- | --- | --- | --- |
| C1 | E1:三解释器 which 探测(test-evidence.md:50-52) | PASS | 三解释器均 `3.10.0rc1 None None`,与记录 :57-59 一致 |
| C2 | E3:SpecError 复现(test-evidence.md:82-94) | PASS | which 双 None;`SpecError raised : '\u672a\u627e\u5230 PowerShell\uff08powershell.exe / pwsh.exe\uff09'`,与 :99-101 一致(注①) |
| C3 | E4:PATH 快照 + 六项探测(test-evidence.md:108-129) | PASS | PATH 7 条逐条一致(:111-117);六项探测值全一致(:123-128) |
| C4 | E5:PATH 修正后断言复算(test-evidence.md:135-152) | PASS | 输出与 :157-162 逐行一致(含 `powershell.EXE`、argv、三断言 True)(注①) |
| C5 | §4.4 带 PATH 修正 pytest(test-evidence.md:178-182) | PASS | `1 passed in 0.04s`(exit 0),pytest-9.0.3 / Python 3.10.0rc1,符合 :188 预期"带 PATH 修正行 → PASSED"(注②③) |
| C6 | §4.4 去 PATH 修正 pytest(预期 test-evidence.md:188) | PASS | `1 failed in 0.10s`(exit 1):SpecError 抛自 scripts/process_terminal.py:65,调用点 tests/test_process_terminal.py:135,复现 :188 预期与 warmup-qa.md:9 现象(注③④) |

注①(转录差异,不影响判定):E3/E5 的记录输出块(test-evidence.md:99-101、:157-162)省略了代码 print 语句实际输出的行首两空格(:87-88、:93、:145-151);实测输出带该前缀,实质内容逐字一致。
注②(零落盘偏差,不影响判定):C5/C6 追加 §2 所述两项参数;被测用例无裸 assert、不用 cache 夹具(实读 tests/test_process_terminal.py:125-151),判定语义不变。
注③(证据未记载的环境事实):C5/C6 头部显示 `rootdir: C:\Users\E0465\agent-workspace\workspace`、`configfile: pyproject.toml`,详见 §5 N1。
注④(措辞差异,不影响判定):pytest 对测试体内异常报 `1 failed`;test-evidence.md:188 与 warmup-qa.md:9 的 `errors=1` 为 unittest 措辞(2026-11-05 记录)。同一现象:用例因 resolve_spec 抛 SpecError 而未过。

### C1 E1:三解释器 which 探测

命令(test-evidence.md:51 代表形式,对三个解释器各执行一次):

```powershell
& '<解释器>' -B -c "import shutil,sys; print(sys.version.split()[0], shutil.which('pwsh'), shutil.which('powershell'))"
```

实测输出:

```text
--- skill-venv ---      → 3.10.0rc1 None None
--- parent-venv ---     → 3.10.0rc1 None None
--- system-py ---       → 3.10.0rc1 None None
```

与记录(test-evidence.md:54-60)一致:三个解释器均为 Python 3.10.0rc1,`shutil.which('pwsh')` / `shutil.which('powershell')` 均返回 None,即 scripts/process_terminal.py:63 的两个探测目标全部落空。**PASS**。

### C2 E3:SpecError 复现(技能 venv,`python -B -c`)

命令:test-evidence.md:83-93 代码原文执行。实测输出:

```text
  which(pwsh)       = None
  which(powershell) = None
  SpecError raised : '\u672a\u627e\u5230 PowerShell\uff08powershell.exe / pwsh.exe\uff09'
```

与记录(test-evidence.md:98-102)一致(注①);ascii 串解码 = `未找到 PowerShell（powershell.exe / pwsh.exe）`,与 scripts/process_terminal.py:65 的消息逐字一致。**PASS**。

### C3 E4:进程 PATH 快照与六项探测

复核进程 PATH 实测(7 条,顺序与值和 test-evidence.md:111-117 逐条一致):

```text
C:\Users\E0465\AppData\Local\Programs\Python\Python310
C:\Users\E0465\AppData\Local\Programs\Python\Python310\Scripts
C:\QUAN\App\vscode
C:\Windows\System32
C:\QUAN\App\node_modules\.bin
C:\Users\E0465\AppData\Local\Microsoft\WindowsApps
C:\QUAN\App\docling-offline-portable-py311-win64
```

六项探测(值与 test-evidence.md:123-128 一一对应):

```text
[exist] C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe : True
[exist] C:\Program Files\PowerShell\7\pwsh.exe : False
[path ] process PATH contains C:\Windows\System32 : True
[path ] process PATH contains any WindowsPowerShell entry : False
[reg  ] HKCU persisted PATH contains WindowsPowerShell\v1.0 : True
[reg  ] HKLM persisted PATH contains WindowsPowerShell\v1.0 : False
```

**PASS**。

### C4 E5:PATH 修正后按用例断言逐条等价复算

命令:`$env:Path = 'C:\Windows\System32\WindowsPowerShell\v1.0;' + $env:Path`(test-evidence.md:136 原文,仅当前进程)+ :141-151 代码,技能 venv `python -B -c`。实测输出:

```text
  which(pwsh)       = None
  which(powershell) = C:\Windows\System32\WindowsPowerShell\v1.0\powershell.EXE
  argv              = ['C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.EXE', '-NoProfile', '-NoLogo', '-Command', '-']
  assert1 -Command in argv         : True
  assert2 argv[after -Command]==-  : True
  assert3 OutputEncoding in init   : True
```

与记录(test-evidence.md:154-163)逐行一致(注①):argv 构成与 scripts/process_terminal.py:66-67 一致;`powershell.EXE` 大写扩展名复现(:165 所述非笔误)。**PASS**。

### C5 §4.4 带 PATH 修正版:pytest 单节点

命令(cwd=技能根;PATH 修正行 = test-evidence.md:180 原文;pytest 行 = :181 原文 + 零落盘追加项 `-p no:cacheprovider`;环境变量 `PYTHONDONTWRITEBYTECODE=1`):

```powershell
$env:Path = "$env:windir\System32\WindowsPowerShell\v1.0;$env:Path"
$env:PYTHONDONTWRITEBYTECODE = '1'
& C:\Users\E0465\agent-workspace\.venv\Scripts\python.exe -m pytest "tests\test_process_terminal.py::ProcessSpecTests::test_powershell_preset_uses_command_dash" -v -p no:cacheprovider
```

实测输出(节选):

```text
platform win32 -- Python 3.10.0rc1, pytest-9.0.3, pluggy-1.6.0 -- C:\Users\E0465\agent-workspace\.venv\Scripts\python.exe
rootdir: C:\Users\E0465\agent-workspace\workspace
configfile: pyproject.toml
collecting ... collected 1 item

tests\test_process_terminal.py::ProcessSpecTests::test_powershell_preset_uses_command_dash PASSED [100%]

============================== 1 passed in 0.04s ==============================
EXITCODE=0
```

符合 test-evidence.md:188 预期"带 PATH 修正行 → PASSED"。**PASS**(注②③)。

### C6 §4.4 去 PATH 修正版:pytest 单节点

命令:同 C5 但去掉 PATH 修正行。实测输出(节选;控制台回显中中文呈 GBK 乱码,消息字节内容经 C2 的 ascii 输出独立证实与源码一致):

```text
tests\test_process_terminal.py::ProcessSpecTests::test_powershell_preset_uses_command_dash FAILED [100%]
...
tests\test_process_terminal.py:135: 
...
E               process_terminal.SpecError: 未找到 PowerShell（powershell.exe / pwsh.exe）
scripts\process_terminal.py:65: SpecError
=========================== short test summary info ===========================
FAILED tests\test_process_terminal.py::ProcessSpecTests::test_powershell_preset_uses_command_dash
============================== 1 failed in 0.10s ==============================
EXITCODE=1
```

复现 test-evidence.md:188 预期"去掉修正行复跑 → 复现"(注④):失败即 SpecError,调用点 tests/test_process_terminal.py:135、抛点 scripts/process_terminal.py:65,与 §4.2 E3 的预判(test-evidence.md:104)及 warmup-qa.md:9 记录的 2026-11-05 现象同构。**PASS**。

## 4 配套"实测"声明复核

| # | 证据声明(锚点) | 本轮实测 | 判定 |
| --- | --- | --- | --- |
| F1 | 技能 .venv 无 pytest(`ModuleNotFoundError: No module named 'pytest'`;test-evidence.md:34、:186) | 同名 Traceback,exit 1 | 一致 |
| F2 | 父级 venv 可 `import pytest`(9.0.3;test-evidence.md:34、:186) | `9.0.3` | 一致 |
| F3 | 系统 Python pytest 9.0.3(test-evidence.md:186) | `9.0.3` | 一致 |
| F4 | 技能根与 tests/ 五项配置文件枚举全 False(test-evidence.md:187) | 根 conftest.py / pytest.ini / pyproject.toml / setup.cfg、tests/conftest.py 均 False | 一致 |
| F5 | 技能 .venv include-system-site-packages = false、父级 = true(test-evidence.md:34) | .venv/pyvenv.cfg:2 = false;C:\Users\E0465\agent-workspace\.venv\pyvenv.cfg:2 = true | 一致 |
| F6 | 治本参考②引 scripts/serial_bringup.py:64-66 的 %SystemRoot% 全路径兜底(test-evidence.md:190) | 实读一致(powershell_exe()) | 一致 |
| F7 | §3/E2 静态锚点(test-evidence.md:27-29、:66-78) | 全部实读有效,明细见下 | 一致 |

F7 明细(本轮逐条实读):docs/test-plan.md:46、:49;progress/progress.md:24;warmup-qa.md:9;scripts/process_terminal.py:22、:25-26、:52、:57-58、:62-65、:66-67、:71-74、:107-112;tests/test_process_terminal.py:9-11、:125、:126-128、:130-132、:134-138、:154(全文件唯一 skip,属 CmdPresetSmokeTests)。

F2 补充(与记录相容的环境细节):父级 venv 的 pytest 实际解析自系统 site-packages(实测 `pytest.__file__` = C:\Users\E0465\AppData\Local\Programs\Python\Python310\Lib\site-packages\pytest\__init__.py;父级 venv include-system-site-packages = true,其自身 site-packages 仅 pip/setuptools/ruamel 类包)——test-evidence.md:186"系统 Python……等价可用"实为同一份安装,不构成矛盾。

## 5 新观察(证据未记载;均不动摇已记输出)

- **N1 工作区级 pytest 配置**:从技能根起跑 pytest 时,pytest 向上逐级寻得 C:\Users\E0465\agent-workspace\workspace\pyproject.toml 的 `[tool.pytest.ini_options]`(:30,`testpaths = ["tests"]` :31)并采用之为 configfile,实测头部 `rootdir: C:\Users\E0465\agent-workspace\workspace`、`configfile: pyproject.toml`;显式节点 ID 不受 testpaths 影响(仍 collected 1 item)。含义:test-evidence.md:189 所述"pytest 会在 rootdir 生成 .pytest_cache"的落点在本技能树之外的工作区根。test-evidence.md:187 的五项枚举就其范围(技能根与 tests/)准确;本轮另实测工作区根与 skills/ 层亦无 conftest.py,故"单节点收集不涉 Qt"成立且经 C5 实跑验证(未设 QT_QPA_PLATFORM,收集运行正常)。
- **N2 2026-11-05 失败身份的既存旁证(只读)**:工作区根 .pytest_cache(目录建于 2026-10-14T14:26:49)内 lastfailed(mtime 2026-11-05T18:32:56)唯一条目 = `skills/serial-debug/tests/test_process_terminal.py::ProcessSpecTests::test_powershell_preset_uses_command_dash`,旁证 progress/progress.md:24 与 warmup-qa.md:9 所记"唯一失败即本用例";条目路径相对工作区根,与 N1 的 rootdir 一致。
- **N3 nodeids 计数**:同缓存 nodeids(mtime 2026-11-05T18:49:36)共 173 条、全部属 serial-debug、含上述 powershell 节点;warmup-qa.md:9 记录为 171 passed / 1 failed(合计 172),相差 1。只读手段无法判定该缓存对应 session 的构成,与 test-evidence.md:33"未跑 pytest,无法实测复核当前通过数"的限定一致;不构成对任何命令记录输出的反驳。
- **N4 仓库 mtime 批量刷新与 pyc 过期**:实测技能树大部分源文件 mtime 为 2026-11-06T13:57:30(test_serial_service.py、test_ui_settings_layout.py、serial_common.py、serial_gui_qt.py、serial_service.py 为 13:58:02;serial_bringup.py 仍为 2026-10-27T15:12:54、test_ui_bringup.py 为 2026-11-05T18:27:29);该时段处于本批产出序列之中(test-evidence.md 写入 13:56:40 之后、本轮探测时 verify-lane1.md/verify-lane2.md 写入 14:01–14:03 之前)。tests/__pycache__ 与 scripts/__pycache__ 内 2026-11-05 生成的 pyc 头部记录的源 mtime 为 2026-11-05T16:40:23,小于当前源 mtime 且字节数相同(test_process_terminal.py 为 6237、process_terminal.py 为 9623,与 pyc 记录一致)——即既有 pyc 已过期,常规 pytest 复跑会重写之(test-evidence.md:189 所述写盘在本树当前状态下必然发生,本轮以 §2 参数避免)。mtime 刷新来源无法以只读手段判定,不在本复核范围(不臆测,同 test-evidence.md:131 的处理);本轮全部命令在刷新后的当前树上实跑,证据锚点与输出仍逐条成立(§3/§4),故该刷新未影响可复现性。

## 6 零落盘证明(复跑前后快照比对)

- tests\__pycache__(31 个文件)与 scripts\__pycache__(14 个文件)的名称/大小/mtime 清单在复跑前后完全一致,全部 mtime ≤ 2026-11-05T18:32:37;
- 技能根 .pytest_cache 与 __pycache__ 复跑前后均不存在;tests/(20 个文件)与 scripts/(16 个文件)文件数不变;
- 工作区根 .pytest_cache 各条目 mtime ≤ 2026-11-05T18:49:36,本轮未触碰(含 lastfailed/nodeids);
- 本轮唯一写入 = 本文件(批次目录内,UTF-8 无 BOM)。

## 7 结论

test-evidence.md 所载 6 条命令(C1–C6,含 PATH 修正版与去修正版)全部实跑复现、输出与记录一致;配套"实测"声明(F1–F7)全部核实一致;4 条新观察(N1–N4)为环境补充事实,不动摇任何已记输出。**该证据文件的命令级可复现性成立(6/6 PASS)。**
