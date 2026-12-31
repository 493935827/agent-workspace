#!/usr/bin/env node
// Direct-HTTP innostar file send: no browser, no sleeps, session cached on disk.
// Usage: node send-fast.mjs --file <path> [--description <text>] [--zones 安全桌面,开发网] [--json]
import crypto from 'node:crypto';
import fs from 'node:fs';
import https from 'node:https';
import os from 'node:os';
import path from 'node:path';
import zlib from 'node:zlib';

const BASE = 'https://172.16.15.88';
const PONG = 'PONG';
const CACHE_DIR = path.join(process.env.LOCALAPPDATA || os.homedir(), 'innostar-file-send');
const CACHE_FILE = path.join(CACHE_DIR, 'session.json');
const SESSION_TTL_MS = 50 * 60 * 1000;
const agent = new https.Agent({ rejectUnauthorized: false, keepAlive: true, maxSockets: 16 });

const args = process.argv.slice(2);
function arg(name, def = '') {
  const i = args.indexOf(name);
  if (i < 0) return def;
  const v = args[i + 1];
  if (v === undefined || v.startsWith('--')) return def;
  return v;
}
const fileArg = arg('--file');
const checkTicket = arg('--check-ticket');
const zones = (arg('--zones', '安全桌面,开发网')).split(',').map((s) => s.trim()).filter(Boolean);
const description = arg('--description', '');
const asJson = args.includes('--json');
const debug = args.includes('--debug');
const verifyListFlag = args.includes('--verify');
const startedAt = process.hrtime.bigint();
function logDebug(msg) { if (debug) console.error(msg); }

function fail(msg) {
  console.error(msg);
  process.exit(1);
}
if (!fileArg && !checkTicket) fail('Usage: node send-fast.mjs --file <path> [--description <text>] [--zones 安全桌面,开发网] [--json]');
const filePath = fileArg ? path.resolve(fileArg) : '';
let fileStat;
if (fileArg) {
  try { fileStat = fs.statSync(filePath); } catch { fail(`file not found: ${filePath}`); }
  if (!fileStat.isFile()) fail(`not a file: ${filePath}`);
}
const fileName = fileArg ? path.basename(filePath) : '';
const finalDescription = (description || fileName).trim();

function evpKeyIv(passphrase, salt) {
  let prev = Buffer.alloc(0);
  const chunks = [];
  let total = 0;
  while (total < 48) {
    prev = crypto.createHash('md5').update(Buffer.concat([prev, Buffer.from(passphrase), salt])).digest();
    chunks.push(prev);
    total += prev.length;
  }
  const buf = Buffer.concat(chunks);
  return { key: buf.subarray(0, 32), iv: buf.subarray(32, 48) };
}
function aesEncrypt(plain, pass) {
  const salt = crypto.randomBytes(8);
  const { key, iv } = evpKeyIv(pass, salt);
  const cipher = crypto.createCipheriv('aes-256-cbc', key, iv);
  const ciphertext = Buffer.concat([cipher.update(Buffer.from(plain, 'utf8')), cipher.final()]);
  return Buffer.concat([Buffer.from('Salted__'), salt, ciphertext]).toString('base64');
}
function encryptStrings(value, pass) {
  if (Array.isArray(value)) return value.map((v) => encryptStrings(v, pass));
  if (value && typeof value === 'object') {
    const out = {};
    for (const [k, v] of Object.entries(value)) out[k] = encryptStrings(v, pass);
    return out;
  }
  return typeof value === 'string' ? aesEncrypt(value, pass) : value;
}
function stripForSign(pathname, style) {
  let p = pathname;
  if (style === 'main') {
    const idx = p.indexOf('/gapi');
    if (idx >= 0) p = p.slice(idx + 5);
  } else {
    p = p.replace(/\/(gapi|zxfile)/g, '');
  }
  return p.trim();
}
function signHeaders(method, pathname, bodyText, sessionKey, style) {
  const token = `${method.toLowerCase()}\n${stripForSign(pathname, style)}\n${bodyText}\n`;
  const md5 = crypto.createHash('md5').update(token).digest('hex');
  const t = style === 'main' ? Date.now() : Math.floor(Date.now() / 1000);
  const sig = aesEncrypt(`key=${md5}&r=${Math.random()}&t=${t}`, sessionKey);
  return { sign: sig, md5data: String(t) };
}

