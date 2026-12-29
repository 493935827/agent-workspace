# serial-debug-ui 批次契约（b-20261215-serial-debug-ui）

状态：两段式冻结完成——第一段骨架经队长零矛盾核准（D8），第二段全文（t7）落盘即契约 v1.0 冻结。本文件为批次唯一执行事实源。架构输入：design-brief.md；需求输入：requirements.md v1.0（t1，26 条 AC，§验收 转引 AC-01~26）。

## 骨架（第一段冻结内容）

**入口**：端口 3001。page.tsx 固定壳＋内嵌 AgentInterface 聊天舱；聊天走冻结基线 POST /api/chat；agent.ts 导出 graph 与 demo 同构，tools=8 个 serial（无 weather/search）。SimEngine globalThis 单例，工具与 REST 双入口共享；interlock 引擎层强制：写操作集=configure/open/send/capture，manual 下返回 {blocked:"manual-mode"}，其余与 mode 切换不受限；工具返回含组件渲染所需全字段。

**工具（8）**：serial_list_ports 列端口｜serial_configure 设参数｜serial_open 开口｜serial_close 闭口｜serial_send 收发应答｜serial_capture 启动采集｜serial_get_log 环形日志｜serial_get_status 全局状态。

**组件（4，defineComponent+zod4，openuiLibrary.extend）**：PortStatus 状态条｜LogExcerpt 着色日志｜ConfirmForm 确认表单（@ToAssistant）｜CaptureReport 采集报告。

**REST/SSE（不经模型）**：GET /api/serial/ports；POST /api/serial/[action]（configure|open|close|mode）；GET /api/workbench/status；GET /api/terminal/stream＝SSE 连接即全量 snapshot 后增量，无 Last-Event-ID，重连重取（D5）。

**文件归属（原样收录+D4 补行）**：

| 轨 | 独占路径 |
| --- | --- |
| impl-tools | `src/lib/serial/**`、`src/lib/agent.ts`、`src/app/api/serial/**`、`src/app/api/terminal/**`、`src/app/api/workbench/**` |
| impl-genui | `src/lib/library.ts`、`src/lib/prompt-options.ts`、`src/lib/starters.tsx`、`src/components/genui/**`、`src/generated/spec.json` |
| impl-ui | `src/app/page.tsx`、`src/app/layout.tsx`、`src/components/workbench/**` |
| impl-ui（D4 补行） | `src/app/globals.css` |

**共有基线冻结清单**（冻结；改须队长仲裁+amend_task）：D1＝`src/app/api/chat/route.ts`、`src/lib/env.ts`、`src/lib/models.tsx`、`src/lib/openui.ts`；扩列（提请仲裁②）＝`src/app/api/frontend-token/route.ts`（活性）、`src/app/icon.svg`、`src/components/cloud-chat.tsx`、`src/components/openui-wordmark.tsx`、`src/hooks/use-persisted-model.ts`、`src/lib/tools/get-weather.ts`、`package.json`+lock、`next.config.ts`、`tsconfig.json`、`eslint.config.mjs`（D6 零新增依赖）；demo 遗留不清理。

**映射**：brief§三层架构→§架构｜Engine 接口→§引擎｜Agent 工具→§工具签名｜REST/SSE→§接口｜自定义组件+promptOptions+starters→§组件/§组件库｜agent.ts→§agent 接线｜环境与运行→§环境（D7）｜验收标准→§验收（转引 requirements.md AC-01~26）｜文件归属→上表+基线清单｜截图→§验收⑤。

**提请仲裁**：①CaptureReport 序改 duration_ms,bytes,lines,errors,path?（位置纪律，语义不变）；②基线扩列 6 文件+src 外配置（D4 完备化）。

## 仲裁收录记录（队长三批，2026-12-15）

