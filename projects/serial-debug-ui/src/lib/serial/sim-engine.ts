/**
 * SimEngine — the default SerialEngine implementation (contract.md §引擎).
 *
 * Three simulated ports, no hardware required:
 * - COM3  "USB-传感器节点 SNS-01 behind CH340": RX banner on open, the AT
 *         command set, ADC telemetry and capture (A2/A3).
 * - COM7  "NMEA GPS 模拟器": starts a 1 Hz $GPRMC/$GPGGA stream while open;
 *         any sent command is answered with "ERROR" (A1).
 * - COM12 "ST-Link VCP（空口）": opens fine but no device answers; send and
 *         capture fail with an explicit "no-device" error (AC-06).
 *
 * All mutable state lives in the globalThis workbench state (state.ts), so
 * the engine survives HMR and is shared by the LangChain tools and the REST
 * routes (D3). The manual-mode interlock is enforced here and nowhere else.
 */

import type {
  EngineResult,
  LogLine,
  PortInfo,
  SerialConfig,
  SerialEngine,
  WriteOp,
} from "./engine";
import {
  getWorkbenchState,
  nowStamp,
  pushLogLine,
  RING_LOG_LIMIT,
  type WorkbenchState,
} from "./state";

export const BAUD_RATES: number[] = [
  1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200, 230400, 460800, 921600,
];

const DEFAULT_CONFIG: SerialConfig = {
  baud: 115200,
  data_bits: 8,
  parity: "none",
  stop_bits: 1,
  flow_control: "none",
};

type RiskLevel = "low" | "medium" | "high";

interface SimPortSpec {
  port: string;
  label: string;
  hasDevice: boolean;
}

const PORTS: SimPortSpec[] = [
  { port: "COM3", label: "USB-Serial CH340 — SNS-01 传感器节点", hasDevice: true },
  { port: "COM7", label: "NMEA GPS 模拟器", hasDevice: true },
  { port: "COM12", label: "ST-Link VCP（空口）", hasDevice: false },
];

/**
 * A3 static command risk table: reset/erase/factory class = high, queries =
 * low, parameter writes and anything unknown = medium (conservative).
 */
function classifyRisk(command: string): RiskLevel {
  const upper = command.trim().toUpperCase();
  if (/RESET|ERASE|FACTORY|FORMAT/.test(upper)) return "high";
  if (upper === "AT" || /^AT\+(ID|VER|TEMP|ADC)\?$/.test(upper)) return "low";
  return "medium";
}

/** ADC waveform reused from the demo: 24-period sine + 5-period sine + noise, 12-bit, 3.3 V. */
function nextRaw(state: WorkbenchState): number {
  const i = state.sampleIndex++;
  const wave = Math.sin((2 * Math.PI * i) / 24) * 900 + Math.sin((2 * Math.PI * i) / 5) * 120;
  const noise = (Math.random() - 0.5) * 40;
  return Math.max(0, Math.min(4095, Math.round(2048 + wave + noise)));
}

/** SNS-01 AT command set (contract §引擎 设备语义 COM3). */
function deviceReply(state: WorkbenchState, command: string): string {
  const upper = command.trim().toUpperCase();
  if (upper === "AT") return "OK";
  if (upper === "AT+ID?") return "SNS-01-88A3";
  if (upper === "AT+VER?") return "fw=1.4.2 hw=B";
  if (upper === "AT+TEMP?") return (25.2 + Math.sin(state.sampleIndex / 7) * 1.8).toFixed(2);
  if (upper === "AT+ADC?") return String(nextRaw(state));
  const led = /^AT\+LED=(0|1)$/.exec(upper);
  if (led) {
    state.led = led[1] === "1";
    return "OK";
  }
  if (upper === "AT+RESET") {
    state.sampleIndex = 0;
    return "OK, counters cleared";
  }
  return "ERROR: UNKNOWN COMMAND";
}

function nmeaChecksum(body: string): string {
  let sum = 0;
  for (let i = 0; i < body.length; i++) {
    sum ^= body.charCodeAt(i);
  }
  return sum.toString(16).toUpperCase().padStart(2, "0");
}

