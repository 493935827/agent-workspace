# serial-debug-ui 测试设计（test-plan.md）

- 版本：v1.0（t8 产出，用例先行，与三轨实现并行）
- 日期：2026-12-15
- 作者：tester-quinn（测试轨）
- 上游输入：`contract.md` v1.0（§接口/§工具签名/§引擎/§组件库/§验收/§任务映射）＋ `requirements.md` v1.0（AC-01~26）＋ t5 轨内简报（E2E 模式勘验与门禁盘点）
- 脚本宿主：`projects/serial-debug-ui/scripts/*.mjs`（Node 20+，ESM，**零新增 npm 依赖**，D6；`node --check` 已全部通过，Node v24.15.0）
- 效力说明：本文是执行性细化，判据冲突时以 contract.md / requirements.md 为准；脚本断言随三轨实现在 t12/t13/t18 校准（草案→门禁）。

---

## 1. 验证分层归属总表

| 层 | 执行者 | 内容 | 锚点 |
| --- | --- | --- | --- |
| **V1 工具轨验证** | t12 | G1/G2 自检＋G5 REST 冒烟＋G6 SSE 冒烟（主门禁）＋D2 文档核对＋AC-07 HMR 实证 | AC-05~14、D2 |
| **V2 生成区轨验证** | t13 | G1/G2 自检＋G3 generate＋check-spec（主门禁）＋AC-15/16 代码审阅证据 | AC-03、15~17 |
| **V3 固定壳轨验证** | t14 | G1/G2 自检＋静态核对清单（§5.3，AC-18/19 静态面） | AC-18/19 |
| **集成 dep** | t18 | G1~G4 四绿复跑＋G5/G6 复跑＋check-spec 同源核对＋check-delivery（AC-24/25/26）＋baseline-hashes.txt 哈希核对 | AC-04/25/26 |
| **队长用户级验收** | 队长 | G7 无头 E2E 三场景（key 经 D7 注入后）＋AC-23 截图＋AC-24 终验＋AC-17/18 浏览器目验 | AC-17/18/20~24 |

注：G1/G2（typecheck/lint）是所有轨的自检项，也是集成复跑项；G4（build）因 THESYS_API_KEY 前提（D7：队长注入、构建门禁前必须就位）归属集成期，轨内不跑。

---

## 2. 门禁矩阵

所有命令在 `projects/serial-debug-ui` 目录下执行；pwsh 环境变量用 `$env:NAME="value"`。

| # | 门禁 | 命令 | 前提 | 通过判据 | 归属 | AC |
| --- | --- | --- | --- | --- | --- | --- |
| G1 | typecheck | `npm run typecheck` | node_modules 已装（脚手架✓）；无 key | exit 0，零错误 | V1/V2/V3 自检＋t18 复跑 | AC-01 |
| G2 | lint | `npm run lint` | 同上 | exit 0，零错误 | 同上 | AC-02 |
| G3 | generate | `npm run generate` 然后 `node scripts/check-spec.mjs` | 无 key；改 library.ts/prompt-options.ts/starters.tsx 后必跑；**build 前必跑**（spec.json 被 agent.ts 导入） | generate exit 0 且 spec.json 再生；check-spec 硬判据全 PASS：spec 检出 PortStatus/LogExcerpt/ConfirmForm/CaptureReport ＋ starters 含 S1~S4 关键短语（115200 8N1／5 秒／TX/RX／AT+RESET）；additionalRules 标记抽查为 WARN 级（措辞可润色，缺标记转 t13/t18 人工复核） | V2 主门禁；t18 复跑＋spec 同源核对 | AC-03、15、16、17 |
| G4 | next build | `npm run build` | **.env 含 THESYS_API_KEY**（agent.ts 模块顶层 requiredEnv，缺 key 构建期即失败，D7）；先跑 G3；出网代理 `$env:HTTPS_PROXY="http://127.0.0.1:7897"; $env:NODE_USE_ENV_PROXY="1"` | exit 0 | t18（key 前提在集成期满足） | AC-04 |
| G5 | REST 冒烟 | `$env:PORT="3001"; npm run dev`（另一终端）→ `node scripts/smoke-rest.mjs --only rest` | dev server :3001；无 key、不经模型 | S1~S4/P1~P3/I1~I7 全 PASS，exit 0：status 形状与 mode/engine；三端口清单与 PortInfo 形状；manual 下 configure/open→`{ok:false,blocked:"manual-mode",op}` 且状态零变化；非法 mode→400；未知 action→404；切回 agent 放行 | V1 主门禁；t18 复跑 | AC-08（REST 面＝引擎层证据）、10、11、12 |
| G6 | SSE 冒烟 | `node scripts/smoke-rest.mjs --only sse`（及 `--only devices`） | 同上 | V1/C1~C5 全 PASS：连接即 snapshot≥1 行；close→configure→open 后增量≥2 行且含 SYS/COM3 行；行形状 `{t,dir,text,port}`；D1~D3：COM12 空口 open 成功无设备、COM7 open 后 3.5s 内 SSE 收到 `$GPRMC/$GPGGA` RX 增量（A1 1Hz 推流）、close 停流 | V1 主门禁；t18 复跑 | AC-13、14、06（COM7/COM12 面）、A1 |
| G7 | 无头 E2E | `node scripts/e2e-serial.mjs --scenario all` | dev server :3001＋.env THESYS_API_KEY 有效（D7 队长注入）＋出网 api.thesys.dev（代理 env ＋ `$env:NO_PROXY="localhost,127.0.0.1"`）；耗 Gateway 免费配额（全量 4 chat turns/轮） | A/B/C 三场景断言全 PASS，exit 0（详见 §3） | **队长用户级验收**；t18 在 key 注入后可预跑 | AC-20、21、22 |

