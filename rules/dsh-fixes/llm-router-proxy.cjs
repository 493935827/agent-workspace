#!/usr/bin/env node
'use strict';
/*
 * failover-proxy.cjs - queue-aware dual-model failover proxy for llm.innostar-semi.com
 *
 * Sits between DSH (DSH settings.yaml baseURL) and the Innostar LiteLLM gateway.
 * POST /v1/chat/completions:
 *   - tries the requested model first, then the fallback chain
 *   - image/multimodal requests are pinned to CONFIG.visionModels (flash only;
 *     pp2 excluded for now) so they never fail over to text-only glm-5.3,
 *     which 400s with "multimodal processing is not enabled"
 *   - failover triggers: upstream header timeout / first-byte timeout (flow-control
 *     gate hang), 408/429/5xx, connect or TLS errors
 *   - when a whole round of candidates fails transiently, keep POLLING the chain
 *     (retryPollMs pause between rounds) until pollBudgetMs (5 min) is exhausted,
 *     then answer 502; a client disconnect aborts the poll immediately
 *   - known-model 400s are forwarded untouched, EXCEPT context_length overflow:
 *     that one is deterministic (retries/"继续" only grow the context), so it is
 *     forwarded with an explicit "start a new session" hint instead of the raw
 *     gateway JSON
 *   - on success reads llm_provider-x-llm-d-flow-queue-duration-ms; queue wait
 *     >= hotQueueMs marks the model hot (cooldown) so the NEXT request skips it
 *   - failed models get a short cooldown; state is shared (same JSON file) with
 *     llm-call.ps1  (%TEMP%\llm-router-state.json)
 *   - SSE is streamed through; response "model" field is rewritten back to the
 *     requested model id; response header x-served-by names the real model
 * Everything else under /v1/* is proxied single-attempt. GET /health for status.
 */
const http = require('node:http');
const https = require('node:https');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { Transform } = require('node:stream');

const CONFIG = {
  port: 8791,
  host: '127.0.0.1',
  upstream: { host: 'llm.innostar-semi.com', port: 443 },
  headerTimeoutMs: 20000,     // max wait for upstream response headers
  firstByteTimeoutMs: 30000,  // streaming: max wait (from request start) for first body byte
  nonStreamTimeoutMs: 600000, // non-streaming: max wait for the whole body
  streamIdleMs: 120000,       // mid-stream inactivity cap after first byte
  failCoolMs: 120000,         // cooldown after failed attempt
  retryPollMs: 2000,          // pause between polling rounds after a full-chain failure
  pollBudgetMs: 300000,       // keep polling failover rounds up to 5 min before answering 502
  hotQueueMs: 5000,           // queue wait >= this marks model hot on success
  hotCoolMs: 300000,          // hot cooldown TTL
  stateFile: path.join(os.tmpdir(), 'llm-router-state.json'),
  logFile: path.join(__dirname, 'proxy.log'),
  chain: {
    'glm-5.3-flash': ['glm-5.3', 'glm-5.2-fp8-pp2'],
    'glm-5.3': ['glm-5.3-flash', 'glm-5.2-fp8-pp2'],
    'glm-5.2-fp8-pp2': ['glm-5.3', 'glm-5.3-flash'],
  },
  // Models that accept image/multimodal input. Probe-verified 2026-12-02:
  // glm-5.3 rejects images (400 "multimodal processing is not enabled");
  // glm-5.3-flash and glm-5.2-fp8-pp2 accept them. Per 2026-12-02 decision,
  // image requests fail over to flash ONLY (pp2 not used for now).
  visionModels: ['glm-5.3-flash'],
  // Gateway context check is (prompt_tokens + max_tokens) vs contextWindow, and
  // it reports actual = prompt + max_tokens. DSH fills max_tokens with
  // (window - its own prompt estimate); a ~0.4% estimate drift then 400s the
  // request no matter how much real headroom exists. Portal-stated output cap
  // is 128K, so clamp anything larger (2026-12-04, see proxy.log 619183 case).
  maxOutputCap: 131072,
  // 2026-12-07: the gateway/upstream sometimes cuts a long streaming generation
  // early (observed mid-reasoning after 30-200s at 387..7753 output tokens while
  // the request carried max_completion_tokens=131072) and stamps it
  // finish_reason=length. DSH then shows "已达到输出 token 上限" and the user must
  // click 继续 (full 600KB+ re-prefill each time). When a stream ends with
  // finish_reason=length while a large part of the requested output budget is
  // still unused, treat it as a bogus cut: transparently issue a follow-up
  // request (original messages + partial assistant + user "继续", the same shape
  // DSH's manual continue sends) and splice its SSE into the same client stream.
  autoContinue: true,
  autoContinueMaxSegments: 3,     // 1 original + up to 2 continuations
  autoContinueMinBudgetLeft: 8192, // continue only if at least this much output budget remains
  // TEST ONLY (env DSH_PROXY_FORCE_CONTINUE=1): treat EVERY finish_reason=length
  // as bogus so the splice path can be exercised with a tiny max_tokens probe.
  forceContinueTest: process.env.DSH_PROXY_FORCE_CONTINUE === '1',
  // 2026-12-07: the gateway cannot disable thinking on glm-5.3 / glm-5.3-flash
  // (probe-verified: thinking{type:disabled}, reasoning_effort:none,
  // chat_template_kwargs and enable_thinking:false all still think). A tiny
  // max_completion_tokens therefore gets eaten by reasoning alone -> content=null
  // + finish_reason=length, and DSH fails the whole turn with
  // "Unexpected non-whitespace character after JSON" (its parser wastes 5 retries
  // re-sending the same doomed request). Raise implausibly small output budgets
  // so reasoning can wrap up and leave room for visible output.
  minOutputTokens: 1024,
  minOutputTokensModels: ['glm-5.3', 'glm-5.3-flash', 'glm-5.2-fp8-pp2'],
  // When a stream ends finish_reason=length with NO visible content and NO tool
  // call, the client's parser dies on the truncated payload. Close the SSE
  // cleanly instead: rewrite the finish_reason to "stop" and append an empty
  // "content": "" chunk so a text block always exists. Set to false to restore
  // the raw pass-through of truncated streams.
  safeTruncatedFinish: true,
  // 2026-12-08 (second root cause of "GLM 说几句话就停"): the upstream emits the
  // last data event and the "data: [DONE]" sentinel separated by a BARE "\n"
  // with no blank line, and the proxy used to forward every line as "…}\n". The
  // client's SSE parser then grouped the whole block as ONE event and
  // JSON.parse died with "Unexpected non-whitespace character after JSON at
  // position 185~197 (line 2 column 1)" -> PI_AI_ERROR on every GLM turn that
  // ended that way (DeepSeek never hits it: different upstream). consumeSegment
  // now reassembles complete lines into events, splits glued complete payloads
  // apart (SSE-SPLIT), emits every event with its own blank-line terminator,
  // and pulls an embedded "[DONE]" out of the finish line (SSE-DONE-EMBEDDED).
  sseJoinMultiLineEvents: true,
  // 2026-12-09 "pi-ai stream idle timeout after 300000ms" root cause: while the
  // proxy holds a client stream open but writes NOTHING, DSH's pi-ai idle
  // watchdog (dsh-llm-pi-ai, streamIdleTimeoutMs default 3e5, rearmed per
  // received chunk) fires after 5 min of silence and kills the turn. Two silent
  // spans produce exactly that: (a) the POLL loop when all candidates failed
  // transiently (up to pollBudgetMs of nothing), and (b) the auto-continue splice
  // (awaiting the follow-up upstream's first byte). Observed 2026-12-09
  // session-64e60a91: 4 chunks, then 300s silence, two attempts in a row.
  // Fix: once upstream headers are sent, emit a data heartbeat on a short
  // interval until real data resumes. An SSE COMMENT (": ping") is NOT enough -
  // the client's SSE decoder skips comments without yielding, so DSH's iterator
  // still sits in next() and its watchdog still fires. The heartbeat must be a
  // real, parseable chunk with an empty delta (no content, no finish_reason),
  // which every OpenAI-compatible client treats as a no-op delta.
  sseKeepaliveMs: 50000,
};

