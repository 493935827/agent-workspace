# review-tests.md — test-evidence.md 独立取证评审

| 项 | 值 |
| --- | --- |
| 文件 | review-tests.md |
| 批次 | b-20261106-audit-pipeline |
| 日期 | 2026-11-06 |
| 轨名 | 测试证据独立取证评审(reviewer-b) |
| 结论 | **APPROVE** |

评审对象:test-evidence.md(全文 205 行,当轮逐行读取)。评审任务:①重新推导 fail-closed 判定链是否成立(读 scripts/process_terminal.py 源码);②评审证据是否足以支撑"环境差异非代码回归"判定(test-evidence.md:169)。规格依据:contract.md:9-12(硬约束)、contract.md:29-31(test-evidence 规格)、contract.md:36-39(证据纪律);锚点格式按 contract.md:37。

## 2 评审声明(只读)

- 未跑 pytest:与 test-evidence.md:15 同由(contract.md:9 禁一切写盘命令含 pytest);本人全部实测以 `python -B -c` 内存执行与 PowerShell 只读探测(`Test-Path`、`Get-ItemProperty`、`git status`)完成,无落盘副作用。
- 未修改/未删除任何既有代码、配置、文档;唯一写入为本文件(本批次目录内,UTF-8 无 BOM)。
- 会话内 `$env:Path` 前置修正仅作用于当前 pwsh 进程及其子进程,进程退出即失效,不改注册表/任何持久配置(同 test-evidence.md:20 的声明方式)。
- 评审时间与环境:2026-11-06,本机 DSH 会话派生的 pwsh 进程;命令与输出在 §4.2 摘录。

## 3 fail-closed 判定链独立重推导(scripts/process_terminal.py)

### 3.1 正向链:用例为何在本机以 error 失败

从源码逐行重推(不依赖 test-evidence.md 的转述):

1. tests/test_process_terminal.py:135 `argv, env, init, cwd = resolve_spec('proc://powershell')` —— 返回值直接解包,无 assertRaises 包裹;任何异常将直接终结用例并被 unittest 记为 error(而非 failure)。
2. scripts/process_terminal.py:55 `name = spec[len(SCHEME):].strip()` → `'powershell'`(SCHEME 常量定义于 :20)。
3. scripts/process_terminal.py:57 `if not name:` —— name 非空,不触发(:57-58 空 spec 分支是另一条 fail-closed 路径)。
4. scripts/process_terminal.py:62 `elif lowered in ('powershell', 'pwsh'):` 命中。
5. scripts/process_terminal.py:63 `exe = shutil.which('pwsh') or shutil.which('powershell')` —— 唯二的探测目标,短路求值;两者均返回 None 时 exe 为 None(本人实测见 §4.2 R1/R1b)。
6. scripts/process_terminal.py:64-65 `if exe is None: raise SpecError('未找到 PowerShell（powershell.exe / pwsh.exe）')` —— 显式抛错,不静默降级。
7. SpecError 为 ValueError 子类(scripts/process_terminal.py:25-26),未被用例捕获 → 传播出 :135 调用点 → errors=1,与 warmup-qa.md:9 记录的 `FAILED (errors=1)` 现象形态吻合。

**推导结论:失败路径唯一且确定 —— which 双落空 → :64-65 显式 SpecError → 用例 error。判定链成立。**

### 3.2 反向链:PATH 修正后为何通过(反事实对照)

1. 进程 PATH 前置 `C:\Windows\System32\WindowsPowerShell\v1.0` 后,scripts/process_terminal.py:63 的 `shutil.which('powershell')` 命中全路径(本人实测 §4.2 R2:`C:\Windows\System32\WindowsPowerShell\v1.0\powershell.EXE`;大写扩展名为 which 按 PATHEXT 命中的返回原样,同 test-evidence.md:165 注)。
2. scripts/process_terminal.py:66-67 构造 `argv = [exe, '-NoProfile', '-NoLogo', '-Command', '-']`,`init = POWERSHELL_INIT`(定义于 :22,含 b'OutputEncoding')。
3. tests/test_process_terminal.py:136-138 三断言逐一成立(本人实测 §4.2 R2:True / True / True)。
4. 等价性论证(断言复算可代表 pytest 结果):ProcessSpecTests 无 setUp/tearDown(tests/test_process_terminal.py:125-152 区间通读核实),测试文件仅 import os/sys/time/unittest/pathlib(tests/test_process_terminal.py:3-7),无 Qt 依赖;故该用例在 pytest 下的全部逻辑 = :135 调用 + :136-138 三断言,test-evidence.md:140-152 的断言等价复算覆盖完整,与真实 pytest 执行的差异仅剩框架收集/报告层,不影响断言结果。

### 3.3 fail-closed 为既定设计(而非回归)的独立依据