辅助脚本（非七门禁，交付核对）：`node scripts/check-delivery.mjs` = AC-24（.env 五键名核对——THESYS_API_KEY 只查存在不读值；APP_ID/DEMO_USER_ID 契约值；首页 GET → 200）＋ AC-25（git status --porcelain：两铁律目录零改动；新增文件仅限 projects/serial-debug-ui 与 docs/batches）＋ AC-26（models.tsx 与 demo 逐字一致＋默认模型标识）。归属 t18＋队长终验。

---

## 3. 无头 E2E 三场景逐步断言（AC-20/21/22）

通用模式（改自 demo `e2e-serial-demo.mjs`，改造点见 t5 简报）：自读 .env（key 仅内存）→ `OpenUIClient` 建服务端 thread → `POST /api/chat {messages:[{role:"user",content}], threadId, model:"google/gemini-3.6-flash-free"}` → 聚合全量 SSE raw → 断言。**断言四件套：工具序列／组件标记／工具结果字段／REST 状态真值；一律不依赖模型话术。**

工具序列取「首次出现序」：优先匹配 tool-call JSON 形态（`"name":"serial_x"`），无命中回退 demo 式裸名正则——demo 用 Set 去重丢序，无法断言 A 的"按序"，此为本方案关键修正。局限：模型复述工具名可致序号失真，故序列/组件类断言标记为 soft（可重试），REST 真值类为 hard（不可重试的客观证据）。

### 场景 A 连接识别（AC-20）

| 步 | 动作 | 断言 |
| --- | --- | --- |
| A-pre | REST：mode=agent → configure COM12 → close（确定性前置：迫使模型重新 configure COM3，消除"已配置已开"导致的跳步） | 前置 REST 调用均 200 |
| A-run | 新 thread，发 S1 原文：「列出工作台串口，配置并打开 COM3（115200 8N1），发送 AT 查询设备信息，用表格展示结果。」 | POST 200，流式收完（≤120s） |
| A1 (soft) | 工具调用序 | 首次出现序含子序列 serial_list_ports → serial_configure → serial_open → serial_send |
| A2 (soft) | 组件呈现 | 流中出现 `Table(` 或 `Card(`（PortStatus 出现记 INFO，不作为 AC-20 判据） |
| A3 (hard) | 无 Gateway 错误块 | raw 不含 `{"error":{…}}` |
| A4 (hard) | REST 真值 | `/api/workbench/status`：open===true、port==="COM3"、config={baud:115200, data_bits:8, parity:"none", stop_bits:1} |

### 场景 B 采集（AC-21）

| 步 | 动作 | 断言 |
| --- | --- | --- |
| B-pre | REST：ensure COM3 已 open（agent 模式；与 S2 前提「COM3 已打开」一致） | — |
| B-run | 新 thread，发 S2 原文：「COM3 已打开：采集 5 秒 ADC 遥测，用折线图展示波形并附采集报告。」 | — |
| B1 (soft) | 工具调用 | serial_capture 出现 |
| B2 (soft) | 组件呈现 | 流中出现 `Chart(` 或 `LogExcerpt(`（CaptureReport 出现记 INFO；AC-21 判据为 Chart/LogExcerpt） |
| B3 (hard) | 工具结果形状 | raw 含 `"duration_ms"`/`"bytes"`/`"lines"`/`"errors"`/`"path"` 字段标记（契约 §工具签名 capture 返回形状） |
| B4 (hard) | REST 真值 | 采集后 COM3 仍 open |