// ---------- logging ----------
function log(msg) {
  try {
    fs.appendFileSync(CONFIG.logFile, new Date().toISOString() + ' ' + msg + '\n');
  } catch {}
}
try { // truncate oversized log at boot
  const st = fs.statSync(CONFIG.logFile);
  if (st.size > 5 * 1024 * 1024) fs.writeFileSync(CONFIG.logFile, '');
} catch {}
log(`proxy starting pid=${process.pid} port=${CONFIG.port}`);

process.on('uncaughtException', (e) => log('uncaughtException: ' + (e && e.stack || e)));
process.on('unhandledRejection', (e) => log('unhandledRejection: ' + (e && e.stack || e)));

// ---------- cooldown state (shared with llm-call.ps1) ----------
const cool = new Map(); // model -> hotUntil epoch ms
function loadState() {
  try {
    const raw = JSON.parse(fs.readFileSync(CONFIG.stateFile, 'utf8'));
    for (const [k, v] of Object.entries(raw || {})) cool.set(k, Number(v) || 0);
  } catch {}
}
function saveState() {
  try {
    const o = {};
    for (const [k, v] of cool) if (v > Date.now()) o[k] = v;
    fs.writeFileSync(CONFIG.stateFile, JSON.stringify(o));
  } catch {}
}
function isCool(m) { return (cool.get(m) || 0) > Date.now(); }
function markCool(m, ms) { cool.set(m, Date.now() + ms); saveState(); }
loadState();

function candidatesFor(requested) {
  const chain = CONFIG.chain[requested] || ['glm-5.3', 'glm-5.3-flash', 'glm-5.2-fp8-pp2'];
  const list = [requested, ...chain.filter((m) => m !== requested)];
  return list.filter((m) => !isCool(m)).concat(list.filter((m) => isCool(m)));
}

// Detect image/multimodal parts in an OpenAI-style chat request body
// (covers user pastes and tool results that carry images back to the model).
function requestHasMultimodal(body) {
  const msgs = Array.isArray(body && body.messages) ? body.messages : [];
  return msgs.some((m) => Array.isArray(m && m.content) && m.content.some((p) =>
    p && typeof p === 'object' && (
      p.type === 'image_url' || p.type === 'image' || p.type === 'input_image' ||
      p.type === 'video_url' || p.type === 'input_video' ||
      p.type === 'audio_url' || p.type === 'input_audio'
    )));
}

// ---------- upstream helpers ----------
const upstreamAgent = new https.Agent({
  keepAlive: true,
  rejectUnauthorized: false, // internal gateway; cert chain is trusted by Windows store, not Node's bundle
});

function upstreamChat(reqBodyObj, candidate, clientReq, activeRef) {
  return new Promise((resolve, reject) => {
    const payloadObj = { ...reqBodyObj, model: candidate };
    // clamp runaway max_tokens (see CONFIG.maxOutputCap note)
    for (const k of ['max_tokens', 'max_completion_tokens']) {
      if (typeof payloadObj[k] === 'number' && payloadObj[k] > CONFIG.maxOutputCap) {
        log(`CLAMP ${k} ${payloadObj[k]} -> ${CONFIG.maxOutputCap} (model=${candidate})`);
        payloadObj[k] = CONFIG.maxOutputCap;
      }
    }
    // floor implausibly small output budgets on models that force thinking
    // (see CONFIG.minOutputTokens note): reasoning alone would eat the budget
    // and the turn would die client-side on a contentless truncated stream
    if (CONFIG.minOutputTokensModels.includes(candidate)) {
      for (const k of ['max_tokens', 'max_completion_tokens']) {
        const v = payloadObj[k];
        if (typeof v === 'number' && v > 0 && v < CONFIG.minOutputTokens) {
          log(`FLOOR ${k} ${v} -> ${CONFIG.minOutputTokens} (model=${candidate}; thinking cannot be disabled)`);
          payloadObj[k] = CONFIG.minOutputTokens;
        }
      }
    }
    const payload = Buffer.from(JSON.stringify(payloadObj));
    const req = https.request(
      {
        host: CONFIG.upstream.host,
        port: CONFIG.upstream.port,
        method: 'POST',
        path: '/v1/chat/completions',
        agent: upstreamAgent,
        headers: {
          'content-type': 'application/json',
          accept: clientReq.headers['accept'] || 'application/json',
          authorization: clientReq.headers['authorization'] || '',
          'content-length': payload.length,
        },
      },
      (res) => {
        // 2026-12-09: req.setTimeout() is INACTIVITY-based and stays armed for
        // the whole request, so a 20s header budget also killed live streams 20s
        // in ("STREAM-ERR ... aborted", surfacing as a truncated answer plus a
        // client-side idle timeout). Disarm it the moment headers arrive; the
        // body is then bounded by firstByteTimeoutMs / streamIdleMs instead.
        req.setTimeout(0);
        resolve(res);
      },
    );
    activeRef.upstream = req;
    req.setTimeout(CONFIG.headerTimeoutMs, () => {
      const e = new Error('upstream header timeout');
      e.code = 'UPSTREAM_HEADER_TIMEOUT';
      req.destroy(e);
    });
    req.on('error', reject);
    req.end(payload);
  });
}

