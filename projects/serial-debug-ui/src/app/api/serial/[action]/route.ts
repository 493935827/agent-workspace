import { getEngine } from "@/lib/serial/engine";
import type { FlowControl, Parity, SerialConfig } from "@/lib/serial/engine";

export const runtime = "nodejs";

type Body = Record<string, unknown>;

/**
 * POST /api/serial/[action] — fixed-shell control endpoint (contract.md §接口).
 * action ∈ configure | open | close | mode. Routes are thin engine wrappers:
 * domain results (including interlock blocks) are HTTP 200 engine JSON; only
 * routing errors (unknown action → 404) and the invalid mode value (→ 400)
 * produce 4xx, per contract.
 *
 * Next 16 route handler `params` is a Promise (verified against
 * node_modules/next/dist/docs, D2).
 */
export async function POST(
  request: Request,
  { params }: { params: Promise<{ action: string }> },
) {
  const { action } = await params;
  const body = await readBody(request);
  const engine = getEngine();

  switch (action) {
    case "configure": {
      const cfg: Partial<SerialConfig> = {};
      if (body.baud !== undefined) cfg.baud = body.baud as number;
      if (body.data_bits !== undefined) cfg.data_bits = body.data_bits as 7 | 8;
      if (body.parity !== undefined) cfg.parity = body.parity as Parity;
      if (body.stop_bits !== undefined) cfg.stop_bits = body.stop_bits as 1 | 2;
      if (body.flow_control !== undefined) cfg.flow_control = body.flow_control as FlowControl;
      const port = typeof body.port === "string" ? body.port : "";
      return Response.json(engine.configure(port, cfg));
    }
    case "open": {
      const port = typeof body.port === "string" && body.port.trim() ? body.port.trim() : undefined;
      return Response.json(engine.open(port));
    }
    case "close":
      return Response.json(engine.close());
    case "mode": {
      const mode = body.mode;
      if (mode !== "agent" && mode !== "manual") {
        return Response.json(
          { ok: false, error: "bad-args", message: "mode must be 'agent' or 'manual'" },
          { status: 400 },
        );
      }
      return Response.json(engine.setMode(mode));
    }
    default:
      return Response.json({ ok: false, error: `unknown action: ${action}` }, { status: 404 });
  }
}

/** Parse the JSON body; anything unreadable or non-object counts as empty (domain validation happens in the engine). */
async function readBody(request: Request): Promise<Body> {
  try {
    const raw = (await request.json()) as unknown;
    return raw && typeof raw === "object" && !Array.isArray(raw) ? (raw as Body) : {};
  } catch {
    return {};
  }
}
