# tests/mutation — 突变基建（批次 b-20261211-histbug-mutation）

把 serial-debug 历史 bug（契约 §2 seed 清单）编码为**可逆突变配方**并验证「测试能找到该 bug」：
HEAD 修复态全绿 → apply 突变（修复态→缺陷态）→ 至少 1 项定向测试红 → restore 字节级复原。
本目录是 runner 与配方聚合层；`recipes_gui.py` / `recipes_service.py` 为配方交付物。

## 文件

| 文件 | 作用 |
| --- | --- |
| `run_mutation.py` | runner CLI：守卫→基线→apply→pytest→restore→判定→落盘 |
| `registry.py` | 聚合 recipes_gui/recipes_service + 内置 PILOT 自检突变体；防御性加载 |
| `recipes_service.py` | HB-09..16 配方（sys-cataloger 交付，条目内注明 diff 出处） |
| `recipes_gui.py` | HB-01..08 配方（gui-cataloger 交付后出现；缺失时 registry 降级为空集+警告） |
| `selftest/` | PILOT 自检脚手架（`pilot_target.py` 等）；用例文件**不匹配 `test_*.py`**，常规套件遍历不收集，runner 以 pytest 显式文件参数强制收集（W1 实测：显式传文件绕过 `python_files` 过滤） |

## 用法（一律用技能 venv python；pytest 子进程 cwd=技能根、QT_QPA_PLATFORM=offscreen）

```bat
cd skills\serial-debug
.venv\Scripts\python.exe tests\mutation\run_mutation.py --list
.venv\Scripts\python.exe tests\mutation\run_mutation.py --bug PILOT-01
.venv\Scripts\python.exe tests\mutation\run_mutation.py --bug PILOT-02 --timeout 1
.venv\Scripts\python.exe tests\mutation\run_mutation.py --all [--component bridge] ^
    [--timeout 300] [--pytest-args "-k xxx"] [--results <json路径>]
```

- `--bug`：只输出判定，**不写任何文件**。`--all`/`--component`：先基线（全部 target_tests
  并集在 HEAD 一次跑绿并记录）再逐 mutant 跑批，落盘
  `docs/batches/b-20261211-histbug-mutation/mutation-results.json` + `mutation-report.md`。
- 退出码：`0` 安全完成；`1` 不安全（恢复失败/新增脏项）；`2` 拒绝运行（守卫/空选择）；
  `3` --all 基线红；`130` Ctrl+C（已恢复）。

## 判定语义（契约 §4）

| 判定 | 含义 |
| --- | --- |
| `killed` | 基线绿且突变态 ≥1 项 target 测试红 —— 测试找到了该 bug |
| `survivor` | 突变态仍全绿 —— 杀伤缺口，交 gap-tester 补回归 |
| `timeout` | pytest 子进程超过 `--timeout` 被杀 —— **不算 killed**，配方须改造成快速失败 |
| `blocked` | 基线红 / find 不命中 / pytest 未收集到用例等配方失效情形 |

`killed` 时 runner 记录 `killed_by`（命中测试清单）与 `known_cover_hit`
（known_cover 回归是否就是命中者；否 → known_cover 指向需修订）。
PILOT（selftest 组件）不计入 HB killed 率统计。

## 安全协议（契约 §4）

1. **脏树守卫（exit 2）**：产品码 `scripts/`、`windows/` 相对 HEAD 零改动，且所选配方的
   已跟踪目标文件零改动，否则拒绝运行。口径说明：本共享工作区长期存在与本批无关的
   并行轨脏项（`progress/progress.md`、根 `.gitignore`、截图、`.agent-teams/` 等），
   「全局 porcelain 非空即拒绝」会让 runner 永远无法运行；故守卫收敛到契约要保护的
   不变量（产品码与突变目标必须 pristine），并以「结束后不得新增任何脏项」的快照差集
   复核兜底，两者合起来等价于 §4 的开跑拒绝/结束复原要求。