function firstChunk(res, timeoutMs) {
  return new Promise((resolve) => {
    let done = false;
    const t = setTimeout(() => finish(null), Math.max(1000, timeoutMs));
    const onData = (c) => finish(c);
    function finish(v) {
      if (done) return;
      done = true;
      clearTimeout(t);
      res.removeListener('data', onData);
      resolve(v);
    }
    res.once('data', onData);
  });
}

function readAll(res, timeoutMs) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    const t = setTimeout(() => {
      const e = new Error('upstream body timeout');
      e.code = 'UPSTREAM_BODY_TIMEOUT';
      res.destroy(e);
    }, Math.max(1000, timeoutMs));
    res.on('data', (c) => chunks.push(c));
    res.on('end', () => { clearTimeout(t); resolve(Buffer.concat(chunks)); });
    res.on('error', (e) => { clearTimeout(t); reject(e); });
  });
}

function noteQueueWait(res, model) {
  const raw = res.headers['llm_provider-x-llm-d-flow-queue-duration-ms'];
  const ms = raw == null ? -1 : Number(String(Array.isArray(raw) ? raw[0] : raw));
  if (Number.isFinite(ms) && ms >= CONFIG.hotQueueMs) {
    markCool(model, CONFIG.hotCoolMs);
    log(`HOT ${model} queue_ms=${ms} -> cooldown ${CONFIG.hotCoolMs / 1000}s`);
  }
  return ms;
}

const HEADER_KEEP = [
  'content-type', 'x-litellm-call-id', 'x-litellm-model-name', 'x-litellm-model-group',
  'x-litellm-response-duration-ms', 'request-id', 'x-request-id',
];
function sendHeaders(clientRes, upstreamRes, status, extra) {
  const h = {};
  for (const k of HEADER_KEEP) {
    if (upstreamRes && upstreamRes.headers[k]) h[k] = upstreamRes.headers[k];
  }
  Object.assign(h, extra || {});
  clientRes.writeHead(status, h);
}

// ---------- SSE keepalive ----------
// Keep a client stream alive through a silent span. DSH's pi-ai watchdog arms a
// 5-minute timer per outstanding read of the ADAPTER's iterator, and the OpenAI
// SSE decoder drops comment lines without yielding - so an SSE comment keeps
// the socket warm but NOT the watchdog. The keepalive therefore writes a real
// chat.completion.chunk whose delta is empty and whose finish_reason is null:
// the decoder parses it, yields it, the adapter sees a valid chunk with no
// content and re-arms its watchdog, and no client-visible text changes.
function startKeepalive(clientRes, tag, model, rid) {
  let pings = 0;
  let timer = null;
  const beatChunk = () => ({
    id: 'chatcmpl-proxy-keepalive-' + rid,
    object: 'chat.completion.chunk',
    created: Math.floor(Date.now() / 1000),
    model,
    choices: [{ index: 0, delta: {}, finish_reason: null }],
  });
  const stop = () => {
    if (timer !== null) { clearTimeout(timer); timer = null; }
  };
  const arm = () => {
    stop();
    if (clientRes.destroyed || clientRes.writableEnded) return;
    timer = setTimeout(() => {
      timer = null;
      if (clientRes.destroyed || clientRes.writableEnded) return;
      try {
        clientRes.write('data: ' + JSON.stringify(beatChunk()) + '\n\n');
        if (pings++ === 0) log(`KEEPALIVE ${tag} empty-delta heartbeat every ${CONFIG.sseKeepaliveMs}ms while silent`);
      } catch {
        return;
      }
      arm();
    }, CONFIG.sseKeepaliveMs);
    if (typeof timer.unref === 'function') timer.unref();
  };
  arm();
  return {
    beat: arm,
    stop,
    pings: () => pings,
  };
}

// ---------- SSE model rewrite + bogus-length auto-continue ----------
// ---------- SSE framing ----------
// Merge the MULTIPLE `data:` lines of ONE SSE event into a single data line.
// Per the SSE spec a `data:` event may span several lines (joined with "\n"),
// but an OpenAI-style JSON chunk cannot survive that join, so it has to be
// collapsed before anything is re-serialized with blank-line separators.
// See CONFIG.sseJoinMultiLineEvents for the bug this fixes.
function joinSSEEventLines(lines) {
  const dataIdx = [];
  for (let i = 0; i < lines.length; i++) if (lines[i].startsWith('data:')) dataIdx.push(i);
  if (dataIdx.length <= 1) return lines;
  const parts = dataIdx.map((i) => lines[i].slice(5).replace(/^ /, ''));
  const out = [];
  for (let i = 0; i < lines.length; i++) if (!lines[i].startsWith('data:')) out.push(lines[i]);
  out.push('data: ' + parts.filter((p) => p !== '').join('\n'));
  return out;
}

// Buffer a text chunk into complete SSE LINES. A line only exists once its
// terminating newline arrived: mid-chunk forwarders that split on a bare "\n"
// tear "[DONE]" away from the line before it (see sseJoinMultiLineEvents).
// "\r\n" is normalised to a plain line break even when a chunk boundary falls
// between the CR and the LF (the LF-only search below would otherwise never see
// the CR and the NEXT chunk's short line would be mistaken for the blank line).
function createSSELineBuffer() {
  return {
    buf: '',
    push(text, out) {
      this.buf += text;
      let idx;
      while ((idx = this.buf.indexOf('\n')) >= 0) {
        out.push(this.buf.slice(0, idx).replace(/\r$/, ''));
        this.buf = this.buf.slice(idx + 1);
      }
      // trailing lone CR: hold it back, a following LF must not become a LF-only
      // match that swallows it (the line is complete either way)
      if (this.buf.endsWith('\r')) { out.push(this.buf.slice(0, -1)); this.buf = ''; }
    },
    flush(out) {
      if (this.buf !== '') { out.push(this.buf.replace(/\r$/, '')); this.buf = ''; }
    },
  };
}