/** $GPRMC / $GPGGA alternating; valid checksums, constant coordinates, incrementing UTC time (A1). */
function nextNmeaSentence(state: WorkbenchState): string {
  const totalSeconds = 6 * 3600 + 30 * 60 + state.com7Seq;
  const hh = String(Math.floor(totalSeconds / 3600) % 24).padStart(2, "0");
  const mm = String(Math.floor((totalSeconds % 3600) / 60)).padStart(2, "0");
  const ss = String(totalSeconds % 60).padStart(2, "0");
  const time = `${hh}${mm}${ss}.00`;
  const isRmc = state.com7Seq % 2 === 0;
  state.com7Seq += 1;
  const body = isRmc
    ? `GPRMC,${time},A,3114.9123,N,12123.4567,E,0.05,078.4,151224,,,A`
    : `GPGGA,${time},3114.9123,N,12123.4567,E,1,08,0.9,546.4,M,46.9,M,,`;
  return `$${body}*${nmeaChecksum(body)}`;
}

function stopCom7Stream(state: WorkbenchState): void {
  if (state.com7Timer !== null) {
    clearInterval(state.com7Timer);
    state.com7Timer = null;
  }
}

function startCom7Stream(state: WorkbenchState): void {
  stopCom7Stream(state);
  state.com7Timer = setInterval(() => {
    pushLogLine(state, { t: nowStamp(), dir: "RX", text: nextNmeaSentence(state), port: "COM7" });
  }, 1000);
}

/** Close the currently open port (auto-close on port switch and on close), stopping the COM7 stream. */
function detachOpenPort(state: WorkbenchState, reason: "switching" | "close"): void {
  if (!state.isOpen) return;
  const port = state.selectedPort;
  stopCom7Stream(state);
  state.isOpen = false;
  pushLogLine(state, {
    t: nowStamp(),
    dir: "SYS",
    text: reason === "switching" ? "closed (switching port)" : `${port ?? "?"} closed`,
    port: port ?? "-",
  });
}

function portInfo(state: WorkbenchState, spec: SimPortSpec): PortInfo {
  const runtime = state.ports[spec.port];
  return {
    port: spec.port,
    label: spec.label,
    device_attached: spec.hasDevice,
    selected: state.selectedPort === spec.port,
    state: state.isOpen && state.selectedPort === spec.port ? "open" : "closed",
    baud: runtime?.config.baud ?? null,
  };
}

/** Lines added to the ring log since logStart and the approximate RX text bytes among them. */
function captureWindowStats(state: WorkbenchState, logStart: number): { lines: number; bytes: number } {
  const added = state.log.slice(logStart);
  let bytes = 0;
  for (const line of added) {
    if (line.dir === "RX") {
      bytes += line.text.length;
    }
  }
  return { lines: added.length, bytes };
}

export class SimEngine implements SerialEngine {
  listPorts(): EngineResult {
    const state = getWorkbenchState();
    return {
      ok: true,
      ports: PORTS.map((spec) => portInfo(state, spec)),
      note:
        "COM3 has the SNS-01 sensor node (AT commands); COM7 is an NMEA GPS simulator " +
        "streaming at 1 Hz while open; COM12 has nothing attached.",
    };
  }

  configure(port: string, cfg?: Partial<SerialConfig>): EngineResult {
    const blocked = this.interlock("configure");
    if (blocked) return blocked;
    const state = getWorkbenchState();
    const name = typeof port === "string" ? port.trim() : "";
    if (!name) {
      return { ok: false, error: "port-required" };
    }
    if (!PORTS.some((spec) => spec.port === name)) {
      return {
        ok: false,
        error: "unknown-port",
        message: `unknown port ${name}; available: ${PORTS.map((spec) => spec.port).join(", ")}`,
      };
    }
    if (cfg?.baud !== undefined && !BAUD_RATES.includes(cfg.baud)) {
      return {
        ok: false,
        error: "unsupported-baud",
        message: `unsupported baud ${String(cfg.baud)}; supported: ${BAUD_RATES.join(", ")}`,
      };
    }
    if (cfg?.data_bits !== undefined && cfg.data_bits !== 7 && cfg.data_bits !== 8) {
      return { ok: false, error: "bad-args", message: "data_bits must be 7 or 8" };
    }
    if (cfg?.parity !== undefined && cfg.parity !== "none" && cfg.parity !== "even" && cfg.parity !== "odd") {
      return { ok: false, error: "bad-args", message: "parity must be none, even or odd" };
    }
    if (cfg?.stop_bits !== undefined && cfg.stop_bits !== 1 && cfg.stop_bits !== 2) {
      return { ok: false, error: "bad-args", message: "stop_bits must be 1 or 2" };
    }
    if (
      cfg?.flow_control !== undefined &&
      cfg.flow_control !== "none" &&
      cfg.flow_control !== "rtscts" &&
      cfg.flow_control !== "xonxoff"
    ) {
      return { ok: false, error: "bad-args", message: "flow_control must be none, rtscts or xonxoff" };
    }
    if (state.isOpen && state.selectedPort !== name) {
      detachOpenPort(state, "switching");
    }
    const runtime = state.ports[name] ?? { config: { ...DEFAULT_CONFIG }, configured: false };
    runtime.config = { ...runtime.config, ...cfg };
    runtime.configured = true;
    state.ports[name] = runtime;
    state.selectedPort = name;
    const c = runtime.config;
    pushLogLine(state, {
      t: nowStamp(),
      dir: "SYS",
      text: `${name} configured ${c.baud} ${c.data_bits}${c.parity[0].toUpperCase()}${c.stop_bits}`,
      port: name,
    });
    return { ok: true, port: name, config: { ...c } };
  }

