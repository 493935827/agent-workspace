/**
 * props-probe.mjs — t13 验证探针：从 spec.json 递归提取 4 个自定义组件的 props
 * （字段名、顺序、必填/可选），作为"props 与 spec 一致（逐条核对）"的直接证据。
 * 用法：node props-probe.mjs [spec 路径，默认项目 spec.json]
 */
import { readFileSync } from "node:fs";

const specPath = process.argv[2] ?? "D:/App/agent-workspace/projects/serial-debug-ui/src/generated/spec.json";
const spec = JSON.parse(readFileSync(specPath, "utf8"));
const want = ["PortStatus", "LogExcerpt", "ConfirmForm", "CaptureReport"];

// spec 形状：顶层 components 映射（signature/description）+ 渲染 schema 内嵌 $defs（字段级 JSON Schema）。
// 递归找 $defs 节点：含 4 组件名且子项形如 {type:"object", properties}。
let defs = null;
(function findDefs(o, depth = 0) {
  if (defs || !o || typeof o !== "object" || depth > 4) return;
  if (o.$defs && want.every((n) => o.$defs[n]?.properties)) {
    defs = o.$defs;
    return;
  }
  for (const k in o) findDefs(o[k], depth + 1);
})(spec);

let allFound = true;
for (const n of want) {
  const schema = defs?.[n];
  if (!schema) {
    console.log(`${n}: NOT FOUND in $defs`);
    allFound = false;
    continue;
  }
  const props = schema.properties ?? {};
  const required = schema.required ?? [];
  console.log(`\n${n}（spec $defs 字段级）:`);
  for (const key of Object.keys(props)) {
    const p = props[key];
    const type = p.type ?? JSON.stringify(p.anyOf ?? p.$ref ?? p)?.slice(0, 90);
    const enumStr = p.enum ? ` enum=${JSON.stringify(p.enum)}` : "";
    console.log(`  ${key}: ${type}${enumStr} [${required.includes(key) ? "required" : "optional"}]`);
  }
  if (schema.additionalProperties === false) console.log("  additionalProperties: false（严格签名）");
}
console.log(allFound ? "\nprops-probe: 4/4 组件在 spec 中检出" : "\nprops-probe: 存在缺失");
process.exit(allFound ? 0 : 1);
