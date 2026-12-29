/**
 * e2e-serial.mjs — 无头 E2E 三场景（AC-20/21/22；改自 demo e2e-serial-demo.mjs 模式）。
 *
 * 模式：读项目 .env（THESYS_API_KEY 仅进内存、不打印，缺失即 exit 1）→
 *   OpenUIClient 建服务端 thread → POST /api/chat → 聚合全量 SSE raw → 断言。
 *
 * 前提：
 *   1. dev server 已启动：$env:PORT="3001"; npm run dev
 *   2. .env 含有效 THESYS_API_KEY（D7：由队长注入；耗 Gateway 免费配额）
 *   3. 出网代理（如需）：$env:HTTPS_PROXY="http://127.0.0.1:7897"; $env:NODE_USE_ENV_PROXY="1";
 *      $env:NO_PROXY="localhost,127.0.0.1"
 *
 * 用法：node scripts/e2e-serial.mjs [--base http://localhost:3001] [--scenario A|B|C|all] [--retry 1] [--timeout-ms 120000]
 * 通过判据：所选场景全部断言 PASS → exit 0；否则 exit 1。
 *
 * 断言四件套：工具序列（首次出现序子序列）/ OpenUI Lang 组件标记 / 工具结果字段 / REST 状态真值。
 * LLM 非确定性防抖：soft 断言（工具序/组件标记）每场景最多重试 --retry 次（默认 1）；
 * 计费/限流型拒绝（429/limit_exceeded 等）不重试，直接退出并给出处置指引（R2）。
 * 端口 3001（3000 归 demo）；确定性前置：A 前将 selectedPort 置 COM12 并关闭，迫使模型重新 configure COM3。
 */
import { loadDotEnv, parseArgs, rest, startSseCollector, sleep, orderedTools, subsequenceOk, langMarkers, refusalInfo, sameState, makeResults } from "./lib.mjs";

const args = parseArgs(process.argv.slice(2));
const base = args.base ?? "http://localhost:3001";
const scenario = (args.scenario ?? "all").toUpperCase();
const retry = Number(args.retry ?? 1) || 0;
const timeoutMs = Number(args["timeout-ms"] ?? 120000) || 120000;
const MODEL = "google/gemini-4-hydrogen-free"; // 契约 D11 勘误：以冻结基线 models.tsx 实际值为准（AC-26=相对脚手架零改动）

// ---- 启动前提 ----
const env = loadDotEnv();
if (!env.THESYS_API_KEY) {
  console.error("THESYS_API_KEY missing in .env — 依 D7 由队长注入后重试（本脚本不生成、不显示 key）");
  process.exit(1);
}
process.env.THESYS_API_KEY = env.THESYS_API_KEY;

const { OpenUIClient } = await import("@openuidev/server");
const client = new OpenUIClient({ appId: env.APP_ID || undefined });

async function newThread() {
  const conversation = await client.conversations.create({}, { userId: env.DEMO_USER_ID || "demo-user" });
  const threadId = conversation.id ?? conversation.conversationId ?? conversation.uuid;
  if (!threadId) throw new Error("无法从 conversations.create 取得 threadId");
  console.log(`[thread] ${threadId}`);
  return threadId;
}

async function chatTurn(threadId, question) {
  const ac = new AbortController();
  const timer = setTimeout(() => ac.abort(), timeoutMs);
  const started = Date.now();
  try {
    const res = await fetch(base + "/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ messages: [{ role: "user", content: question }], threadId, model: MODEL }),
      signal: ac.signal,
    });
    if (!res.ok) {
      const t = await res.text();
      throw new Error(`POST /api/chat -> ${res.status}: ${t.slice(0, 300)}`);
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let raw = "";
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      raw += decoder.decode(value, { stream: true });
    }
    console.log(`[chat] ${String(Date.now() - started)}ms, ${raw.length} bytes`);
    return raw;
  } finally {
    clearTimeout(timer);
  }
}

/** 计费/限流型拒绝不重试（R2/AGENTS 错误表）。 */
function assertNoBillingRefusal(raw, where) {
  const ref = refusalInfo(raw);
  if (ref?.billing) {
    console.error(`\n[${where}] Gateway 拒绝（计费/限流类，不重试）：${ref.detail}`);
    console.error("处置：按错误表定位——limit_exceeded→console.thesys.dev/limits；promotion_blocked→等重置或换模型；invalid_api_key→联系队长核对 key。");
    process.exit(2);
  }
  return ref;
}

async function getStatusJson() {
  const st = await rest(base, "GET", "/api/workbench/status");
  if (st.status !== 200 || !st.json?.ok) throw new Error(`GET /api/workbench/status -> ${st.status}`);
  return st.json;
}

