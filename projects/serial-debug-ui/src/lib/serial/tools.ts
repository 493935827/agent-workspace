/**
 * The 8 serial workbench LangChain tools (contract.md §工具签名).
 *
 * Pattern mirrors the demo (projects/genui-chat-app/src/lib/tools/*): every
 * tool is a zod-schema `tool()` wrapper plus an `executeXxx(argsJson?)`
 * export that returns a JSON string. Tools only call the shared engine
 * singleton from engine.ts — the manual-mode interlock and all domain rules
 * live in the engine layer, nowhere else (D3). Tool returns carry every
 * field the generated UI components need (PortStatus/LogExcerpt/ConfirmForm/
 * CaptureReport/Chart), so the model never invents data (纪律③).
 */

import { tool } from "@langchain/core/tools";
import { z } from "zod";
import { getEngine } from "./engine";
import type { FlowControl, Parity } from "./engine";

function parseArgs<T>(argsJson?: string): T | null {
  if (argsJson === undefined || argsJson === "") {
    return {} as T;
  }
  try {
    return JSON.parse(argsJson) as T;
  } catch {
    return null;
  }
}

// ---------------------------------------------------------------------------
// Execute functions (server-side; also usable without LangChain)
// ---------------------------------------------------------------------------

export async function executeSerialListPorts(): Promise<string> {
  return JSON.stringify(getEngine().listPorts());
}

export async function executeSerialConfigure(argsJson?: string): Promise<string> {
  const args = parseArgs<{
    port?: unknown;
    baud?: unknown;
    data_bits?: unknown;
    parity?: unknown;
    stop_bits?: unknown;
    flow_control?: unknown;
  }>(argsJson);
  if (!args || typeof args.port !== "string" || !args.port.trim()) {
    return JSON.stringify({ ok: false, error: "port-required" });
  }
  return JSON.stringify(
    getEngine().configure(args.port.trim(), {
      baud: args.baud as number | undefined,
      data_bits: args.data_bits as 7 | 8 | undefined,
      parity: args.parity as Parity | undefined,
      stop_bits: args.stop_bits as 1 | 2 | undefined,
      flow_control: args.flow_control as FlowControl | undefined,
    }),
  );
}

export async function executeSerialOpen(argsJson?: string): Promise<string> {
  const args = parseArgs<{ port?: unknown }>(argsJson);
  const port = typeof args?.port === "string" && args.port.trim() ? args.port.trim() : undefined;
  return JSON.stringify(getEngine().open(port));
}

export async function executeSerialClose(): Promise<string> {
  return JSON.stringify(getEngine().close());
}

export async function executeSerialSend(argsJson?: string): Promise<string> {
  const args = parseArgs<{ command?: unknown }>(argsJson);
  if (!args || typeof args.command !== "string" || !args.command.trim()) {
    return JSON.stringify({ ok: false, error: "command-required" });
  }
  return JSON.stringify(getEngine().send(args.command));
}

export async function executeSerialCapture(argsJson?: string): Promise<string> {
  const args = parseArgs<{ duration_ms?: unknown }>(argsJson);
  const duration_ms = args?.duration_ms === undefined ? undefined : Number(args.duration_ms);
  return JSON.stringify(getEngine().capture({ duration_ms }));
}

export async function executeSerialGetLog(argsJson?: string): Promise<string> {
  const args = parseArgs<{ last?: unknown }>(argsJson);
  const last = args?.last === undefined ? undefined : Number(args.last);
  return JSON.stringify(getEngine().getLog(last));
}

export async function executeSerialGetStatus(): Promise<string> {
  return JSON.stringify(getEngine().getStatus());
}

// ---------------------------------------------------------------------------
// LangChain tool declarations (wired into the agent in src/lib/agent.ts)
// ---------------------------------------------------------------------------

export const serialListPorts = tool(async () => executeSerialListPorts(), {
  name: "serial_list_ports",
  description:
    "List the serial ports of the workbench and which ones have a device attached. " +
    "Call this first, before configuring or opening a port.",
  schema: z.object({}),
});

export const serialConfigure = tool(async (args) => executeSerialConfigure(JSON.stringify(args)), {
  name: "serial_configure",
  description:
    "Configure a serial port (baud / data bits / parity / stop bits / flow control) after " +
    "serial_list_ports. Omitted fields keep their current or default value (115200, 8, none, 1, none).",
  schema: z.object({
    port: z.string().describe("Port name from serial_list_ports, e.g. COM3"),
    baud: z.number().int().describe("Baud rate, e.g. 115200").optional(),
    data_bits: z.union([z.literal(7), z.literal(8)]).optional(),
    parity: z.enum(["none", "even", "odd"]).optional(),
    stop_bits: z.union([z.literal(1), z.literal(2)]).optional(),
    flow_control: z.enum(["none", "rtscts", "xonxoff"]).optional(),
  }),
});

export const serialOpen = tool(async (args) => executeSerialOpen(JSON.stringify(args)), {
  name: "serial_open",
  description:
    "Open a serial port (defaults to the configured one). COM3 carries the SNS-01 sensor node, " +
    "which greets with a banner and answers AT commands; COM7 is an NMEA GPS simulator that " +
    "streams sentences at 1 Hz while open.",
  schema: z.object({ port: z.string().optional() }),
});

export const serialClose = tool(async () => executeSerialClose(), {
  name: "serial_close",
  description: "Close the currently open serial port.",
  schema: z.object({}),
});

export const serialSend = tool(async (args) => executeSerialSend(JSON.stringify(args)), {
  name: "serial_send",
  description:
    "Send one AT command to the open device and return its reply together with a risk level " +
    "(low/medium/high). COM3 supports: AT, AT+ID?, AT+VER?, AT+TEMP?, AT+ADC?, AT+LED=0/1, " +
    "AT+RESET. High-risk commands such as AT+RESET must be confirmed by the user through " +
    "ConfirmForm before sending.",
  schema: z.object({ command: z.string().min(1) }),
});

export const serialCapture = tool(async (args) => executeSerialCapture(JSON.stringify(args)), {
  name: "serial_capture",
  description:
    "Acquire data from the open device for duration_ms (100-30000, default 5000). COM3 returns " +
    "ADC samples {t_ms, raw, volt} plus stats; COM7 counts the NMEA lines received during the " +
    "window. Returns a capture report with bytes/lines/errors/path.",
  schema: z.object({
    duration_ms: z.number().int().min(100).max(30000).optional(),
  }),
});

export const serialGetLog = tool(async (args) => executeSerialGetLog(JSON.stringify(args)), {
  name: "serial_get_log",
  description: "Return the recent TX/RX/system log of the workbench, newest last.",
  schema: z.object({
    last: z.number().int().min(1).max(80).optional(),
  }),
});

export const serialGetStatus = tool(async () => executeSerialGetStatus(), {
  name: "serial_get_status",
  description:
    "Return the full workbench status: mode (agent/manual), engine, all ports with their " +
    "state, the open port and its config. Use it to check the current mode or connection " +
    "state before acting.",
  schema: z.object({}),
});
