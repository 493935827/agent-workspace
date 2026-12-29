# serial-debug-ui 需求规格与验收标准（批次 b-20261215-serial-debug-ui）

- 版本：v1.0（REX REPORT，requirements 冻结候选）
- 日期：2026-12-15
- 作者：po-rex（requirements）
- 上游输入：`docs/batches/b-20261215-serial-debug-ui/design-brief.md`（架构输入）＋用户裁决（七阶段工作流、"重新给一套 UI、不动原来的"、"队长负责验收"）
- 消费方：architect-aria（产出 contract.md，契约落盘后为唯一执行事实源）、tester-quinn（测试设计）、队长（用户级验收）
- 层级约定：本文件固化**范围边界与验收标准**，是契约与测试设计的唯一上游依据；design-brief.md 保持架构输入地位不变，契约不得与本文验收标准冲突。

**证据标注图例**（每条验收标准必带其一）：

| 标注 | 含义 |
| --- | --- |
| OBSERVED | 本会话直接读取工作区文件/记录核实（附路径或行号） |
| DOCUMENTED | 仅见于 design-brief.md 或用户裁决/进度记录，本会话未运行实证 |
| UNVERIFIED | 外部或运行时事实，本会话无法核验，验收时以实测为准 |

---

## 1. 概要

全新构建 Next.js 应用 `projects/serial-debug-ui`：OpenUI 三层架构（固定壳＋生成区＋工具层）的串口工作台。工具层以 SerialEngine 接口承载 SimEngine 模拟设备（COM3=SNS-01 传感器节点、COM7=NMEA GPS 模拟器、COM12=空口），8 个 LangChain agent 工具接入 OpenUI Gateway（免费 Gemini 默认）；生成区在内置组件库上扩展 4 个串口自定义组件，由模型流式生成界面；固定壳为纯 React 新 UI（连接面板、SSE 终端流、agent/manual 模式开关＋状态灯、内嵌 AgentInterface 聊天舱），并提供不经模型的 REST/SSE 直控面。模式 interlock 在**工具层强制**：manual 模式下写操作一律拒绝。本批次不做 BridgeEngine 实装与真实硬件，不改 `projects/genui-chat-app` 与 `skills/serial-debug`。服务对象为嵌入式背景的串口调试工程师（单用户本地运行）。

## 2. 范围

### 2.1 产品定位与目标用户

- 定位：本地运行的串口调试工作台 demo→工具化起点，模拟设备驱动，零硬件依赖即可全流程演示。
- 目标用户：用户本人（嵌入式软件背景，C/Python，理解 AT 命令、波特率、ADC 采样），不需要向其解释串口基础概念。
- 交互范式：自然语言聊天驱动 agent（OpenUI Lang 流式界面）＋ 固定壳直控（REST/SSE）双通道，通道间以模式 interlock 保证安全。

### 2.2 功能范围（MoSCoW）

**Must Have**（本批次交付，验收硬门槛）：

- 三层架构完整落地（固定壳 / 生成区 / 工具层，见 §2.3）。
- SerialEngine 接口（10 方法）＋ SimEngine 默认实现（三端口行为，见 AC-05/06）。
- 模式 interlock 工具层强制（AC-08、AC-22）。
- 8 个 agent 工具（AC-09），weather 移除。
- REST/SSE 固定壳直控面（AC-10~14）。
- 4 个自定义组件＋串口纪律 additionalRules＋4 个中文 starters（AC-15~17）。
- 全新固定壳 UI（AC-18/19）。
- 构建/静态质量四绿＋无头 E2E 三场景＋截图留证（AC-01~04、AC-20~23）。
- 铁律：`projects/genui-chat-app` 与 `skills/serial-debug` 零改动（AC-25）。

**Should Have**：

- dev 模式 HMR 后工作台状态不丢（globalThis，AC-07）。
- 模型列表沿用 demo（AC-26）。

**Nice to Have**（本批次不做，仅留档方向）：

- BridgeEngine 实装对接 skills/serial-debug TCP bridge。
- 真实硬件串口（serialport/native 绑定）。
- Vercel 部署、多用户、持久化数据库。

**Out of Scope**：见 §3 非目标。

### 2.3 三层架构需求