// One complete SSE event (the lines up to a blank line) -> client bytes.
// Each rewritten data line is followed by a BLANK line so the client's SSE
// parser sees one event per chunk. An empty data payload ("data:" with nothing
// after it) is dropped: the parser trims it and JSON.parse('') would throw.
function sseEventToWire(lines, requested) {
  if (!lines.length) return '';
  const joined = CONFIG.sseJoinMultiLineEvents ? joinSSEEventLines(lines) : lines;
  let out = '';
  for (const line of joined) {
    if (line === 'data:' || line === 'data: ') continue;
    out += rewriteLine(line, requested) + '\n\n';
  }
  return out;
}

// Rewrite the opening chunk of a spliced continuation: drop delta.role so the
// client never sees a second assistant-role declaration inside one stream, and
// keep the requested model id. Lines that carry no role pass through untouched.
function stripRoleFromChunk(buf, requested) {
  const text = Buffer.isBuffer(buf) ? buf.toString('utf8') : String(buf);
  const lines = createSSELineBuffer();
  const out = [];
  lines.push(text, out);
  lines.flush(out);
  const kept = out.map((line) => {
    if (!line.startsWith('data:')) return line;
    const payload = line.slice(5).trim();
    if (!payload || payload === '[DONE]' || payload[0] !== '{') return line;
    let j;
    try { j = JSON.parse(payload); } catch { return line; }
    if (!j || !Array.isArray(j.choices)) return line;
    let touched = false;
    for (const ch of j.choices) {
      if (ch && ch.delta && 'role' in ch.delta) { delete ch.delta.role; touched = true; }
    }
    if (!touched) return line;
    if (j.model) j.model = requested;
    // an empty delta with no finish reason carries no information
    if (j.choices.length && j.choices[0] && !j.choices[0].finish_reason &&
        j.choices[0].delta && Object.keys(j.choices[0].delta).length === 0 &&
        !j.usage) return '';
    return 'data: ' + JSON.stringify(j);
  }).filter((line) => line !== '');
  return kept.map((line) => line + '\n\n').join('');
}

function rewriteLine(line, requested) {
  if (!line.startsWith('data:')) return line;
  const payload = line.slice(5).trim();
  if (!payload || payload === '[DONE]' || payload[0] !== '{') return line;
  try {
    const j = JSON.parse(payload);
    if (j && 'model' in j && j.model !== requested) {
      j.model = requested;
      return 'data: ' + JSON.stringify(j);
    }
    return line;
  } catch { return line; }
}