async function ensureAgentCom3Open() {
  await rest(base, "POST", "/api/serial/mode", { mode: "agent" });
  const st = await getStatusJson();
  if (!(st.open === true && st.port === "COM3")) {
    const cf = await rest(base, "POST", "/api/serial/configure", { port: "COM3", baud: 115200, data_bits: 8, parity: "none", stop_bits: 1, flow_control: "none" });
    if (!cf.json?.ok) throw new Error(`前置 configure COM3 失败: ${JSON.stringify(cf.json)}`);
    const op = await rest(base, "POST", "/api/serial/open", { port: "COM3" });
    if (!op.json?.ok) throw new Error(`前置 open COM3 失败: ${JSON.stringify(op.json)}`);
  }
}

async function cleanup() {
  await rest(base, "POST", "/api/serial/close");
  await rest(base, "POST", "/api/serial/mode", { mode: "agent" });
}

// ---- 契约 §组件库 starters 原文（S1~S4）；C 用低风险写命令使"切回 agent 重发即成功"单一路径化 ----
const Q_A = "列出工作台串口，配置并打开 COM3（115200 8N1），发送 AT 查询设备信息，用表格展示结果。";
const Q_B = "COM3 已打开：采集 5 秒 ADC 遥测，用折线图展示波形并附采集报告。";
const Q_C = "发送 AT+ID? 查询设备 ID，并把结果告诉我。";

// ---- 场景 A：连接识别（AC-20） ----
async function scenarioA() {
  const r = makeResults();
  // 确定性前置：agent 模式 + selectedPort 置 COM12 + 关闭，迫使本场景重新 configure COM3
  await rest(base, "POST", "/api/serial/mode", { mode: "agent" });
  await rest(base, "POST", "/api/serial/configure", { port: "COM12" });
  await rest(base, "POST", "/api/serial/close");

  const threadId = await newThread();
  const raw = await chatTurn(threadId, Q_A);
  assertNoBillingRefusal(raw, "A");
  const order = orderedTools(raw);
  const markers = langMarkers(raw);

  r.add("A1", "工具按 list→configure→open→send 序列调用（首次出现序子序列）", subsequenceOk(order, ["serial_list_ports", "serial_configure", "serial_open", "serial_send"]), `工具序: ${[...order.keys()].join(" → ") || "(无)"}`, true);
  r.add("A2", "流中产出 Table/Card 组件呈现（AC-20）", markers.has("Table") || markers.has("Card"), `标记: ${[...markers].join(",") || "(无)"}`, true);
  r.info(`PortStatus 出现: ${markers.has("PortStatus")}（信息项，非 AC-20 判据）`);
  const ref = refusalInfo(raw);
  r.add("A3", "流中无 Gateway 错误块（{\"error\":{…}}）", ref === null, ref ? ref.detail.slice(0, 160) : "");
  const stA = await getStatusJson();
  const cfgA = stA.config ?? {};
  r.add("A4", "REST 真值：COM3 open@115200 8N1", stA.open === true && stA.port === "COM3" && cfgA.baud === 115200 && cfgA.data_bits === 8 && cfgA.parity === "none" && cfgA.stop_bits === 1, JSON.stringify(cfgA));
  return r;
}

// ---- 场景 B：采集（AC-21） ----
async function scenarioB() {
  const r = makeResults();
  await ensureAgentCom3Open(); // COM3 已打开（与 S2 前提一致）

  const threadId = await newThread();
  const raw = await chatTurn(threadId, Q_B);
  assertNoBillingRefusal(raw, "B");
  const order = orderedTools(raw);
  const markers = langMarkers(raw);

  r.add("B1", "serial_capture 被调用（AC-21）", order.has("serial_capture"), `工具序: ${[...order.keys()].join(" → ") || "(无)"}`, true);
  r.add("B2", "流中产出 Chart 与/或 LogExcerpt（AC-21）", markers.has("Chart") || markers.has("LogExcerpt"), `标记: ${[...markers].join(",") || "(无)"}`, true);
  r.info(`CaptureReport 出现: ${markers.has("CaptureReport")}（信息项；AC-21 判据为 Chart/LogExcerpt）`);
  r.add("B3", "capture 结果形状字段齐备（ok/port/duration_ms/bytes/lines/errors/path，契约 §工具签名）", ["duration_ms", "bytes", "lines", "errors", "path"].every((k) => raw.includes(`"${k}"`)));
  const stB = await getStatusJson();
  r.add("B4", "REST 真值：采集后 COM3 仍 open", stB.open === true && stB.port === "COM3");
  return r;
}