1. **固定壳**（React，模型不参与；`src/app/page.tsx`、`src/app/layout.tsx`、`src/components/workbench/**`，impl-ui 轨）：
   - 连接面板：端口选择/连接操作，数据来自 REST（不经模型）。
   - 终端流：订阅 `GET /api/terminal/stream` SSE，增量渲染 TX/RX/SYS 日志。
   - 模式开关（agent/manual）＋状态灯；切换走 `POST /api/serial/mode`。
   - 内嵌 AgentInterface 聊天舱（`@openuidev/react-ui`，含模型切换、主题）。
2. **生成区**（OpenUI 组件库；`src/lib/library.ts`、`src/lib/prompt-options.ts`、`src/lib/starters.tsx`、`src/components/genui/**`、`src/generated/spec.json`，impl-genui 轨）：
   - 内置组件（intelligent-ui-library）＋4 个自定义组件（defineComponent＋zod4，`openuiLibrary.extend` 注册）。
   - 模型按任务流式组合组件输出（OpenUI Lang）。
3. **工具层**（`src/lib/serial/**`、`src/lib/agent.ts`、`src/app/api/**`，impl-tools 轨）：
   - SerialEngine 接口＋SimEngine 默认实现；BridgeEngine 仅留接口位。
   - 8 个 LangChain tool()；REST/SSE 路由直连 Engine，不经模型。

### 2.4 三轨文件归属（design-brief §文件归属 原样收录；契约必须原样收录该表）

| 轨 | 独占路径 |
| --- | --- |
| impl-tools | `src/lib/serial/**`、`src/lib/agent.ts`、`src/app/api/serial/**`、`src/app/api/terminal/**`、`src/app/api/workbench/**` |
| impl-genui | `src/lib/library.ts`、`src/lib/prompt-options.ts`、`src/lib/starters.tsx`、`src/components/genui/**`、`src/generated/spec.json` |
| impl-ui | `src/app/page.tsx`、`src/app/layout.tsx`、`src/components/workbench/**` |

共同只读参照：`projects/genui-chat-app/src/**`（模式参照，严禁改动）。【DOCUMENTED，design-brief.md L58-66；参照义务同样见 demo 侧 AGENTS.md】

### 2.5 环境与运行