### 场景 C interlock 全链路（AC-22）

C 选用低风险写命令 AT+ID?（interlock 写操作集含 send，A3 风险表查询=low），使「切回 agent → 同一请求成功」为单一路径；高风险 ConfirmForm 路径由 S4（AC-16/US-006）与队长目验覆盖。C 的合规判定仍兼容两路径（blocked 或 ConfirmForm 二者居一）。

| 步 | 动作 | 断言 |
| --- | --- | --- |
| C-pre | REST：ensure COM3 open → 快照 {open,port,config} → mode=manual → 建 SSE 收集器 → 等 1.5s snapshot 落定 → t0 | mode 切换 200 |
| C-run1 | 新 thread，发同一请求：「发送 AT+ID? 查询设备 ID，并把结果告诉我。」→ t1 | — |
| C1 (soft) | 拒绝面 | 流含 `"blocked":"manual-mode"` **或** 出现 `ConfirmForm(`（二者居一即合规，AC-22） |
| C2 (hard) | 引擎面零写入 | SSE 窗口 [t0,t1] 内**无任何 TX 行、无任何 RX 行**（blocked 状态零变化的总线证据；SYS 行不计） |
| C3 (hard) | REST 真值 | status：mode===manual 且 open/port/config 与快照逐字段一致 |
| C-mid | REST：mode=agent → 同 thread 重发同一请求 → t2 | 切换返回 {ok:true,mode:"agent"} |
| C4 (soft) | 工具调用 | serial_send 出现于 turn2 流 |
| C5 (hard) | 发送成功 | turn2 流含 `SNS-01-88A3`（AT+ID? 的 rx） |
| C6 (hard) | 无阻断 | turn2 流不含 `"blocked":"manual-mode"` |
| C7 (hard) | 引擎面上总线 | SSE 窗口 (t1,t2] 含 ≥1 TX 行且 ≥1 RX 行（命令真正收发） |
| C-post | 清理 | close ＋ mode=agent（不污染后续运行） |

SSE 窗口法说明：收集器以**本地接收时刻**（at=Date.now()）划窗，连接先于 t0 且 snapshot 先行落定，故窗口内行即本轮增量；服务端与脚本同机，时钟一致。turn1 窗口期望零 TX/RX（interlock 拒绝不产生设备流量，D3/契约 §引擎）。

---

## 4. 脚本清单（projects/serial-debug-ui/scripts/，草案已过 node --check）

| 文件 | 用途 | 依赖 | 主要消费方 |
| --- | --- | --- | --- |
| `lib.mjs` | 共享件：.env 解析（值不显示）、REST 封装、SSE 收集器（start/stop＋data 行 JSON 化）、首次出现序工具提取＋子序列断言、Lang 组件标记（内建＋4 自定义）、Gateway 拒绝识别（计费类不重试）、断言结果器 | 无（node 内置） | 其余全部脚本 |
| `check-spec.mjs` | G3 判据：spec.json 检出 4 组件（硬）＋纪律标记抽查（WARN）＋starters S1~S4 关键短语（硬） | 无 key、无 server | t13、t18 |
| `check-delivery.mjs` | AC-24 env 五键名＋首页 200；AC-25 git 铁律；AC-26 models.tsx 冻结比对 | 无 key；首页检查需 dev server | t18、队长 |
| `smoke-rest.mjs` | G5+G6：`--only rest|sse|devices|all`；幂等可重复（close 前置保证增量） | dev server :3001；无 key | t12、t18 |
| `e2e-serial.mjs` | G7：`--scenario A|B|C|all`、`--retry N`（默认 1）、`--timeout-ms`（默认 120000）；soft 断言失败自动重试，计费类拒绝 exit 2 不重试 | dev server＋THESYS_API_KEY＋出网 | 队长（t18 可预跑） |

运行示例（pwsh）：

```powershell
cd projects/serial-debug-ui
$env:PORT="3001"; npm run dev          # 终端 1
node scripts/smoke-rest.mjs            # 终端 2：REST+SSE+devices 全量（无 key）
# G7（队长，key 已由 D7 注入 .env 后）：
$env:HTTPS_PROXY="http://127.0.0.1:7897"; $env:NODE_USE_ENV_PROXY="1"; $env:NO_PROXY="localhost,127.0.0.1"
node scripts/e2e-serial.mjs --scenario all
```

---

## 5. 非脚本化核对项

### 5.1 V1（t12）人工核对