// Consume one upstream SSE segment: forward content deltas live (model field
// rewritten), accumulate the partial assistant text into `acc`, and hold
// finish/usage/[DONE] back. Resolves once the segment's HTTP body ends with
// { finish, usage, sawDone, reasoningChars, contentChars, hadToolCalls,
// finishLine } so the caller can decide to continue or finalize.
//
// Lines are grouped into SSE EVENTS before forwarding. The upstream may emit the
// last data line and "data: [DONE]" in one chunk with no blank line between
// them; forwarding them as separate single-line events that share a terminator
// made the OpenAI SDK parse both as ONE event (see sseJoinMultiLineEvents).
function consumeSegment(res, requested, rid, segment, clientRes, acc, suppressRole) {
  return new Promise((resolve, reject) => {
    const lb = createSSELineBuffer();
    let eventLines = [];             // complete lines of the event in progress
    let finish = null, finishLine = null, usage = null, usageLine = null, sawDone = false;
    let reasoningChars = 0, contentChars = 0, hadToolCalls = false;
    function processDataLine(line) {
      const payload = line.slice(5).trim();
      if (!payload) return;                       // empty data line: nothing to forward
      if (payload === '[DONE]') { sawDone = true; return; }
      if (payload[0] !== '{') { clientRes.write(line + '\n\n'); return; }
      // peek at the JSON for finish/usage/delta accounting
      let j = null;
      try { j = JSON.parse(payload); } catch { j = null; }
      const choice = j && Array.isArray(j.choices) ? j.choices[0] : undefined;
      const delta = choice && choice.delta;
      if (delta) {
        if (delta.reasoning_content) { acc.reasoning += delta.reasoning_content; reasoningChars += delta.reasoning_content.length; }
        if (delta.content) { acc.content += delta.content; contentChars += delta.content.length; }
        if (delta.tool_calls) hadToolCalls = true;
      }
      const fr = choice ? choice.finish_reason : undefined;
      if (fr) {
        finish = fr;
        finishLine = rewriteLine(line, requested);
        if (fr === 'length') {
          log(`TRUNC rid=${rid} seg=${segment} requested=${requested} finish_reason=length`);
        }
        return; // hold the finish chunk back
      }
      if (j && j.usage && (!j.choices || j.choices.length === 0)) {
        usage = j.usage; usageLine = rewriteLine(line, requested);
        return; // hold the usage chunk back (forward only the final segment's)
      }
      // A continuation's first chunk opens with delta.role and a fresh index:
      // splicing it into the live stream re-declares the assistant role
      // mid-stream, which clients reject as malformed JSON. Strip role only.
      if (suppressRole && j && Array.isArray(j.choices)) {
        let touched = false;
        for (const ch of j.choices) {
          if (ch && ch.delta && 'role' in ch.delta) { delete ch.delta.role; touched = true; }
        }
        if (touched) {
          if (j.model) j.model = requested;
          if (Object.keys(j.choices[0].delta || {}).length === 0 && !j.choices[0].finish_reason) return;
          clientRes.write('data: ' + JSON.stringify(j) + '\n\n');
          return;
        }
      }
      clientRes.write(line + '\n\n');
    }
    function handleLine(line) {
      if (line === '') {                          // blank line closes the event
        if (eventLines.length) { const ev = eventLines; eventLines = []; handleEvent(ev); }
        return;
      }
      eventLines.push(line);
    }
    function handleEvent(lines) {
      const dataLines = [];
      const otherLines = [];
      for (const line of lines) (line.startsWith('data:') ? dataLines : otherLines).push(line);
      if (!dataLines.length) { for (const line of otherLines) clientRes.write(line + '\n\n'); return; }
      if (dataLines.length === 1) { processDataLine(dataLines[0]); return; }
      // MULTIPLE data lines in one event. Upstreams disagree on what that means:
      //  - a JSON chunk split over several lines must be re-joined (spec-legal
      //    SSE, but JSON cannot survive the "\n" join);
      //  - two COMPLETE JSON chunks (gateway sends the finish line + "data:
      //    [DONE]" with a bare "\n" and no blank line) are two events glued
      //    together and must be split apart - joining them is what made the
      //    client die with "Unexpected non-whitespace character after JSON".
      const payloads = dataLines.map((l) => l.slice(5).replace(/^ /, '')).filter((p) => p !== '');
      const chunks = payloads.map((p) => { try { JSON.parse(p); return true; } catch { return false; } });
      const doneIdx = payloads.findIndex((p) => p === '[DONE]');
      if (payloads.length > 1 && chunks.every((ok, i) => ok || i === doneIdx)) {
        log(`SSE-SPLIT rid=${rid} seg=${segment} ${payloads.length} glued events in one block`);
        for (let i = 0; i < payloads.length; i++) {
          processDataLine(payloads[i] === '[DONE]' ? 'data: [DONE]' : 'data: ' + payloads[i]);
        }
        return;
      }
      log(`SSE-JOIN rid=${rid} seg=${segment} ${dataLines.length} data lines in one event`);
      processDataLine('data: ' + payloads.join('\n'));
    }
    res.on('data', (c) => {
      const lines = [];
      lb.push(c.toString('utf8'), lines);
      for (const line of lines) handleLine(line);
    });
    res.on('end', () => {
      const lines = [];
      lb.flush(lines);
      for (const line of lines) handleLine(line);
      // trailing lines with NO blank-line terminator still form one final event
      // (upstreams close a body right after the last data line all the time)
      if (eventLines.length) { const ev = eventLines; eventLines = []; handleEvent(ev); }
      // [DONE] may carry no line of its own: the gateway also emits "data:
      // [DONE]" glued to the finish line in ONE chunk separated by a bare "\n"
      // (no blank line), which per the SSE spec makes it a continuation of the
      // same event. Such a tail only surfaces once the event is split.
      if (finishLine) {
        const pl = finishLine.slice(5).trim();
        const m = /\n\s*\[DONE\]\s*$/.exec(pl);
        if (m) {
          finishLine = finishLine.slice(0, finishLine.length - m[0].length);
          sawDone = true;
          log(`SSE-DONE-EMBEDDED rid=${rid} seg=${segment} (split "data: [DONE]" out of the finish event)`);
        }
      }
      resolve({ finish, finishLine, usage, usageLine, sawDone, reasoningChars, contentChars, hadToolCalls });
    });
    res.on('error', (e) => {
      // upstream died mid-segment; keep what we forwarded (current behavior for
      // dead streams is an unterminated SSE - do not fabricate a finish here)
      reject(e);
    });
    if (segment > 1) log(`CONTINUE rid=${rid} seg=${segment} upstream connected`);
  });
}