- D1 共有基线：`src/app/api/chat/route.ts`、`src/lib/env.ts`、`src/lib/models.tsx`、`src/lib/openui.ts` 冻结不改；集成期确需改动走队长仲裁+amend_task，任何轨不得擅自修改。
- D2 工具轨验收追加一条：「SSE route 写法已对照 node_modules/next/dist/docs 验证」。
- D3 engine 单实例共享（globalThis）；interlock 收敛引擎层；工具返回含组件所需全字段。
- D4 `src/app/globals.css` 归 impl-ui 独占（壳样式宿主；workbench 样式可进 globals.css 或独立 css 由 impl-ui 定），归属表补一行；三轨+基线覆盖 src 全部路径。
- D5 SSE v1 不做 Last-Event-ID：连接即发全量 snapshot+之后增量；断线重连=重取 snapshot。
- D6 零新增 npm 依赖，全用脚手架已装版本（zustand 维持脚手架锁定版）。
- D7 .env：脚手架预置 THESYS_API_KEY/DEMO_USER_ID/APP_ID；契约 §环境 补 WORKBENCH_MODE（默认 agent）与 SERIAL_ENGINE（默认 sim）；THESYS_API_KEY 值由队长集成后注入（shell 复制，不显示值），构建门禁前必须就位。
- D8 第三批（t6 核准）：骨架零矛盾通过；提请仲裁①（CaptureReport 序 duration_ms,bytes,lines,errors,path?）与②（基线扩列 6 文件+src 外配置）均批准生效；≤1K 预算偏差豁免，t7 全文按现稿展开不压缩。
- D9（t10 实现期，队长记录）：契约 §组件「四件 slots 统一含 Col/Card/Row/Box」不可执行——基座容器 children=z.array(z.any()) 无类型化 content slot，`extend` slots 机制实测报错 "Slot Col has no content slot"。裁定：四组件以无 slots 方式 `components.add` 挂载；容器 children 无类型限制，四件在 Col/Card/Row/Box 内可直接组合，契约意图（可嵌容器）达成。t16 评审以本记录为准，不得以 slots 缺失记 finding。
- D10（t9 实现期，队长记录）：src/agent.ts 归属缺口裁定——冻结基线 chat route 消费 `@/agent`，而 agent 实现归属 src/lib/agent.ts；批准 impl-tools 在 src/agent.ts 落一行 re-export 桥（`export { graph } from "./lib/agent"`）。src/agent.ts 自本记录起归 impl-tools 独占（仅此桥，再改动须仲裁）；chat route 保持冻结不改，AC 链经此保持。
- D11（t9 实现期，队长记录·契约勘误）：§agent 接线 中「DEFAULT_MODEL=google/gemini-3.6-flash-free」为 demo 时代笔误；以 D1 冻结基线 models.tsx 实际值为准（google/gemini-4-hydrogen-free，新脚手架默认免费档）。AC-26 语义=模型列表相对脚手架零改动，成立；agent.ts 仅 import DEFAULT_MODEL 不硬编码。t12/t15 不得据此记 finding。

## 架构裁决（requirements §8 Q1~Q4 提请，契约阶段终局）

- A1（Q1·COM7 NMEA）：open 即启动 1Hz 推流（$GPRMC/$GPGGA 交替，dir=RX 入环形日志）；send 任意命令回 ERROR，不写设备；close 停流。
- A2（Q2·capture 落盘）：v1 仅内存统计（duration_ms/bytes/lines/errors），path 恒空——对齐 requirements 非目标「不做文件持久化」；字段保留为 BridgeEngine 预留。
- A3（Q3·风险分级）：SimEngine 静态命令表：重启/擦除/恢复出厂=high；写参数/存储=medium；查询=low；未知=medium（保守）。serial_send 结果携带 risk；纪律②据此先出 ConfirmForm。
- A4（Q4·SSE 增量边界）：按 D5——连接即全量 snapshot（环形缓冲 ≤80 行）后仅增量；行形状 {t,dir:TX|RX|SYS,text,port}（对齐 AC-13/LogExcerpt）；重连=重取 snapshot。

（骨架「提请仲裁」两项已经 D8 核准生效；A1~A4 依 requirements §8 授权出具，随全文冻结。）

## 全文（第二段冻结·t7，本节落盘即契约 v1.0 冻结）

### §架构（三层，design-brief§三层架构 正文化）

