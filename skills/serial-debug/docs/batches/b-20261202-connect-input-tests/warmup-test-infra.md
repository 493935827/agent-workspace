# 预热简报·测试基建轨(t2)

现状:仓库无 conftest.py / pytest.ini,隔离靠各测试文件约定;统一用 `.venv\Scripts\python.exe -m pytest` 运行。

可复用模式:
1. 路径:每文件头 `sys.path.insert(0, <root>/scripts)`;桥 in-process 用 `importlib.util.spec_from_file_location`(test_shared_serial_bridge.py)。
2. GUI:文件头 `QT_QPA_PLATFORM=offscreen`(setdefault);`HAVE_QT` skipUnless 守卫;setUpClass 建 QApplication;Workbench 隔离 = `persist=False` + tmp settings.json + `port_provider=lambda: []` + addCleanup(close);GUI 须**全程** patch `serial_gui_qt._shell_runtime_dir` 到临时目录(pid 异步写,早撤 patch 会污染真实 windows/.runtime/bridge_shell.pid)。
3. 端口:`free_port()`(bind 127.0.0.1:0 取临时口),tcp/control 各取一个;固定 18890/18891 仅限手工 repro,自动化一律临时口。
4. 超时:桥就绪 in-process 用 `connect_with_retry(port, 3s)`;子进程桥 = 10s 内 probe TCP 且 `bridge.poll() is None` 否则 fail;`read_until(marker, 5~10s)` 轮询;GUI `until(pred, 3~30s)` processEvents 轮询;`subprocess.run(..., timeout=30)`;`Client(timeout=5)`。
5. 清理:try/finally → control 客户端 `service.stop`(吞异常)→ `bridge.wait(5)` → kill+wait(3);connect 子进程 child.kill();日志目录用 `TemporaryDirectory(ignore_cleanup_errors=True)`(ConPTY 句柄迟释);FakePort 泄漏线程用 `park()` 静音。
6. 守卫:`@needs_conpty`(nt + conpty_supported)。

console_user_sim.py 需抽取公共件(建议落 tests/console_user_driver.py,各层复用):
- ctypes 层:COORD/SMALL_RECT/CONSOLE_SCREEN_BUFFER_INFO/CHAR_INFO/KEY_EVENT_RECORD/INPUT_RECORD、kernel32、open_con(CONIN$/CONOUT$)。
- 动作件:`attach(pid)`+finally FreeConsole 恢复;`read_screen()`→{width,height,cursor,rows}(VT 解释后真实用户所见);`type_keys(text)`(down+up 对,vk 映射 \r=0x0D、\b=0x08)。
- 改造点:ROOT/PY/BRIDGE/TCP 硬编码 → 参数化 + 临时端口;固定 sleep(2.5/1.5) → 轮询断言(wait_screen_contains / 屏幕稳定 / cursor 移动);dump 打印 → rows/cursor 断言助手;attach 前记录原控制台、finally 恢复(pytest 进程可能自带控制台);无控制台环境加 skip 守卫。
