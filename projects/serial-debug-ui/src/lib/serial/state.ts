/**
 * globalThis registry for the serial workbench (contract.md §引擎, state.ts).
 *
 * Every mutable piece of workbench state lives on globalThis under a single
 * key so it survives Next.js dev-server HMR: the mode, the active engine
 * name, the per-port runtime state and the ring log (D3). SimEngine is a thin
 * behavior layer over this state, so even a re-created instance after HMR
 * sees exactly the same data, and the LangChain tools and REST routes share
 * one single source of truth.
 */

import type { LogLine, SerialConfig } from "./engine";

export type WorkbenchMode = "agent" | "manual";

/** Per-port runtime configuration. Open state is global (单活动口模型). */
export interface PortRuntime {
  config: SerialConfig;
  configured: boolean;
}

export interface WorkbenchState {
  mode: WorkbenchMode;
  engine: string;
  selectedPort: string | null;
  isOpen: boolean;
  ports: Record<string, PortRuntime>;
  log: LogLine[];
  listeners: Set<(line: LogLine) => void>;
  // SimEngine internals, persisted across HMR like everything else.
  sampleIndex: number;
  led: boolean;
  com7Timer: ReturnType<typeof setInterval> | null;
  com7Seq: number;
}

/** Ring log capacity (contract §引擎: 上限 80 行，超限裁最旧). */
export const RING_LOG_LIMIT = 80;

const STATE_KEY = "__serialDebugUiState";

interface GlobalRegistry {
  __serialDebugUiState?: WorkbenchState;
}

const g = globalThis as typeof globalThis & GlobalRegistry;

function initialMode(): WorkbenchMode {
  // WORKBENCH_MODE: agent/manual, default agent (contract §环境); read via
  // process.env directly — the frozen lib/env.ts stays untouched.
  return process.env.WORKBENCH_MODE === "manual" ? "manual" : "agent";
}

function initialState(): WorkbenchState {
  return {
    mode: initialMode(),
    engine: "sim",
    selectedPort: null,
    isOpen: false,
    ports: {},
    log: [],
    listeners: new Set(),
    sampleIndex: 0,
    led: false,
    com7Timer: null,
    com7Seq: 0,
  };
}

/** The one shared workbench state; created on first access, kept on globalThis (D3). */
export function getWorkbenchState(): WorkbenchState {
  if (!g[STATE_KEY]) {
    g[STATE_KEY] = initialState();
  }
  return g[STATE_KEY];
}

/**
 * Append one line to the ring buffer (oldest trimmed beyond 80) and notify
 * every subscriber (the SSE terminal stream). A failing subscriber (e.g. a
 * just-closed SSE connection) must never break the engine.
 */
export function pushLogLine(state: WorkbenchState, line: LogLine): void {
  state.log.push(line);
  if (state.log.length > RING_LOG_LIMIT) {
    state.log.splice(0, state.log.length - RING_LOG_LIMIT);
  }
  for (const listener of state.listeners) {
    try {
      listener(line);
    } catch {
      // Subscriber errors are ignored on purpose; each listener cleans itself up.
    }
  }
}

/** "HH:MM:SS.mmm" timestamp for LogLine.t (contract §引擎 类型). */
export function nowStamp(): string {
  return new Date().toISOString().slice(11, 23);
}