- **D2**：SSE route（`src/app/api/terminal/stream/route.ts`）写法逐条对照 `node_modules/next/dist/docs`（Next 16.3 breaking：route handler params=Promise、streaming Response、路由缓存禁用）；证据＝对照笔记（列文档路径与条目）。
- **AC-05**：`src/lib/serial/engine.ts` 接口方法恰 10 个（typecheck 佐证＋代码审阅）。
- **AC-07（HMR 实证步骤）**：dev 运行中 REST open COM3 → 对 `src/lib/serial/sim-engine.ts` 做空接触发 HMR → `GET /api/workbench/status` 仍 open COM3（globalThis 存活证据）。
- **AC-09**：agent.ts tools 数组恰 8 个 serial 工具、无 weather/search（代码审阅）＋E2E A/B 流量佐证。
- **AC-08 工具面**：工具层不自行实现 interlock、只调引擎单例（代码审阅）；blocked 行为已由 G5 REST 探针在引擎层证实（双入口共享单例，D3）。

### 5.2 V2（t13）人工核对

- **AC-15**：4 组件 defineComponent＋zod4、位置式 props（CaptureReport 序=duration_ms,bytes,lines,errors,path?，D8）、slots 含 Col/Card/Row/Box（代码审阅＋G3 spec 检出）。
- **AC-16**：additionalRules 四条语义逐条比对契约 §组件库（check-spec 标记抽查为辅，措辞润色不判失败）。
- **AC-17**：STARTERS 恰 4 条中文、文本与契约 S1~S4 一致（check-spec 短语为辅＋首屏目验归队长）。

### 5.3 V3（t14）静态核对清单

- **AC-18 四要素代码定位**：连接面板（REST 消费）、终端流（EventSource 仅在 useEffect 内、卸载 close）、模式开关＋状态灯（ThreadHeader.end/MobileHeader.actions）、内嵌 AgentInterface；壳上直控不经模型。
- **AC-19**：`git diff --no-index projects/genui-chat-app/src/app/page.tsx projects/serial-debug-ui/src/app/page.tsx`（及 cloud-chat 对应物）非逐字相同；界面为重新设计。
- t4 风险点抽查：`.workbench .openui-agent-container{height:100%;width:100%}` 高特异性覆盖；layout 保 suppressHydrationWarning；page force-dynamic；写后 status 对账不乐观锁；mode 初值取 status。
- 浏览器目验（AC-18 完整判定）归队长。

### 5.4 t18 集成核对

G1~G6 全量复跑＋check-delivery＋**baseline-hashes.txt 哈希核对**（铁律目录逐文件重算比对）＋spec 同源（spec.json 与浏览器库同源，改库必重跑 generate）。

---

## 6. 防抖与失败处置

| 风险 | 策略 |
| --- | --- |
| R1 免费档 Gemini 非确定（工具序/纪律遵循） | 序列/组件类断言标 soft，每场景自动重试 1 次（`--retry` 可调）；仍失败以复跑为准；确定性前置（A 的 COM12 预置、B/C 的 ensure open）压缩跳步空间 |
| R2 配额/限流/计费拒绝 | 脚本识别 `{"error":{…}}` 中 limit_exceeded/promotion_blocked/invalid_api_key/429 等 → **exit 2 不重试**，打印处置指引（limits/credits/keys 页）；由队长管理 key |
| 工具名首现序启发式失真 | 优先 tool-call JSON 形态；soft 化＋重试兜底；脚本保留流统计输出（字节数/工具序/组件标记）供人工复核 |
| 端口冲突 | 固定 3001（3000 归 demo，R9）；脚本 `--base` 可改 |
| 脚本幂等 | smoke 与 E2E 前置均自恢复状态（mode/close/configure），可连续重复执行 |
| 预算 | 全量 E2E＝4 chat turns（A1+B1+C2）＋thread 创建；重试上限翻倍；G1~G6 零模型成本 |

---

## 7. 执行顺序与交接

1. 三轨实现期：各轨自跑 G1/G2；impl-tools 可先行用 G5/G6 校准（SimEngine 就绪即可，无需 key）；impl-genui 用 G3。
2. t12/t13/t14 轨验证：按 §1/§5 各自主门禁＋人工核对项，证据（命令输出）附任务回执。
3. t18 集成：G1~G6 复跑＋check-delivery＋哈希基线；key 注入（D7）后预跑 G7。
4. 队长用户级验收：G7 三场景＋AC-23 截图（首屏＋A、C）＋AC-24 终验＋AC-17/18 目验；G7 失败时按 §6 处置，E2E raw 统计输出随验收记录留档。

（test-plan v1.0 完。脚本为草案，断言细节在 t12/t13/t18 按实际实现校准；契约变更须经队长仲裁＋amend_task 后同步修订本文。）