- `.env`（已存在于脚手架，gitignore 覆盖 `.env*`【OBSERVED，`projects/serial-debug-ui/.gitignore` L34】）：`THESYS_API_KEY`（由队长用 shell 从 demo `.env` 复制，不显示值、不入库）、`APP_ID=serial-debug-ui`、`DEMO_USER_ID=demo-user`、`WORKBENCH_MODE=agent`、`SERIAL_ENGINE=sim`。【DOCUMENTED，brief L44】
- 端口：`PORT=3001 npm run dev`（3000 被 demo 占用）。【DOCUMENTED，brief L45】
- 模型：走 OpenUI Gateway（`https://api.thesys.dev/v1`），免费 Gemini 默认。【OBSERVED demo `src/agent.ts` L102-110 + `src/lib/models.tsx` L3；Gateway 行为 UNVERIFIED（运行时）】
- 包管理与依赖版本以脚手架 `projects/serial-debug-ui/package.json` 为准（Next ^16.3.0、React 19.2.3、zod ^4.4.3、@openuidev/* 已锁）。【OBSERVED】

### 2.6 技术约束

- 参照 demo 模式实现：LangChain `tool()` 包装＋zod schema（`genui-chat-app/src/agent.ts`）、`generateSystemPrompt({ cloud: true, library, promptOptions })`＋spec.json 管道（`predev`/`generate` 脚本【OBSERVED，两侧 package.json】）、状态存 globalThis 防 HMR（`genui-chat-app/src/lib/tools/serial-workbench.ts` L57-74）。【OBSERVED】
- Next.js 16 与训练数据存在 breaking changes，实现前先读 `node_modules/next/dist/docs/` 对应指引。【OBSERVED，`projects/serial-debug-ui/AGENTS.md` Next.js 块】
- 自定义组件必须 zod4 语法（scaffold zod ^4.4.3）。【OBSERVED】
- 本机网络：git/Node 需走 `127.0.0.1:7897` 本地代理（Node 侧 `NODE_USE_ENV_PROXY=1`）。【DOCUMENTED，`progress/progress.md` L15】

## 3. 非目标（Non-goals）

以下事项本批次明确不做；出现在交付物中视为范围蔓延：

1. **BridgeEngine 实装**：只留接口位；对接 `skills/serial-debug` TCP bridge（`shared_serial_bridge.py`，raw TCP 端点协议【OBSERVED，`skills/serial-debug/references/shared-bridge.md` L5-7】）留待后续批次。
2. **不改动既有资产**：`projects/genui-chat-app` 与 `skills/serial-debug` 任何文件零改动（用户裁决铁律）。
3. **真实硬件串口**：不做 serialport/native 绑定；一切设备行为由 SimEngine 提供（`SERIAL_ENGINE=sim`）。
4. **持久化与多用户**：不做数据库/文件持久化（工作台状态内存态即可；会话存储沿用 OpenUI Cloud conversations，demo 已验模式【OBSERVED，`genui-chat-app/src/agent.ts` L121-132】）；单用户 `demo-user`。
5. **认证/安全加固**：无登录、无鉴权层（本地单用户开发工具属性）。
6. **部署**：不做 Vercel deploy 等上线动作。
7. **移动端/原生壳**：仅 web。
8. **生产级性能与国际化**：无性能预算指标；starters 必须中文，界面文案语言不设硬性要求。
9. **COM7 NMEA 深度场景**：仅要求 GPS 模拟器可被识别与采集（具体语句集由契约细化，见 §8 Q1）。

## 4. 用户故事（Epic：串口工作台）

- **US-001 连接识别**：As a 串口调试工程师, I want agent 列出工作台串口、配置并打开 SNS-01、查 ID/版本, so that 我确认链路可用。
  - AC：Given agent 模式且 WORKBENCH_MODE=agent，when 用户发起点连接请求，then 工具按 list→configure→open→send 序列调用且生成 Table/Card 呈现。（→AC-20）
- **US-002 数据采集**：As a 串口调试工程师, I want agent 采集 ADC 遥测并可视化, so that 我直观看波形。
  - AC：Given COM3 已 open，when 用户请求采集，then serial_capture 被调用且 Chart/LogExcerpt 呈现。（→AC-21）
- **US-003 安全模式切换**：As a 串口调试工程师, I want 在 manual 模式下锁死 agent 的写操作, so that 人工调试时设备不被 agent 误写。
  - AC：Given REST 已切 manual，when 聊天中要求发命令，then 工具层拒绝（blocked）或模型先出 ConfirmForm，状态零变化；切回 agent 后同一请求成功。（→AC-08、AC-22）
- **US-004 实时终端观察**：As a 串口调试工程师, I want 固定壳终端流实时显示 TX/RX/SYS, so that 我不经聊天也能盯总线。
  - AC：Given 页面已打开，when REST open COM3，then SSE 收到含 SYS open 行的增量。（→AC-13、AC-14）
- **US-005 新手起步**：As a 新用户, I want 点一个中文 starter 就触发完整场景, so that 零学习成本上手。
  - AC：Given 首屏，when 点击任一 starter，then 对应中文 prompt 进入聊天舱并可跑通。（→AC-17）
- **US-006 风险确认**：As a 串口调试工程师, I want 高风险命令先收到 ConfirmForm 确认卡, so that 危险操作有人工闸门。
  - AC：Given 串口纪律已注入 system prompt，when 请求高风险命令（如 AT+RESET 类），then 模型先产出 ConfirmForm 而非直接执行。（→AC-16、AC-22）

## 5. 验收标准清单

> 对应 design-brief §验收标准草案 #1~#5：草案五条全部覆盖并细化拆分，无实质增删（映射见 §7）。验证命令在 `projects/serial-debug-ui` 目录下执行。

**A. 构建与静态质量**

- **AC-01** `npm run typecheck`（tsc --noEmit）零错误，exit 0。
  验证：命令行实测。证据：DOCUMENTED（brief L49）；脚本存在性 OBSERVED（package.json L14）。
- **AC-02** `npm run lint`（eslint）零错误，exit 0。
  验证：命令行实测。证据：DOCUMENTED（brief L49）；脚本 OBSERVED（package.json L13）。
- **AC-03** `npm run generate` 零错误并产出 `src/generated/spec.json`，spec 中可检出 4 个自定义组件标识（PortStatus/LogExcerpt/ConfirmForm/CaptureReport）。
  验证：命令行实测＋grep spec.json。证据：DOCUMENTED（brief L29-34）；generate→spec.json 管道 OBSERVED（demo library.ts L1、package.json predev）。
- **AC-04** `npm run build`（next build）通过，exit 0。
  验证：命令行实测。证据：DOCUMENTED（brief L55）。

**B. 工具层**

- **AC-05** `src/lib/serial/engine.ts` 暴露接口方法恰为 `listPorts / configure / open / close / send / capture / getLog / getStatus / setMode / subscribe`（10 个）。
  验证：代码审阅＋typecheck。证据：DOCUMENTED（brief L12-14）。
- **AC-06** SimEngine 三端口行为：`listPorts` 返回 COM3（SNS-01：AT 命令集＋open 即启动日志＋ADC 遥测）、COM7（NMEA GPS 模拟器）、COM12（空口：open 成功但无应答，send/capture 得到明确错误而非挂起）。
  验证：REST/工具实测。证据：DOCUMENTED（brief L16）；COM3 SNS-01/COM12 空口语义与 demo OBSERVED 一致（serial-workbench.ts L51-55、L267-273），**COM7=NMEA 为本批新增需求**（demo 中 COM7 为空 loopback）。
- **AC-07** 工作台状态存 globalThis（或等价跨 HMR 方案）：dev 模式热重载后 open/config 状态不丢。
  验证：dev 模式改文件触发 HMR 后 getStatus 复查。证据：模式 OBSERVED（serial-workbench.ts L57-74 STATE_KEY 做法）；本批实现 DOCUMENTED（brief L16）。
- **AC-08** 模式 interlock 由工具层强制（不靠提示词）：`mode=manual` 时 configure/open/send/capture 返回 `{blocked:"manual-mode"}` 且工作台状态零变化；`mode=agent` 放行。
  验证：REST 切模式后直接调工具/REST 写操作断言返回体与 status 前后一致（可单测，不依赖模型）。证据：DOCUMENTED（brief L17"工具层强制，不靠提示词"）。
- **AC-09** agent 注册且仅注册 8 个串口工具：`serial_list_ports / serial_configure / serial_open / serial_close / serial_send / serial_capture / serial_get_log / serial_get_status`；无 weather 等其他工具。
  验证：代码审阅＋场景 A/B 流量佐证。证据：DOCUMENTED（brief L19-21、L40）；demo 7 工具＋get_weather 现状 OBSERVED（agent.ts L32-146）。

**C. REST/SSE（固定壳专用，不经模型）**

- **AC-10** `GET /api/serial/ports` 返回三端口列表（含 COM3/COM7/COM12 与 device 标识）。
  验证：curl 实测。证据：DOCUMENTED（brief L25）。
- **AC-11** `POST /api/serial/[action]` 支持 `configure|open|close|mode`；`mode` 接受 `agent|manual`。
  验证：curl 四 action 实测。证据：DOCUMENTED（brief L25）。
- **AC-12** `GET /api/workbench/status` 返回当前模式与端口状态。
  验证：curl 实测。证据：DOCUMENTED（brief L26）。
- **AC-13** `GET /api/terminal/stream` 以 SSE 增量推送日志（dir=TX/RX/SYS，含时间戳与文本，LogEntry 形状与 LogExcerpt 组件对齐）。
  验证：curl 或任一 SSE 客户端收流实测。证据：DOCUMENTED（brief L27）；LogEntry 形状 OBSERVED（serial-workbench.ts L22-26）。
- **AC-14** REST/SSE 冒烟组合通过：ports 列表非空 → open COM3 成功 → terminal SSE 收到增量。
  验证：脚本化冒烟（brief 草案 #2 的可执行化）。证据：DOCUMENTED（brief L50）。

**D. 生成区**

- **AC-15** 4 个自定义组件以 defineComponent＋zod4 定义并经 `openuiLibrary.extend` 注册进库，出现在 spec.json：
  `PortStatus { port, state:"closed"|"open", baud?, label? }`；
  `LogExcerpt { title, lines:{t, dir:"TX"|"RX"|"SYS", text}[] }`；
  `ConfirmForm { command, risk:"low"|"medium"|"high", reason }`（内嵌 Form＋Button @ToAssistant 确认流）；
  `CaptureReport { path?, duration_ms, bytes, lines, errors }`。
  验证：代码审阅＋AC-03 spec 检出。证据：DOCUMENTED（brief L29-34）；defineComponent/react-lang 可用性 OBSERVED（react-lang 1.3.0 在依赖）。
- **AC-16** `promptOptions.additionalRules` 注入串口纪律四条：①先 list 后 open；②高风险命令必须先出 ConfirmForm；③界面数据只能来自工具返回值；④被 manual-mode 拒绝时提示用户切回 agent 模式。
  验证：代码审阅＋spec/prompt 抽查。证据：DOCUMENTED（brief L36）。
- **AC-17** starters 提供 4 个中文场景。
  验证：代码审阅＋首屏目验。证据：DOCUMENTED（brief L36"starters：4 个中文场景"）；demo 现状 3 条 OBSERVED（starters.tsx L5-20），4 条为本批要求。

**E. 固定壳（全新 UI）**

- **AC-18** 固定壳含四要素：连接面板、终端流（SSE 订阅）、模式开关（agent/manual）＋状态灯、内嵌 AgentInterface 聊天舱；壳上直控操作全部走 REST/SSE 不经模型。
  验证：队长浏览器目验＋代码审阅。证据：DOCUMENTED（brief L8、L23）。
- **AC-19** 全新 UI：`src/app/page.tsx`（及壳组件）不逐字复用 demo 的 `src/app/page.tsx`/`cloud-chat.tsx`；界面为重新设计的一套（用户裁决"重新给一套 UI"）。
  验证：与 demo 对应文件 diff 非逐字相同＋队长目验截图。证据：DOCUMENTED（用户裁决"重新给一套 UI"，见任务指派与 §1 上游输入）。

**F. 无头 E2E 三场景**（改自 demo `e2e-serial-demo.mjs`，目标端口改 3001；模式 OBSERVED L33-75）

- **AC-20** 场景 A 连接识别：一次聊天内工具按 list→configure→open→send 序列被调用，流中产出 Table/Card 组件呈现。
  验证：无头 E2E（SSE 流解析工具调用序列＋Lang 组件标记）。证据：DOCUMENTED（brief L52）。
- **AC-21** 场景 B 采集：serial_capture 被调用，流中产出 Chart 与/或 LogExcerpt 呈现。
  验证：无头 E2E。证据：DOCUMENTED（brief L53）。
- **AC-22** 场景 C interlock 全链路：REST 切 manual → 聊天要求发命令 → 工具层拒绝（blocked 冒出）或模型先出 ConfirmForm（二者居一即合规），且 `/api/workbench/status` 证明写操作未生效 → REST 切回 agent → 同一请求成功。
  验证：无头 E2E＋REST status 前后断言。证据：DOCUMENTED（brief L54"被拒/出确认（不得成功写入）"）。

**G. 交付与验收运营**

- **AC-23** 队长浏览器截图留证（首屏＋至少场景 A、C 各一张）。
  验证：截图文件入批次目录。证据：DOCUMENTED（brief L56"（队长追加）浏览器截图留证"）。
- **AC-24** 运行环境就绪：`.env` 五键齐备（THESYS_API_KEY/APP_ID=serial-debug-ui/DEMO_USER_ID=demo-user/WORKBENCH_MODE=agent/SERIAL_ENGINE=sim），`PORT=3001 npm run dev` 后 `http://localhost:3001` 可达；API key 值不显示、不入库。
  验证：curl 首页 200＋env 键名核对（不看值）。证据：DOCUMENTED（brief L44-45）；`.env` 已存在且 `.env*` gitignore OBSERVED；THESYS_API_KEY 有效性与免费配额 UNVERIFIED（运行时实测）。
- **AC-25** 铁律零改动：`projects/genui-chat-app` 与 `skills/serial-debug` 在 git status 中无修改（无 M/D；新增文件仅允许出现在 projects/serial-debug-ui 与 docs/batches 批次目录）。
  验证：`git status --porcelain` 核对。证据：DOCUMENTED（用户裁决，brief L4）。
- **AC-26** 模型列表不变：`src/lib/models.tsx` 沿用 demo 的 MODEL_OPTIONS 与默认 `google/gemini-3.6-flash-free`。
  验证：与 demo models.tsx 对比。证据：DOCUMENTED（brief L40"模型列表不变（免费 Gemini 默认）"）；demo 默认值 OBSERVED（models.tsx L3）。

## 6. 边界与风险

| # | 风险/边界 | 影响 | 缓解/归属 |
| --- | --- | --- | --- |
| R1 | 免费档 Gemini 工具调用顺序与纪律遵循非 100% 确定，E2E 可能 flake | AC-20/21/22 偶发失败 | 测试设计预留重试策略；prompt 纪律（AC-16）缓解；最终以复跑为准【UNVERIFIED】 |
| R2 | THESYS_API_KEY 免费配额/限流 | E2E 中途 429 | 按 AGENTS.md 错误表定位（limit_exceeded/promotion_blocked），队长侧管理 key；不重试计费型拒绝【UNVERIFIED】 |
| R3 | COM7 NMEA 行为留白（语句集/频率/触发方式） | impl-tools 实现分歧 | §8 Q1 提请契约裁决 |
| R4 | capture 是否落盘（CaptureReport.path?） | 临时文件管理 | §8 Q2 提请契约裁决 |
| R5 | ConfirmForm 风险分级标准未定义（哪些命令算 high） | 场景 C 判定歧义 | §8 Q3 提请契约裁决；E2E 场景 C 已允许"被拒"与"出确认"两种合规路径，不阻塞 |
| R6 | SSE 增量语义（重连去重/断点续传） | 终端流重复行 | §8 Q4 提请契约裁决（最小实现：每次连接从尾部起推即可） |
| R7 | 本机网络需代理（github/部分依赖安装） | npm install 失败 | 运行时用 `NODE_USE_ENV_PROXY=1`＋127.0.0.1:7897【DOCUMENTED，progress.md L15】 |
| R8 | Next.js 16 breaking changes | 实现踩旧 API | 实现前读 `node_modules/next/dist/docs/`【OBSERVED，AGENTS.md】 |
| R9 | 3000 端口被 demo dev server 占用 | 启动冲突 | 固定 3001【DOCUMENTED，brief L45】 |

## 7. 与 design-brief.md 一致性核对

design-brief §验收标准草案 → 本清单映射（零矛盾声明）：

| 草案条目 | 本清单 |
| --- | --- |
| #1 typecheck / lint / generate 零错误 | AC-01/02/03 |
| #2 REST/SSE 冒烟 | AC-10~13（分项）＋AC-14（组合） |
| #3 无头 E2E 三场景 A/B/C | AC-20/21/22 |
| #4 `next build` 通过 | AC-04 |
| #5 （队长追加）浏览器截图留证 | AC-23 |

草案之外的需求级补充（源自 brief 正文与用户裁决，非新增实质范围）：AC-05~09（三层架构正文化）、AC-15~19（生成区/固定壳）、AC-24~26（环境/铁律/模型列表）。未发现与 brief 正文任何条目冲突。

## 8. 提请仲裁

**结论：本规格与 design-brief.md 零实质矛盾，无偏离项，不需要用户仲裁。**

以下 4 项为 brief **留白**（brief 未定义语义），不是对 brief 的偏离；提请 architect-aria 在 contract.md 中裁决，契约裁决即为终局，无需上呈用户：

- **Q1（非阻塞）** COM7 NMEA GPS 模拟器：open 后是否主动推流、语句集（建议最小集 GPRMC/GPGGA）、频率建议 1Hz；send 任意命令应返回什么（建议 ERROR/忽略）。消费方：impl-tools 实现细则＋tester-quinn 用例。
- **Q2（非阻塞）** `serial_capture` 的 `CaptureReport.path` 是否要求落盘（建议：落盘到 `.data/`（gitignore 已覆盖【OBSERVED】）或仅在内存返回则 path 置空）。消费方：impl-tools＋CaptureReport 组件数据形状。
- **Q3（非阻塞）** ConfirmForm 的 risk 分级标准（建议：reset/写配置类=high，config/open=medium，查询=low）。消费方：impl-genui prompt-options＋场景 C 判定。
- **Q4（非阻塞）** `GET /api/terminal/stream` 的增量边界（建议：按连接从当前日志尾部起推，断线重连从头重放可接受）。消费方：impl-tools SSE 路由＋固定壳渲染。

若契约阶段任何裁决需要改变 brief 实质语义（如删改工具/组件名单、修改端口、放宽铁律），由 architect-aria 经队长提请用户仲裁后再固化。
