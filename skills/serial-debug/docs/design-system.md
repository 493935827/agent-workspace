# Serial Workbench 统一风格（Design System）

最后更新：2026-12-24 · 适用于 `scripts/serial_gui_qt.py` 工作台与 `scripts/serial_gui_qt_prototype.py` 视觉外壳

## 一句话定位

**深色优先的开发者终端**：紧凑三栏工作台、单一琥珀橙强调、等宽日志区、语义化明暗双主题、无装饰动效。

决策依据：产品类型为开发者工具 / 串口控制台，风格库匹配结果为 Dark Mode + Minimalism（明确列出 "Light mode default" 为反模式）。**深色主题自 2026-12-24 起以暖岩（Gruvbox Material 暖炭系，用户从四候选中选定）为基准**（chrome `#1D2021` / 日志画布 `#282828` / 文本 `#EBDBB2`·`#BDAE93` / 输入框 `#32302F`+边框 `#453F3C` / 强调橙 `#E78A4E` 配深字 `#1D2021` / 状态金 `#D8A657`；此前的 VS Code Dark Modern 冷灰蓝基准因用户反馈「难看」弃用）。选型过程：曜石纯黑 / 极夜蓝 Tokyo Night / 暖岩 / 雾紫 Catppuccin Mocha 四候选以真实主题引擎离屏截图对比（预览存于未跟踪的 `.tmp-theme-candidates/`），四候选均通过 AA 门禁。浅色主题沿用 Fluent 2 官方 token。语义别名体系不变，代码与 QSS 零改动即可换肤。

## 主题与颜色

- **唯一事实源**：`scripts/qt-preview-tokens.json`。代码与 QSS 只允许使用语义别名（`text_primary`、`brand_background_subtle`…），禁止组件内写裸 hex。
- **深色优先**：首次启动默认深色；用户选择持久化到 `serial_qt_settings.json` 的 `dark` 字段，之后以用户选择为准。
- **对比度红线**：正文级文本对背景 ≥ 4.5:1（WCAG AA）；禁用文本为豁免项，保底 ≥ 2.5:1。守卫测试 `tests/test_ui_tokens.py` 逐对校验，token 改动必须先过它。
- **内容色保底（2026-11-30）**：设备 ANSI 调色板（`AnsiLogParser.COLORS`）是固定表，不随主题换肤——亮黄/亮青/亮绿在浅色白底上仅 1.1~1.7:1（隐形），标准 8 色的暗绿/暗红在深底上也只有 ~2.5:1。渲染时（`append_record` → `legible_foreground`）按**实际背景**（含设备 SGR 显式背景与 reverse 交换）把内容色调到 ≥ 4.5:1：浅底太亮就等比压暗、深底太暗就向白提亮，色相保持、已达标颜色不动；主题切换经 `rebuild_view` 自动重算。守卫测试 `tests/test_ui_ansi_legibility.py`。token 红线只约束**界面色**；内容色走这条独立保底。
- 品牌色：浅色 `brand_background`/`brand_foreground` = Fluent `#0f6cbd`（白字 5.38:1）；深色 `brand_background` = 暖橙 `#e78a4e`（深字 `#1d2021` 6.36:1，暖色系强调须配深字而非白字），深色 `danger_foreground` = `#ff7561`（5.59:1），深色 `warning_foreground` = `#d8a657`（6.68:1）。
- 深色层级约定（暖岩）：侧栏/标签栏/状态栏 `#1D2021` 比日志画布 `#282828` 更暗；输入类控件 `#32302F` 浮起；分隔线 `#32302F` 极克制；文本选区 `#463E33` + `#EBDBB2`（编辑器选区，不是按钮橙）；菜单选中 = 实心 `#e78a4e` + 深字。
- 状态语义四色（info/success/warning/danger）各含 background / background_strong / foreground / border 四件套；**状态永远不许只用颜色表达**，必须配文字或图标（如会话状态 = 彩点 + 文字 + 图标三重编码）。

## 字体

| 用途 | 字体 | 基准字号 |
|---|---|---|
| 界面文本 | Microsoft YaHei UI（系统字体，不捆绑分发） | 7pt |
| 次要/说明 | 同上 | 6.75pt |
| 日志、命令、宏 | Consolas（等宽，Windows 系统自带） | 8pt |

- 整体界面缩放 75–200%（Ctrl+= / Ctrl+-），日志字号独立 50–300%（Ctrl+滚轮 / Ctrl+0），全部从 100% 基线换算避免累计漂移。

## 密度与布局

- 三栏结构：设备栏（可折叠至细条，Ctrl+B）/ 主区 / 检查器（Ctrl+Shift+B），分隔线可拖动。
- 紧凑 DevTools 密度：标题栏 30px、日志工具栏 28px、状态栏 23px、主按钮 min-height 16px（均按缩放比例联动）。
- 圆角 4px、边框 1px；用留白和层级区分区域，**不**给每个分组包卡片边框。
- **信息架构（2026-10-27 重组）**：一个动作一个家——高频动作进日志工具栏（清屏/保存/自动滚动/暂停，图标化），配置进检查器「设置」页分区（显示 / 日志文件 / 波特率 / 提醒 / 共享串口桥，可折叠标题行 + 1px 分隔线，默认收起像「设备信息」「命令宏」标签那样先折叠、点标题按需展开，滚动容器），文件动作归「文件」菜单，「更多」只留会话与界面入口。禁止往「更多」菜单或设置页里继续平铺新功能；新配置先找对应分区，没有分区再建分区。守卫测试 `tests/test_ui_settings_layout.py`（含分区默认收起与展开/收起行为）。

## 状态与交互

- 每个可交互控件覆盖 rest / hover / pressed / focus / checked / disabled 状态（见生成 QSS）。
- **焦点可见**：`:focus` 使用 `focus_border`（浅色纯黑 / 深色 `#e78a4e`），不依赖 hover。
- **无效输入**：对话框校验失败使用行内红色提示（`Workbench.inline_form_error`），保留已输入值、对话框不关闭；错误文本用 `role="danger"` 标签。
- **状态栏错误**：`report_error` 在状态栏以 danger 色保持 8 秒（防止被 30ms 轮询覆盖），同时写入日志 ERROR 记录。
- 键盘优先：Tab 仅在命中宏时用于展开，否则保持焦点遍历；快捷键全集见「查看」菜单。

## 动效

有意保持克制：仅 Qt 原生 hover/pressed 变色，无自定义动画、无发光效果。终端工具的价值在信息密度与响应，不在装饰动效。

## 图标

统一 24-unit 描边 SVG 家族（stroke 1.6、圆角端点），定义于 `serial_gui_qt_prototype.py` 的 `ICON_PATHS`；图标按钮必须带 `accessibleName` 与 tooltip；禁止 emoji 当图标。

## 维护规则

1. 改颜色 → 只改 `qt-preview-tokens.json`，跑 `tests/test_ui_tokens.py`；
2. 改布局/控件 → 改 prototype 的 build 系列方法，跑 `tests/test_ui_style.py` 与全量测试；
3. 新增状态色 → 定义语义角色名（不是颜色名），补全 light/dark 两套值与对比度；
4. 双主题都必须截图验证（`python scripts/serial_gui_qt_prototype.py --capture <目录>`，offscreen 可用）。
