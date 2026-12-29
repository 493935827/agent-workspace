/**
 * smoke-rest.mjs — REST/SSE 冒烟门禁（AC-08 REST 面 / AC-10~14；无 key，不依赖模型）。
 *
 * 前提：dev server 已启动（$env:PORT="3001"; npm run dev），默认 BASE http://localhost:3001。
 * 用法：node scripts/smoke-rest.mjs [--base http://localhost:3001] [--only rest|sse|devices|all]
 * 通过判据：全部断言 PASS → exit 0；任一 FAIL → exit 1。
 *
 * 覆盖（契约 §接口 / §引擎 interlock / §引擎设备语义）：
 *  - status/ports 形状与三端口清单（AC-10/12）
 *  - REST interlock 探针：manual 下 configure/open → 200 {ok:false,blocked:"manual-mode",op} 且状态零变化；
 *    非法 mode→400；未知 action→404；切回 agent 放行（AC-08，REST 面即引擎层证据）
 *  - AC-14 组合：ports 非空 → configure/open COM3 → terminal SSE 收到增量
 *  - SSE 形状：连接即 snapshot、增量行 {t,dir,text,port}（AC-13/D5/A4）
 *  - 设备语义 REST 面（AC-06/A1）：COM12 空口 open 成功无设备；COM7 open 即 NMEA 1Hz 推流、close 停流
 */
import { parseArgs, rest, startSseCollector, sleep, sameState, makeResults } from "./lib.mjs";

const args = parseArgs(process.argv.slice(2));
const base = args.base ?? "http://localhost:3001";
const only = args.only ?? "all";
const r = makeResults();

const STATE_KEYS = ["open", "port", "config"];

async function phaseStatusPorts() {
  const st = await rest(base, "GET", "/api/workbench/status");
  r.add("S1", "GET /api/workbench/status → 200 且 ok:true", st.status === 200 && st.json?.ok === true, `HTTP ${st.status}`);
  r.add("S2", "status.mode ∈ {agent,manual} 且 engine=sim", ["agent", "manual"].includes(st.json?.mode) && st.json?.engine === "sim", `mode=${st.json?.mode} engine=${st.json?.engine}`);
  r.add("S3", "status.ports 为 3 端口数组", Array.isArray(st.json?.ports) && st.json.ports.length === 3, `${st.json?.ports?.length ?? 0} ports`);
  r.add("S4", "status 形状含 mode/engine/ports/open/port/config/ts（契约 §接口）", ["mode", "engine", "ports", "open", "port", "config", "ts"].every((k) => k in (st.json ?? {})));

  const pr = await rest(base, "GET", "/api/serial/ports");
  r.add("P1", "GET /api/serial/ports → 200 且 ok:true", pr.status === 200 && pr.json?.ok === true, `HTTP ${pr.status}`);
  const names = (pr.json?.ports ?? []).map((p) => p.port).sort();
  r.add("P2", "端口恰为 COM3/COM7/COM12", JSON.stringify(names) === JSON.stringify(["COM12", "COM3", "COM7"]), names.join(","));
  const shapeOk = (pr.json?.ports ?? []).every((p) => ["port", "label", "device_attached", "selected", "state", "baud"].every((k) => k in p));
  r.add("P3", "PortInfo 形状齐备（port/label/device_attached/selected/state/baud）", shapeOk);
  return st.json;
}

async function phaseInterlock() {
  const m1 = await rest(base, "POST", "/api/serial/mode", { mode: "manual" });
  r.add("I1", "POST mode manual → 200 {ok:true,mode:'manual'}", m1.status === 200 && m1.json?.ok === true && m1.json?.mode === "manual", JSON.stringify(m1.json)?.slice(0, 120));

  const snap = await rest(base, "GET", "/api/workbench/status");
  const before = { open: snap.json?.open, port: snap.json?.port, config: snap.json?.config };

  const c1 = await rest(base, "POST", "/api/serial/configure", { port: "COM3", baud: 9600 });
  r.add("I2", "manual 下 configure → 200 {ok:false,blocked:'manual-mode',op:'configure'}", c1.status === 200 && c1.json?.ok === false && c1.json?.blocked === "manual-mode" && c1.json?.op === "configure", JSON.stringify(c1.json)?.slice(0, 140));

  const o1 = await rest(base, "POST", "/api/serial/open", { port: "COM3" });
  r.add("I3", "manual 下 open → 200 {ok:false,blocked:'manual-mode',op:'open'}", o1.status === 200 && o1.json?.ok === false && o1.json?.blocked === "manual-mode" && o1.json?.op === "open", JSON.stringify(o1.json)?.slice(0, 140));

  const st2 = await rest(base, "GET", "/api/workbench/status");
  r.add("I4", "interlock 后状态零变化（mode=manual 且 open/port/config 不变）", st2.json?.mode === "manual" && sameState(before, st2.json, STATE_KEYS));

  const bad = await rest(base, "POST", "/api/serial/mode", { mode: "bogus" });
  r.add("I5", "非法 mode 值 → 400", bad.status === 400, `HTTP ${bad.status}`);

  const unk = await rest(base, "POST", "/api/serial/warp", {});
  r.add("I6", "未知 action → 404", unk.status === 404, `HTTP ${unk.status}`);

  const m2 = await rest(base, "POST", "/api/serial/mode", { mode: "agent" });
  r.add("I7", "切回 agent → 200 {ok:true,mode:'agent'}", m2.status === 200 && m2.json?.ok === true && m2.json?.mode === "agent");
}

