# 交接档：GUI 宏按钮改版 / Tab 补全 / 专注模式四批演进（2026-12-16）

- 对话：DSH Web GUI 会话（http://127.0.0.1:52687 ，root agent `lead`），handoff 触发于 turn 16（用户消息 m01127 `/handoff`）。
- 项目根：`C:\Users\E0465\agent-workspace\workspace\skills\serial-debug`（live workspace 仓库 master 分支的技能目录；沙箱镜像 `C:\QUAN\Agent\agent-workspace\workspace\skills\serial-debug` 同套代码）。
- 领域：serial-debug GUI（serial_gui_qt_prototype.py Preview 类 + serial_gui_qt.py Workbench 类，双类结构单点改动纪律见领域文档）。

## 本对话完成了什么

### 1. 宏按钮方形化 + 实时宏名 + Tab 宏补全（用户 m00667/m00669 截图反馈）
- 发送栏宏按钮从 18x20 play 图标 QToolButton 改为方形按钮、实时显示当前选中宏名（strip_macro_sync 从只写 tooltip 改为写字）。
- **Tab 冲突修复**：expand_macro 只认全名精确匹配，部分输入返回 False → Tab 落到 Qt 默认焦点切换。改造：eventFilter（wb ~2245）Tab 分支改为 watched is self.command 且非 Shift → complete_macro() 并消费；Shift+Tab 保留反向遍历。
- 新增 complete_macro()（prototype ~3053）：输入=宏全名→展开；前缀唯一→补全（tooltip「再按 Tab 展开」）；多义→补 commonprefix + tooltip 列候选（前 6 个+…）；无匹配→tooltip 提示原文保持；空输入→列全部宏。任何情况消费 Tab 不切焦点。
- 旧守卫 test_ui_style.py 的「无匹配不消费 Tab」契约反转为「消费但不切焦点」+ 新增前缀补全用例。

### 2. 直发模式录制 + 多行宏 Tab 直接运行（m00784 前后，用户授权重打验证）
- 录制挂钩接入 run_commands 多行路径（serial_gui_qt.py:2891 附近）；多行宏 Tab 直发。守卫以 mock window.run_commands 验证接线（offscreen 无真实连接）。
- 坑：多行走 run_commands 需会话 connected+worker；add_macro_command 选中列表末项触发 strip_macro_pick 联动（设计行为），滚轮测试加完宏需显式 strip_macro_pick(0)。

### 3. 专注模式 + 滚轮切会话（m00890 /grill-me，六问超时按推荐默认拍板）
- 单开关隐藏三块：title_strip（prototype:781-811）/tab_row（:868）/send_row（:1075）。入口三份：查看菜单项、Ctrl+Shift+H（**独立挂窗口**——菜单被藏后挂菜单 action 上的快捷键失效）、状态栏 checkable「专注」键（常在兜底）。
- Ctrl+L focus_command 临时显示发送栏，失焦 200ms 后 _maybe_rehide_sendbar 再藏（避免点宏按钮被提前藏掉）。
- 滚轮切会话 cycle_session（循环回绕，count<2 no-op）：Alt+滚轮任意区域 / 设备列表裸滚轮；后补专注态悬停会话标题（self.title/self.subtitle）裸滚轮。日志区 Ctrl+滚轮字号缩放契约未动（prototype:1331-1343）。
- eventFilter 装在 QApplication（prototype:772），wb eventFilter 只拦 KeyPress——Wheel/FocusOut 靠 super() 链回 prototype，扩展滚轮分支时必须放在 prototype 侧。

### 4. 专注模式分模块开关（m01033「可以模块化调整专注模式设置隐藏的模块」）
- `immersive_parts = {'title','tabs','sendbar'}` 开关表（默认全勾=旧行为）；set_immersive 重构为 _apply_immersive_visibility 统一应用；set_immersive_part 限三键、专注关着时只记账下次生效；专注键右键 show_immersive_menu 三勾选项。
- 持久化：save_settings 加 immersive_parts dict、restore 恢复后逐键 set_immersive_part（serial_gui_qt.py ~3211/~3327）。
- 发送栏不在隐藏清单时，Ctrl+L 临时显隐路径自动不介入（守卫专例）。

