# v0.1.9 内网离线包归并交接

- 归档时间：2026-12-31 13:16（Asia/Shanghai）
- 来源会话：`session-5864def1-ac22-41c2-ae88-947c54fb8a0f`（DSH desktop）
- 项目根：`D:\App\agent-workspace`
- 归档文件：`progress/handoff-20261231-131600-merge-v019-offline.md`

## 目标与范围

把内网传来的 `C:\Users\E0465\Downloads\agent-workspace-v0.1.9-offline.zip` 归并进本机工作区：先只读比对摸清差异，再按文件类别合并，保留本机定制，不整包覆盖。范围限工作区文件；不改 `~/.dsh` 配置、不启用 DTS 后台监听。

## 已完成

### 1. 只读比对结论

- zip：8,515,002 字节，823 条目（`workspace/` 820 个文件 + 根 `manifest.json`/`VERSION`/`SHA256SUMS`）；`SHA256SUMS` 校验 0 不匹配。
- `manifest.json`：`version 0.1.9`、`git_commit e0dcf71584fd22e6a0bdba054ce2a73683328f07`、`created_at 2026-12-30T09:20:30+00:00`、`export_mode git`、`file_count 820`。该 commit 不在本机仓库（`git cat-file` 报错），无法做 git merge。
- 合并前本机：`master` @ `97dae99`，VERSION 0.1.8，7 个已跟踪文件有未提交改动。
- 820 个 zip 文件 vs 本机：744 完全一致，29 内容不同，47 只在 zip；本机独有内容（`projects/cloudmusic-r` 1399 个跟踪文件、`.agent-teams/`、`delivery/`、`stack/`、`.venv` 等）与 zip 路径无重叠。
- 方向判断：zip 是 v0.1.8 基础上由沙箱（QUAN）并入 DTS 套件与 serial-debug 本地定制后导出的，不含本机 v0.1.8 之后的提交（`b02807a`、`b513d35`、`62e7b36`、`c3ec31b`、`97dae99`）；规则类文件在 zip 里是旧版。

### 2. 29 个差异文件的裁决

- 取 zip（15）：`VERSION`；`skills/innostar-file-send/SKILL.md`；`skills/serial-debug/` 13 个（`.gitignore`、`docs/design-system.md`、`progress/progress.md`、`scripts/qt-preview-tokens.json`、`scripts/serial_gui_qt.py`、`scripts/serial_gui_qt_prototype.py`、`scripts/serial_service.py`、`tests/test_serial_service.py`、`tests/test_ui_dialog_flows.py`、`tests/test_ui_open_log.py`、`tests/test_ui_settings_layout.py`、`tests/test_ui_shell_bridge.py`、`tests/test_ui_style.py`）。
- 保留本机（13）：`agentctl/bundle.py`、`agentctl/cli.py`、`agentctl/update.py`（stack 同步接线）；`delivery/README.md`；`skills/tdd/SKILL.md`；`skills/teach/SKILL.md`；`rules/dsh-fixes/{cordis.patch.yml.example,llm-router-proxy.cjs,README.md}`；`rules/notereplica/AGENTS.md`；`rules/work-flow-find/README.md`；`rules/work-flow-find/scripts/agent-console-inject.ps1`；`rules/work-flow-find/scripts/agent-teams-switch.ps1`。
- 手工合并（1）：`progress/progress.md`——保留本机全部行（含 v0.1.8 记录），补入 zip 的 DTS 行与日期，追加本次归并注记。
- 只在 zip（47）：全部引入——`skills/innostar-file-send/` 14 个（`references/{dts-inbox,update-aws}.md`、`scripts/{dts-html-lib,dts-html,dts-inbox-lib,dts-inbox,dts-list,dts-proto,dts-send-lib,dts-server,dts-setup,dts-take,dts-watch,update-aws}.ps1`）；`skills/serial-debug/` 33 个（`scripts/serial_bringup.py`、`serial_bringup_main.py`、`serial_bringup_settings.json`、`windows/{bringup_gui.bat,bringup_gui.ps1,probe_banner.py,probe_ce_flags.py,probe_echo_id.py}`、`tests/{test_gui_immersive,test_gui_macro_record,test_ui_bringup,test_ui_buffer_limit,test_ui_chrome_drag}.py`、`docs/batches/b-20261106-audit-pipeline/` 19 个、`progress/handoff-20261216-144518-immersive-macro-gui.md`）。

### 3. 合并执行

- 在临时分支 `merge/v0.1.9-offline` 上先提交本地 7 个改动：`9c40116 chore(merge): snapshot local customizations before v0.1.9 merge`。
- 从解压副本拷贝 62 个文件（47 新增 + 15 取 zip），逐一比对 zip 的 `SHA256SUMS`：0 不匹配。
- `progress/progress.md` 手工合并（保持原文件 CRLF、无 BOM）。
- 提交 `cc77754 chore(merge): merge intranet v0.1.9 offline package`（63 files，+12077/-123）→ `master` fast-forward → 删除临时分支。
- 收尾状态：`master` 已跟踪工作树干净；`VERSION` = 0.1.9；未跟踪本地内容原样保留。

## 验证证据

