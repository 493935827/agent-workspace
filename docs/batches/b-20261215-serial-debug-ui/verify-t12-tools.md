# t12 验证报告：工具层轨（引擎 / 工具 / REST / SSE 冒烟）

- 执行者：tester-quinn（测试轨），attempt 1（ecf4aa4c-ec9d-4315-a766-b40e36f32646）
- 日期：2026-12-15
- 依据：test-plan.md §2 G1/G2/G5/G6、§5.1；contract.md §引擎/§工具签名/§接口 + D10/D11；requirements.md AC-01/02/05~14
- 验证对象：t9 交付的工具层轨（serial/{engine,sim-engine,state,tools}.ts、lib/agent.ts、src/agent.ts 桥、4 个 API 路由）
- 环境：`PORT=3001` dev server（后台，代理 `HTTPS_PROXY=http://127.0.0.1:7897` + `NODE_USE_ENV_PROXY=1` + `NO_PROXY=localhost,127.0.0.1`），验证完即关（job 已 kill）。
- 结论：**全部门禁 PASS，无 t9 实现偏差（无 finding），不阻塞 t15 评审**

## 1. 门禁结果总表

| 门禁 | 命令 | 结果 | 证据摘录 |
| --- | --- | --- | --- |
| G1 typecheck | `npm run typecheck` | **exit 0** | tsc --noEmit 零错误（AC-01） |
| G2 lint | `npm run lint` | **exit 0，0 errors，7 warnings** | 警告全部位于冻结基线文件（src/lib/models.tsx、src/components/openui-wordmark.tsx 的 no-img-element）；t9 报告期 impl-ui WIP 的 3 errors 已随 t11 进展消失。AC-02 达成 |
| G5 REST 冒烟 | `node scripts/smoke-rest.mjs`（rest+sse+devices 全量） | **25/25 PASS，exit 0** | 逐项见 §2 |
| G6 SSE 冒烟 | 同上（sse/devices 阶段） | **PASS** | 见 §2 V1/C3/C5/D3 |
| AC-05 接口面 | `grep` engine.ts | **10 方法逐字匹配契约** | 见 §3 |

## 2. 引擎 / REST / SSE 冒烟明细（smoke-rest.mjs，25 断言全 PASS）

**Status/Ports（AC-10/12）**
- S1 `GET /api/workbench/status` → 200 `{ok:true, mode:"agent", engine:"sim", ports:[…3]}`；S4 形状含 mode/engine/ports/open/port/config/ts 七字段
- P2 端口恰为 COM3/COM7/COM12；P3 PortInfo 六字段齐备（port/label/device_attached/selected/state/baud）

**Interlock（AC-08，REST 面＝引擎层证据）**
- I1 `POST mode manual` → `{ok:true,mode:"manual"}`
- I2 manual 下 configure → 200 `{ok:false,blocked:"manual-mode",op:"configure"}`
- I3 manual 下 open → 200 `{ok:false,blocked:"manual-mode",op:"open"}`
- I4 阻断后 status 与前快照逐字段一致（**状态零变化**），mode 保持 manual
- I5 非法 mode → 400；I6 未知 action → 404；I7 切回 agent → `{ok:true,mode:"agent"}`

**AC-14 组合＋SSE（AC-13/14，D5/A4）**
- V1 连接即 snapshot（2 行落定）
- C1 configure COM3@115200 8N1 → `{ok:true, port:"COM3", config:{baud:115200,data_bits:8,parity:"none",stop_bits:1,flow_control:"none"}}`
- C2 open COM3 → ok:true
- C3 open 后 SSE 增量 **3 行**（SYS "COM3 configured 115200 8N1" / SYS opened / RX banner）
- C5 增量行形状 `{t,dir,text,port}`（对齐 AC-13/LogExcerpt）

**设备语义（AC-06，A1）**
- D1 COM12 空口 open → `{ok:true, device_attached:false}`
- D2 COM7 NMEA open → ok:true
- D3 COM7 open 后 3.5s 窗口 SSE 收到 **4 条 $GPRMC/$GPGGA RX 行**（1Hz 推流，校验和有效），close 停流

**设备横幅（验收条款专项）**
- `POST /api/serial/open {"port":"COM3"}` → `{ok:true, port:"COM3", device_attached:true, banner:"SNS-01 ready", hint:"device is ready; use serial_send for AT commands and serial_capture for ADC telemetry"}`

## 3. AC-05 接口核对（engine.ts L64-73）

`listPorts / configure / open / close / send / capture / getLog / getStatus / setMode / subscribe` 恰 10 方法，签名与契约 §引擎 逐字一致（subscribe 返回退订函数，其余统一 EngineResult 封装）；错误码集与 WriteOp 类型（configure/open/send/capture）同文件证实。

## 4. 观察记录（非 finding；无 t9 偏差）

1. **D11 已核对（OBSERVED）**：models.tsx `DEFAULT_MODEL = "google/gemini-4-hydrogen-free"`；AC-26 语义＝相对脚手架零改动成立。按 D11 指示不据此记 finding。
2. **D10 已核对**：src/agent.ts 为一行 re-export 桥（`export { graph } from "./lib/agent"`），归属 impl-tools，chat route 保持冻结。
3. **D2（t9 申报）**：SSE route 写法对照 node_modules/next/dist/docs 为 t9 文档核对申报，本验证为行为面佐证（连接即 snapshot→增量、LogLine 形状、`Cache-Control: no-cache, no-transform`）——15s `: ping` 保活未在 4s 窗口采样，属实现申报＋行为一致，留 t15 复核。
4. **验证轨脚本维护（非实现改动）**：按 D11 更新 `scripts/e2e-serial.mjs`（MODEL 常量）与 `scripts/check-delivery.mjs`（ac26-model 判据）为 gemini-4-hydrogen-free，避免后续 G7/验收误报。两脚本 node --check 通过。
5. **探针备注**：pwsh 调 REST 时 body 需单引号原样 JSON（`'{"port":"COM3"}'`），反斜杠转义会致服务端按空 body 处理而回落当前配置口——探针口径问题，非实现缺陷（正确 body 下行为契约一致）。
6. **lint 基线**：7 条 warning 全部为脚手架遗留（冻结基线文件），契约"demo 遗留不清理"；0 errors 满足 AC-02。

## 5. AC 映射结论

| AC | 判定 | 证据 |
| --- | --- | --- |
| AC-01 typecheck | ✅ | §1 exit 0 |
| AC-02 lint | ✅ | §1 0 errors |
| AC-05 恰 10 方法 | ✅ | §3 engine.ts L64-73 |
| AC-06 三端口行为（REST 可达面） | ✅ | §2 D1/D2/D3＋banner |
| AC-08 interlock 引擎层强制 | ✅ | §2 I1~I7（REST 面即引擎层证据，工具层透传单例） |
| AC-10/11/12 REST 面 | ✅ | §2 S/P/I 组 |
| AC-13/14 SSE 增量＋组合 | ✅ | §2 V1/C1~C5 |
| AC-07/09（工具面） | 留证 | globalThis/8 工具为代码面＋E2E 流量面，归 t15 评审与队长 G7（本轨 REST 冒烟不涉及） |

（验证自证：smoke-rest.mjs 25/25 全 PASS，脚本为 t8 交付的门禁脚本，本轮按实现校准后零断言放水；未改动任何 t9 实现文件。）
