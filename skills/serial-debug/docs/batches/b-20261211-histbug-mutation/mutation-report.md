# 突变基线跑批报告（b-20261211-histbug-mutation）

- 生成时间：2026-12-21T08:13:40+00:00
- 命令：`run_mutation.py --all`
- 环境：Python 3.12.14，pytest 9.1.1；解释器 D:\App\agent-workspace\skills\serial-debug\.venv\Scripts\python.exe；pytest 子进程 cwd=D:\App\agent-workspace\skills\serial-debug，QT_QPA_PLATFORM=offscreen，--timeout 300.0s
- 起止：2026-12-21T08:13:40+00:00 → 2026-12-21T08:14:53+00:00（UTC），总耗时 72.265s
- 基线：绿（全部 target_tests 并集在 HEAD 一次跑通），27 个节点，20.0s
- 树清洁复核：通过（no new git entries vs pre-run snapshot; applied files sha256-verified）

## 汇总

- HB 配方：17 条 — killed 17，survivor 0，timeout 0，blocked 0；killed 率 17/17
- 自检（selftest）：2 条 — killed 2，timeout 0，survivor 0，blocked 0

## 判定明细

| ID | 组件 | 判定 | 命中测试（首个命中在前） | 耗时s | 恢复 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| HB-01 | gui | killed | tests/test_ui_conpty_render.py::LiveFrameTests::test_frame_detected_with_styled_spans; tests/test_ui_conpty_render.py::ConptyRenderGuiTests::test_g5_typing_converges_to_single_line; tests/test_ui_conpty_render.py::ConptyRenderGuiTests::test_g5_backspace_converges_and_removes_old_line | 1.703 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-02 | gui | killed | tests/test_ui_conpty_render.py::ConptyRenderGuiTests::test_g5_control_only_chunks_neither_append_nor_finalize; tests/test_ui_conpty_render.py::ConptyRenderGuiTests::test_g5_long_press_frames_converge_under_fragmentation; tests/test_ui_conpty_render.py::ConptyRenderGuiTests::test_g5_split_frame_converges_across_chunks | 2.343 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-03 | gui | killed | tests/test_ui_conpty_render.py::ConptyRenderGuiTests::test_g6_wrapped_input_splits_at_the_screen_edge; tests/test_ui_conpty_render.py::ConptyRenderGuiTests::test_g6_backspace_back_into_the_base_row_undoes_the_wrap | 1.906 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-04 | gui | killed | tests/test_ui_direct_arrows.py::DirectBackspaceEndpointTests::test_backspace_is_del_byte_on_proc_sessions | 1.703 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-05 | gui | killed | tests/test_ui_ansi_legibility.py::AnsiRenderLegibilityTests::test_bright_yellow_body_is_readable_in_light_theme; tests/test_ui_ansi_legibility.py::AnsiRenderLegibilityTests::test_dark_standard_green_is_readable_in_dark_theme | 3.25 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-06 | gui | killed | tests/test_ui_direct_arrows.py::DirectArrowTests::test_left_right_are_never_transmitted; tests/test_ui_direct_arrows.py::DirectArrowTests::test_typed_line_survives_arrow_keys | 1.578 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-07 | gui | killed | tests/test_ui_titlebar_drag.py::TitleBarDragTests::test_hb07_menubar_blank_area_routes_press_to_window_move | 1.344 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-08 | gui | killed | tests/test_ui_rerender_find_perf.py::RerenderFindPerfTests::test_search_does_not_rescan_per_received_record; tests/test_ui_rerender_find_perf.py::RerenderFindPerfTests::test_switch_with_full_buffer_stays_interactive | 4.812 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-09 | bridge | killed | tests/test_shared_serial_bridge.py::RunConnectContractTests::test_backspace_auto_selects_del_for_process_endpoints | 0.906 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-10 | service | killed | tests/test_serial_service.py::ReaderRobustnessTests::test_scan_reads_exclusively_never_concurrent_with_reader | 1.437 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-11 | service | killed | tests/test_serial_service.py::ServiceTests::test_call_channel_rebuilds_after_transport_death | 1.11 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-12 | bridge | killed | tests/test_shared_serial_bridge.py::RunSendResponseContractTests::test_silent_device_returns_exit_3_with_warning | 1.156 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-13 | service | killed | tests/test_serial_service.py::ServiceTests::test_agent_takeover_during_baud_scan_aborts_scan_first | 1.5 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-14 | service | killed | tests/test_serial_service.py::AutoBaudTests::test_device_loss_drops_pending_scan_request | 4.094 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-15 | bridge | killed | tests/test_serial_service.py::AutoBaudTests::test_auto_scan_switches_baud_on_sustained_garbage_without_writing | 6.406 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-16 | bridge | killed | tests/test_process_terminal.py::ProcessTerminalTests::test_echo_hook_receives_processed_line | 3.125 | sha256 OK | mutant state red (>=1 target test failed) |
| HB-17 | controller | killed | tests/test_windows_launcher.py::WindowsLauncherFailureTests::test_no_venv_no_pyside6_fails_loudly_with_guidance | 1.5 | sha256 OK | mutant state red (>=1 target test failed) |
| PILOT-01 | selftest | killed | tests/mutation/selftest/pilot_cases.py::PilotAddTests::test_pilot_add_returns_sum | 0.781 | sha256 OK | mutant state red (>=1 target test failed) |
| PILOT-02 | selftest | killed | tests/mutation/selftest/pilot_slow_cases.py::PilotSlowTests::test_pilot_check_is_true_after_delay | 10.797 | sha256 OK | mutant state red (>=1 target test failed) |

## Survivor 清单与初判

无 survivor——本次跑批全部真实配方均被测试套件杀死（≥1 项 target 红）。

## 处置注记

- survivor 初判与清单见上节；处置统一为交 gap-tester（T5）补杀伤回归并回填 target_tests（契约 §4）。
- timeout / blocked：不算 killed；配方须改造成快速失败后复跑（契约 §4）。
- killed 且 known_cover 未出现在 killed_by：说明杀伤来自其他测试，known_cover 指向需修订（数据记录在 mutation-results.json 的 known_cover_hit）。

机器可读结果：`D:\App\agent-workspace\skills\serial-debug\docs\batches\b-20261211-histbug-mutation\mutation-results.json`

