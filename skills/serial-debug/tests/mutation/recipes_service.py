# -*- coding: utf-8 -*-
"""服务/桥/控制器类历史 bug 突变配方（HB-09..HB-17）。

每个条目把一条历史缺陷编码为「可逆突变」：find 是 HEAD 修复态中恰好出现一次的
片段，replace 忠实复刻修复 diff（`git show <fix_commit>`）之前的历史缺陷态。
apply = find→replace（修复态→缺陷态），restore = 原字节写回。语义统一、条目内
注释注明 diff 出处（commit + 文件 + 大致 hunk）。本模块 import 无任何副作用。

EOL 约定（runner 必须遵守，本机 core.autocrlf=true）：find/replace 一律按
`git show HEAD:<path>` 的行尾（LF）书写；本机工作区检出为 CRLF。apply 时把
工作区文本 CRLF→LF 归一后做 count/替换，再按该文件原行尾（CRLF）写回；
restore 写回留存的原字节并 sha256 复核（本批 4 个目标文件均为纯 CRLF，
LF↔CRLF 往返字节级无损）。

配套证据：每条 target_tests 均已在交付前按契约 §6 自证（施加→红→字节级恢复→
HEAD 绿→git status 复核），见批次任务 t4 output。
"""

MUTANTS = [
    # ---------------------------------------------------------------------------
    # HB-09 — connect 端点退格仲裁（auto：进程端点发 DEL \x7f）
    # 出处：fe65ff1 scripts/shared_serial_bridge.py，run_connect 内新增
    # resolve_backspace_mode()（hunk @@ -229,20 +372,123 @@ 一带）：
    #   +        if kind == "process":
    #   +            backspace_state["mode"] = "del"
    # 修复前键盘路径恒发 args.backspace_mode（默认 "bs"=\x08）：
    #   -                    send_bytes(translate_windows_key(char, msvcrt.getwch))
    # ConPTY 输入侧把裸 \x08 译为 Ctrl+Backspace（删词），一个退格键抹掉整词。
    # replace 复刻缺陷态：删去 process→del 分支，auto 恒落 \x08。
    # ---------------------------------------------------------------------------
    dict(
        id="HB-09",
        title="connect 退格 auto 未按端点选字节（proc 应发 \\x7f）",
        component="bridge",
        fix_commit="fe65ff1",
        symptom="proc://（ConPTY）会话里按退格删掉整个词而不是单个字符。",
        root_cause="退格键字节不区分端点：修复前 connect 恒发 \\x08，被 ConPTY 输入侧译为 Ctrl+Backspace 删词。",
        files=[dict(
            path="scripts/shared_serial_bridge.py",
            find='        if kind == "process":\n'
                 '            backspace_state["mode"] = "del"\n'
                 '            return\n'
                 '        backspace_state["mode"] = "bs"\n',
            replace='        backspace_state["mode"] = "bs"\n',
        )],
        target_tests=["tests/test_shared_serial_bridge.py::RunConnectContractTests::"
                      "test_backspace_auto_selects_del_for_process_endpoints"],
        known_cover="tests/test_shared_serial_bridge.py::RunConnectContractTests::"
                    "test_backspace_auto_selects_del_for_process_endpoints",
        notes="fe65ff1 hunk：resolve_backspace_mode 新增 process 端点选 del 分支。"
              "该 seed 的另两半（stdout VT 启用、terminal.resize 尺寸同步）有独立测试"
              "（test_connect_control_launch.py / RunConnectContractTests 尺寸组），"
              "本配方编码杀伤最确定、最贴近用户症状的退格仲裁半边。",
    ),

    # ---------------------------------------------------------------------------
    # HB-10 — 被动扫描与 _reader 并发 device.read（读侧静默死亡）
    # 出处：403cb92 scripts/serial_service.py，监控（扫描）线程循环，hunk
    # @@ -618,6 +677,24 @@：在 `self.scan_abort.clear()` 与
    # `try: self._perform_scan(request)` 之间新增 _reader_parked 握手。
    # pyserial win32 对一个 Serial 对象的所有 read() 共用一个 OVERLAPPED，
    # 两个在飞的 read 会把 reader 永久卡死（status 却 connected:true）。
    # replace 复刻缺陷态：删掉握手块，扫描不等 reader 停车直接读设备。
    # ---------------------------------------------------------------------------
    dict(
        id="HB-10",
        title="被动扫描不等 reader 停车，并发 device.read",
        component="service",
        fix_commit="403cb92",
        symptom="桥状态一直 connected:true/error:null 但零字节转发（读侧静默死亡）。",
        root_cause="扫描线程与 reader 线程对同一 Serial 对象并发 read()，共享 OVERLAPPED 被并发占用后 reader 永久卡死。",
        files=[dict(
            path="scripts/serial_service.py",
            find="            self.scan_abort.clear()\n"
                 "            # Handshake first: the reader must be parked OUTSIDE device.read\n"
                 "            # before the scan touches the device. pyserial win32 read() shares\n"
                 "            # one OVERLAPPED per Serial object, so a scan read overlapping the\n"
                 "            # reader's read can wedge both forever (silent RX death). A\n"
                 "            # timed-out wait means the reader is wedged or dead; scanning\n"
                 "            # anyway is exactly the race this handshake exists to close.\n"
                 "            if not self._reader_parked.wait(READER_PAUSE_TIMEOUT):\n"
                 "                with self.lock:\n"
                 "                    self.scan_active = False\n"
                 "                    if self.transition == 'baud_scan':\n"
                 "                        self.transition = None\n"
                 "                    self.auto_baud_state['last_reason'] = 'reader_unavailable'\n"
                 "                    self._suspect_window.clear()\n"
                 "                    self.changed.notify_all()\n"
                 "                    self._emit('baud_scan', state='failed', reason='reader_unavailable',\n"
                 "                               trigger='manual' if request.get('manual') else 'auto')\n"
                 "                    self._emit('state', state=self.status())\n"
                 "                continue\n"
                 "            try:\n"
                 "                self._perform_scan(request)\n",
            replace="            self.scan_abort.clear()\n"
                    "            try:\n"
                    "                self._perform_scan(request)\n",
        )],
        target_tests=["tests/test_serial_service.py::ReaderRobustnessTests::"
                      "test_scan_reads_exclusively_never_concurrent_with_reader"],
        known_cover="tests/test_serial_service.py::ReaderRobustnessTests::"
                    "test_scan_reads_exclusively_never_concurrent_with_reader",
        notes="403cb92 hunk：监控循环新增 _reader_parked.wait(READER_PAUSE_TIMEOUT) 握手"
              "（修复说明：scan/reader exclusivity 旧代码确认红）。同 seed 的"
              " rx/tx_bytes_total 与 watchdog 也有既有回归（ReaderRobustnessTests），"
              "本配方编码并发读这一最核心的半边。",
    ),

    # ---------------------------------------------------------------------------
    # HB-11 — Client.call 通道死亡后不自愈（30s 空闲被掐 → 会话假在线）
    # 出处：c6c3afa scripts/serial_client.py，Client.call，hunk
    # @@ -30,16 +30,44 @@：裸 sendall/read 包进 try，通道死亡时
    # `self._rebuild_channel()` 后 raise（本呼叫失败但下次呼叫可用）。
    # 修复前：通道死亡后死 socket 留在原地，之后每次 send 都失败，只能手动
    # 断开重连。serial_service_client.py 有同形修复（同 commit、同 hunk 形状）。
    # replace 复刻缺陷态：except 里只 raise，通道不自愈。
    # ---------------------------------------------------------------------------
    dict(
        id="HB-11",
        title="call 通道死亡后不自愈重建（空闲会话假在线）",
        component="service",
        fix_commit="c6c3afa",
        symptom="闲置 30 秒后 GUI 会话看似在线，实际每次发送都失败，必须手动断开重连。",
        root_cause="Client.call 遇到通道死亡（OSError/EOF/协议错）只把异常抛出，死 socket 不重建，后续呼叫继续打在死通道上。",
        files=[dict(
            path="scripts/serial_client.py",
            find="            except (OSError, EOFError, ValueError):\n"
                 "                # The call channel died mid-call (idle timeout on the far end,\n"
                 "                # dropped connection, closed socket). The outcome of THIS call\n"
                 "                # is unknown: surface the failure but rebuild the channel so\n"
                 "                # the next call works without a full reconnect. Never resend.\n"
                 "                self._rebuild_channel()\n"
                 "                raise\n",
            replace="            except (OSError, EOFError, ValueError):\n"
                    "                raise\n",
        )],
        target_tests=["tests/test_serial_service.py::ServiceTests::"
                      "test_call_channel_rebuilds_after_transport_death"],
        known_cover="tests/test_serial_service.py::ServiceTests::"
                    "test_call_channel_rebuilds_after_transport_death",
        notes="c6c3afa hunk：call() 的 except 分支新增 _rebuild_channel()。"
              "serial_service_client.py 携带同形缺陷与同形修复（同 commit），"
              "其端到端回归 tests/test_serial_gui.py::GuiTests::"
              "test_service_session_recovers_call_channel_after_transport_death 需要"
              " Qt offscreen；本配方的最小杀伤子集用 headless 服务级测试（serial_client）。",
    ),

    # ---------------------------------------------------------------------------
    # HB-12 — send 空回应谎报 exit 0（命令可能已送达）
    # 出处：184abcd scripts/shared_serial_bridge.py，run_send，hunk
    # @@ -102,12 +144,30 @@：打印输出后新增空回应判定（exit 3 + stderr 提示）
    # 与 --expect 命中/未命中语义（0/4）。修复前：`return 0` 无条件，
    # 设备静默时脚本化调用方拿到假成功。replace 复刻缺陷态：删掉尾部
    # 空回应判定，恒 return 0。
    # ---------------------------------------------------------------------------
    dict(
        id="HB-12",
        title="send 空回应静默谎报成功（应 exit 3）",
        component="bridge",
        fix_commit="184abcd",
        symptom="命令已发出但设备零回应时，bridge send 仍报 exit 0，脚本化调用拿到假成功。",
        root_cause="run_send 打印输出后无条件 return 0，空回应与真实成功不可区分。",
        files=[dict(
            path="scripts/shared_serial_bridge.py",
            find="    if not text:\n"
                 "        sys.stderr.write(EMPTY_RESPONSE_HINT)\n"
                 "        return 3\n"
                 "    return 0\n",
            replace="    return 0\n",
        )],
        target_tests=["tests/test_shared_serial_bridge.py::RunSendResponseContractTests::"
                      "test_silent_device_returns_exit_3_with_warning"],
        known_cover="tests/test_shared_serial_bridge.py::RunSendResponseContractTests::"
                    "test_silent_device_returns_exit_3_with_warning",
        notes="184abcd hunk：run_send 尾部新增 `if not text: … return 3`。"
              "同 seed 的 --expect 0/4 语义有同组既有回归（test_expect_match_returns_"
              "exit_0 / test_expect_timeout_with_unrelated_output_returns_exit_4），"
              "本配方编码空回应→exit 3 这一最短路径。",
    ),

    # ---------------------------------------------------------------------------
    # HB-13 — takeover×扫描竞态（换主不中止在跑的扫描）
    # 出处：367aed4 scripts/serial_service.py，_revoke，hunk
    # @@ -406,7 +407,31 @@：_revoke 首行新增 `self._abort_scan_and_wait()`
    # （协作式中止 + 等扫描让出设备）。修复前：agent.takeover/revoke 不中止
    # 在跑的波特率扫描，扫描在换主后仍占用设备并可能翻转波特率。
    # replace 复刻缺陷态：_revoke 不再中止+等待扫描。
    # ---------------------------------------------------------------------------
    dict(
        id="HB-13",
        title="takeover 不先中止在跑的波特率扫描",
        component="service",
        fix_commit="367aed4",
        symptom="波特率扫描进行中接管设备后，扫描仍在后台跑并可能把波特率翻到新主名下。",
        root_cause="_revoke 清 token 换主但没有协作式中止在飞的扫描并等它释放设备，扫描线程与新主并发操作同一设备。",
        files=[dict(
            path="scripts/serial_service.py",
            find="    def _revoke(self):\n"
                 "        self._abort_scan_and_wait()\n"
                 "        self.token = None\n",
            replace="    def _revoke(self):\n"
                    "        self.token = None\n",
        )],
        target_tests=["tests/test_serial_service.py::ServiceTests::"
                      "test_agent_takeover_during_baud_scan_aborts_scan_first"],
        known_cover="tests/test_serial_service.py::ServiceTests::"
                    "test_agent_takeover_during_baud_scan_aborts_scan_first",
        notes="367aed4 hunk：_revoke 首行新增 _abort_scan_and_wait()（修复说明："
              "takeover-during-scan 旧代码确认红）。同 seed 的桥死假在线/raw 拒发不断连/"
              "raw_clients 锁有既有回归（test_ui_service_worker.py 探活组、"
              "test_raw_send_rejection_keeps_connection_and_notifies、"
              "test_reader_survives_concurrent_raw_notice_drop），本配方编码"
              " takeover×扫描竞态这一 P1 主轴。",
    ),

    # ---------------------------------------------------------------------------
    # HB-14 — 设备消失不清挂起的扫描请求（'requested' 卡死）
    # 出处：5bd9670 scripts/serial_service.py，_disconnect，hunk
    # @@ -492,6 +495,10 @@：设备失效（reader 报错/拔线）时新增
    # `self.scan_requested = None`。修复前：挂起的扫描请求随设备死亡存活，
    # autobaud.status 永远 'requested'，CLI 假成功、后续扫描被 'busy' 卡死。
    # replace 复刻缺陷态：删掉该清空，请求卡死。
    # ---------------------------------------------------------------------------
    dict(
        id="HB-14",
        title="设备消失后挂起的扫描请求不清空",
        component="service",
        fix_commit="5bd9670",
        symptom="拔线/设备失效后 autobaud.status 一直 'requested'，CLI 谎报成功，后续在线检测被 'busy' 卡住。",
        root_cause="_disconnect 清 device/token 时不清 scan_requested，死设备留下的请求永远占用扫描槽位。",
        files=[dict(
            path="scripts/serial_service.py",
            find="            # A queued scan request dies with the device: leaving it set kept\n"
                 "            # 'requested' stuck on, reporting bogus success and blocking later\n"
                 "            # scans with 'busy' until the port returned.\n"
                 "            self.scan_requested = None\n"
                 "            self._cancel_jobs()\n",
            replace="            self._cancel_jobs()\n",
        )],
        target_tests=["tests/test_serial_service.py::AutoBaudTests::"
                      "test_device_loss_drops_pending_scan_request"],
        known_cover="tests/test_serial_service.py::AutoBaudTests::"
                    "test_device_loss_drops_pending_scan_request",
        notes="5bd9670 hunk：_disconnect 新增 scan_requested=None。同 seed 的"
              " 锁内赋值半边有 test_serial_close_drops_pending_scan_request，"
              " exit 4/5 语义在 tests/test_shared_serial_bridge.py::"
              "RunAutoBaudExitCodeTests（本配方可选杀伤面），本配方编码拔线不清请求的"
              " 最短确定性红路径。",
    ),

    # ---------------------------------------------------------------------------
    # HB-15 — 乱码监视喂入缺失（滑窗永不累计，自动重扫不触发）
    # 出处：af63f9c scripts/serial_service.py，_reader，hunk
    # @@ -796,6 +891,8 @@：reader 收到数据后新增
    # `self._auto_baud_feed(data, time.monotonic())`。修复前：设备中途换波特率
    # 后一直打乱码，没有恢复手段（须释放桥重新检测）。replace 复刻缺陷态：
    # 删掉喂入调用，乱码滑窗永不累计。
    # ---------------------------------------------------------------------------
    dict(
        id="HB-15",
        title="RX 乱码不触发自动重扫（监视喂入缺失）",
        component="bridge",
        fix_commit="af63f9c",
        symptom="设备中途切换波特率后终端持续乱码，桥永远不自愈到新波特率。",
        root_cause="reader 不把收到的数据喂给乱码监视器（_auto_baud_feed），滑窗累计乱码→触发重扫的链路断了。",
        files=[dict(
            path="scripts/serial_service.py",
            find="                    self._emit('rx', data=base64.b64encode(data).decode())\n"
                 "                    self._auto_baud_feed(data, time.monotonic())\n",
            replace="                    self._emit('rx', data=base64.b64encode(data).decode())\n",
        )],
        target_tests=["tests/test_serial_service.py::AutoBaudTests::"
                      "test_auto_scan_switches_baud_on_sustained_garbage_without_writing"],
        known_cover="tests/test_serial_service.py::AutoBaudTests::"
                    "test_auto_scan_switches_baud_on_sustained_garbage_without_writing",
        notes="af63f9c hunk：_reader 新增 _auto_baud_feed 喂入（乱码监视主链路）。"
              "乱码触发主体逻辑在 serial_service.py（合同 §2 主战场列"
              " shared_serial_bridge.py/serial_baud_scan.py 对应 CLI 与评分核，"
              "已有独立测试覆盖），本配方的最小杀伤用服务级自动重扫回归。",
    ),

    # ---------------------------------------------------------------------------
    # HB-16 — proc:// 行纪律缺失（CR→CRLF 归一被砍）
    # 出处：a60480c scripts/process_terminal.py（新文件）ProcessTerminal.
    # _emit_line：`payload = line + b'\r\n'`——完成行归一为 CRLF 后发给子进程
    # 并交给 echo_hook 广播。修复前不存在 proc:// 适配层：无行纪律，管道壳收
    # 不到规整提交行。replace 复刻缺陷态：完成行只补 \n，无 CR 归一
    #（echo_hook 收到的不再是 CRLF 提交行）。
    # ---------------------------------------------------------------------------
    dict(
        id="HB-16",
        title="proc:// 行纪律不做 CR→CRLF 归一",
        component="bridge",
        fix_commit="a60480c",
        symptom="proc:// 管道会话的完成行没有按终端规约归一为 CRLF，回显广播与子进程提交行缺半个换行符。",
        root_cause="_emit_line 不把完成行归一为 line+b'\\r\\n'，行纪律的 CR→CRLF 半边缺失。",
        files=[dict(
            path="scripts/process_terminal.py",
            find="    def _emit_line(self, line):\n"
                 "        payload = line + b'\\r\\n'\n"
                 "        self._write_stdin(payload)\n",
            replace="    def _emit_line(self, line):\n"
                    "        payload = line + b'\\n'\n"
                    "        self._write_stdin(payload)\n",
        )],
        target_tests=["tests/test_process_terminal.py::ProcessTerminalTests::"
                      "test_echo_hook_receives_processed_line"],
        known_cover="tests/test_process_terminal.py::ProcessTerminalTests::"
                    "test_echo_hook_receives_processed_line",
        notes="a60480c hunk：新文件 process_terminal.py 的 _emit_line。同 seed 的"
              " 待发行退格编辑/Ctrl+C 清行也有既有回归（test_backspace_edits_pending_"
              "line / test_ctrl_c_clears_pending_line_only），本配方编码"
              " CR→CRLF 归一这一行纪律主轴。",
    ),

    # ---------------------------------------------------------------------------
    # HB-17 — serial_gui.cmd 先 start 后验证（无 .venv/无 PySide6 静默闪退）
    # 出处：0308d3f windows/serial_gui.cmd，hunk @@ -4,4 +4,22 @@。修复新增
    # 「入口存在 + python -c "import PySide6"」先验证再 start，失败打印英文可读
    # 指引 + pause + exit /b 1。修复前（减侧原文）：无任何验证，直接 start——
    # 失败只在新控制台里瞬间闪过（用户报障「打开没反应」）。
    # t4 曾记 DROPPED（彼时无用例可杀）；t7 由 gap-tester 补建 cmd 级回归
    # tests/test_windows_launcher.py 后复活为本配方。施加/恢复一律经
    # run_mutation.py（windows/ 只读产品码，配方字符串仅存本文件）。
    # ---------------------------------------------------------------------------
    dict(
        id="HB-17",
        title="serial_gui.cmd 旧拷贝无 .venv/无 PySide6 时静默闪退（应先验证再 start）",
        component="controller",
        fix_commit="0308d3f",
        symptom="双击 serial_gui.cmd「打开没反应」：无 .venv、PATH python 无 PySide6 时 "
                "start 的新控制台打印 ModuleNotFoundError 即闪退，零反馈。",
        root_cause="启动器先 start 后验证：失败只在新控制台里瞬间闪过；应先验证入口与 "
                   "PySide6，失败给英文可读指引并 pause（exit 1 不闪退）。",
        files=[dict(
            path="windows/serial_gui.cmd",
            find='set "ENTRY=%TOOL_DIR%..\\scripts\\serial_gui_qt.py"\n'
                 'if not exist "%ENTRY%" (\n'
                 '  echo [serial_gui] entry script not found: %ENTRY%\n'
                 '  pause\n'
                 '  exit /b 1\n'
                 ')\n'
                 'rem Validate before start: a failed start flashes a console and closes ("nothing happens").\n'
                 'rem NOTE: cmd parses batch bytes with the OEM codepage, so echoed text must stay ASCII.\n'
                 '"%PYTHON%" -c "import PySide6" >nul 2>&1\n'
                 'if errorlevel 1 (\n'
                 '  echo [serial_gui] Python or PySide6 not available: %PYTHON%\n'
                 '  echo [serial_gui] Create a repo-local .venv per windows\\README.md:\n'
                 '  echo [serial_gui]   uv venv .venv\n'
                 '  echo [serial_gui]   uv pip install --python .venv\\Scripts\\python.exe -r windows\\requirements.txt\n'
                 '  echo [serial_gui] or use the packaged SerialWorkbench.exe.\n'
                 '  pause\n'
                 '  exit /b 1\n'
                 ')\n'
                 'start "Serial Workbench" "%PYTHON%" "%ENTRY%"\n',
            replace='start "Serial Workbench" "%PYTHON%" "%TOOL_DIR%..\\scripts\\serial_gui_qt.py"\n',
        )],
        target_tests=["tests/test_windows_launcher.py::WindowsLauncherFailureTests::"
                      "test_no_venv_no_pyside6_fails_loudly_with_guidance"],
        known_cover="tests/test_windows_launcher.py::WindowsLauncherFailureTests::"
                    "test_no_venv_no_pyside6_fails_loudly_with_guidance",
        notes="0308d3f hunk：先验证（入口 + PySide6 导入探针）再 start；replace 为该 "
              "diff 减侧原文（单行 start）。回归以 %TEMP% 隔离布局复刻历史场景：原字节"
              "拷贝 serial_gui.cmd、入口桩存在、无 .venv、PATH 首位指向 import PySide6 "
              "必败的真实 base 解释器（.NET csc 编译 python.exe 兜底；桩禁用 .cmd/.bat——"
              "批处理调批处理不经 call 控制权不返回，启动器验证段永不执行）、chcp 437 "
              "前缀保批处理解析确定（详见测试文件 docstring）。",
    ),
]

# -----------------------------------------------------------------------------
# DROPPED（无法无头复现 / 无既有可自动化 target_tests）：
#
# 无。原 DROPPED 的 HB-17 已由 t7 复活为上方正式配方：gap-tester 补建了 cmd 级
# 回归 tests/test_windows_launcher.py（%TEMP% 隔离布局 + 无 PySide6 解释器模拟 +
# chcp 437 确定解析），t4 当时的 DROPPED 理由（无用例引用 serial_gui.cmd、缺
# cmd 驱动基建、windows/ 只读）分别由新回归、runner 临时突变通道与配方文件内
# 唯一存放的配方字符串化解。
# -----------------------------------------------------------------------------