- scripts/process_terminal.py:52 resolve_spec 文档串自述预设集合与解析顺序("Presets: proc://cmd, proc://powershell (prefers pwsh), proc://python. …");
- 三条 fail-closed 路径同构::57-58(空 spec)、:64-65(powershell 预设 which 落空)、:72-73(通用名 which 落空;:71 允许 isfile 全路径直供);
- 契约测试锁定:tests/test_process_terminal.py:126-128(unknown preset 必抛 SpecError)、:130-132(empty spec 必抛 SpecError)——两测试不依赖 powershell 存在性,正常环境可通过,证明"找不到即抛错"是既定行为契约;
- scripts/process_terminal.py:107-112 子进程 Popen 失败亦包装为 OSError 上抛,不静默吞错,模块整体 fail-closed 风格一致。

## 4 证据逐条复核(取证记录)

### 4.1 锚点回读核对(全部有效)

本人当轮逐条回读 test-evidence.md 引用的锚点:

| 证据文件引用 | 回读结果 |
| --- | --- |
| scripts/process_terminal.py:22、:25-26、:49、:52、:57-58、:62-65、:66-67、:71-74、:107-110、:107-112 | 全部有效,源码内容与转述一致 |
| tests/test_process_terminal.py:9-11、:125、:126-128、:130-132、:134、:135、:136、:137、:138、:154 | 全部有效;:154 为全文件唯一 skip 装饰器(通读全文 167 行核实),属 CmdPresetSmokeTests,与 test-evidence.md:40 的陈述一致 |
| docs/test-plan.md:45-47、:46、:49 | 有效;:49 原文"当前基线:101 项全部通过(2026-10-20 本机 offscreen 实测约 530 秒……)"逐字一致 |
| progress/progress.md:24 | 有效;原文"全套 171 项测试绿(1 项 powershell 预设失败为本机 PATH 精简找不到 powershell.exe,环境问题非代码回归)"逐字一致 |
| warmup-qa.md:9、:14、:15 | 有效 |
| scripts/serial_bringup.py:64-66 | 有效:`powershell_exe()` 以 `%SystemRoot%` 全路径兜底,与 test-evidence.md:190 转述一致 |
| .venv/pyvenv.cfg:2(include-system-site-packages = false) | 有效;父级 `C:\Users\E0465\agent-workspace\.venv\pyvenv.cfg:2` = true 亦核实 |
| contract.md:9、:23、:29-31、:37、:38;requirements.md:8、:12 | 有效 |

### 4.2 独立实测记录(R1–R5,均为本人当轮亲测)

**R1(复核 E1+E3)技能 venv which 探测 + SpecError 复现**

命令要点:技能 venv `python.exe -B -c`,scripts/ 入 sys.path 后调 `resolve_spec('proc://powershell')` 并捕获 SpecError(等价 test-evidence.md:82-94 的 E3 代码)。输出:

```text
pyver = 3.10.0rc1
which(pwsh)       = None
which(powershell) = None
SpecError raised : '\u672a\u627e\u5230 PowerShell\uff08powershell.exe / pwsh.exe\uff09'
```

ascii 解码 = `未找到 PowerShell（powershell.exe / pwsh.exe）`,与 scripts/process_terminal.py:65 消息逐字一致;与 test-evidence.md:98-102(E3 输出)、:57-59(E1 skill-venv 行)一致。

**R1b(复核 E1 三解释器一致性)** 对技能 venv、父级 venv(`C:\Users\E0465\agent-workspace\.venv`)、系统 Python(`C:\Users\E0465\AppData\Local\Programs\Python\Python310`)各执行 `python -B -c "import shutil,sys; …"`:

```text
[which] skill-venv  py 3.10.0rc1 | pwsh = None | powershell = None
[which] parent-venv py 3.10.0rc1 | pwsh = None | powershell = None
[which] system-py   3.10.0rc1 | pwsh = None | powershell = None
```

与 test-evidence.md:57-59 三行逐项一致(含版本号 3.10.0rc1)。

**R2(复核 E5)PATH 前置修正后断言等价复算**

命令:进程内 `$env:Path = 'C:\Windows\System32\WindowsPowerShell\v1.0;' + $env:Path` 后执行技能 venv `python -B -c`(代码同 test-evidence.md:140-152 形式)。输出:

```text
which(pwsh)       = None
which(powershell) = C:\Windows\System32\WindowsPowerShell\v1.0\powershell.EXE
argv = ['C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.EXE', '-NoProfile', '-NoLogo', '-Command', '-']
init = b'[Console]::OutputEncoding=[System.Text.Encoding]::UTF8\r\n'
assert1 -Command in argv        : True
assert2 argv[after -Command]==- : True
assert3 OutputEncoding in init  : True
```

与 test-evidence.md:156-163 逐行一致;argv 构成与 scripts/process_terminal.py:66-67 一致,init 与 :22 一致。