const jar = new Map();
function absorbCookies(headers) {
  const setCookie = headers['set-cookie'] || [];
  for (const raw of Array.isArray(setCookie) ? setCookie : [setCookie]) {
    const first = raw.split(';')[0];
    const i = first.indexOf('=');
    if (i > 0) jar.set(first.slice(0, i), first.slice(i + 1));
  }
}
function cookieHeader() {
  return [...jar.entries()].map(([k, v]) => `${k}=${v}`).join('; ');
}
function decodeBody(buf, encoding) {
  if (!encoding) return buf;
  try {
    if (encoding.includes('gzip')) return zlib.gunzipSync(buf);
    if (encoding.includes('deflate')) return zlib.inflateSync(buf);
    if (encoding.includes('br')) return zlib.brotliDecompressSync(buf);
  } catch {}
  return buf;
}
function request(method, target, { body, headers = {} } = {}) {
  return new Promise((resolve, reject) => {
    const url = new URL(target, BASE);
    let payload;
    const h = {
      'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36',
      Accept: 'application/json, text/plain, */*',
      'X-Requested-With': 'X-Requested-WithX-Requested-With',
      ...headers,
    };
    if (body !== undefined) {
      if (Buffer.isBuffer(body)) {
        payload = body;
      } else {
        payload = typeof body === 'string' ? body : JSON.stringify(body);
      }
      if (!h['Content-Type']) h['Content-Type'] = 'application/json;charset=UTF-8';
      h['Content-Length'] = Buffer.isBuffer(payload) ? payload.length : Buffer.byteLength(payload);
    }
    const cookie = cookieHeader();
    if (cookie && !h.Cookie) h.Cookie = cookie;
    const req = https.request({
      hostname: url.hostname,
      port: url.port || 443,
      path: url.pathname + url.search,
      method,
      headers: h,
      agent,
      rejectUnauthorized: false,
    }, (res) => {
      const chunks = [];
      res.on('data', (c) => chunks.push(c));
      res.on('end', () => {
        absorbCookies(res.headers);
        const text = decodeBody(Buffer.concat(chunks), res.headers['content-encoding']).toString('utf8');
        let json = null;
        try { json = JSON.parse(text); } catch {}
        resolve({ status: res.statusCode, headers: res.headers, text, json });
      });
    });
    req.on('error', reject);
    req.end(payload);
  });
}