单 Next.js 应用（App Router），dev 端口 3001。三层数据流：

1. 固定壳（impl-ui）：`src/app/page.tsx` 布局 + `src/components/workbench/**`。纯 React，不经模型；经 REST/SSE 直控（§接口）并内嵌 AgentInterface 聊天舱（§固定壳）。
2. 生成区（impl-genui）：`src/lib/library.ts`、`prompt-options.ts`、`starters.tsx`、`src/components/genui/**`、`src/generated/spec.json`。内置组件（intelligent-ui-library@0.0.6）+ 4 自定义组件（§组件），模型流式组合 OpenUI Lang。
3. 工具层（impl-tools）：`src/lib/serial/**` + `src/lib/agent.ts` + REST/SSE 路由。SerialEngine 接口 + SimEngine 实现（§引擎），8 个 LangChain 工具（§工具签名）经冻结基线 `/api/chat` 服务模型（§agent 接线）。

- 单活动口模型：同时至多一个 open 端口；configure/open 换口时自动关旧口并记 SYS（demo 同构）。
- 状态唯一事实源：SimEngine 内存态存 globalThis 防 HMR（D3）；工具与 REST 双入口共享同一单例；interlock 只在引擎层实现，各入口透传结果（D3）。

### §引擎（src/lib/serial/，impl-tools）

文件分工：`engine.ts`=SerialEngine 接口 + `getEngine()`（按 SERIAL_ENGINE 返回单例，本批次仅 sim）；`sim-engine.ts`=SimEngine 实现；`state.ts`=globalThis 注册表（键 `__serialDebugUiState`，含 mode/engine/端口态/环形日志，防 HMR）；`tools.ts`=8 工具（§工具签名）。

接口（恰 10 方法，AC-05；除 subscribe 返回退订函数外，全部返回统一封装）：

```ts
interface SerialEngine {
  listPorts(): EngineResult;
  configure(port: string, cfg?: Partial<SerialConfig>): EngineResult;
  open(port?: string): EngineResult;
  close(): EngineResult;
  send(command: string): EngineResult;
  capture(opts?: { duration_ms?: number }): EngineResult;
  getLog(last?: number): EngineResult;
  getStatus(): EngineResult;
  setMode(mode: "agent" | "manual"): EngineResult;
  subscribe(listener: (line: LogLine) => void): () => void;
}
```

类型：`SerialConfig{ baud(默认 115200；合法集 1200/2400/4800/9600/19200/38400/57600/115200/230400/460800/921600), data_bits:7/8(默认8), parity:"none"/"even"/"odd"(默认none), stop_bits:1/2(默认1), flow_control:"none"/"rtscts"/"xonxoff"(默认none) }`；`LogLine{ t:"HH:MM:SS.mmm"字符串, dir:"TX"/"RX"/"SYS", text:string, port:string }`；`PortInfo{ port, label, device_attached:boolean, selected:boolean, state:"closed"/"open", baud:number|null }`。环形日志上限 80 行，超限裁最旧。

结果封装（工具与 REST 统一）：成功 `{ok:true,...payload}`；interlock 拒绝 `{ok:false,blocked:"manual-mode",op}`；其他失败 `{ok:false,error:<code>,message?}`，code ∈ `port-required / unknown-port / unsupported-baud / no-port-selected / no-device / port-closed / command-required / bad-args`。

interlock（D3，引擎层唯一实现）：写操作集=configure/open/send/capture；`mode=manual` 时一律返回 `{ok:false,blocked:"manual-mode",op}` 且状态零变化；`setMode` 与读操作（list/log/status/close）不受限；mode 变更记 SYS 日志。

设备语义（SimEngine，AC-06）：