### 5. 专注模式拖拽修复（m01091「切成专注模式后无法拖动窗口」）
- 根因：无边框窗口拖拽面 = DragStrip（标题栏条/页签行），全藏后无拖拽面，属设计缺口。
- 修法：新增 ImmersiveDragStatus（prototype ~227，DragMenuBar 后）作状态栏宿主（_build_status_bar 的 row(..., host=ImmersiveDragStatus)）——**仅专注态**空白处/文字上左键拖动（begin_window_move）、双击空白切换最大化；普通态不抢标题栏职责。QLabel 未接受鼠标事件会冒泡到父 DragStrip，故文字上也能拖。

### 6. 四轮重打部署（均用户明示「重打」授权）
- 构建固定 SOP：PyInstaller 6.21.0（workspace venv），SerialWorkbench.spec --distpath dist_rebuild --workpath build_rebuild（dist 正版被运行中桥锁死，直接打必 PermissionError）；冒烟判据 = 无参启动存活 5s（windowed exe --help 会挂/退出码 1 均非缺陷）；部署 4 点 = live/沙箱 windows 直写 + 两 dist「旧 exe 改名让位」(Windows 对运行中 exe 只锁覆盖不锁改名)；探活孤儿进程确认归我后再杀。
- 版本链（SHA256 前 8 位 / 回滚点）：
  - 91D41435（12-15 18:48，.old-1809）→ E4721333（.old-1050）→ 4A7177A0（12-16 11:22，.old-1123）→ 977FFF42（11:43，.old-1143）→ 5A3810E8（13:2x 部署）→ **AEF8FEC0（14:43 部署，当前版，回滚点 .old-1433 = 5A3810E8）**。
- BringupConsole 无需重打（其 spec 不打包 serial_gui_qt）。

## 验证证据
- 守卫三套全绿（最后一次全量：test_gui_immersive 11/11、test_gui_macro_record 12/12、test_ui_style 9/9）。
- 运行命令：workspace venv `C:\Users\E0465\agent-workspace\workspace\.venv\Scripts\python.exe`，cwd=skill 根，`python -m unittest discover -s tests -p <file>`。**坑：serial-debug 本地 .venv 无 PySide6，必须用 workspace venv**；offscreen 断言显隐用 isHidden()（未 show 窗口 isVisible() 恒 False）；涉及模态对话框的测试先 monkeypatch QInputDialog（历史两次挂死教训）。
- QWheelEvent 构造参数序 = (pos, globalPos, **pixelDelta**, angleDelta, buttons, modifiers, phase, inverted)——pixel 在 angle 前，写反报 TypeError。

## 未验证 / 待办
- **实机人工验收**：专注态状态栏拖拽、右键分模块菜单、标题悬停滚轮——离线守卫覆盖接线与契约，真实鼠标手感未验。
- **运行中旧实例未动（归用户）**：cmd 桥 PID 36392（live dist, tcp 18797）、powershell 桥 PID 4688（沙箱, tcp 8890）、沙箱 GUI 9924/19504——重启后才吃到新版。
- **git 未提交**（离线区纪律）：本对话全部改动停在已验证未提交；live workspace 工作树同时载有 12-15 批次未归档改动（v0.1.6 导入约 99/105 处、Bring-up 入口恢复、dbg 桥僵尸回收、gdb 桥选项、pre_cmd 形态修复+elf 预填）——**那批尚无交接档**，归档表最新仅到 2026-12-08/09，续接时勿把两批改动混为一谈。
- 何时提交/推送由用户明示（git-delivery 默认不自动 commit/push）。

## 其他开放线索
- workflow_fine（C:\QUAN\Code\workflow_fine）三继续点仍等用户指令：①149 条 full vs classic 存活体差集定性 ②proptest_1215 产物归置 ③fuzz 接 gA–gE 分组语料（per-group harness）。详见该仓 progress/handoff-20261215-182700-fuzz-four-repo.md。
- DSH 记忆高权限模式未开启，memory_write 仍被拒。

## 建议技能（不构成授权）
- 续接 GUI 改动：serial-debug 技能本体；改 UI 先看 serial_gui_qt_prototype.py 对应段落 + 领域文档。
- 用户报障截图取证：先复制为 .png 再 modlens 读图（无扩展名附件解析失败的前科）。
- 重打部署：按上文 SOP，勿直接打 dist 正版路径。
