/**
 * SerialEngine contract (design-brief §Engine 接口, contract.md §引擎).
 *
 * The interface has exactly 10 methods (AC-05). All of them except subscribe
 * return the unified EngineResult envelope; subscribe returns an unsubscribe
 * function. The manual-mode interlock is enforced inside the engine layer —
 * the only place it exists (D3) — so every entry point (LangChain tools and
 * REST routes) just forwards the engine result.
 */

import { SimEngine } from "./sim-engine";
import { getWorkbenchState, nowStamp, pushLogLine } from "./state";

export type Parity = "none" | "even" | "odd";
export type FlowControl = "none" | "rtscts" | "xonxoff";

export interface SerialConfig {
  /** Default 115200; legal values in BAUD_RATES (see sim-engine). */
  baud: number;
  data_bits: 7 | 8;
  parity: Parity;
  stop_bits: 1 | 2;
  flow_control: FlowControl;
}

export type LogDir = "TX" | "RX" | "SYS";

export interface LogLine {
  /** "HH:MM:SS.mmm" timestamp string. */
  t: string;
  dir: LogDir;
  text: string;
  port: string;
}

export interface PortInfo {
  port: string;
  label: string;
  device_attached: boolean;
  selected: boolean;
  state: "closed" | "open";
  baud: number | null;
}

export type EngineErrorCode =
  | "port-required"
  | "unknown-port"
  | "unsupported-baud"
  | "no-port-selected"
  | "no-device"
  | "port-closed"
  | "command-required"
  | "bad-args";

/** Operations blocked while mode = "manual" (contract §引擎 interlock). */
export type WriteOp = "configure" | "open" | "send" | "capture";

export type EngineResult =
  | ({ ok: true } & Record<string, unknown>)
  | { ok: false; blocked: "manual-mode"; op: WriteOp }
  | { ok: false; error: EngineErrorCode; message?: string };

export interface SerialEngine {
  listPorts(): EngineResult;
  configure(port: string, cfg?: Partial<SerialConfig>): EngineResult;
  open(port?: string): EngineResult;
  close(): EngineResult;
  send(command: string): EngineResult;
  capture(opts?: { duration_ms?: number }): EngineResult;
  getLog(last?: number): EngineResult;
  getStatus(): EngineResult;
  setMode(mode: "agent" | "manual"): EngineResult;
  subscribe(listener: (line: LogLine) => void): () => void;
}

const ENGINE_KEY = "__serialDebugUiEngine";

interface EngineRegistry {
  __serialDebugUiEngine?: SerialEngine;
  __serialDebugUiEngineFallbackWarned?: boolean;
}

const g = globalThis as typeof globalThis & EngineRegistry;

/**
 * The shared engine singleton (D3): tools and REST routes must observe the
 * same state, so the instance itself is kept on globalThis too. This batch
 * only ships SimEngine; a non-sim SERIAL_ENGINE falls back to sim and logs a
 * SYS warning once (contract §环境).
 */
export function getEngine(): SerialEngine {
  if (!g[ENGINE_KEY]) {
    g[ENGINE_KEY] = new SimEngine();
    const requested = process.env.SERIAL_ENGINE;
    if (requested && requested !== "sim" && !g.__serialDebugUiEngineFallbackWarned) {
      g.__serialDebugUiEngineFallbackWarned = true;
      const state = getWorkbenchState();
      pushLogLine(state, {
        t: nowStamp(),
        dir: "SYS",
        text: `SERIAL_ENGINE=${requested} is not available in this build; falling back to sim`,
        port: state.selectedPort ?? "-",
      });
    }
  }
  return g[ENGINE_KEY];
}