- **COM3**「USB-Serial CH340 — SNS-01 传感器节点」：open 即 RX banner `SNS-01 ready`。AT 命令集（大小写不敏感）：`AT`→`OK`；`AT+ID?`→`SNS-01-88A3`；`AT+VER?`→`fw=1.4.2 hw=B`；`AT+TEMP?`→25.2±1.8 两位小数波动；`AT+ADC?`→0..4095 整数；`AT+LED=0/1`→`OK`（置 LED 态）；`AT+RESET`→`OK, counters cleared`（采样序号清零，risk=high）；其余→`ERROR: UNKNOWN COMMAND`。ADC 波形复用 demo：24 周期正弦+5 周期正弦+噪声，12bit 0..4095，3.3V 基准。
- **COM7**「NMEA GPS 模拟器」（A1）：open 即启动 1Hz 推流——`$GPRMC`/`$GPGGA` 交替、有效校验和、坐标常数、时间字段递增，dir=RX 入环形日志；send 任意命令→设备回 `ERROR`（工具返回 ok:true, rx:"ERROR"）；close 停流。
- **COM12**「ST-Link VCP（空口）」：open 成功，SYS `line opened, but no device answers`；send/capture→`{ok:false,error:"no-device"}`（明确错误，不挂起，AC-06）。
- **capture**（A2）：仅内存统计。参数 duration_ms（100..30000，默认 5000）；采样间隔 100ms，样本数=clamp(duration_ms/100, 1, 256)；COM3 产 `samples{t_ms,raw,volt}` + `stats{min,max,mean,unit:"V"}`，COM7 采集期间 RX 行计数；返回 `{ok,port,duration_ms,bytes,lines,errors,path,samples?,stats?}`——bytes=RX 文本近似字节数，lines=期间新增日志行数，errors=错误响应计数（sim 恒 0，字段留给 BridgeEngine），path 恒 null。

### §工具签名（src/lib/serial/tools.ts，8 个 LangChain tool()）

模式（demo 同构）：每工具=zod schema 的 `tool()` 包装 + `executeXxx(argsJson?: string): Promise<string>` 导出（返回 JSON 字符串）；描述写清用途与调用时机；工具只调引擎单例，不自行实现 interlock（D3）。工具名恰为：`serial_list_ports / serial_configure / serial_open / serial_close / serial_send / serial_capture / serial_get_log / serial_get_status`（AC-09）。

- **serial_list_ports**——参数：无。返回 `{ok, ports:PortInfo[], note}`。
- **serial_configure**——参数：`port:string`（必填，取自 serial_list_ports）；`baud?:number`；`data_bits?:7/8`；`parity?:"none"/"even"/"odd"`；`stop_bits?:1/2`；`flow_control?:"none"/"rtscts"/"xonxoff"`（省略字段沿用现值或默认）。返回 `{ok, port, config:{baud,data_bits,parity,stop_bits,flow_control}}`；换口时自动关旧口（SYS）。
- **serial_open**——参数：`port?:string`（默认当前配置口）。返回 `{ok, port, config, device_attached, banner:string|null, hint}`；重复打开幂等返回 `{ok, already_open:true, ...}`。
- **serial_close**——参数：无。返回 `{ok, port}`；未开时 `{ok, note:"port was not open"}`。
- **serial_send**——参数：`command:string`（非空）。返回 `{ok, port, command, risk:"low"/"medium"/"high", rx:string, elapsed_ms:number}`；risk 按 A3 静态命令表（AT+RESET 类=high；写参数/存储=medium；查询=low；未知=medium）；COM7 恒 rx="ERROR"。
- **serial_capture**——参数：`duration_ms?:number`（100..30000，默认 5000）。返回 `{ok, port, duration_ms, bytes, lines, errors, path, samples?, stats?}`（语义见 §引擎 capture）。
- **serial_get_log**——参数：`last?:number`（1..80，默认 20）。返回 `{ok, entries:LogLine[], open, port, count}`。
- **serial_get_status**——参数：无。返回 `{ok, mode, engine, ports:PortInfo[], open, port, config, ts}`。

D3（全字段）：以上返回已含组件渲染所需全部字段——PortStatus←ports*；LogExcerpt←entries；CaptureReport←duration_ms/bytes/lines/errors/path；Chart←samples[]；ConfirmForm←risk。模型不得使用工具返回之外的数据（纪律③）。

### §接口（REST/SSE，固定壳专用，不经模型；impl-tools）

