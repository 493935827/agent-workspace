## 测试文件清单

unittest共20文件172例。锚=首类行/import行;被测对象默认scripts/同名模块,detect_*在windows/。

test_serial_service.py:58/17|34(+serial_control:16)
test_shared_serial_bridge.py:110/22|12
test_process_terminal.py:46/11|16
test_detect_serial_baud.py:15/8|12
test_serial_baud_scan.py:39/7|11
test_ui_bringup.py:29/18|8(serial_bringup)
test_detect_serial_port.py:46/7|6
test_serial_commands.py:9/6|2
test_ui_tokens.py:53/12|2(qt-preview-tokens.json)
serial_gui_qt.py:
test_ui_open_log.py:28/21|17、test_ui_log_noise.py:52/25|8、test_ui_style.py:39/19|8、test_ui_service_worker.py:94/24|8、test_ui_settings_layout.py:20/13|5、test_ui_service_controls.py:76/21|5、test_ui_autobaud.py:24/14|4、test_ui_detect.py:83/21|4、test_ui_direct_arrows.py:46/24|4、test_ui_rerender_find_perf.py:54/32|4、test_serial_gui.py:26/14|2

## 覆盖疑点

1. scripts/下serial_protocol、serial_service_cli零测试引用。
2. 12个UI文件依赖PySide6,缺库即skip(test_serial_gui.py:25)或收集失败(test_ui_bringup.py:16)。
3. 桩跨文件复用:test_serial_gui.py:19等导入test_serial_service的FakeSerial。
