# 突变基线跑批报告（b-20261211-histbug-mutation）

- 生成时间：2026-12-11T11:31:50+00:00
- 命令：`run_mutation.py --all`
- 环境：Python 3.12.14，pytest 9.1.1；解释器 D:\App\agent-workspace\skills\serial-debug\.venv\Scripts\python.exe；pytest 子进程 cwd=D:\App\agent-workspace\skills\serial-debug，QT_QPA_PLATFORM=offscreen，--timeout 300.0s
- 起止：2026-12-11T11:31:50+00:00 → 2026-12-11T11:33:10+00:00（UTC），总耗时 80.031s
- 基线：绿（全部 target_tests 并集在 HEAD 一次跑通），27 个节点，34.765s
- 树清洁复核：通过（no new git entries vs pre-run snapshot; applied files sha256-verified）

## 汇总

- HB 配方：17 条 — killed 17，survivor 0，timeout 0，blocked 0；killed 率 17/17
- 自检（selftest）：2 条 — killed 2，timeout 0，survivor 0，blocked 0

## 判定明细

| ID | 组件 | 判定 | 命中测试（首个命中在前） | 耗时s | 恢复 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| HB-01 | gui | killed | tests/test_ui_conpty_render.py::LiveFrameTests::test_frame_detected_with_styled_spans; tests/test_ui_conpty_render.py::ConptyRenderGuiTests::test_g5_typing_converges_to_single_line; tests/test_ui_conpty_render.py::ConptyRenderGuiTests::test_g5_backspace_converges_and_removes_old_line | 1.375 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-02 | gui | killed | tests/test_ui_conpty_render.py::ConptyRenderGuiTests::test_g5_control_only_chunks_neither_append_nor_finalize; tests/test_ui_conpty_render.py::ConptyRenderGuiTests::test_g5_long_press_frames_converge_under_fragmentation; tests/test_ui_conpty_render.py::ConptyRenderGuiTests::test_g5_split_frame_converges_across_chunks | 1.734 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-03 | gui | killed | tests/test_ui_conpty_render.py::ConptyRenderGuiTests::test_g6_wrapped_input_splits_at_the_screen_edge; tests/test_ui_conpty_render.py::ConptyRenderGuiTests::test_g6_backspace_back_into_the_base_row_undoes_the_wrap | 1.359 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-04 | gui | killed | tests/test_ui_direct_arrows.py::DirectBackspaceEndpointTests::test_backspace_is_del_byte_on_proc_sessions | 1.234 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-05 | gui | killed | tests/test_ui_ansi_legibility.py::AnsiRenderLegibilityTests::test_bright_yellow_body_is_readable_in_light_theme; tests/test_ui_ansi_legibility.py::AnsiRenderLegibilityTests::test_dark_standard_green_is_readable_in_dark_theme | 2.329 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-06 | gui | killed | tests/test_ui_direct_arrows.py::DirectArrowTests::test_left_right_are_never_transmitted; tests/test_ui_direct_arrows.py::DirectArrowTests::test_typed_line_survives_arrow_keys | 1.281 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-07 | gui | killed | tests/test_ui_titlebar_drag.py::TitleBarDragTests::test_hb07_menubar_blank_area_routes_press_to_window_move | 1.032 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-08 | gui | killed | tests/test_ui_rerender_find_perf.py::RerenderFindPerfTests::test_search_does_not_rescan_per_received_record; tests/test_ui_rerender_find_perf.py::RerenderFindPerfTests::test_switch_with_full_buffer_stays_interactive | 3.703 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-09 | bridge | killed | tests/test_shared_serial_bridge.py::RunConnectContractTests::test_backspace_auto_selects_del_for_process_endpoints | 0.75 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-10 | service | killed | tests/test_serial_service.py::ReaderRobustnessTests::test_scan_reads_exclusively_never_concurrent_with_reader | 1.297 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-11 | service | killed | tests/test_serial_service.py::ServiceTests::test_call_channel_rebuilds_after_transport_death | 1.0 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-12 | bridge | killed | tests/test_shared_serial_bridge.py::RunSendResponseContractTests::test_silent_device_returns_exit_3_with_warning | 1.063 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-13 | service | killed | tests/test_serial_service.py::ServiceTests::test_agent_takeover_during_baud_scan_aborts_scan_first | 1.453 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-14 | service | killed | tests/test_serial_service.py::AutoBaudTests::test_device_loss_drops_pending_scan_request | 4.297 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-15 | bridge | killed | tests/test_serial_service.py::AutoBaudTests::test_auto_scan_switches_baud_on_sustained_garbage_without_writing | 6.75 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-16 | bridge | killed | tests/test_process_terminal.py::ProcessTerminalTests::test_echo_hook_receives_processed_line | 0.812 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-17 | controller | killed | tests/test_windows_launcher.py::WindowsLauncherFailureTests::test_no_venv_no_pyside6_fails_loudly_with_guidance | 1.5 | sha256 OK | mutant state red (>=1 target test failed) |
| PILOT-01 | selftest | killed | tests/mutation/selftest/pilot_cases.py::PilotAddTests::test_pilot_add_returns_sum | 0.657 | sha256 OK | mutant state red (>=1 target test failed) |
| PILOT-02 | selftest | killed | tests/mutation/selftest/pilot_slow_cases.py::PilotSlowTests::test_pilot_check_is_true_after_delay | 11.0 | sha256 OK | mutant state red (>=1 target test failed) |