路由为引擎薄封装：领域结果（含 blocked）一律 HTTP 200 + 引擎 JSON；仅参数/路由错误 4xx。Next 16 的 route handler `params` 为 Promise。

- `GET /api/serial/ports` → 200 `{ok, ports:PortInfo[]}`（AC-10）。
- `POST /api/serial/[action]`，action ∈ configure/open/close/mode（AC-11）：
  - configure：body `{port?, baud?, data_bits?, parity?, stop_bits?, flow_control?}` → 引擎 configure 结果；
  - open：body `{port?}` → 引擎 open 结果；
  - close：body 空 → 引擎 close 结果；
  - mode：body `{mode:"agent"/"manual"}` → `{ok, mode}`；非法 mode 值→400；未知 action→404。
- `GET /api/workbench/status` → 200 `{ok, mode, engine, ports, open, port, config, ts}`（AC-12）。
- `GET /api/terminal/stream` → SSE（AC-13）。**事件格式（D5/A4）**：runtime nodejs；响应头 `Content-Type: text/event-stream`、`Cache-Control: no-cache, no-transform`；连接即按序（旧→新）写出环形缓冲全部现有行（≤80），其后每新增一行推一条；每条为默认 message 事件，`data:` 为单行 LogLine JSON（`{t,dir,text,port}`）；每 15s 写注释行 `: ping` 保活；无 Last-Event-ID/续传语义，断线重连=客户端重建 EventSource 即得新 snapshot。
- **D2（工具轨验收追加）：SSE route 写法已对照 `node_modules/next/dist/docs` 验证**（Next 16.3 breaking：params=Promise、路由缓存禁用等以安装版文档为准）。

### §组件（4 个自定义组件，defineComponent+zod4；impl-genui）

文件：`src/components/genui/{port-status, log-excerpt, confirm-form, capture-report}.tsx`。规范：位置式 props（必填在前、可选在后）、扁平、描述含单位/取值范围/何时选用（并写明与 Badge/Code/Form 等内建的选用边界）；四件 slots 统一含 Col/Card/Row/Box；命名不与内建冲突。

- **PortStatus**(port: string, state: "closed"/"open", baud?: number, label?: string)——端口状态条。port=端口名（如 COM3）；state=连接状态；baud=波特率 bps（open 且已配置时有意义）；label=设备短标签（如 "SNS-01 传感器节点"）。内渲 Badge（open→success、closed→danger）+ 等宽数字。
- **LogExcerpt**(title: string, lines: `{t:string, dir:"TX"/"RX"/"SYS", text:string}[]`, maxLines?: number=200)——日志摘录。title=面板标题；lines=日志行（t 为 HH:MM:SS.mmm 字符串，dir 决定 TX/RX/SYS 着色）；maxLines=最多渲染行数，超出保留最近（尾部）行。等宽字体逐行渲染。
- **ConfirmForm**(command: string, risk: "low"/"medium"/"high", reason: string, confirmLabel?: string="确认发送")——风险命令确认表单。command=待确认完整命令；risk=风险级（着色；high 必经此组件）；reason=需确认原因一句话；confirmLabel=确认按钮文字。内嵌 Form+Input+Button；确认经 @ToAssistant 回传，固定话术「确认发送：{command}」；取消话术「取消发送：{command}」。
- **CaptureReport**(duration_ms: number, bytes: number, lines: number, errors: number, path?: string)——采集报告（props 序经 D8 核准：必填在前）。duration_ms=时长 ms；bytes=字节数；lines=日志行数；errors=错误计数（>0 染 warning）；path=落盘路径（v1 恒空，A2）。波形可视化由模型另行组合 Chart。

### §组件库（library.ts / prompt-options.ts / starters.tsx / spec.json；impl-genui）