2. **apply（两级匹配链，双配方行尾约定兼容）**：
   - ① **原字节精确匹配**：`find` 在目标文件原字节上 count==1 → 字节级直接替换、写盘，
     不做任何行尾归一（recipes_gui.py 约定：find/replace 已按 CRLF 形态字节级书写）；
   - ② **EOL 归一匹配**：①未命中且文件为**纯 CRLF** 时，CRLF→LF 归一后 count==1 匹配、
     在归一文本上替换，再按原行尾（CRLF）整文件转回写盘（recipes_service.py 约定：
     find/replace 按 `git show HEAD:` 的 LF 形态书写；本机 `core.autocrlf=true`，
     工作区文件为 CRLF，归一往返对纯 CRLF 文件字节级无损）；
   - 两级都未命中 / 任一级命中多次 / 混合行尾文件走不到② → **invalid recipe**（blocked）；
   - 先对全部条目校验；**同一文件的多个条目按配方顺序累积施加**（每文件只读一次、
     留存原始字节、恰好在最后写盘一次），多文件/多条目配方无半途失败、无条目相互
     覆盖；restore 用每文件留存的原始字节写回并 sha256 复核（与条目顺序无关）。
   - 写盘前清除目标文件旁的 `__pycache__`，且 pytest 子进程设
     `PYTHONDONTWRITEBYTECODE=1`——防护同尺寸+同秒改写（如 True→False）下的
     陈旧字节码，避免子进程读到与磁盘不符的状态。
   - 配方作者约定：gui 配方按 CRLF 字节形态书写 find/replace（落①）；service 配方按
     LF 形态书写（落②）。两份约定文件头均注明出处（recipes_*.py 文件头）。
3. **restore**：写回 apply 前留存的原字节并 sha256 复核；失败重试一次，仍失败 → exit 1。
4. **异常路径**：pytest 超时（子进程被杀）、内部错误、Ctrl+C/Ctrl+Break（SIGBREAK 已装
   处理器）都经 try/finally 强制恢复后 exits。
5. **终态复核**：跑批前 porcelain 快照 vs 结束后快照做差集，出现新增脏项即 exit 1；
   已跟踪目标文件逐一确认相对 HEAD 无残留。
6. 每 mutant 一个**全新 python 子进程**跑 pytest（测试经 sys.path/importlib 加载产品模块，
   进程内复用会被 `sys.modules` 缓存吃掉突变）。
7. **进程硬杀边界（t8 F-01）**：try/finally + atexit 只覆盖 runner 进程内的异常路径
   （软超时、内部错误、Ctrl+C/SIGBREAK）；外部 `taskkill /F /T` 等硬杀不可拦截，极端情况下
   可能把工作区留在突变态。恢复步骤：先 `git status --porcelain -- scripts windows` 核对
   漂移文件，再逐个 `git checkout -- <突变目标>` 回到 HEAD（配方目标均为跟踪中的产品
   文件），随后用 `--bug <ID>` 复跑验证 apply→restore 链路完好。

## 已知坑（W1 warmup 实测）

- root `pyproject.toml` 的 `testpaths=["tests"]` 在 pytest 9 下相对**调用 cwd** 解析；
  runner 一律显式传 target 文件/node，禁裸跑 pytest。
- 产品目标文件均无 BOM、纯 CRLF；recipes_gui.py 的 find/replace 按 CRLF 字节形态书写
  （落匹配链①）、recipes_service.py 按 LF 形态书写（落匹配链②）、selftest 脚手架为
  纯 LF —— runner 两级匹配链双兼容，配方作者按各自文件头约定书写即可。
- `selftest/` 用例文件刻意不匹配 `test_*.py`：目录遍历不收集（0 collected 实测），
  显式传参强制收集（1 collected 实测）——PILOT 依赖后者。

## 已知限制（t8 终审留档，评审通过后不改代码）

- **F-02**：`--all` 基线红（target_tests 在 HEAD 不过）时，`mutation-results.json` 仍落盘
  （逐条 blocked 判定），但 `mutation-report.md` 不重写——报告只在安全完成（exit 0）的
  全量批次后生成；blocked 详情请读 json。
- **F-03**：`--results` 只重定向 `mutation-results.json` 路径；`mutation-report.md` 始终写
  默认路径 `docs/batches/b-20261211-histbug-mutation/mutation-report.md`，不跟随重定向。
