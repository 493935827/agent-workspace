# warmup-lane1:serial-debug/scripts/ 勘察简报

只读勘察:共 14 个 .py、0 个 .ps1。规模=行数/KB。

## 文件清单

|文件|规模|职责|
|---|---|---|
|serial_gui_qt.py|2441/119K|Qt 串口工作台,真实 I/O(serial_gui_qt.py:1)|
|serial_gui_qt_prototype.py|2290/115K|纯视觉预览原型,仅模拟数据(serial_gui_qt_prototype.py:1)|
|serial_service.py|1067/54K|共享端口托管服务,双 TCP 通道(serial_service.py:1)|
|serial_bringup.py|598/27K|ATOM02 bring-up 对话框,封装外部脚本(serial_bringup.py:1)|
|shared_serial_bridge.py|450/19K|串口共享 TCP 桥(shared_serial_bridge.py:2)|
|process_terminal.py|257/10K|proc:// 进程终端适配(process_terminal.py:2)|
|serial_common.py|252/10K|ANSI/告警/宏公共规则(serial_common.py:1)|
|serial_baud_scan.py|189/7K|波特率评分与在线重扫(serial_baud_scan.py:1)|
|serial_service_client.py|155/5K|服务端 Qt-free 客户端(serial_service_client.py:1)|
|serial_client.py|118/4K|控制通道 Qt-free 客户端(serial_client.py:1)|
|serial_control.py|71/4K|机读 CLI 入口(serial_control.py:2)|
|serial_commands.py|76/3K|命令文法+流缓冲(serial_commands.py:1)|
|serial_protocol.py|60/2K|换行 JSON 协议(serial_protocol.py:1)|
|serial_service_cli.py|7/1K|服务最简启动器(serial_service_cli.py:3)|

## 风险注记

1. 体积最大:两个 GUI 文件合计 4731 行(约 6 成体量);serial_gui_qt_prototype.py 名为原型,实为 Workbench 的生产基类(serial_gui_qt.py:528 继承 Preview),职责最模糊,建议重点审计。
2. 客户端重叠:serial_client.py 与 serial_service_client.py 均为 Qt-free 客户端,后者复制而非复用 serial_protocol.py 的 encode/read_message(serial_service_client.py:27;serial_protocol.py:17),两处维护易漂移。
3. 环境耦合:serial_bringup.py:35-38 硬编码本机绝对路径(仓库/Cygwin 工具链/die-bringup 目录),跨机不可用;scripts/ 还混有 __pycache__ 与 qt-preview-tokens.json 等非脚本文件。