- `library.ts`：`openuiLibrary.extend({ components: { add: [4 组件] } })` 产扩展库，模块顶层单例导出 `library`；`npm run generate` 写 `src/generated/spec.json`，spec 与浏览器库同源（两消费端一致，改库必重跑 generate）。
- `prompt-options.ts`：独立无组件文件（server 可安全 import），导出 promptOptions（bindings 继承内建 + additionalRules + examples）；library.ts 将其并入 spec。
- additionalRules 串口纪律恰四条（措辞可润色、语义冻结，AC-16；纪律②按名点名 ConfirmForm 并引用 A3 风险表）：
  1. 先 serial_list_ports 再 serial_configure/serial_open；未列出的端口不得操作。
  2. 高风险命令（重启/擦除/恢复出厂类，如 AT+RESET）必须先出 ConfirmForm（risk="high"）获用户确认后再 serial_send。
  3. 界面数据只能来自工具返回值，不得编造端口/参数/读数。
  4. 工具返回 `{blocked:"manual-mode"}` 时，告知用户用固定壳开关切回 agent 模式后重试，不得反复重试写操作。
- `starters.tsx`：STARTERS 恰 4 条中文场景（AC-17，沿用 demo 导出形状；OPENUI_LOGO 沿用）：
  - S1「列出工作台串口，配置并打开 COM3（115200 8N1），发送 AT 查询设备信息，用表格展示结果。」
  - S2「COM3 已打开：采集 5 秒 ADC 遥测，用折线图展示波形并附采集报告。」
  - S3「展示最近的 TX/RX 日志摘录。」
  - S4「我想重启 SNS-01：发送 AT+RESET。高风险操作请先向我确认。」

### §agent 接线（src/lib/agent.ts；impl-tools）

与 demo 同构（冻结基线 `api/chat/route.ts` 消费 `import { graph } from "@/agent"`——导出名与形状不得变）：`import librarySpec from "./generated/spec.json"` 解构 `{promptOptions, ...library}`；`export const graph = createAgent({ model: cloudModel(DEFAULT_MODEL), tools: [8 个 serial 工具], systemPrompt: generateSystemPrompt({ cloud: true, library, promptOptions }), stateSchema: CloudAgentState, middleware: [selectedModel, persistTurn] })`。不含 weather/search 或任何其他工具（AC-09）。模型列表不变（AC-26）：models.tsx 冻结，DEFAULT_MODEL=`google/gemini-3.6-flash-free`。THESYS_API_KEY 经 requiredEnv（cloudModel 内，demo 同构；缺 key 构建期即失败——D7 前提）。

### §固定壳（src/app/page.tsx / layout.tsx / src/components/workbench/**；impl-ui）

- page.tsx：`force-dynamic`；布局=侧区（连接面板+终端流+状态）+主区聊天舱；四要素齐备（AC-18）：连接面板、终端流、模式开关+状态灯、内嵌 AgentInterface。
- 聊天舱（impl-ui 自建文件）：接线完整保留 demo cloud-chat.tsx 全部能力——`llm=fetchLLM({url:"/api/chat", streamAdapter:langGraphAdapter(), messageFormat:langGraphMessageFormat, body:{model:selectedModel}})`；`storage=useOpenuiCloudStorage({token:"/api/frontend-token", apiBaseUrl:"https://api.thesys.dev", features:{artifact:false}})`；componentLibrary=生成区 library；starters=STARTERS；ThemeProvider+useThemeModePreference；ModelSwitcher（MODEL_OPTIONS；桌面 ThreadHeader.start、移动 MobileHeader，位置可随新 UI 重排但能力不缺）；Welcome 槽位可用（中文标题）。聊天舱外层 impl-ui 自建 ErrorBoundary：云存储失败不得拖垮终端流。
- 连接面板：GET /api/serial/ports 拉列表；POST /api/serial/[action] 执行 configure/open/close/mode；每次写后 GET /api/workbench/status 对账（不乐观锁）；mode 初值取 status（不直读 env）。
- 模式开关+状态灯：桌面 ThreadHeader.end、移动 MobileHeader.actions；mode 来自 status，切换即 POST mode 后对账。
- 终端流：EventSource("/api/terminal/stream") 仅在 useEffect 内创建、卸载即 close；行按 dir 着色；自动滚动+上滚暂停+清屏（仅清 UI，不动引擎缓冲）；断线重连=重建 EventSource（即得新 snapshot，D5）。行渲染类型与 LogExcerpt 行共用（{t,dir,text}；SSE 行多 port 字段，忽略即可）。
- 样式：宿主由 impl-ui 定（globals.css 或独立 css；D4 globals.css 归 impl-ui）；`.workbench` 容器内以高特异性覆盖 `.openui-agent-container{height:100%;width:100%}`（该容器默认锁 100dvh/100dvw 且不透传 className）；layout.tsx 保 suppressHydrationWarning（data-openui-theme 写 html），metadata 标题改「serial-debug 工作台」。
- AC-19：全新 UI——不逐字复用 demo page.tsx/cloud-chat.tsx。

