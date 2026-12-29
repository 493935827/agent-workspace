/**
 * check-delivery.mjs — 交付核对（AC-24 env 五键＋首页可达；AC-25 git 铁律；AC-26 模型列表冻结）。
 *
 * 用法：node scripts/check-delivery.mjs [--base http://localhost:3001]
 * 无 key 依赖（THESYS_API_KEY 只查键名存在，值不读不显）。
 * 归属：t18 集成核对 ＋ 队长用户级验收终验。
 */
import { readFileSync, existsSync } from "node:fs";
import { execFileSync } from "node:child_process";
import path from "node:path";
import { PROJECT_ROOT, loadDotEnv, parseArgs, rest, makeResults } from "./lib.mjs";

const args = parseArgs(process.argv.slice(2));
const base = args.base ?? "http://localhost:3001";
const r = makeResults();
let hardFail = false;
const fail = (id, desc, evidence) => {
  hardFail = true;
  r.add(id, desc, false, evidence);
};

// --- AC-24: .env 五键齐备（键名核对，不看 THESYS_API_KEY 值） ---
const env = loadDotEnv();
for (const key of ["THESYS_API_KEY", "APP_ID", "DEMO_USER_ID", "WORKBENCH_MODE", "SERIAL_ENGINE"]) {
  const ok = typeof env[key] === "string" && env[key].length > 0;
  if (!ok) fail(`env-${key}`, `.env 含键 ${key}`, "缺失或为空");
  else r.add(`env-${key}`, `.env 含键 ${key}`, true, "（值不显示）");
}
if (env.APP_ID !== undefined && env.APP_ID !== "serial-debug-ui") {
  fail("env-appid", "APP_ID=serial-debug-ui（契约 §环境）", `实际 APP_ID 非契约值`);
} else if (env.APP_ID === "serial-debug-ui") {
  r.add("env-appid", "APP_ID=serial-debug-ui（契约 §环境）", true);
}
if (env.DEMO_USER_ID !== undefined && env.DEMO_USER_ID !== "demo-user") {
  fail("env-user", "DEMO_USER_ID=demo-user（契约 §环境）", "实际值非契约值");
} else if (env.DEMO_USER_ID === "demo-user") {
  r.add("env-user", "DEMO_USER_ID=demo-user（契约 §环境）", true);
}
if (env.WORKBENCH_MODE !== undefined && !["agent", "manual"].includes(env.WORKBENCH_MODE)) {
  fail("env-mode", "WORKBENCH_MODE ∈ {agent, manual}", `实际值非法`);
} else {
  r.add("env-mode", "WORKBENCH_MODE ∈ {agent, manual}（缺省 agent）", true, env.WORKBENCH_MODE ?? "未设置→缺省 agent");
}

// --- AC-24: 首页可达 ---
try {
  const home = await rest(base, "GET", "/");
  if (home.status === 200) r.add("home", `GET ${base}/ → 200`, true);
  else fail("home", `GET ${base}/ → 200`, `HTTP ${home.status}`);
} catch (e) {
  fail("home", `GET ${base}/ → 200`, `${String(e?.message ?? e).slice(0, 120)} — dev server 未启动？先 $env:PORT="3001"; npm run dev`);
}

// --- AC-25: git 铁律（genui-chat-app 与 skills/serial-debug 零改动；新增文件仅限允许区） ---
const PROTECTED = ["projects/genui-chat-app/", "skills/serial-debug/"];
const ALLOWED_NEW = ["projects/serial-debug-ui/", "docs/batches/"];
let repoRoot = PROJECT_ROOT;
while (repoRoot !== path.dirname(repoRoot) && !existsSync(path.join(repoRoot, ".git"))) {
  repoRoot = path.dirname(repoRoot);
}
if (!existsSync(path.join(repoRoot, ".git"))) {
  r.add("git-root", "定位 git 仓库根", false, "未找到 .git（跳过 AC-25 核对，人工执行 git status --porcelain）");
} else {
  let out = "";
  try {
    out = execFileSync("git", ["status", "--porcelain"], {
      cwd: repoRoot,
      encoding: "utf8",
    });
    r.add("git-run", "git status --porcelain 可执行", true);
  } catch (e) {
    fail("git-run", "git status --porcelain 可执行", String(e?.message ?? e).slice(0, 160));
  }
  const warns = [];
  for (const line of out.split(/\r?\n/)) {
    if (!line.trim()) continue;
    const status = line.slice(0, 2);
    let file = line.slice(3).trim();
    if (file.includes(" -> ")) file = file.split(" -> ").pop() ?? file;
    if (file.startsWith('"')) file = file.slice(1, -1);
    if (PROTECTED.some((p) => file.startsWith(p))) {
      fail("ac25", `铁律目录出现改动: ${status} ${file}`, "projects/genui-chat-app 与 skills/serial-debug 必须零改动（AC-25）");
    } else if (status.trim() === "??" && !ALLOWED_NEW.some((p) => file.startsWith(p))) {
      fail("ac25", `新增文件越界: ${file}`, "新增仅允许出现在 projects/serial-debug-ui 与 docs/batches 批次目录（AC-25）");
    } else {
      warns.push(`${status} ${file}`);
    }
  }
  if (warns.length) r.info(`git 其余改动（不判失败）: ${warns.slice(0, 20).join(" | ") || "（无）"}`);
  if (!out.split(/\r?\n/).some((l) => l.trim())) r.add("ac25-clean", "git 工作区干净（含两铁律目录零改动）", true);
}

// --- AC-26: models.tsx 与 demo 逐字一致 ---
const modelsPath = path.join(PROJECT_ROOT, "src", "lib", "models.tsx");
const demoModelsPath = path.resolve(PROJECT_ROOT, "..", "genui-chat-app", "src", "lib", "models.tsx");
if (!existsSync(modelsPath) || !existsSync(demoModelsPath)) {
  fail("ac26", "models.tsx 存在性（本项目与 demo）", "一侧文件缺失");
} else {
  const ours = readFileSync(modelsPath, "utf8");
  const demo = readFileSync(demoModelsPath, "utf8");
  if (ours === demo) r.add("ac26", "src/lib/models.tsx 与 demo 逐字一致（冻结基线）", true);
  else {
    const a = ours.split(/\r?\n/);
    const b = demo.split(/\r?\n/);
    let d = 0;
    while (d < Math.max(a.length, b.length) && a[d] === b[d]) d++;
    fail("ac26", "src/lib/models.tsx 与 demo 逐字一致（冻结基线）", `首个差异行 ${d + 1} — models.tsx 属冻结基线，须与 demo 相同（AC-26）`);
  }
  if (!ours.includes("google/gemini-4-hydrogen-free")) {
    fail("ac26-model", "默认模型 google/gemini-4-hydrogen-free（D11 勘误）", "models.tsx 未含默认模型标识");
  } else {
    r.add("ac26-model", "默认模型 google/gemini-4-hydrogen-free（D11 勘误）", true);
  }
}

console.log(hardFail ? "check-delivery: FAIL" : "check-delivery: PASS");
process.exit(hardFail ? 1 : 0);