  open(port?: string): EngineResult {
    const blocked = this.interlock("open");
    if (blocked) return blocked;
    const state = getWorkbenchState();
    const name = typeof port === "string" && port.trim() ? port.trim() : state.selectedPort;
    if (!name) {
      return { ok: false, error: "no-port-selected", message: "no port selected; call serial_configure first" };
    }
    const spec = PORTS.find((candidate) => candidate.port === name);
    if (!spec) {
      return {
        ok: false,
        error: "unknown-port",
        message: `unknown port ${name}; available: ${PORTS.map((candidate) => candidate.port).join(", ")}`,
      };
    }
    const runtime = state.ports[name] ?? { config: { ...DEFAULT_CONFIG }, configured: false };
    state.ports[name] = runtime;
    const config = { ...runtime.config };
    if (state.isOpen && state.selectedPort === name) {
      return {
        ok: true,
        port: name,
        config,
        device_attached: spec.hasDevice,
        banner: null,
        hint: "port is already open",
        already_open: true,
      };
    }
    if (state.isOpen) {
      detachOpenPort(state, "switching");
    }
    state.selectedPort = name;
    state.isOpen = true;
    pushLogLine(state, { t: nowStamp(), dir: "SYS", text: `${name} opened @ ${config.baud}`, port: name });
    let banner: string | null = null;
    if (name === "COM3") {
      banner = "SNS-01 ready";
      pushLogLine(state, { t: nowStamp(), dir: "RX", text: banner, port: name });
    } else if (name === "COM7") {
      // First sentence immediately, then the 1 Hz interval keeps streaming (A1).
      pushLogLine(state, { t: nowStamp(), dir: "RX", text: nextNmeaSentence(state), port: name });
      startCom7Stream(state);
    } else {
      pushLogLine(state, { t: nowStamp(), dir: "SYS", text: "line opened, but no device answers", port: name });
    }
    return {
      ok: true,
      port: name,
      config,
      device_attached: spec.hasDevice,
      banner,
      hint: !spec.hasDevice
        ? "nothing attached to this port; open COM3 instead"
        : name === "COM3"
          ? "device is ready; use serial_send for AT commands and serial_capture for ADC telemetry"
          : "NMEA GPS simulator streams one sentence per second while open",
    };
  }

  close(): EngineResult {
    const state = getWorkbenchState();
    if (!state.isOpen) {
      return { ok: true, note: "port was not open" };
    }
    const port = state.selectedPort;
    detachOpenPort(state, "close");
    return { ok: true, port };
  }

  send(command: string): EngineResult {
    const blocked = this.interlock("send");
    if (blocked) return blocked;
    const state = getWorkbenchState();
    if (typeof command !== "string" || !command.trim()) {
      return { ok: false, error: "command-required" };
    }
    const port = state.selectedPort;
    if (!state.isOpen || !port) {
      return { ok: false, error: "port-closed", message: "port is closed; call serial_open first" };
    }
    const spec = PORTS.find((candidate) => candidate.port === port);
    if (!spec?.hasDevice) {
      return { ok: false, error: "no-device", message: `no device on ${port}; open COM3 instead` };
    }
    const cmd = command.trim();
    pushLogLine(state, { t: nowStamp(), dir: "TX", text: cmd, port });
    const started = Date.now();
    const rx = port === "COM7" ? "ERROR" : deviceReply(state, cmd);
    pushLogLine(state, { t: nowStamp(), dir: "RX", text: rx, port });
    return { ok: true, port, command: cmd, risk: classifyRisk(cmd), rx, elapsed_ms: Date.now() - started };
  }

