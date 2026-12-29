import { getEngine } from "@/lib/serial/engine";

export const runtime = "nodejs";

/** GET /api/workbench/status — shell reconciliation endpoint (contract.md §接口). Written state is re-read here, never optimistically locked. */
export async function GET() {
  return Response.json(getEngine().getStatus());
}
