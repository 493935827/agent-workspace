# t14 验证报告：固定壳轨（类型 / 静态契约核对）

- 执行者：tester-quinn（测试轨），attempt 1（af9c0aab-e10e-4a9c-a0e9-ca270a8924f3）
- 日期：2026-12-15
- 依据：test-plan.md §2 G1/G2、§5.3 V3 静态核对清单；contract.md §固定壳/§组件库/§接口 + D4/D5/D9；requirements.md AC-01/02/18/19
- 验证对象：t11 交付的固定壳轨（page.tsx、layout.tsx、src/components/workbench/** 共 8 文件）
- 结论：**门禁 PASS；静态核对 1 项契约偏差（F1，high）——其余全部符合；F1 交队长派发 t11 修复轮，本轨未动任何实现文件**

## 1. 门禁结果

| 门禁 | 命令 | 结果 | 证据 |
| --- | --- | --- | --- |
| G1 typecheck | `npm run typecheck` | **exit 0** | tsc --noEmit 零错误（AC-01） |
| G2 lint | `npm run lint` | **exit 0，0 errors，7 warnings** | 警告全在冻结基线文件（models.tsx / openui-wordmark.tsx 的 no-img-element），AC-02 达成 |

## 2. 静态契约核对（逐项）

**2.1 page.tsx 布局分区 —— ✅**
- `force-dynamic` ✓；`layout.tsx` suppressHydrationWarning ✓、metadata 标题「serial-debug 工作台」✓
- workbench.tsx：侧区＝状态灯（模式/引擎/端口三枚 StatusBadge）＋通知条＋ConnectionPanel＋Terminal，主区＝ChatCabin；ThemeProvider 外置＋useThemeModePreference ✓
- AC-18 四要素齐备：连接面板 ✓ / 终端流 ✓ / 模式开关＋状态灯 ✓ / 内嵌 AgentInterface ✓；壳上直控全部走 REST/SSE 不经模型 ✓

**2.2 AgentInterface 接线 —— ⚠️ 1 项偏差（F1），其余完整**
- llm＝`fetchLLM({url:"/api/chat", streamAdapter:langGraphAdapter(), messageFormat:langGraphMessageFormat, body:{model:selectedModel}})` ✓（契约逐字）
- storage＝`useOpenuiCloudStorage({token:"/api/frontend-token", apiBaseUrl:"https://api.thesys.dev", features:{artifact:false}})` ✓
- ThemeProvider ✓；starters＝STARTERS（4 条中文）✓；ModelSwitcher＝MODEL_OPTIONS（桌面 ThreadHeader.start、移动 MobileHeader）✓；Welcome 中文槽位 ✓；CabinErrorBoundary（云存储失败不拖垮终端流）✓；ModeSwitch 于 ThreadHeader.end＋MobileHeader.actions ✓
- **F1（见 §3）**：`componentLibrary={library}` 的 `library` 实际 import 自 `@openuidev/intelligent-ui-library`（基座库），非契约要求的生成区扩展库 `@/lib/library`

**2.3 终端流 —— ✅**
- `new EventSource("/api/terminal/stream")` 仅在 useEffect 内创建、卸载即 close ✓
- 重连＝重建 EventSource 并先清空 UI 行重取 snapshot（D5 语义，重连不重复）✓
- 自动滚动＋上滚暂停（FOLLOW_THRESHOLD 32px）＋清屏（仅清 UI）✓；行渲染 {t,dir,text}、port 字段忽略（契约 §固定壳）✓；TX/RX/SYS 三色 class ✓

**2.4 连接面板端点 —— ✅**
- `GET /api/serial/ports`（挂载＋写后 refreshTick＋手动刷新三触发）✓（AC-10）
- `POST /api/serial/[action]`（configure/open/close/mode；close 空 body）✓（AC-11）
- 写后 `GET /api/workbench/status` 对账、不乐观锁 ✓；mode 初值取 status、不直读 env ✓；`blocked:"manual-mode"` 渲染「切回 Agent 模式」提示 ✓
- serial-contract.ts：类型镜像契约（PortInfo/LogLine/WorkbenchStatus/EngineResult）、无 engine import（轨间解耦）✓

**2.5 样式与容器覆盖 —— ✅**
- workbench.css：`.workbench .openui-agent-container` 高特异性覆盖（L20，针对 100dvh/100dvw 锁定）✓；样式宿主为 workbench.css（D4 授权 impl-ui 定宿主）；globals.css 按 t11 申报未动（项目目录未纳 git 跟踪，逐字节核对归 t18 基线）

**2.6 AC-19 全新 UI —— ✅**
- page.tsx vs demo page.tsx：差异恰为组合根替换（`CloudChat`→`Workbench`，+2/-2），非逐字相同
- chat-cabin.tsx vs demo cloud-chat.tsx：**118 insertions / 48 deletions**——工作台版全新接线与布局（＋ModeSwitch/ErrorBoundary/中文 Welcome），非逐字复用
- 终端/连接面板/模式开关/状态灯均为全新文件，demo 无对应物

**2.7 铁律边界 —— ✅（含 1 项 t18 备注）**
- `git diff --stat -- projects/genui-chat-app skills/serial-debug`＝空（零 M/D 修改）
- 备注（非本批所致）：skills/serial-debug 下存在 4 个**未跟踪**文件（.agent-teams/ 与 3 个 2026-12-02/11 的 serial_proc 日志），时间先于本批次（12-15）；归 t18 AC-25 基线核对口径裁定

## 3. Finding F1（high）：componentLibrary 用了基座库，两消费端失配

- **位置**：`src/components/workbench/chat-cabin.tsx` L9
- **现状**：`import { library, ThemeProvider } from "@openuidev/intelligent-ui-library";` → 传入 AgentInterface 的 `componentLibrary` 是**基座库**（51 内建组件，已运行时验证该包导出对象含 library/componentGroups 等）
- **契约要求**：§固定壳「componentLibrary=生成区 library」；§组件库「spec 与浏览器库同源（两消费端一致，改库必重跑 generate）」
- **后果**：agent.ts 的 system prompt 来自扩展 spec（t13 已证含 4 自定义组件），而浏览器渲染端不认识 PortStatus/LogExcerpt/ConfirmForm/CaptureReport → unknown-component/语句丢弃（t3 简报明确警示的失配形态）；S3/S4 starters 与 E2E 自定义组件呈现面失效，G7 与用户级验收受影响
- **佐证**：L77 注释自称「组件库经 @/lib/library 取生成区扩展库」与 L9 实际 import 矛盾（应为笔误级遗留）
- **修复建议（归 t11 修复轮，验证轨不代改）**：L9 拆分——`import { library } from "@/lib/library";`（ThemeProvider 保留自基座包，或按其导出面一并调整）；复验＝重跑本报告 §2.2＋t18 spec 同源核对
- **severity**：high（契约明确条款＋E2E/验收呈现面直接受影响；修复为一行 import）

## 4. AC 映射结论

| AC | 判定 | 证据 |
| --- | --- | --- |
| AC-01/02（轨内自检） | ✅ | §1 双绿 |
| AC-18 四要素＋REST/SSE 直控 | ✅ | §2.1/2.3/2.4（浏览器目验归队长） |
| AC-19 全新 UI | ✅ | §2.6 diff 证据 |
| componentLibrary=生成区 library | ❌ | **F1**（§3） |

（验证自证：本报告全部核对点基于源码逐文件阅读＋运行时包导出验证＋git diff 实证；未改动任何 t11 实现文件。）
