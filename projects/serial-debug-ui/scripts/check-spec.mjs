/**
 * check-spec.mjs — G3 spec 侧判据（AC-03 / AC-15 / AC-16 / AC-17 的脚本面）。
 *
 * 用法：node scripts/check-spec.mjs   （cwd 任意；先 `npm run generate`）
 * 无 key、无 dev server 依赖。
 *
 * 硬判据：spec.json 检出 4 个自定义组件标识；starters.tsx 含 S1~S4 契约固定关键短语。
 * 软判据（WARN）：additionalRules 纪律标记抽查（措辞可润色，缺标记交人工复核，不判失败）。
 */
import { readFileSync, existsSync } from "node:fs";
import path from "node:path";
import { PROJECT_ROOT, makeResults } from "./lib.mjs";

const r = makeResults();
let hardFail = false;

// --- AC-03/AC-15: spec.json 检出 4 个自定义组件 ---
const specPath = path.join(PROJECT_ROOT, "src", "generated", "spec.json");
if (!existsSync(specPath)) {
  console.log(`FAIL  [spec-exists] src/generated/spec.json 不存在 — 先运行 npm run generate`);
  process.exit(1);
}
const raw = readFileSync(specPath, "utf8");
try {
  JSON.parse(raw);
  r.add("spec-json", "spec.json 可解析为合法 JSON", true);
} catch (e) {
  r.add("spec-json", "spec.json 可解析为合法 JSON", false, String(e).slice(0, 120));
  process.exit(1);
}

for (const name of ["PortStatus", "LogExcerpt", "ConfirmForm", "CaptureReport"]) {
  const ok = raw.includes(name);
  if (!ok) hardFail = true;
  r.add(`comp-${name}`, `spec 检出自定义组件 ${name}`, ok);
}

// --- AC-16: additionalRules 纪律标记抽查（软判据：措辞可润色） ---
const ruleMarkers = ["serial_list_ports", "ConfirmForm", "工具返回值", "manual-mode"];
const missing = ruleMarkers.filter((m) => !raw.includes(m));
r.add(
  "rules-spot",
  "additionalRules 纪律标记抽查（4 项）",
  missing.length === 0,
  missing.length ? `未检出: ${missing.join(", ")}（措辞润色可致，交 t13/t18 人工复核 AC-16）` : "4/4 检出",
);

// --- AC-17: starters.tsx 含 S1~S4 契约固定关键短语 ---
const startersPath = path.join(PROJECT_ROOT, "src", "lib", "starters.tsx");
if (!existsSync(startersPath)) {
  hardFail = true;
  r.add("starters", "src/lib/starters.tsx 存在", false, "文件缺失");
} else {
  const sx = readFileSync(startersPath, "utf8");
  const phrases = [
    ["S1", "115200 8N1"],
    ["S2", "5 秒"],
    ["S3", "TX/RX"],
    ["S4", "AT+RESET"],
  ];
  for (const [id, phrase] of phrases) {
    const ok = sx.includes(phrase);
    if (!ok) hardFail = true;
    r.add(`starter-${id}`, `starters 含场景 ${id} 关键短语「${phrase}」`, ok);
  }
}

console.log(hardFail ? "check-spec: FAIL" : "check-spec: PASS");
process.exit(hardFail ? 1 : 0);
