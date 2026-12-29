import { getEngine } from "@/lib/serial/engine";

export const runtime = "nodejs";

/** GET /api/serial/ports — port list for the fixed shell (contract.md §接口). Domain results are always HTTP 200. */
export async function GET() {
  return Response.json(getEngine().listPorts());
}