## Survivor 清单与初判

无 survivor——本次跑批全部真实配方均被测试套件杀死（≥1 项 target 红）。

## 处置注记

- survivor 初判与清单见上节；处置统一为交 gap-tester（T5）补杀伤回归并回填 target_tests（契约 §4）。
- timeout / blocked：不算 killed；配方须改造成快速失败后复跑（契约 §4）。
- killed 且 known_cover 未出现在 killed_by：说明杀伤来自其他测试，known_cover 指向需修订（数据记录在 mutation-results.json 的 known_cover_hit）。

机器可读结果：`D:\App\agent-workspace\skills\serial-debug\docs\batches\b-20261211-histbug-mutation\mutation-results.json`

## gap 回归清单（T7 补齐，终态已并入 killed 统计）

| 缺口来源 | 补齐回归 | 说明 |
| --- | --- | --- |
| HB-07（标题栏拖拽死区，t6 复跑判 survivor） | `tests/test_ui_titlebar_drag.py::TitleBarDragTests`（新建） | 真键序注入 + begin_window_move spy，覆盖菜单栏空白/标签行空白/菜单项不拖三面；target_tests/known_cover 已回填 recipes_gui.py |
| HB-17（T2 曾判 DROPPED，见下节） | `tests/test_windows_launcher.py::WindowsLauncherFailureTests`（新建）+ recipes_service.py 新增 HB-17 配方 | %TEMP% 隔离布局驱动 serial_gui.cmd：无 .venv + 无 PySide6 的 base 解释器，断言 exit 1 + 英文指引 |
| HB-02 第二 facets（分包第二缺陷面） | `tests/test_ui_conpty_render.py::ConptyRenderGuiTests::test_g5_split_frame_converges_across_chunks`（新建并回填 target_tests/known_cover） | live 路由块减侧（pending_live_spans 提前定稿），突变态 3/3 全红 |

## DROPPED / Manual 留档

- HB-17（controller，windows/serial_gui.cmd）：T2 曾判 DROPPED——tests/ 无用例引用
  serial_gui.cmd、缺陷态为 cmd.exe 批处理行为需新建驱动基建、windows/ 本批只读。
  T7 以 %TEMP% 隔离布局实现稳定无头自动化（含批处理调批处理/编码陷阱规避，实测稳定），
  解除 DROPPED 转正为配方 + 杀伤回归，无需 Manual 仲裁。终态 HB-01..17 全部 killed，
  **本批无 DROPPED / Manual 残留项**（契约 §8.2：终态 killed 率 100% 达成）。

## 附录：t8 终审 findings 处置（verdict=pass，findings 非阻断）

- **F-01（medium）taskkill /F /T 硬杀 runner 残留突变态边界**：按「评审通过后不改代码」
  原则以文档落实——tests/mutation/README.md 安全协议新增第 7 条「进程硬杀边界」，
  给出 `git status` 核对 + `git checkout -- <突变目标>` 恢复步骤。
- **F-02（low）--all 基线红时 json 落盘但报告不重写**：留档为已知限制
  （README「已知限制」节）。理由：报告仅在安全完成的全量批次后生成属当前设计语义，
  json 已完整承载 blocked 详情。
- **F-03（low）--results 只重定向 json 不跟随报告**：留档为已知限制（同节）。理由：
  报告为固定人读文档路径，重定向报告会破坏跨批次比对约定；如需双产物重定向属新需求。

## 门禁仲裁（队长，2026-12-11 深夜）

全量门禁 272 passed / 2 skipped / 1 failed + 6 errors（38:31），失败项全部为 L1-C 真控制台用例（test_connect_console.py×5 + test_connect_control_launch.py×2）。经队长独立复核（隔离复跑复现 1F+6E，258.70s + 所涉跟踪文件对 HEAD 字节零改动 + 错误点 `console_user_driver.py:564 _wait_prompt`），判定为 **HEAD 既有基建竞速**：`serial_service.py:998 _broadcast_raw` 无重放缓冲 × PowerShell 冷启动时序，晚接入的 raw 客户端错过 init+prompt（桥日志有完整 init+prompt、晚连 raw 口 0 字节 / 早连 1337 字节）。与本批交付物无关（详见契约 §9 仲裁记录）；修复候选（桥侧 raw 客户端接入时有界重放缓冲 / driver 侧等 proc 首帧再 spawn connect）另立批次。本批自身范围（突变基线 17/17 + PILOT 2/2 + 新回归）全绿。