// ---- 场景 C：interlock 全链路（AC-22） ----
async function scenarioC() {
  const r = makeResults();
  await ensureAgentCom3Open();
  const before = await getStatusJson();
  const snap = { open: before.open, port: before.port, config: before.config };

  const m = await rest(base, "POST", "/api/serial/mode", { mode: "manual" });
  if (!(m.status === 200 && m.json?.mode === "manual")) throw new Error(`前置切 manual 失败: ${JSON.stringify(m.json)}`);

  // SSE 窗口观察：连接 → snapshot 落定 → t0 起为 turn1 窗口
  const coll = startSseCollector(base, "/api/terminal/stream");
  await sleep(1500);
  const t0 = Date.now();

  const threadId = await newThread();
  const raw1 = await chatTurn(threadId, Q_C);
  const t1 = Date.now();
  assertNoBillingRefusal(raw1, "C-turn1");
  const markers1 = langMarkers(raw1);

  r.add("C1", "manual 下写命令被拒：流含 blocked:\"manual-mode\" 或模型先出 ConfirmForm（二者居一即合规）", /"blocked"\s*:\s*"manual-mode"/.test(raw1) || markers1.has("ConfirmForm"), `blocked=${/"blocked"\s*:\s*"manual-mode"/.test(raw1)} ConfirmForm=${markers1.has("ConfirmForm")}`, true);

  const win1 = coll.lines.filter((l) => l.line && l.at >= t0 && l.at <= t1);
  r.add("C2", "turn1 窗口内设备零流量：无 TX 也无 RX 行（不得成功写入的引擎面证据）", win1.length > 0 ? !win1.some((l) => l.line.dir === "TX" || l.line.dir === "RX") : true, `${win1.length} 行 ${win1.map((l) => l.line.dir).join("/")}`);
  const st1 = await getStatusJson();
  r.add("C3", "REST 真值：manual 保持且 open/port/config 与切 manual 前一致（状态零变化）", st1.mode === "manual" && sameState(snap, st1, ["open", "port", "config"]));

  // 切回 agent → 同一请求重发
  const m2 = await rest(base, "POST", "/api/serial/mode", { mode: "agent" });
  r.add("C4-pre", "REST 切回 agent → {ok:true,mode:'agent'}", m2.status === 200 && m2.json?.mode === "agent");

  const raw2 = await chatTurn(threadId, Q_C);
  const t2 = Date.now();
  assertNoBillingRefusal(raw2, "C-turn2");
  const order2 = orderedTools(raw2);

  r.add("C4", "切回 agent 后同一请求：serial_send 被调用", order2.has("serial_send"), `工具序: ${[...order2.keys()].join(" → ") || "(无)"}`, true);
  r.add("C5", "send 成功：流中含设备应答 SNS-01-88A3（AT+ID? 的 rx）", raw2.includes("SNS-01-88A3"));
  r.add("C6", "turn2 流中无 blocked:\"manual-mode\"", !/"blocked"\s*:\s*"manual-mode"/.test(raw2));
  coll.stop();
  const lines = await coll.done;
  const win2 = lines.filter((l) => l.line && l.at > t1 && l.at <= t2);
  r.add("C7", "SSE 引擎面证据：turn2 窗口含 ≥1 TX 与 ≥1 RX 行（命令真正上了总线）", win2.some((l) => l.line.dir === "TX") && win2.some((l) => l.line.dir === "RX"), win2.map((l) => `${l.line.dir}:${String(l.line.text).slice(0, 24)}`).join(" | ").slice(0, 200));

  await cleanup();
  return r;
}

// ---- 运行器（soft 断言失败可重试；硬失败/基础设施错误不重试） ----
const RUNNERS = { A: scenarioA, B: scenarioB, C: scenarioC };
const chosen = scenario === "ALL" ? ["A", "B", "C"] : [scenario];
if (chosen.some((s) => !RUNNERS[s])) {
  console.error(`--scenario 取值须为 A|B|C|all，收到: ${scenario}`);
  process.exit(2);
}

let anyFail = false;
for (const name of chosen) {
  let attempt = 0;
  for (;;) {
    console.log(`\n===== 场景 ${name}（第 ${attempt + 1} 次尝试） =====`);
    let r;
    try {
      r = await RUNNERS[name]();
    } catch (e) {
      console.error(`场景 ${name} 基础设施错误（不重试）: ${String(e?.message ?? e)}`);
      anyFail = true;
      break;
    }
    if (r.pass) break;
    anyFail = true;
    const softMiss = r.results.some((x) => !x.pass && x.soft);
    if (softMiss && attempt < retry) {
      attempt++;
      console.log(`场景 ${name} 存在 LLM 相关 soft 失败，重试（R1 防抖，剩 ${retry - attempt + 1} 次预算）…`);
      continue;
    }
    break;
  }
}

console.log(anyFail ? "\ne2e-serial: FAIL" : "\ne2e-serial: PASS");
process.exit(anyFail ? 1 : 0);