// Streaming path with bogus-length auto-continue. The caller has already sent
// headers + the first chunk of `firstRes`. Returns the number of continuations.
async function streamWithAutoContinue(opts) {
  const { body, firstRes, firstChunkData, cand, clientRes, requested, rid, activeRef, authHeaders } = opts;
  const maxSegments = CONFIG.autoContinue ? CONFIG.autoContinueMaxSegments : 1;
  const budgetRaw = body.max_completion_tokens ?? body.max_tokens;
  const budget = typeof budgetRaw === 'number' && budgetRaw > 0 && budgetRaw <= CONFIG.maxOutputCap
    ? budgetRaw : CONFIG.maxOutputCap;
  let emittedTokens = 0;      // completion tokens summed across segments
  let totalCompletion = 0;    // gateway-reported completion tokens across segments
  let acc = { content: '', reasoning: '', hadToolCalls: false };
  let continuations = 0;
  let currentRes = firstRes;

  const writeHeld = (seg) => {
    if (seg.finishLine) clientRes.write(seg.finishLine + '\n\n');
    // when continuations ran, report the SUMMED completion tokens so DSH's
    // usage accounting stays honest for the whole (spliced) answer
    let usageLine = seg.usageLine;
    if (usageLine && continuations > 0 && seg.usage && typeof seg.usage.completion_tokens === 'number') {
      try {
        const j = JSON.parse(usageLine.slice(5).trim());
        if (j && j.usage) {
          j.usage.completion_tokens = totalCompletion;
          if (typeof j.usage.total_tokens === 'number') {
            j.usage.total_tokens = j.usage.prompt_tokens != null
              ? j.usage.prompt_tokens + totalCompletion
              : j.usage.total_tokens;
          }
          usageLine = 'data: ' + JSON.stringify(j);
        }
      } catch {}
    }
    if (usageLine) clientRes.write(usageLine + '\n\n');
    if (seg.sawDone) clientRes.write('data: [DONE]\n\n');
  };

  // Account for the deltas inside the raw first chunk the caller already wrote
  // to the client (it is forwarded as-is, so it must stay a self-contained SSE
  // event: a chunk cut mid-line would glue onto the next forwarded line).
  const accountFirstChunk = (data) => {
    try {
      const lines = [];
      const lb = createSSELineBuffer();
      lb.push(data.toString('utf8'), lines);
      lb.flush(lines);
      for (const line of lines) {
        if (!line.startsWith('data:')) continue;
        const p = line.slice(5).trim();
        if (!p || p === '[DONE]' || p[0] !== '{') continue;
        let j = null;
        try { j = JSON.parse(p); } catch { continue; }
        const d = j && j.choices && j.choices[0] && j.choices[0].delta;
        if (d) {
          if (d.reasoning_content) acc.reasoning += d.reasoning_content;
          if (d.content) acc.content += d.content;
          if (d.tool_calls) acc.hadToolCalls = true;
        }
      }
    } catch {}
  };

  let segIndex = 0;
  for (;;) {
    segIndex++;
    const res = currentRes;
    if (segIndex === 1 && firstChunkData) accountFirstChunk(firstChunkData);
    let seg;
    try {
      seg = await consumeSegment(res, requested, rid, segIndex, clientRes, acc, segIndex > 1);
    } catch (e) {
      log(`STREAM-ERR rid=${rid} seg=${segIndex}: ${e && e.message || e}`);
      return continuations; // dead stream: client keeps what it got (previous behavior)
    }
    acc.hadToolCalls = acc.hadToolCalls || seg.hadToolCalls;
    if (seg.usage && typeof seg.usage.completion_tokens === 'number') {
      emittedTokens += seg.usage.completion_tokens;
      totalCompletion += seg.usage.completion_tokens;
    } else {
      const est = Math.ceil((seg.reasoningChars + seg.contentChars) / 4);
      emittedTokens += est;
      totalCompletion += est;
    }
    const budgetLeft = budget - emittedTokens;
    const canContinue = CONFIG.autoContinue &&
      segIndex < maxSegments &&
      !acc.hadToolCalls &&
      seg.finish === 'length' &&
      (CONFIG.forceContinueTest || budgetLeft >= CONFIG.autoContinueMinBudgetLeft);
    if (!canContinue) {
      if (seg.finish === 'length' && CONFIG.autoContinue && segIndex < maxSegments && !acc.hadToolCalls) {
        log(`TRUNC-KEEP rid=${rid} seg=${segIndex} budget_left=${budgetLeft} < ${CONFIG.autoContinueMinBudgetLeft} (forwarded as-is)`);
      }
      // A stream cut at the budget with no visible content is not a usable
      // response: the client's parser dies on the truncated payload and burns
      // its whole retry budget on the same doomed request. Close it cleanly.
      if (CONFIG.safeTruncatedFinish && seg.finish === 'length' && !acc.hadToolCalls && acc.content.length === 0) {
        log(`TRUNC-SAFE rid=${rid} seg=${segIndex} finish_reason=length content=0 reasoning=${acc.reasoning.length} (closing stream as empty text)`);
        clientRes.write('data: ' + JSON.stringify({
          id: 'chatcmpl-proxy-empty',
          object: 'chat.completion.chunk',
          created: Math.floor(Date.now() / 1000),
          model: requested,
          choices: [{ index: 0, delta: { role: 'assistant', content: '' }, finish_reason: null }],
        }) + '\n\n');
        clientRes.write('data: ' + JSON.stringify({
          id: 'chatcmpl-proxy-empty',
          object: 'chat.completion.chunk',
          created: Math.floor(Date.now() / 1000),
          model: requested,
          choices: [{ index: 0, delta: {}, finish_reason: 'stop' }],
        }) + '\n\n');
        if (seg.usageLine) clientRes.write(seg.usageLine + '\n');
        clientRes.write('data: [DONE]\n\n');
        return continuations;
      }
      writeHeld(seg);
      return continuations;
    }
    // bogus length cut: continue with the same shape DSH's manual continue sends
    continuations++;
    log(`CONTINUE rid=${rid} seg=${segIndex + 1} reason=bogus-length emitted_tokens=${emittedTokens} budget_left=${budgetLeft}`);
    const assistantPartial = { role: 'assistant', content: acc.content.length > 0 ? acc.content : null };
    if (acc.reasoning.length > 0) assistantPartial.reasoning_content = acc.reasoning;
    const contBody = {
      ...body,
      messages: [...body.messages, assistantPartial, { role: 'user', content: '继续' }],
    };
    try {
      const authStub = { headers: authHeaders };
      const nextRes = await upstreamChat(contBody, cand, authStub, activeRef);
      if (nextRes.statusCode !== 200) {
        try { await readAll(nextRes, 5000); } catch {}
        log(`CONTINUE-FAIL rid=${rid} seg=${segIndex + 1} http=${nextRes.statusCode} (forwarding held length finish)`);
        writeHeld(seg);
        return continuations;
      }
      // The keepalive is already running from the outer streaming path; the
      // follow-up request's prefill can exceed the client's idle budget, so the
      // silent window here must stay covered by SSE comments.
      const first = await firstChunk(nextRes, CONFIG.firstByteTimeoutMs);
      if (!first) {
        nextRes.destroy();
        log(`CONTINUE-FAIL rid=${rid} seg=${segIndex + 1} first-byte timeout (forwarding held length finish)`);
        writeHeld(seg);
        return continuations;
      }
      nextRes.setTimeout(CONFIG.streamIdleMs, () => nextRes.destroy(new Error('mid-stream idle timeout')));
      // continuation deltas append seamlessly into the same client stream; the
      // segment's opening chunk re-declares delta.role, which a client mid-stream
      // rejects, so rewrite it role-free before splicing
      clientRes.write(stripRoleFromChunk(first, requested));
      currentRes = nextRes;
      continue;
    } catch (e) {
      log(`CONTINUE-FAIL rid=${rid} seg=${segIndex + 1}: ${e && e.code || e && e.message || e} (forwarding held length finish)`);
      writeHeld(seg);
      return continuations;
    }
  }
}

function sseRewriteStream(requested, rid) {
  // legacy simple pass-through kept for non-auto-continue fallbacks
  const lb = createSSELineBuffer();
  let eventLines = [];
  const emit = (lines) => sseEventToWire(lines, requested);
  return new Transform({
    transform(chunk, enc, cb) {
      const lines = [];
      lb.push(chunk.toString('utf8'), lines);
      let out = '';
      for (const line of lines) {
        if (line === '') {
          if (eventLines.length) { out += emit(eventLines); eventLines = []; }
          continue;
        }
        eventLines.push(line);
      }
      cb(null, out);
    },
    flush(cb) {
      const lines = [];
      lb.flush(lines);
      let out = '';
      for (const line of lines) {
        if (line === '') { if (eventLines.length) { out += emit(eventLines); eventLines = []; } continue; }
        eventLines.push(line);
      }
      if (eventLines.length) { out += emit(eventLines); eventLines = []; }
      cb(null, out);
    },
  });
}