**R3(复核 E4)环境事实探测**(全部只读)

- 进程 PATH 共 7 条,与 test-evidence.md:111-117 快照逐条一致(Python310、Python310\Scripts、vscode、System32、node_modules\.bin、WindowsApps、docling-offline-portable-py311-win64);
- `Test-Path`:`C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe` = True;`C:\Program Files\PowerShell\7\pwsh.exe` = False;
- 进程 PATH 含 `C:\Windows\System32` = True、含任何 WindowsPowerShell 条目 = False;
- 持久 PATH:HKCU(`Get-ItemProperty 'HKCU:\Environment'`)含 WindowsPowerShell\v1.0 = True;HKLM(`GetEnvironmentVariable('Path','Machine')`)= False。

六项与 test-evidence.md:123-128 全部一致。

**R4(复核 test-evidence.md:34、:186 的 venv pytest 事实)**

技能 venv `import pytest` → `ModuleNotFoundError: No module named 'pytest'`;父级 venv 与系统 Python 均 `3.10.0rc1 pytest 9.0.3`。一致。

**R5(复核 test-evidence.md:187 配置文件枚举)**

`Test-Path`:serial-debug 根目录 conftest.py / pytest.ini / pyproject.toml / setup.cfg 与 tests\conftest.py(另加测 tests\pytest.ini)全部 False。一致。

### 4.3 只读声明侧面核验

`git status --porcelain=v1`(git 全路径,只读;cwd=serial-debug 根)输出仅一行 `?? skills/serial-debug/docs/batches/` —— 本批次产出全部为未跟踪新文件,无任何已跟踪文件处于修改/删除状态,与 test-evidence.md:16 的只读声明相容。

## 5 评审发现(均非阻塞,不改变判定)

- **F1(口径观察)**:progress/progress.md:24 "全套 171 项测试绿" 实为 171 passed + 1 failed(总数 172,warmup-qa.md:9 同口径);docs/test-plan.md:49 的 "101 项全部通过" 为 101 passed/101 total。test-evidence.md:33 以 "171" 概括并与 101 对比,两数字口径不同(passed vs passed/total)但各自引用忠实,且该差异已按 contract.md:23 归轨2 列为发现(test-evidence.md:33)。建议轨2 报告统一标注 passed/total。
- **F2(表述观察)**:test-evidence.md:50 将 E1 命令标为"代表形式",:57-59 三行输出带 `[which] …` 标签,系三个解释器输出的整理汇总而非单一终端逐字记录;本人三解释器复测(§4.2 R1b)与该三行逐项一致(含版本号),事实成立,仅记录表述方式差异。
- **F3(可选补强)**:判定链未引用 progress/progress.md:16(2026-10-27 proc:// 功能入库:"全套 157 项绿"、探针"PS `-Command -` UTF-8 往返正常(pwsh 优先)")作为"同一代码此前全绿、期间环境变迁"的旁证;因该行未逐一列出用例名,不能确证 test_powershell_preset_uses_command_dash 当时在列(不臆测),仅可为弱旁证。现有证据(§3.3 契约测试 + §4.2 R2 反事实对照)已足以支撑判定,不依赖此点。

## 6 结论

**APPROVE** —— test-evidence.md 的 fail-closed 判定链成立,"powershell 预设失败为环境差异、非代码回归"(test-evidence.md:169)的判定证据充分。理由:

1. **判定链经源码逐行重推成立**(§3.1):失败唯一路径 = scripts/process_terminal.py:63 which 双落空 → :64-65 显式 SpecError;异常未被用例捕获(tests/test_process_terminal.py:135 无 assertRaises)→ error 形态与 warmup-qa.md:9 记录吻合。
2. **fail-closed 是既定设计而非回归**(§3.3)::52 文档串自述 + :57-58/:72-73 同构分支 + tests/test_process_terminal.py:126-128/:130-132 契约测试锁定;E2 各行锚点经本人回读全部有效(§4.1)。
3. **环境归因证据充分且全部独立复现**(§4.2):E1/E3/E4/E5 及 venv pytest 事实,本人实测逐项一致;powershell.exe 实体存在、仅当前进程 PATH 不可达(R3),属机器环境状态而非代码输入;同一代码仅前置进程 PATH 即三断言全绿(R2 反事实对照),直接排除代码逻辑缺陷;断言复算与真实 pytest 的等价性有依据(ProcessSpecTests 无 setUp、测试文件无 Qt 依赖,§3.2)。
4. **证据文件自身合规**(§4.1、§4.3):章节与条目符合 contract.md:29-31;锚点抽检全部有效;只读声明经 git status 侧面核验相容;基线差异已按契约归轨2(test-evidence.md:33)。

F1–F3 为非阻塞观察,不影响判定。
