# 终端输入缺陷修复与全套测试需求规格

PO（t7），2026-12-02。标签：OBSERVED=复现实证；DOCUMENTED=既有先例；UNVERIFIED=待实验。

## 1. 五问裁决（repro-findings §5）

1. **connect**：采纳 VT+尺寸同步：stdout 启用 VT（退出恢复）；新增 `terminal.resize(cols,rows)`，启动/尺寸变化时上报→桥调 ConPtyTerminal.resize（OBSERVED，process_terminal:821）；多端 last-writer-wins。否决本地行编辑（破坏 PSReadLine，推理）。
2. **退格双删**：根因 a=PSReadLine/conhost 键事件翻译、b=桥/客户端，impl 微实验（abc+BS/ab+BS+BS/空行 BS/\x08 vs \x7f）定案；验收=真实控制台一次退格恰删一字符。connect 仅发单 \x08（OBSERVED）；根因（UNVERIFIED）。
3. **GUI**：选 a——渲染保持追加式，proc:// 会话显示「请用交互终端」引导；防损底线：直发对差分流停用回显擦除（不作用于含光标定位流）。否决 b/c（违背追加式设计/范围外）。既有决策（DOCUMENTED，progress 10-23）；差分流性质（OBSERVED）。
4. **resize 非 ConPTY**：COM/loop:///管道返回 `unsupported`（不静默 no-op）；ConPTY 接受并转发。serial.baud/autobaud 同型先例（DOCUMENTED）；no-op 会掩盖不匹配（推理）。
5. **测试分层**：真实控制台自动化=L1-C（L1 的 Windows 控制台子层，L0–L5 不动）。test-plan 术语（DOCUMENTED）；手法可行（OBSERVED）。

## 2. 验收标准（可测，标注测试层）

- AC1 逐键单回显（L1-C）：控制台每键输入，屏幕恰增一字符、无重复。
- AC2 退格恰删一字符（L1-C/L3）："ab"+BS→"a"，回车命令与所见一致。
- AC3 尺寸不匹配渲染正确（L1-C/L3）：80x30 vs 120x30 同步后无错位无重复、拖动再同步。
- AC4 GUI 行为决策（L2）：proc:// 会话显示引导且入口可达；直发退格不删历史；COM 回显型擦除不回归。
- AC5 resize 契约（L0/L1）：ConPTY 生效（status 可见尺寸）、非 ConPTY `unsupported`、last-writer-wins。
- AC6 零回归（L0–L2/L3）：管道模式、COM、exit code、Ctrl+C、GUI、ps1 菜单 11。

## 3. 测试分层（对齐 docs/test-plan.md）

- L0：键位翻译、resize 契约、VT 启用/恢复、ConPTY resize、擦除守卫。
- L1：loop:// 不回归；真桥+connect 验证 resize 落地。L2 offscreen GUI：AC4。
- **L1-C 真实控制台自动化（新增）**：真实 Windows 控制台宿主（console_user_sim.py 手法：CREATE_NEW_CONSOLE spawn connect+WriteConsoleInput+ReadConsoleOutput 读屏断言），无硬件、全自动；覆盖 AC1–AC3；运行=pytest marker `console`（Windows 默认含、非 Windows skip、窗口隐藏）；触发=bridge/connect/process_terminal 改动。
- L3 增补：L3-8 真交互终端验收（单回显/退格/行编辑/中文/Ctrl+C/拖动重同步）；L3-9 GUI 起桥→交互终端→ps1 互停。
- L4/L5 不变；L5 增 terminal.resize 文档一致性（shared-bridge/SKILL）。

## 4. 范围

- 内：connect VT/尺寸/键位、service resize 路由、process_terminal 接线、GUI 引导+擦除守卫、tests/、test-plan.md、shared-bridge.md。
- 外：VT 屏幕模型、ConPTY/PSReadLine 自身、管道行编辑重做、Conserver、固件、ps1 代码。

## 5. GitHub 发布

不可用：未装 gh CLI，无法按 issue-tracker 约定发布 493935827/serial-debug（查重未执行）；未擅自装工具，有 gh 后查重发布回填。