async function phaseSse() {
  // 确保处于 agent 模式（幂等前置）
  await rest(base, "POST", "/api/serial/mode", { mode: "agent" });

  const coll = startSseCollector(base, "/api/terminal/stream");
  await sleep(1500); // 等 snapshot 落定（D5：连接即全量 snapshot，≤80 行）
  const snapCount = coll.lines.length;
  r.add("V1", "SSE 连接即收到 snapshot（≥1 行）", snapCount >= 1 && !coll.lines.some((l) => l.error), `${snapCount} 行`);

  // 先 close 再 configure/open：保证重复执行本脚本时也有全新增量（close 幂等）
  await rest(base, "POST", "/api/serial/close");
  const cf = await rest(base, "POST", "/api/serial/configure", { port: "COM3", baud: 115200, data_bits: 8, parity: "none", stop_bits: 1, flow_control: "none" });
  r.add("C1", "configure COM3@115200 8N1 → ok:true", cf.status === 200 && cf.json?.ok === true, JSON.stringify(cf.json)?.slice(0, 140));
  const op = await rest(base, "POST", "/api/serial/open", { port: "COM3" });
  r.add("C2", "open COM3 → ok:true（AC-14 组合第 2 步）", op.status === 200 && op.json?.ok === true, JSON.stringify(op.json)?.slice(0, 140));

  await sleep(4000); // 收增量窗口
  coll.stop();
  const lines = await coll.done;
  const inc = lines.slice(snapCount).filter((l) => l.line);
  r.add("C3", "open 后 SSE 收到增量（≥2 条新行，AC-14 第 3 步）", inc.length >= 2, `新增 ${inc.length} 行`);
  r.add("C4", "增量含 SYS 行且提及 COM3", inc.some((l) => l.line?.dir === "SYS" && /com3/i.test(l.line?.text ?? "")));
  r.add("C5", "增量行形状 {t,dir,text,port}（对齐 AC-13/LogExcerpt/D5）", inc.length === 0 || inc.every((l) => ["t", "dir", "text", "port"].every((k) => k in (l.line ?? {}))));
  const dirs = new Set(inc.map((l) => l.line?.dir));
  r.info(`增量 dir 分布: ${[...dirs].join("/") || "无"}；样例: ${JSON.stringify(inc[0]?.line)?.slice(0, 160)}`);

  // 清理：恢复关闭＋agent 模式，不污染后续 E2E 前置
  await rest(base, "POST", "/api/serial/close");
  await rest(base, "POST", "/api/serial/mode", { mode: "agent" });
}

async function phaseDevices() {
  // AC-06 的 REST 可达面：COM12 空口明确成功但无设备；COM7 NMEA open 即 1Hz 推流（A1）
  await rest(base, "POST", "/api/serial/mode", { mode: "agent" });
  await rest(base, "POST", "/api/serial/close");

  const o12 = await rest(base, "POST", "/api/serial/open", { port: "COM12" });
  r.add("D1", "COM12（空口）open → ok:true 且 device_attached=false", o12.status === 200 && o12.json?.ok === true && o12.json?.device_attached === false, JSON.stringify(o12.json)?.slice(0, 140));
  await rest(base, "POST", "/api/serial/close");

  const coll = startSseCollector(base, "/api/terminal/stream");
  await sleep(1200);
  const snapCount = coll.lines.length;
  const o7 = await rest(base, "POST", "/api/serial/open", { port: "COM7" });
  r.add("D2", "COM7（NMEA GPS）open → ok:true", o7.status === 200 && o7.json?.ok === true, JSON.stringify(o7.json)?.slice(0, 140));
  await sleep(3500); // 1Hz 推流窗口（$GPRMC/$GPGGA 交替）
  await rest(base, "POST", "/api/serial/close"); // A1：close 停流
  await sleep(500);
  coll.stop();
  const lines = (await coll.done).slice(snapCount).filter((l) => l.line);
  const nmea = lines.filter((l) => l.line.dir === "RX" && /\$GP(RMC|GGA)/.test(l.line.text ?? ""));
  r.add("D3", "COM7 open 后 SSE 收到 NMEA RX 增量（$GPRMC/$GPGGA，A1）", nmea.length >= 1, `${nmea.length} 条 NMEA 行；样例 ${JSON.stringify(nmea[0]?.line)?.slice(0, 120)}`);

  // 清理：恢复关闭＋agent 模式
  await rest(base, "POST", "/api/serial/close");
  await rest(base, "POST", "/api/serial/mode", { mode: "agent" });
}

let ran = false;
try {
  if (only === "all" || only === "rest") {
    await phaseStatusPorts();
    await phaseInterlock();
    ran = true;
  }
  if (only === "all" || only === "sse") {
    await phaseSse();
    ran = true;
  }
  if (only === "all" || only === "devices") {
    await phaseDevices();
    ran = true;
  }
  if (!ran) {
    console.error(`--only 取值须为 rest|sse|devices|all，收到: ${only}`);
    process.exit(2);
  }
} catch (e) {
  console.error(`smoke-rest 中止: ${String(e?.message ?? e)}`);
  console.error("前提检查：dev server 是否已启动？ $env:PORT=\"3001\"; npm run dev");
  process.exit(2);
}

console.log(r.pass ? "smoke-rest: PASS" : "smoke-rest: FAIL");
process.exit(r.pass ? 0 : 1);