### §环境（.env 与运行）

- 五键（AC-24）：`THESYS_API_KEY`（**队长集成后经 shell 注入，不显示值、不入库；构建门禁前必须就位**——agent.ts 模块���层 requiredEnv 缺 key 即 build 失败）、`APP_ID=serial-debug-ui`、`DEMO_USER_ID=demo-user`、`WORKBENCH_MODE`（agent/manual，缺省 agent，=引擎 mode 初值）、`SERIAL_ENGINE`（缺省 sim；非 sim 值回退 sim 并记 SYS 警告）。
- 引擎读取 WORKBENCH_MODE/SERIAL_ENGINE 用 process.env+默认值（不改冻结 lib/env.ts）；THESYS_API_KEY 走 requiredEnv（冻结 env.ts）。
- 端口 3001：`PORT=3001 npm run dev`（3000 归 demo）。出网代理：`HTTPS_PROXY=http://127.0.0.1:7897` + `NODE_USE_ENV_PROXY=1`（build/E2E 用）。
- 依赖纪律（D6）：零新增 npm 依赖；zustand 如需使用维持脚手架锁定版。

### §文件归属与基线

以骨架节「文件归属表（含 D4 补行）」与「共有基线冻结清单」为准，效力等同冻结（D4/D8 核准）。共同只读参照：`projects/genui-chat-app/src/**`（严禁改动，AC-25；哈希基线 `baseline-hashes.txt` 由集成核对）。

### §验收（转引 requirements.md AC-01~26）

逐条以 requirements.md §5 原文为准，契约不复制不修改。补充两条执行性注记：

1. D2：工具轨（t9 实现 / t12 验证 / t15 评审）验收追加「SSE route 写法已对照 node_modules/next/dist/docs 验证」。
2. 分层归属：AC-01/02/05~14+D2→工具轨；AC-03、15~17→生成区轨；AC-18/19→固定壳轨（AC-18 的浏览器目验归队长）；AC-04/25/26+spec 同源→集成（t18）；AC-20~24（E2E 三场景/截图/env 就绪）→队长用户级验收（可执行脚本由 t8 产出、t18 交接）。

### §任务映射（team 任务→契约节）

- t9 impl-tools → §引擎 §工具签名 §接口 §agent 接线 §环境；锚点 AC-05~14、D2（AC-01/02 轨内自检）。
- t10 impl-genui → §组件 §组件库；锚点 AC-03、AC-15~17。
- t11 impl-ui → §固定壳（§接口 为消费端形状）；锚点 AC-18/19（静态面）。
- t12 验证·工具轨 → §工具签名 §接口 冒烟；锚点 AC-05~14。
- t13 验证·生成区轨 → §组件 §组件库；锚点 AC-15~17、AC-03。
- t14 验证·固定壳轨 → §固定壳 静态核对；锚点 AC-18/19。
- t15/t16/t17 评审 → 基线=contract.md 对应节+requirements.md；findings 带 文件:行 锚点。
- t18 集成 → 全文；锚点 AC-04/25/26、spec 同源核对、哈希基线核对。
- t8 测试设计 → §工具签名 §接口 §验收；E2E 三场景（A/B/C）脚本。
- 队长用户级验收 → §验收 §环境；锚点 AC-20~24。

（契约 v1.0 全文冻结。此后任何变更走队长仲裁+amend_task；三轨实现、验证、评审均以本文件为唯一执行事实源。）
