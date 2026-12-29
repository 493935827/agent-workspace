import { getEngine } from "@/lib/serial/engine";
import type { LogLine } from "@/lib/serial/engine";

export const runtime = "nodejs";

/**
 * GET /api/terminal/stream — SSE log tail for the fixed shell (contract.md §接口, D5/A4).
 *
 * On connect the full ring buffer (old → new, ≤80 lines) is written as a
 * snapshot, then every new line is pushed as a default `message` event whose
 * `data:` is a single-line LogLine JSON ({t, dir, text, port}). A `: ping`
 * comment every 15 s keeps intermediaries from idling the connection out.
 * There is no Last-Event-ID/resume semantics (D5): a reconnect simply
 * rebuilds the EventSource and receives a fresh snapshot.
 *
 * Write style verified against the installed Next 16.3 docs (D2):
 * app/getting-started/route-handlers.md, app/guides/streaming.md
 * ("Streaming in Route Handlers" via a Web ReadableStream) and
 * app/api-reference/file-conventions/route-segment-config/runtime.md
 * (`runtime = "nodejs"`; Cache Components is not enabled in next.config.ts).
 */
export async function GET(request: Request) {
  const engine = getEngine();
  const encoder = new TextEncoder();
  let dispose: (() => void) | null = null;

  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      let closed = false;
      let streaming = false;
      const seen = new Set<LogLine>();
      const pending: LogLine[] = [];

      const enqueue = (chunk: string) => {
        if (closed) return;
        try {
          controller.enqueue(encoder.encode(chunk));
        } catch {
          // Consumer is gone; the abort handler finishes the cleanup.
          closed = true;
        }
      };
      const sendLine = (line: LogLine) => enqueue(`data: ${JSON.stringify(line)}\n\n`);

      // Subscribe before reading the snapshot so no line can fall into the
      // gap; lines captured meanwhile are buffered and identity-deduplicated
      // against the snapshot (ring-buffer entries keep object identity).
      const unsubscribe = engine.subscribe((line) => {
        if (streaming) {
          sendLine(line);
        } else {
          pending.push(line);
        }
      });

      const snap = engine.getLog(80);
      if (snap.ok) {
        const entries = snap.entries as LogLine[];
        for (const line of entries) {
          seen.add(line);
          sendLine(line);
        }
      }
      streaming = true;
      for (const line of pending) {
        if (!seen.has(line)) {
          sendLine(line);
        }
      }
      pending.length = 0;
      seen.clear();

      const ping = setInterval(() => enqueue(": ping\n\n"), 15000);
      dispose = () => {
        clearInterval(ping);
        unsubscribe();
      };

      request.signal.addEventListener("abort", () => {
        dispose?.();
        dispose = null;
        closed = true;
        try {
          controller.close();
        } catch {
          // Already closed by the consumer.
        }
      });
    },
    cancel() {
      // Fallback cleanup when the stream is cancelled without an abort event.
      dispose?.();
      dispose = null;
    },
  });

  return new Response(stream, {
    headers: {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-cache, no-transform",
    },
  });
}