- 工作区全量：`\.venv\Scripts\python.exe -m pytest -q --basetemp=<新目录>` → **261 passed, 1 skipped**（204.74s）。默认 basetemp 清理报 `PermissionError: ...\pytest-of-E0465\pytest-current`，换 basetemp 后正常，与代码无关。
- `git diff --check` 通过。
- serial-debug（skill 自带 venv：PySide6 6.12.0 / pytest 9.1.1；`QT_QPA_PLATFORM=offscreen`；Git 自带 `timeout.exe` 限时）：
  - `test_serial_service.py` 43 passed + 11 subtests
  - `test_ui_style.py` 9、`test_ui_settings_layout.py` 5、`test_ui_open_log.py` 20、`test_ui_dialog_flows.py` 49
  - `test_ui_shell_bridge.py` 32、`test_ui_buffer_limit.py` 7、`test_ui_chrome_drag.py` 11
  - `test_gui_immersive.py` 18、`test_gui_macro_record.py` 13
  - `test_ui_bringup.py`：39 passed / 8 skipped / **3 failed**，均为本机缺外部依赖（非本次归并回归）：
    - `test_atom_flash_env_path_prepends_cygwin_bin`：`C:\Andestech\AndeSight_STD_v532\cygwin\bin` 不存在
    - `test_ch347_gdb_spawns_detached_with_andes_root`：`CH347_ANDES_ROOT=C:\Andestech\AndeSight_STD_v532` 不存在，`_ch347_gdb` 提前告警返回
    - `test_selftest_round_trip_reports_script_paths`：`recover_icon_sram.ps1` 属 `C:\Users\E0465\.agents\skills\die-bringup\windows`（本机不存在）
- 首次把 11 个 serial-debug 测试文件一起跑（默认平台）超过 23 分钟未结束被中止；改为逐文件 + offscreen + timeout 后在分钟级完成，后续复跑建议照后者。

## 未验证 / 未做

- 3 个 bringup 外部依赖用例未通过（缺 AndeSight v532 与 die-bringup skill）。
- DTS 套件只合并了脚本与文档；本机**未**运行 `dts-setup.ps1`、未启用 `dts-inbox` 监听或本地 Web 控制台（zip 进度行里的 PID 9936 是导出方沙箱机器的状态）。
- serial-debug 源码已更新，未核对 `skills/serial-debug/dist/SerialWorkbench.exe` 是否需按新源码重打（`windows/` 未见 `BringupConsole.exe`）。
- 合并提交尚未推送到 `origin/master`（见下文）。

## 关键决定与被否决的做法

- 否决整包解压覆盖：会拿 zip 的旧 `rules/dsh-fixes`、旧 `notereplica/AGENTS.md`、旧 `agent-console-inject.ps1`/`agent-teams-switch.ps1` 覆盖本机较新版本，并冲掉本机定制的 tdd/teach/agentctl stack 接线。
- 否决 git merge：zip 的 `e0dcf71` 本地不存在，且 zip 是从 v0.1.8 侧枝导出。
- 保留本机 `agent-console-inject.ps1` 的 DSH 0.3.x 导航修复（`uiWorkspace.openSession` + `snap.badge`）；zip 的是 0.3.x 之前旧版。
- 回滚：`git reset --hard 9c40116` 回到合并前（保留 7 文件改动快照）；`git revert -m 1 cc77754` 只撤销归并；`git reset --hard 97dae99` 全部回退。

## 工作树与仓库状态

- 分支 `master`；本地领先 `origin/master` 4 个提交（`97dae99`、`c3ec31b` 为 12-29 旧提交；`9c40116`、`cc77754` 为本次），`origin/master` 本地引用停在 `62e7b36`。
- 远端 `origin` = `https://github.com/493935827/agent-workspace.git`。
- 网络：直连与 `HTTPS_PROXY=http://127.0.0.1:7897` 下 `git ls-remote origin refs/heads/master` 均报 `schannel: failed to receive handshake, SSL/TLS connection failed`。
- 除本交接文档与 `progress/progress.md` 索引更新外，已跟踪工作树无其他改动；未跟踪本地内容保持原样。

## 保留的临时产物

- `%TEMP%\agent-workspace-compare-v019\`：`differ.txt`、`only-in-zip.txt`、`identical.txt`、`tracked-not-in-zip.txt`、`untracked.txt`、`differ-stats.json`、`stage-list.txt`
- `%TEMP%\aw-v019-extract\`：zip 解压副本（含 `SHA256SUMS`）
- `%TEMP%\aw-pytest-basetemp\`：pytest basetemp
- 均在系统临时目录，可删。

## 下一步

1. 推送：尝试 `git push origin HEAD:refs/heads/master`；若 GitHub 仍不可达，保留本地提交、告知用户并在网络恢复后重推。推送会带上上述 4 个提交。
2. 若用户要求，运行 `powershell -File skills\innostar-file-send\scripts\dts-setup.ps1` 启用本机 DTS 监听/控制台（先确认不覆盖用户现有 Startup 配置）。
3. 补装 AndeSight v532 / die-bringup 后复跑 `skills/serial-debug/tests/test_ui_bringup.py`（offscreen）。
4. 若用户要 exe，按 `skills/serial-debug/windows/build_exe.cmd` 重打 `SerialWorkbench.exe` 并核对 `BringupConsole.exe`。
5. 后续按用户新需求推进。

## 建议技能（仅供参考，不构成调用授权）

- `git-delivery`：提交与推送收尾约定。
- `handoff`：下次继续本项目时按本归档续接。
