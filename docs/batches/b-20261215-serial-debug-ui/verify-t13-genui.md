# t13 验证报告：生成区轨（spec / 提示词 / 类型门禁）

- 执行者：tester-quinn（测试轨），attempt 2（bd5f0f67-4d92-4d54-873b-e46413cb7947）
- 日期：2026-12-15
- 依据：test-plan.md §2 G1~G3、§5.2；contract.md v1.0 §组件/§组件库 + D9；requirements.md AC-01/02/03/15/16/17
- 验证对象：t10 交付的生成区轨（4 组件 + library.ts + prompt-options.ts + starters.tsx + spec.json，共 8 文件）
- 结论：**全部门禁 PASS，AC-03/15/16/17 达成，无 t10 实现偏差（无 finding），不阻塞 t16 评审**

## 1. 门禁结果

| 门禁 | 命令（cwd=projects/serial-debug-ui） | 结果 | 证据 |
| --- | --- | --- | --- |
| G3 generate | `npm run generate` | **exit 0** | "Written to …\src\generated\spec.json"（重生成成功） |
| G3 判据（脚本面） | `node scripts/check-spec.mjs` | **10/10 PASS，exit 0** | spec 检出 4 组件；additionalRules 标记 4/4；starters S1~S4 短语 4/4（此前脚手架期为预期 FAIL，t10 交付后转绿） |
| G1 typecheck | `npm run typecheck`（tsc --noEmit） | **exit 0** | 零错误 |
| G2 lint | `npm run lint` | **exit 0，0 errors**，8 warnings | 警告归属见 §4.3 |
| prompt 生成 | `npx --no-install openui generate src/lib/library.ts --out <批次目录>\prompt.txt --no-interactive` | **exit 0** | prompt.txt（40048 字节 / 294 行）＋ prompt.spec.json sidecar 落盘 docs/batches/b-20261215-serial-debug-ui/ |

注：任务原文建议 `npx @openuidev/cli@latest`；实际改用**项目锁定版 0.6.4**（`npx --no-install`，与 demo 同版），避免 registry 拉取与版本漂移，判据不受影响。

## 2. prompt.txt 人工核对（无重名 / 无歧义 / 组件出现）

- 4 个自定义组件出现在组件签名区 `### Other` 组（prompt.txt L98-102），位于全部内建组之后、`## Built-in Functions`（@函数区）之前——**每个组件恰出现一次签名，全文件无重名、无内建同名冲突**。
- 签名与契约 §组件 逐字一致（位置式、必填在前）：
  - `PortStatus(port: string, state: "closed" | "open", baud?: number, label?: string)`
  - `LogExcerpt(title: string, lines: {t: string, dir: "TX" | "RX" | "SYS", text: string}[], maxLines?: number)`
  - `ConfirmForm(command: string, risk: "low" | "medium" | "high", reason: string, confirmLabel?: string)`
  - `CaptureReport(duration_ms: number, bytes: number, lines: number, errors: number, path?: string)`（D8 核准序）
- 描述含单位/取值/枚举时机与内建选用边界（vs Badge/Code/List、Chart 另行组合），满足契约"描述须写清选用边界"规范。
- 串口纪律四条附加在内建规则之后（L291-294），语义与契约 §组件库 四条逐条一致；纪律②按名点名 ConfirmForm 并引用 A3 风险表（重启/擦除/恢复出厂=high）。

## 3. props 与 spec 逐条核对（spec.json $defs 字段级）

探针：`node props-probe.mjs`（本目录，可复跑）→ **4/4 检出，exit 0**。

| 组件 | spec $defs 字段（required/optional） | 与契约 §组件 比对 |
| --- | --- | --- |
| PortStatus | port:string〔req〕；state:string enum[closed,open]〔req〕；baud:number〔opt〕；label:string〔opt〕 | **一致** |
| LogExcerpt | title:string〔req〕；lines:array〔req〕，items={t:string req, dir:enum[TX,RX,SYS] req, text:string req, additionalProperties:false}；maxLines:number〔opt〕（默认 200 由组件实现＋描述承载） | **一致**（含行对象子 schema） |
| ConfirmForm | command:string〔req〕；risk:string enum[low,medium,high]〔req〕；reason:string〔req〕；confirmLabel:string〔opt〕（默认"确认发送"由实现＋描述承载） | **一致** |
| CaptureReport | duration_ms,bytes,lines,errors:number〔均 req，顺序即 D8 序〕；path:string〔opt〕 | **一致** |

四件均为 `additionalProperties: false` 严格签名；字段顺序与契约（含 D8 修正序）一致。

## 4. 观察记录（非 finding；无 t10 实现偏差）

1. **D9 slots 偏差（已裁定，不计 finding）**：四组件以无 slots 方式 `components.add` 挂载（library.ts 注释与 D9 记录一致）；基座容器 children 无类型限制，可嵌组合意图达成。t16 评审以 D9 为准。
2. **PortStatus 内渲 Tag(success/danger) 而非 Lang builtin Badge**：OpenUI Lang 组件不可嵌进自定义组件的 React 树，react-components 原语 Tag 为正确实现形态；着色语义（open→success、closed→danger）与等宽数字均达成。记观察项供 t16 参考。
3. **lint 8 条 warning 归属**：7 条 `<img>` 警告位于冻结基线文件（src/lib/models.tsx 6 条、src/components/openui-wordmark.tsx 1 条）——先于本批次存在，契约"demo 遗留不清理"，不归 t10；0 errors 满足 AC-02。另 1 条为验证轨自有脚本 check-spec.mjs 未用变量，验证中已修复并复验（eslint 该文件 0 warning）。
4. **两消费端同源**：prompt.txt 与 spec.json 由同一次 generate 管线生成（同版 CLI、同 library.ts），签名与 $defs 完全对应；t18 集成将按 test-plan 复跑同源核对。

## 5. AC 映射结论

| AC | 判定 | 证据 |
| --- | --- | --- |
| AC-03 generate 零错误＋spec 检出 4 组件 | ✅ | §1（generate exit 0；check-spec 4/4） |
| AC-15 defineComponent+zod4 经 extend 注册、props 序正确 | ✅ | §3 字段级核对＋源码审阅（4 文件均 defineComponent+zod/v4；CaptureReport D8 序） |
| AC-16 additionalRules 四条纪律 | ✅ | prompt-options.ts L8-13 ＋ prompt.txt L291-294 |
| AC-17 starters 恰 4 条中文场景 | ✅ | starters.tsx（S1~S4 与契约逐字一致；OPENUI_LOGO 沿用） |
| AC-01/02（轨内自检） | ✅ | typecheck exit 0；lint 0 errors |

（验证自证：本报告探针 props-probe.mjs 与 check-spec.mjs 均在验证中复跑通过；未改动任何 t10 实现文件。）