async function login() {
  const rawUser = process.env.INNOSTAR_IC_USER;
  const pass = process.env.INNOSTAR_IC_PASS;
  if (!rawUser || !pass) throw new Error('缺少环境变量 INNOSTAR_IC_USER / INNOSTAR_IC_PASS');
  const domain = process.env.INNOSTAR_IC_DOMAIN || 'innostar-ic';
  const username = rawUser.includes('.') ? rawUser : `${domain}.${rawUser}`;
  jar.clear();

  const pub = await request('GET', '/gapi/publickey');
  const publicKey = pub.json?.result;
  if (!publicKey) throw new Error(`获取公钥失败: ${pub.text.slice(0, 200)}`);
  const sessionKey = String(Math.random());
  const enkey = crypto.publicEncrypt(
    { key: publicKey, padding: crypto.constants.RSA_PKCS1_PADDING },
    Buffer.from(sessionKey, 'utf8'),
  ).toString('base64');

  const syncBody = JSON.stringify({ enkey });
  const syncSig = signHeaders('POST', '/gapi/synckey', syncBody, sessionKey, 'main');
  let res = await request('POST', '/gapi/synckey', {
    body: syncBody,
    headers: {
      'isp-token-enkey': enkey,
      'Content-Type': 'application/json;charset=UTF-8',
      ...syncSig,
    },
  });
  if (res.json?.status !== true) throw new Error(`synckey 失败: ${res.text.slice(0, 200)}`);

  const loginBody = JSON.stringify({
    username: aesEncrypt(username, PONG),
    password: aesEncrypt(pass, PONG),
    captchaId: '',
    captchaValue: '',
  });
  const loginSig = signHeaders('POST', '/gapi/login', loginBody, sessionKey, 'main');
  res = await request('POST', '/gapi/login', {
    body: loginBody,
    headers: {
      'isp-token-enkey': enkey,
      'Content-Type': 'application/json;charset=UTF-8',
      ...loginSig,
    },
  });
  if (res.status !== 200 || res.json?.status !== true || !res.json?.user?.token) {
    throw new Error(`登录失败: ${res.json?.msg || res.text.slice(0, 200)}`);
  }
  const ispToken = String(res.json.user.token).split('.').pop();
  const loginName = res.json.user.loginName || username;
  const sourceZoneId = res.json.user.currentZone?.zoneId ?? 10;

  const sess = await request('GET', `/zxfile/accounts/isptlogin/?isp-token=${encodeURIComponent(ispToken)}&schema=${encodeURIComponent(BASE + '/')}`);
  if (!jar.has('sessionid')) throw new Error(`获取 Seafile 会话失败: ${sess.text.slice(0, 200)}`);
  const page = await request('GET', '/zxfile/');
  if (!jar.has('sfcsrftoken')) throw new Error(`获取 CSRF 失败: ${page.text.slice(0, 120)}`);

  return { sessionKey, enkey, ispToken, loginName, sourceZoneId, savedAt: Date.now(), expiresAt: Date.now() + SESSION_TTL_MS };
}
function sessionFromCache() {
  if (!fs.existsSync(CACHE_FILE)) return null;
  try {
    const data = JSON.parse(fs.readFileSync(CACHE_FILE, 'utf8'));
    if (!data.sessionKey || !data.enkey || !data.ispToken || !data.loginName || !data.cookies) return null;
    if (!data.expiresAt || data.expiresAt - Date.now() < 60_000) return null;
    jar.clear();
    for (const [k, v] of Object.entries(data.cookies)) jar.set(k, v);
    return data;
  } catch { return null; }
}
function saveSession(session) {
  fs.mkdirSync(CACHE_DIR, { recursive: true });
  const out = {
    version: 1,
    baseUrl: BASE,
    sessionKey: session.sessionKey,
    enkey: session.enkey,
    ispToken: session.ispToken,
    loginName: session.loginName,
    sourceZoneId: session.sourceZoneId,
    cookies: Object.fromEntries(jar.entries()),
    zones: session.zones || undefined,
    savedAt: session.savedAt,
    expiresAt: session.expiresAt,
  };
  fs.writeFileSync(CACHE_FILE, JSON.stringify(out, null, 2) + '\n', { mode: 0o600 });
}
function zxfileHeaders(session) {
  return {
    'isp-token': session.ispToken,
    'isp-token-enkey': session.enkey,
    'X-CSRFToken': jar.get('sfcsrftoken') || '',
    Referer: BASE + '/zxfile/',
  };
}
function mainHeaders(session) {
  return {
    'isp-token': session.ispToken,
    'isp-token-enkey': session.enkey,
    'X-CSRFToken': jar.get('sfcsrftoken') || '',
    Referer: BASE + '/',
  };
}
async function zxfilePost(session, endpoint, payload) {
  const encrypted = encryptStrings(payload, session.sessionKey);
  const bodyText = JSON.stringify(encrypted);
  const sig = signHeaders('POST', endpoint, bodyText, session.sessionKey, 'iframe');
  const res = await request('POST', endpoint, {
    body: bodyText,
    headers: { ...zxfileHeaders(session), 'Content-Type': 'application/json;charset=UTF-8', ...sig },
  });
  if (res.status === 401 || res.status === 403) {
    const err = new Error(`session expired: ${res.status}`);
    err.code = 'AUTH';
    throw err;
  }
  if (res.status !== 200) throw new Error(`${endpoint} HTTP ${res.status}: ${res.text.slice(0, 200)}`);
  return res.json;
}
async function mainPost(session, endpoint, payload) {
  const encrypted = encryptStrings(payload, session.sessionKey);
  const bodyText = JSON.stringify(encrypted);
  const sig = signHeaders('POST', endpoint, bodyText, session.sessionKey, 'main');
  const res = await request('POST', endpoint, {
    body: bodyText,
    headers: { ...mainHeaders(session), 'Content-Type': 'application/json;charset=UTF-8', ...sig },
  });
  if (res.status === 401 || res.status === 403) {
    const err = new Error(`session expired: ${res.status}`);
    err.code = 'AUTH';
    throw err;
  }
  if (res.status !== 200) throw new Error(`${endpoint} HTTP ${res.status}: ${res.text.slice(0, 200)}`);
  return res.json;
}
async function getZones(session) {
  if (session.zones?.length) return session.zones;
  const data = await mainPost(session, '/gapi/api/ticket/chain', { src_zone_id: session.sourceZoneId, use_scope: 1 });
  if (data.code !== 0) throw new Error(`获取保护区失败: ${JSON.stringify(data).slice(0, 200)}`);
  const zonesList = [];
  for (const z of data.result || []) {
    for (const c of z.chain_list || []) {
      zonesList.push({ zone: z.zone_name, zoneId: c.dst_zone_id ?? z.zone_id, chainId: c.chain_id });
    }
  }
  session.zones = zonesList;
  saveSession(session);
  return zonesList;
}
async function uploadToLink(session, uploadLink, file) {
  const stat = fs.statSync(file);
  const total = stat.size === 0 ? 1 : stat.size;
  const chunkSize = 8 * 1024 * 1024;
  const url = uploadLink + (uploadLink.includes('?') ? '&' : '?') + 'ret-json=1';
  const fd = fs.openSync(file, 'r');
  try {
    let last = null;
    for (let start = 0; start < total; start += chunkSize) {
      const end = Math.min(total, start + chunkSize) - 1;
      const len = stat.size === 0 ? 0 : end - start + 1;
      const buf = Buffer.alloc(len);
      if (len > 0) fs.readSync(fd, buf, 0, len, start);
      const res = await request('POST', url, {
        body: buf,
        headers: {
          Accept: 'application/json; text/javascript, */*; q=0.01',
          'Content-Type': 'application/octet-stream',
          'Content-Disposition': `attachment; filename="${encodeURI(fileName)}"`,
          'Content-Range': `bytes ${start}-${end}/${total}`,
          'Isp-Token': session.ispToken,
          'X-Custom-Relative-Path': '',
        },
      });
      if (res.status !== 200) throw new Error(`上传文件失败 HTTP ${res.status}: ${res.text.slice(0, 200)}`);
      last = res.json;
    }
    return last;
  } finally {
    fs.closeSync(fd);
  }
}
async function sendZone(session, zoneTarget, zoneName) {
  const zoneStart = Date.now();
  const pre = await zxfilePost(session, '/zxfile/ticket/submit/', { op: 'pre' });
  logDebug(`zone ${zoneName}: pre ${Date.now() - zoneStart}ms`);
  if (pre.err_code !== 0) throw new Error(`创建上传会话失败 [${zoneName}]: ${pre.err_msg || JSON.stringify(pre)}`);
  const repoId = pre.result?.repo_id;
  const ticketUuid = pre.result?.ticket_uuid;
  if (!repoId || !ticketUuid) throw new Error(`pre 响应缺少 repo/ticket_uuid [${zoneName}]`);

  const doRes = await zxfilePost(session, '/zxfile/ticket/submit/', { op: 'do', repo_id: repoId });
  logDebug(`zone ${zoneName}: do ${Date.now() - zoneStart}ms`);
  if (doRes.err_code !== 0) throw new Error(`获取上传地址失败 [${zoneName}]: ${doRes.err_msg || JSON.stringify(doRes)}`);
  const uploadLink = doRes.result?.upload_link;
  if (!uploadLink) throw new Error(`do 响应缺少 upload_link [${zoneName}]`);

  await uploadToLink(session, uploadLink, filePath);
  logDebug(`zone ${zoneName}: upload ${Date.now() - zoneStart}ms`);

  const zoneDescription = `${finalDescription}（${zoneName}）`;
  const fin = await zxfilePost(session, '/zxfile/ticket/submit/', {
    op: 'fin',
    repo_id: repoId,
    ticket_uuid: ticketUuid,
    msg: {
      src_zone_id: session.sourceZoneId,
      dst_zone_id: zoneTarget.zoneId,
      files: [fileName],
      chain_id: zoneTarget.chainId,
      zg_id: 0,
      zg_node_id: '',
      zone_flag: 0,
      src_type: 'local',
      rcv_type: ['user'],
      custom_list: [{ type: 'textarea', name: '描述', value: zoneDescription, formId: 5 }],
      custom_list_en: [{ type: 'textarea', name: 'Description', value: zoneDescription, formId: 5 }],
      designated_review: [],
      recipient_user: [{ node_id: '', zone_id: 0, ou: [], group: [], users: session.loginName, server: '' }],
    },
  });
  logDebug(`zone ${zoneName}: fin ${Date.now() - zoneStart}ms`);
  if (fin.err_code !== 0) throw new Error(`提交工单失败 [${zoneName}]: ${fin.err_msg || JSON.stringify(fin)}`);
  return { zone: zoneName, ticket: String(fin.result), description: zoneDescription };
}
async function verifyDetail(session, results, attempts = 3, delayMs = 120) {
  if (!results.length) return [];
  const verifyStart = Date.now();
  for (let i = 0; i < attempts; i++) {
    const checks = await Promise.all(results.map(async (r) => {
      const detail = await mainPost(session, '/gapi/api/ticket/detail', {
        ticket_id: parseInt(r.ticket, 10),
        role: 'standard',
        lang: 'cn',
        page: 1,
        page_size: 5,
        file_name: '',
        source: 'own-ticket',
      });
      const result = detail?.result || {};
      const files = result.file_list || [];
      const fileOk = !fileName
        || files.some((f) => f.file_name === fileName && (!fileStat || f.file_size === fileStat.size));
      const zoneOk = !r.zone || result.dst_zone_name === r.zone;
      return detail?.code === 0
        && String(result.ticket_id) === String(r.ticket)
        && zoneOk
        && fileOk;
    }));
    logDebug(`detail verify attempt ${i + 1}: ${Date.now() - verifyStart}ms`);
    if (checks.every(Boolean)) return results.map((r) => ({ ...r, verified: true }));
    if (i + 1 < attempts) await new Promise((resolve) => setTimeout(resolve, delayMs));
  }
  return results.map((r) => ({ ...r, verified: false }));
}
async function verifyList(session, results, attempts = 25, delayMs = 200) {
  if (!results.length) return [];
  const verifyStart = Date.now();
  const payload = { file_name: '', search_type: 'ticket', page_size: 20 };
  const encrypted = encryptStrings(payload, session.sessionKey);
  const bodyText = JSON.stringify(encrypted);
  const sig = signHeaders('POST', '/zxfile/ticket/search/send/', bodyText, session.sessionKey, 'iframe');
  for (let i = 0; i < attempts; i++) {
    const res = await request('POST', '/zxfile/ticket/search/send/', {
      body: bodyText,
      headers: { ...zxfileHeaders(session), 'Content-Type': 'application/json;charset=UTF-8', ...sig },
    });
    logDebug(`list verify attempt ${i + 1}: ${Date.now() - verifyStart}ms`);
    if (res.status !== 200) return results.map((r) => ({ ...r, verified: false }));
    const list = res.json?.result || [];
    const found = new Set(list.map((x) => String(x.ticket_id)));
    if (results.every((r) => found.has(String(r.ticket)))) {
      return results.map((r) => ({ ...r, verified: true }));
    }
    if (i + 1 < attempts) await new Promise((r) => setTimeout(r, delayMs));
  }
  return results.map((r) => ({ ...r, verified: false }));
}

