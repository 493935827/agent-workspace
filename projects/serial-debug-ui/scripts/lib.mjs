/**
 * serial-debug-ui test scripts — shared helpers.
 *
 * Zero new npm dependencies (contract D6). Node 20+, ESM.
 * Drafted by t8 (test design, batch b-20261215-serial-debug-ui);
 * consumed by t12/t18 verification and captain user-level acceptance.
 *
 * THESYS_API_KEY values are loaded into memory only and are never printed.
 */
import { readFileSync, existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

export const SCRIPT_DIR = path.dirname(fileURLToPath(import.meta.url));
export const PROJECT_ROOT = path.resolve(SCRIPT_DIR, "..");

/** Parse the project-root .env into an object (values stay in memory). */
export function loadDotEnv() {
  const p = path.join(PROJECT_ROOT, ".env");
  if (!existsSync(p)) return {};
  return Object.fromEntries(
    readFileSync(p, "utf8")
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter((line) => line && !line.startsWith("#") && line.includes("="))
      .map((line) => {
        const i = line.indexOf("=");
        return [line.slice(0, i).trim(), line.slice(i + 1)];
      }),
  );
}

/** Minimal --key value / --flag parser. */
export function parseArgs(argv) {
  const out = { _: [] };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a.startsWith("--")) {
      const key = a.slice(2);
      const next = argv[i + 1];
      if (next === undefined || next.startsWith("--")) out[key] = true;
      else {
        out[key] = next;
        i++;
      }
    } else out._.push(a);
  }
  return out;
}

export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** One REST call against the workbench. Returns {status, json}. */
export async function rest(base, method, urlPath, body) {
  const res = await fetch(base + urlPath, {
    method,
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(15000),
  });
  let json = null;
  try {
    json = await res.json();
  } catch {
    /* non-JSON body */
  }
  return { status: res.status, json };
}

/**
 * Start a background SSE collector for an event-stream endpoint.
 * Each record: { line: <parsed JSON of a `data:` line>, at: Date.now() }.
 * Comment lines (`: ping`) and non-JSON payloads are ignored.
 * Call stop() then await done to get the full list.
 */
export function startSseCollector(base, urlPath = "/api/terminal/stream") {
  const ac = new AbortController();
  const lines = [];
  const done = (async () => {
    try {
      const res = await fetch(base + urlPath, {
        signal: ac.signal,
        headers: { Accept: "text/event-stream" },
      });
      if (!res.ok || !res.body) {
        lines.push({ error: `SSE HTTP ${res.status}`, at: Date.now() });
        return lines;
      }
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buf = "";
      for (;;) {
        const { done: d, value } = await reader.read();
        if (d) break;
        buf += decoder.decode(value, { stream: true });
        let idx;
        while ((idx = buf.indexOf("\n")) >= 0) {
          const raw = buf.slice(0, idx).replace(/\r$/, "");
          buf = buf.slice(idx + 1);
          if (raw.startsWith("data:")) {
            const data = raw.slice(5).trim();
            try {
              lines.push({ line: JSON.parse(data), at: Date.now() });
            } catch {
              /* keep-alive or partial frame */
            }
          }
        }
      }
    } catch (e) {
      if (e?.name !== "AbortError") lines.push({ error: String(e?.message ?? e), at: Date.now() });
    }
    return lines;
  })();
  return { lines, stop: () => ac.abort(), done };
}

/**
 * First-occurrence order of serial tool names in a raw SSE chat stream.
 * Prefers the JSON tool-call form ("name":"serial_x"); falls back to bare
 * mentions (demo e2e pattern) when no tool-call frames are detected.
 */
export function orderedTools(raw) {
  const order = new Map();
  let m;
  const re = /"name"\s*:\s*"(serial_[a-z_]+)"/g;
  while ((m = re.exec(raw)) !== null) if (!order.has(m[1])) order.set(m[1], m.index);
  if (order.size === 0) {
    const re2 = /serial_[a-z_]+/g;
    while ((m = re2.exec(raw)) !== null) if (!order.has(m[0])) order.set(m[0], m.index);
  }
  return order;
}

/** True when `seq` appears in `order` as an increasing subsequence (AC-20 list→configure→open→send). */
export function subsequenceOk(order, seq) {
  let prev = -1;
  for (const name of seq) {
    const idx = order.get(name);
    if (idx === undefined || idx <= prev) return false;
    prev = idx;
  }
  return true;
}

/** OpenUI Lang component markers visible in the stream (built-ins + 4 custom). */
export const LANG_COMPONENTS = [
  "Col", "Row", "Card", "Box", "Table", "Chart", "Title", "Badge",
  "Form", "Button", "Input", "Code", "List", "Text",
  "PortStatus", "LogExcerpt", "ConfirmForm", "CaptureReport",
];

export function langMarkers(raw) {
  const found = new Set();
  const re = new RegExp("\\b(" + LANG_COMPONENTS.join("|") + ")\\(", "g");
  let m;
  while ((m = re.exec(raw)) !== null) found.add(m[1]);
  return found;
}

/** Gateway-style refusal chunks {"error":{...}} — billing/limit refusals must not be retried. */
export function refusalInfo(raw) {
  const chunks = raw.match(/"error"\s*:\s*\{[^}]{0,300}/g) ?? [];
  if (chunks.length === 0) return null;
  const blob = chunks.join(" | ");
  const billing = /limit_exceeded|promotion_blocked|insufficient_balance|org_blocked|invalid_api_key|authentication_error|permission_error|429/.test(blob);
  return { billing, detail: blob.slice(0, 300) };
}

/** Assertion list with console output; `soft` marks LLM-flake-tolerant checks (eligible for retry). */
export function makeResults() {
  const results = [];
  return {
    results,
    add(id, desc, pass, evidence = "", soft = false) {
      results.push({ id, desc, pass, evidence, soft });
      console.log(`${pass ? "PASS" : "FAIL"}  [${id}] ${desc}${evidence ? " — " + evidence : ""}`);
    },
    info(msg) {
      console.log(`INFO      ${msg}`);
    },
    get pass() {
      return results.every((r) => r.pass);
    },
  };
}

/** Field-wise JSON equality for selected keys (open/port/config snapshots). */
export function sameState(a, b, keys) {
  return keys.every((k) => JSON.stringify(a?.[k] ?? null) === JSON.stringify(b?.[k] ?? null));
}
