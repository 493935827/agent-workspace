# serial-debug 测试环境差异证据（warmup-qa）

b-20261106-audit-pipeline · qa-1 · 2026-11-06 · 只读审计

## 环境差异清单

| 用例 | 现象 | 实测证据 | 判定 |
| --- | --- | --- | --- |
| tests/test_process_terminal.py:134 test_powershell_preset_uses_command_dash | 2026-11-05 全量 171 passed / 1 failed，唯一失败即本用例 | ① 实测 `& "...\.venv\Scripts\python.exe" -c "import shutil; print(shutil.which('pwsh'), shutil.which('powershell'))"` 输出 `None None`；② 单跑本用例 FAILED (errors=1)：tests/test_process_terminal.py:135 调 resolve_spec('proc://powershell')，scripts/process_terminal.py:63 两个 which 均落空，:65 抛 SpecError「未找到 PowerShell」；③ 本进程 PATH 含 C:\Windows\System32 但无 WindowsPowerShell\v1.0；powershell.exe 实体存在（Test-Path=True），仅 PATH 不可达 | 环境差异非代码缺陷：PATH 精简缺 WindowsPowerShell 目录；resolve_spec 按设计 fail-closed（scripts/process_terminal.py:62-65） |

## 稳定性建议

1. 环境：PATH 补回 C:\Windows\System32\WindowsPowerShell\v1.0（或装 PowerShell 7 提供 pwsh）；已运行进程需重启生效。
2. 代码（供决策，本次未改）：powershell 预设仿 scripts/serial_bringup.py:64-66 以 %SystemRoot% 全路径兜底。
3. 测试：用例加 skipUnless(which 探测) 并对 SpecError 分支显式断言，避免精简 PATH 机器误报回归。
4. 流程：全量跑测附 which 探测与 PATH 快照，使 171+1 基线可归因。