let session = sessionFromCache();
const sessionReused = !!session;
if (!session) {
  session = await login();
  saveSession(session);
}
if (checkTicket) {
  const [result] = await verifyDetail(session, [{ ticket: checkTicket }]);
  const ok = result?.verified;
  console.log(ok ? `VERIFIED ${checkTicket}` : `UNVERIFIED ${checkTicket}`);
  process.exit(0);
}
let zoneTargets;
try {
  zoneTargets = await getZones(session);
} catch (e) {
  if (e.code === 'AUTH') {
    session = await login();
    saveSession(session);
    zoneTargets = await getZones(session);
  } else throw e;
}
const targetByZone = new Map();
for (const z of zoneTargets) if (!targetByZone.has(z.zone)) targetByZone.set(z.zone, z);
const missing = zones.filter((z) => !targetByZone.has(z));
if (missing.length) fail(`未知保护区: ${missing.join(',')}；可用: ${[...targetByZone.keys()].join(',')}`);

let results;
try {
  results = await Promise.all(zones.map((zone) => sendZone(session, targetByZone.get(zone), zone)));
  results = await verifyDetail(session, results);
  if (verifyListFlag) results = await verifyList(session, results);
} catch (e) {
  if (e.code === 'AUTH') {
    session = await login();
    saveSession(session);
    zoneTargets = await getZones(session);
    const tb = new Map();
    for (const z of zoneTargets) if (!tb.has(z.zone)) tb.set(z.zone, z);
    results = await Promise.all(zones.map((zone) => sendZone(session, tb.get(zone), zone)));
    results = await verifyDetail(session, results);
    if (verifyListFlag) results = await verifyList(session, results);
  } else {
    fail(e.message);
  }
}
const elapsed = Number(process.hrtime.bigint() - startedAt) / 1e9;
const output = {
  file: fileName,
  bytes: fileStat.size,
  elapsedSeconds: Number(elapsed.toFixed(3)),
  sessionReused,
  results,
};
if (asJson) {
  console.log(JSON.stringify(output));
} else {
  for (const r of results) {
    const suffix = ` (${r.verified ? 'verified' : 'unverified'})`;
    console.log(`TICKET ${r.ticket} [${r.zone}]${suffix}`);
  }
  console.log(`TOTAL ${elapsed.toFixed(2)}s for ${zones.length} zone(s), file=${fileName}`);
}
process.exit(0);
