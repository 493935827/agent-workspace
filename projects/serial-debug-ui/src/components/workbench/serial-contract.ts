// Client-side view of the frozen REST/SSE contract
// (docs/batches/b-20261215-serial-debug-ui/contract.md §接口 / §引擎).
// The fixed shell only consumes these shapes; the engine lives behind the
// routes (impl-tools track). Types mirror the contract verbatim — no invented
// fields, no engine imports (tracks stay decoupled).

export type WorkbenchMode = "agent" | "manual";

export type Parity = "none" | "even" | "odd";
export type FlowControl = "none" | "rtscts" | "xonxoff";

export interface SerialConfig {
  baud: number;
  data_bits: 7 | 8;
  parity: Parity;
  stop_bits: 1 | 2;
  flow_control: FlowControl;
}

export interface PortInfo {
  port: string;
  label: string;
  device_attached: boolean;
  selected: boolean;
  state: "closed" | "open";
  baud: number | null;
}

/**
 * One log row. `LogExcerpt` renders {t, dir, text}; SSE rows carry the extra
 * `port` field, which the terminal ignores (contract §固定壳).
 */
export interface LogLine {
  t: string;
  dir: "TX" | "RX" | "SYS";
  text: string;
  port: string;
}

export interface WorkbenchStatus {
  ok: true;
  mode: WorkbenchMode;
  engine: string;
  ports: PortInfo[];
  open: boolean;
  port: string | null;
  config: SerialConfig | null;
  ts: number;
}

/** Engine envelope shared by tools and REST (contract §引擎 结果封装). */
export interface EngineResult {
  ok: boolean;
  blocked?: "manual-mode";
  op?: string;
  error?: string;
  message?: string;
  [key: string]: unknown;
}

export type SerialAction = "configure" | "open" | "close" | "mode";

/** Legal baud set from the contract (SerialConfig). */
export const LEGAL_BAUDS = [
  1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200, 230400, 460800, 921600,
] as const;

export class HttpError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "HttpError";
    this.status = status;
  }
}

function describeErrorBody(body: unknown): string | null {
  if (typeof body === "object" && body !== null) {
    const { error, message } = body as { error?: unknown; message?: unknown };
    if (typeof error === "string") {
      return typeof message === "string" ? `${error}: ${message}` : error;
    }
  }
  return null;
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    // Domain results (including interlock blocks) arrive as HTTP 200 + engine
    // JSON; only parameter/route errors use 4xx (contract §接口).
    let detail = `HTTP ${res.status}`;
    try {
      detail = describeErrorBody(await res.json()) ?? detail;
    } catch {
      // Non-JSON error body — keep the status line.
    }
    throw new HttpError(res.status, detail);
  }
  return (await res.json()) as T;
}

/** GET /api/serial/ports → 200 {ok, ports}（AC-10）. */
export function fetchSerialPorts(): Promise<{ ok: true; ports: PortInfo[] }> {
  return requestJson("/api/serial/ports");
}

/** GET /api/workbench/status → {ok, mode, engine, ports, open, port, config, ts}（AC-12）. */
export function fetchWorkbenchStatus(): Promise<WorkbenchStatus> {
  return requestJson("/api/workbench/status");
}

/**
 * POST /api/serial/[action]（AC-11）. `close` takes an empty body; the other
 * actions take a JSON body. Returns the engine result — including
 * {ok:false, blocked:"manual-mode"}, which also arrives as HTTP 200.
 */
export function postSerialAction<T extends EngineResult>(
  action: SerialAction,
  body?: Record<string, unknown>,
): Promise<T> {
  return requestJson<T>(`/api/serial/${action}`, {
    method: "POST",
    ...(body === undefined
      ? {}
      : {
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }),
  });
}
