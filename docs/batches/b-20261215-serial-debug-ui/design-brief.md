# serial-debug-ui 设计简报（批次 b-20261215-serial-debug-ui）

来源：用户 2026-12-15 认可的七阶段工作流 + demo 实证（projects/genui-chat-app，未改动）。
目标：全新 Next.js 应用 `projects/serial-debug-ui`，OpenUI 三层架构的串口工作台。**不动** genui-chat-app 与 skills/serial-debug。

## 三层架构

1. **固定壳**（React，模型不参与）：连接面板、终端流（SSE）、模式开关（agent/manual）、状态灯；内嵌 AgentInterface 聊天舱。
2. **生成区**（OpenUI 组件库）：内置组件 + 4 个自定义组件，模型按任务流式组合。
3. **工具层**：SerialEngine 接口 + SimEngine（默认实现）；BridgeEngine 仅留接口位（对接 skills/serial-debug TCP bridge，本批次不做）。

## Engine 接口（src/lib/serial/engine.ts）

`listPorts / configure / open / close / send / capture / getLog / getStatus / setMode / subscribe`

- SimEngine：COM3 = SNS-01 传感器节点（AT 命令集 + 捕获启动日志 + ADC 遥测）；COM7 = NMEA GPS 模拟器；COM12 = 空口（无应答）。状态存 globalThis 防 HMR 丢失（参照 demo serial-workbench.ts 做法）。
- **模式 interlock（工具层强制，不靠提示词）**：`mode=manual` 时写操作（configure/open/send/capture）返回 `{blocked:"manual-mode"}`；`mode=agent` 放行。

## Agent 工具（8 个，LangChain tool()，参照 demo 模式）

`serial_list_ports / serial_configure / serial_open / serial_close / serial_send / serial_capture / serial_get_log / serial_get_status`

## REST/SSE（固定壳专用，不经模型）

- `GET /api/serial/ports`；`POST /api/serial/[action]`（configure|open|close|mode）
- `GET /api/workbench/status`
- `GET /api/terminal/stream`（SSE 日志增量推送）

## 自定义组件（4 个，defineComponent + zod4，`openuiLibrary.extend`）

- `PortStatus { port, state: "closed"|"open", baud?, label? }`
- `LogExcerpt { title, lines: {t, dir:"TX"|"RX"|"SYS", text}[] }`
- `ConfirmForm { command, risk:"low"|"medium"|"high", reason }` → 内嵌 Form + Button @ToAssistant 确认流
- `CaptureReport { path?, duration_ms, bytes, lines, errors }`

promptOptions.additionalRules（串口纪律）：先 list 后 open；高风险命令必须先出 ConfirmForm；界面数据只能来自工具返回值；被 manual-mode 拒绝时提示用户切回 agent 模式。starters：4 个中文场景。

## agent.ts

`generateSystemPrompt({ cloud: true, library, promptOptions })`；tools = 8 个 serial 工具（移除 weather）；模型列表不变（免费 Gemini 默认）。

## 环境与运行

- `.env`：THESYS_API_KEY（由队长用 shell 从 demo .env 复制，不显示值）、APP_ID=serial-debug-ui、DEMO_USER_ID=demo-user、WORKBENCH_MODE=agent、SERIAL_ENGINE=sim
- 端口 3001（3000 被 demo 占用）：`PORT=3001 npm run dev`

## 验收标准（契约 §验收 的输入）

1. typecheck / lint / generate 零错误
2. REST/SSE 冒烟：ports 列表、open COM3、terminal SSE 有增量
3. 无头 E2E 三场景（参照 demo e2e-serial-demo.mjs 改造）：
   - A 连接识别：list→configure→open→send 按序调用，Table/Card 呈现
   - B 采集：capture + Chart/LogExcerpt 呈现
   - C interlock：REST 切 manual → 聊天要求发命令 → 被拒/出确认（不得成功写入）→ 切回 agent → 成功
4. `next build` 通过
5. （队长追加）浏览器截图留证

## 文件归属（冲突隔离，契约必须原样收录）

| 轨 | 独占路径 |
| --- | --- |
| impl-tools | `src/lib/serial/**`、`src/lib/agent.ts`、`src/app/api/serial/**`、`src/app/api/terminal/**`、`src/app/api/workbench/**` |
| impl-genui | `src/lib/library.ts`、`src/lib/prompt-options.ts`、`src/lib/starters.tsx`、`src/components/genui/**`、`src/generated/spec.json` |
| impl-ui | `src/app/page.tsx`、`src/app/layout.tsx`、`src/components/workbench/**` |

共同只读参照：`projects/genui-chat-app/src/**`（模式参照，严禁改动）；本简报为架构输入，契约以 architect 产出的 contract.md 为唯一执行事实源。