  capture(opts?: { duration_ms?: number }): EngineResult {
    const blocked = this.interlock("capture");
    if (blocked) return blocked;
    const state = getWorkbenchState();
    const duration = opts?.duration_ms === undefined ? 5000 : Number(opts.duration_ms);
    if (!Number.isFinite(duration) || duration < 100 || duration > 30000) {
      return { ok: false, error: "bad-args", message: "duration_ms must be between 100 and 30000" };
    }
    const port = state.selectedPort;
    if (!state.isOpen || !port) {
      return { ok: false, error: "port-closed", message: "port is closed; call serial_open first" };
    }
    const spec = PORTS.find((candidate) => candidate.port === port);
    if (!spec?.hasDevice) {
      return { ok: false, error: "no-device", message: `no device on ${port}; open COM3 instead` };
    }
    const logStart = state.log.length;
    if (port === "COM3") {
      // Fixed 100 ms sampling cadence; sample count clamped to 256 (A2).
      const count = Math.max(1, Math.min(256, Math.round(duration / 100)));
      pushLogLine(state, { t: nowStamp(), dir: "TX", text: `AT+ACQ ${count}x100ms`, port });
      const samples: Array<{ t_ms: number; raw: number; volt: number }> = [];
      for (let k = 0; k < count; k++) {
        const raw = nextRaw(state);
        samples.push({ t_ms: k * 100, raw, volt: Number(((raw * 3.3) / 4095).toFixed(3)) });
      }
      const volts = samples.map((sample) => sample.volt);
      const stats = {
        min: Math.min(...volts),
        max: Math.max(...volts),
        mean: Number((volts.reduce((sum, v) => sum + v, 0) / volts.length).toFixed(3)),
        unit: "V",
      };
      pushLogLine(state, { t: nowStamp(), dir: "RX", text: `${count} samples, mean ${stats.mean} V`, port });
      const { lines, bytes } = captureWindowStats(state, logStart);
      return { ok: true, port, duration_ms: duration, bytes, lines, errors: 0, path: null, samples, stats };
    }
    // COM7 (A1/A2): the 1 Hz stream keeps running while open; engine methods
    // are synchronous by contract, so the window's RX line count is derived
    // from the stream rate (1 sentence per second) instead of a real wait.
    const sentences = Math.max(1, Math.floor(duration / 1000));
    const bytes = sentences * 76; // approximate RX text size of one NMEA sentence
    pushLogLine(state, { t: nowStamp(), dir: "TX", text: `AT+ACQ ${duration}ms`, port });
    pushLogLine(state, { t: nowStamp(), dir: "RX", text: `${sentences} NMEA sentences in window`, port });
    return { ok: true, port, duration_ms: duration, bytes, lines: sentences, errors: 0, path: null };
  }

  getLog(last?: number): EngineResult {
    const state = getWorkbenchState();
    const requested = Number(last ?? 20);
    const n = Math.max(1, Math.min(RING_LOG_LIMIT, Number.isFinite(requested) ? Math.round(requested) : 20));
    const entries = state.log.slice(-n);
    return { ok: true, entries, open: state.isOpen, port: state.selectedPort, count: entries.length };
  }

  getStatus(): EngineResult {
    const state = getWorkbenchState();
    const runtime = state.selectedPort ? state.ports[state.selectedPort] : undefined;
    return {
      ok: true,
      mode: state.mode,
      engine: state.engine,
      ports: PORTS.map((spec) => portInfo(state, spec)),
      open: state.isOpen,
      port: state.selectedPort,
      config: runtime ? { ...runtime.config } : null,
      ts: new Date().toISOString(),
    };
  }

  setMode(mode: "agent" | "manual"): EngineResult {
    const state = getWorkbenchState();
    if (mode !== "agent" && mode !== "manual") {
      return { ok: false, error: "bad-args", message: "mode must be agent or manual" };
    }
    if (state.mode !== mode) {
      state.mode = mode;
      pushLogLine(state, { t: nowStamp(), dir: "SYS", text: `mode -> ${mode}`, port: state.selectedPort ?? "-" });
    }
    return { ok: true, mode };
  }

  subscribe(listener: (line: LogLine) => void): () => void {
    const state = getWorkbenchState();
    state.listeners.add(listener);
    return () => {
      state.listeners.delete(listener);
    };
  }

  /** The one interlock implementation (D3): write ops are refused in manual mode, zero state change. */
  private interlock(op: WriteOp): EngineResult | null {
    const state = getWorkbenchState();
    return state.mode === "manual" ? { ok: false, blocked: "manual-mode", op } : null;
  }
}