// ---------- chat completions with failover + polling ----------
async function handleChat(clientReq, clientRes) {
  const chunks = [];
  for await (const c of clientReq) chunks.push(c);
  let body;
  try {
    body = JSON.parse(Buffer.concat(chunks).toString('utf8'));
  } catch {
    clientRes.writeHead(400, { 'content-type': 'application/json' });
    clientRes.end('{"error":{"message":"invalid json body"}}');
    return;
  }
  const requested = body.model || 'glm-5.3-flash';
  const streaming = body.stream === true;
  const activeRef = {};
  // NOTE: req 'close' fires as soon as the body is consumed (Node >=16), so watch
  // the response stream instead: premature close = client actually disconnected.
  clientRes.on('close', () => {
    if (!clientRes.writableEnded && activeRef.upstream) activeRef.upstream.destroy();
  });

  const needsVision = requestHasMultimodal(body);
  const rid = Math.random().toString(36).slice(2, 8);
  // image request: never fail over to a text-only model (glm-5.3 400s on images)
  const pickCandidates = () => {
    const list = candidatesFor(requested);
    if (!needsVision) return list;
    const vis = list.filter((m) => CONFIG.visionModels.includes(m));
    return vis.length ? vis : [...CONFIG.visionModels];
  };
  log(`req rid=${rid} requested=${requested} stream=${streaming} vision=${needsVision ? 1 : 0} bytes=${Buffer.concat(chunks).length} mt=${body.max_tokens ?? '-'} mct=${body.max_completion_tokens ?? '-'} te=${body.temperature ?? '-'} re=${body.reasoning_effort ?? '-'} candidates=[${pickCandidates().join(' -> ')}]`);
  const failures = [];
  // 2026-12-07: one transient failure of the whole chain is no longer final -
  // poll the chain (pickCandidates re-sorts by cooldown each round) with
  // retryPollMs pauses until pollBudgetMs is used up, only then answer 502.
  const pollDeadline = Date.now() + CONFIG.pollBudgetMs;
  let round = 0;

  for (;;) {
    round++;
    const candidates = pickCandidates();
    if (round > 1) log(`POLL requested=${requested} round=${round} left_ms=${pollDeadline - Date.now()} candidates=[${candidates.join(' -> ')}]`);

    for (const cand of candidates) {
      if (clientRes.destroyed || clientRes.writableEnded) { log('client gone, abort'); return; }
      const started = Date.now();
      try {
        const res = await upstreamChat(body, cand, clientReq, activeRef);
        const status = res.statusCode;
        if (status === 200) {
          if (streaming) {
            const first = await firstChunk(res, CONFIG.firstByteTimeoutMs - (Date.now() - started));
            if (!first) {
              res.destroy();
              markCool(cand, CONFIG.failCoolMs);
              failures.push(`${cand}: first-byte timeout`);
              log(`FAIL ${cand} first-byte timeout after ${Date.now() - started}ms round=${round}`);
              continue;
            }
            const qms = noteQueueWait(res, cand);
            res.setTimeout(CONFIG.streamIdleMs, () => res.destroy(new Error('mid-stream idle timeout')));
            sendHeaders(clientRes, res, 200, {
              'x-served-by': cand,
              'x-requested-model': requested,
              'cache-control': 'no-cache',
            });
            // headers are out: keep the client stream alive through any silent
            // span (silent upstream, or the continue-splice below) so a client
            // idle watchdog cannot kill a turn the proxy is still serving
            const ka = startKeepalive(clientRes, `rid=${rid}`, requested, rid);
            try {
            // Forward the first chunk only when it ends on a line boundary: a raw
            // chunk cut inside a data line would glue onto the next forwarded line
            // and the client would see one unparseable SSE event.
            const firstText = first.toString('utf8');
            if (firstText === '' || firstText.endsWith('\n')) clientRes.write(first);
            else log(`HELD-FIRST rid=${rid} first chunk ends mid-line (${first.length}B; re-emitted by the segment reader)`);
            const continued = await streamWithAutoContinue({
              body, firstRes: res, firstChunkData: first, cand, clientRes, requested, rid, activeRef,
              authHeaders: {
                authorization: clientReq.headers['authorization'] || '',
                accept: clientReq.headers['accept'] || 'application/json',
              },
            });
            log(`served-by=${cand} rid=${rid} requested=${requested} stream=200 total_ms=${Date.now() - started} queue_ms=${qms} round=${round} continuations=${continued} keepalive_pings=${ka.pings()}`);
            } finally {
              ka.stop();
            }
            // The stream is finished: terminate the response. Without this the
            // client socket stays open with every byte already delivered, and a
            // client-side idle watchdog fires on an answer that actually
            // completed (2026-12-09: "[DONE] received yet the turn still ended
            // with a 300s pi-ai idle timeout").
            if (!clientRes.writableEnded) clientRes.end();
            return;
          } else {
            const full = await readAll(res, CONFIG.nonStreamTimeoutMs - (Date.now() - started));
            const qms = noteQueueWait(res, cand);
            let out = full;
            try {
              const j = JSON.parse(full.toString('utf8'));
              if (j && 'model' in j && j.model !== requested) { j.model = requested; out = Buffer.from(JSON.stringify(j)); }
            } catch {}
            sendHeaders(clientRes, res, 200, {
              'x-served-by': cand,
              'x-requested-model': requested,
              'content-length': String(out.length),
            });
            clientRes.end(out);
            log(`served-by=${cand} rid=${rid} requested=${requested} json=200 total_ms=${Date.now() - started} queue_ms=${qms} round=${round}`);
            return;
          }
        }
        // non-200
        let errBody = Buffer.alloc(0);
        try { errBody = await readAll(res, 5000); } catch {}
        const knownModel = Object.prototype.hasOwnProperty.call(CONFIG.chain, requested);
        const transient = status === 408 || status === 429 || status === 403 || status === 404 ||
          status >= 500 || (status === 400 && !knownModel); // unknown/forbidden model -> try fallbacks
        if (transient) {
          markCool(cand, CONFIG.failCoolMs);
          failures.push(`${cand}: http ${status}`);
          log(`FAIL ${cand} http=${status} after ${Date.now() - started}ms round=${round}`);
          continue;
        }
        // client error (400/401/...) - failover will not help, forward as-is,
        // except context overflow: rewrite the gateway's cryptic JSON into an
        // explicit hint - retries/"继续" cannot fix an over-limit conversation
        // (context only grows), a new session is the only way out. NOTE: the
        // gateway embeds the detail JSON as an escaped string (\"type\": ...),
        // so matching and number extraction must tolerate escaped quotes.
        const rawErr = errBody.toString('utf8');
        const overCtx = rawErr.includes('context_length') ||
          /context length|prompt is too long|too many tokens/i.test(rawErr);
        if (overCtx) {
          const lim = (rawErr.match(/limit\\?"\s*:\s*(\d+)/) || [])[1] || '?';
          const act = (rawErr.match(/actual\\?"\s*:\s*(\d+)/) || [])[1] || '?';
          log(`PASS ${cand} http=${status} context_length limit=${lim} actual=${act} (forwarded with new-session hint)`);
          const hint = {
            message: `会话上下文已超过模型上限 (limit=${lim} tokens, actual=${act} tokens)。此错误无法通过重试/"继续"恢复——每次重试上下文只会更大；请新开会话接续（工作区 progress/progress.md 保存了最新快照，可让新会话先读它）。上游细节: ${rawErr.slice(0, 400)}`,
            type: 'Bad Request',
            param: null,
            code: '400',
          };
          const out = Buffer.from(JSON.stringify(hint));
          sendHeaders(clientRes, res, status, { 'x-served-by': cand, 'content-length': String(out.length) });
          clientRes.end(out);
          return;
        }
        log(`PASS ${cand} http=${status} (client error, forwarded)`);
        sendHeaders(clientRes, res, status, { 'x-served-by': cand, 'content-length': String(errBody.length) });
        clientRes.end(errBody);
        return;
      } catch (e) {
        const code = e && e.code ? e.code : e && e.message ? e.message : 'unknown';
        markCool(cand, CONFIG.failCoolMs);
        failures.push(`${cand}: ${code}`);
        log(`FAIL ${cand} ${code} after ${Date.now() - started}ms round=${round}`);
      }
    }

    // every candidate failed transiently this round -> keep polling the chain
    if (clientRes.destroyed || clientRes.writableEnded) { log('client gone, abort'); return; }
    if (Date.now() >= pollDeadline) break;
    const waitMs = Math.min(CONFIG.retryPollMs, pollDeadline - Date.now());
    log(`POLL requested=${requested} round=${round} all candidates failed; retry in ${waitMs}ms (left_ms=${pollDeadline - Date.now()})`);
    await new Promise((resolve) => setTimeout(resolve, waitMs));
  }

  log(`ALL FAILED requested=${requested}${needsVision ? ' (vision)' : ''} rounds=${round} budget=${CONFIG.pollBudgetMs / 1000}s: ${failures.join('; ')}`);
  clientRes.writeHead(502, { 'content-type': 'application/json' });
  clientRes.end(JSON.stringify({ error: {
    message: needsVision
      ? `all vision-capable models failed for image request after ${round} polling round(s) in ${CONFIG.pollBudgetMs / 1000}s (tried: ${pickCandidates().join(', ')})`
      : `all candidate models failed after ${round} polling round(s) in ${CONFIG.pollBudgetMs / 1000}s`,
    detail: failures.slice(-12), // last attempts only - keep the 502 body readable
  } }));
}

// ---------- simple passthrough (GET /v1/models etc.) ----------
function handlePassthrough(clientReq, clientRes) {
  const opts = {
    host: CONFIG.upstream.host,
    port: CONFIG.upstream.port,
    method: clientReq.method,
    path: clientReq.url,
    agent: upstreamAgent,
    headers: { ...clientReq.headers, host: CONFIG.upstream.host },
  };
  delete opts.headers['content-length'];
  const up = https.request(opts, (res) => {
    const h = { ...res.headers };
    delete h['transfer-encoding'];
    clientRes.writeHead(res.statusCode || 502, h);
    res.pipe(clientRes);
  });
  clientRes.on('close', () => { if (!clientRes.writableEnded) up.destroy(); });
  up.setTimeout(CONFIG.headerTimeoutMs, () => up.destroy(new Error('passthrough timeout')));
  up.on('error', (e) => {
    if (!clientRes.headersSent) {
      clientRes.writeHead(502, { 'content-type': 'application/json' });
      clientRes.end(JSON.stringify({ error: { message: 'upstream error: ' + (e.code || e.message) } }));
    } else clientRes.destroy();
  });
  clientReq.pipe(up);
}

// ---------- server ----------
const server = http.createServer((clientReq, clientRes) => {
  try {
    if (clientReq.url === '/health') {
      const now = Date.now();
      const cooldowns = {};
      for (const [k, v] of cool) if (v > now) cooldowns[k] = Math.round((v - now) / 1000);
      clientRes.writeHead(200, { 'content-type': 'application/json' });
      clientRes.end(JSON.stringify({
        ok: true,
        pid: process.pid,
        upstream: `${CONFIG.upstream.host}:${CONFIG.upstream.port}`,
        cooldownSec: cooldowns,
        uptimeSec: Math.round(process.uptime()),
      }));
      return;
    }
    if (clientReq.method === 'POST' && clientReq.url === '/v1/chat/completions') {
      handleChat(clientReq, clientRes).catch((e) => {
        log('handleChat error: ' + (e && e.stack || e));
        if (!clientRes.headersSent) {
          clientRes.writeHead(500, { 'content-type': 'application/json' });
          clientRes.end(JSON.stringify({ error: { message: 'proxy internal error' } }));
        } else clientRes.destroy();
      });
      return;
    }
    if (clientReq.url.startsWith('/v1/')) { handlePassthrough(clientReq, clientRes); return; }
    clientRes.writeHead(404, { 'content-type': 'application/json' });
    clientRes.end('{"error":{"message":"not found"}}');
  } catch (e) {
    log('handler error: ' + (e && e.stack || e));
    if (!clientRes.headersSent) clientRes.writeHead(500).end();
    else clientRes.destroy();
  }
});
server.on('error', (e) => {
  if (e.code === 'EADDRINUSE') { log('port in use - another instance running, exit'); process.exit(0); }
  log('server error: ' + (e && e.stack || e));
});
server.listen(CONFIG.port, CONFIG.host, () => log(`listening on http://${CONFIG.host}:${CONFIG.port}`));
