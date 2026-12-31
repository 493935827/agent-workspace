# dts-html-lib.ps1 - 把 DTS 收件箱状态渲染为单文件 HTML（默认 C:\Users\E0465\dts-inbox.html）
# 依赖 dts-inbox-lib.ps1 的 Read-DtsState / Invoke-DtsStateLock（调用前先点源 dts-inbox-lib.ps1）。
# 离线 file:// 打开时是只读快照；由本地控制台（dts-server.ps1）经 http://127.0.0.1:18790/ 提供时显示交互操作。

function ConvertTo-DtsFileUrl([string]$Path) {
    if (-not $Path) { return '' }
    try { $u = New-Object System.Uri($Path); return $u.AbsoluteUri } catch { return '' }
}

function Write-DtsInboxHtml {
    param(
        [string]$StatePath = $script:DtsDefaultStatePath,
        [string]$InboxDir = $script:DtsDefaultInboxDir,
        [string]$OutPath = '',
        [string]$AppUrl = 'http://127.0.0.1:18790/'
    )
    if (-not $OutPath) { $OutPath = Join-Path (Split-Path -Parent $StatePath) 'dts-inbox.html' }
    $snap = Invoke-DtsStateLock -Action {
        $state = Read-DtsState -StatePath $StatePath
        $list = New-Object System.Collections.ArrayList
        foreach ($k in @($state.items.Keys)) { [void]$list.Add($state.items[$k]) }
        return @{ Items = @($list); LastCheck = $state.lastCheck; Initialized = [bool]$state.initialized }
    }
    $now = [DateTimeOffset]::Now
    $pending = New-Object System.Collections.ArrayList
    $history = New-Object System.Collections.ArrayList
    $baseline = New-Object System.Collections.ArrayList
    $counts = @{ pending = 0; expiringSoon = 0; taken = 0; expired = 0; missing = 0; error = 0; baseline = 0 }
    foreach ($e in @($snap['Items'])) {
        $st = [string]$e['status']
        if ($st -eq 'pending') {
            $counts.pending = [int]$counts.pending + 1
            $expIso = [string]$e['expiresAt']
            $remainMin = $null
            if ($expIso) {
                try {
                    $exp = [DateTimeOffset]::Parse($expIso)
                    $remainMin = [int][Math]::Floor(($exp - $now).TotalMinutes)
                    if ($remainMin -le 120) { $counts.expiringSoon = [int]$counts.expiringSoon + 1 }
                } catch { }
            }
            $sp = [string]$e['savePath']
            $exists = $false
            if ($sp) { $exists = Test-Path -LiteralPath $sp }
            [void]$pending.Add(@{
                savedName = [string]$e['savedName']; name = [string]$e['name']; ticketId = [string]$e['ticketId'];
                size = $e['size']; downloadedAt = [string]$e['downloadedAt']; expiresAt = $expIso;
                remainingMinutes = $remainMin; fileUrl = (ConvertTo-DtsFileUrl $sp);
                dirUrl = (ConvertTo-DtsFileUrl (Split-Path -Parent $sp)); exists = [bool]$exists
            })
        } elseif ($st -eq 'baseline') {
            $counts.baseline = [int]$counts.baseline + 1
            [void]$baseline.Add(@{ name = [string]$e['name']; ticketId = [string]$e['ticketId']; size = $e['size']; seenAt = [string]$e['seenAt']; type = [string]$e['type'] })
        } else {
            if ($counts.ContainsKey($st)) { $counts[$st] = [int]$counts[$st] + 1 }
            $time = ''
            foreach ($f in @('takenAt', 'expiredAt', 'missingAt', 'attemptedAt', 'downloadedAt')) {
                if ($e.ContainsKey($f) -and $e[$f]) { $time = [string]$e[$f]; break }
            }
            $label = ''
            if ($st -eq 'taken') { $label = '已取走' } elseif ($st -eq 'expired') { $label = '已过期删除' } elseif ($st -eq 'missing') { $label = '文件丢失' } elseif ($st -eq 'error') { $label = '下载失败' } else { $label = $st }
            $detail = ''
            if ($st -eq 'taken') { $detail = '移到 ' + [string]$e['takenTo'] }
            elseif ($st -eq 'error') { $detail = [string]$e['lastError'] }
            elseif ($st -eq 'expired') { $detail = '满 24 小时未取，已删本地文件' }
            elseif ($st -eq 'missing') { $detail = '临时目录里找不到该文件' }
            [void]$history.Add(@{
                status = $st; statusText = $label; savedName = [string]$e['savedName']; name = [string]$e['name'];
                ticketId = [string]$e['ticketId']; size = $e['size']; time = $time; detail = $detail
            })
        }
    }
    $pendingSorted = @($pending | Sort-Object -Property @{ Expression = { if ($null -eq $_['remainingMinutes']) { [int]::MaxValue } else { [int]$_['remainingMinutes'] } } })
    $historySorted = @($history | Sort-Object -Property @{ Expression = { if ($_['time']) { try { return [DateTimeOffset]::Parse([string]$_['time']) } catch { return [DateTimeOffset]::MinValue } } else { return [DateTimeOffset]::MinValue } } } -Descending)
    $baselineSorted = @($baseline | Sort-Object -Property @{ Expression = { if ($_['seenAt']) { try { return [DateTimeOffset]::Parse([string]$_['seenAt']) } catch { return [DateTimeOffset]::MinValue } } else { return [DateTimeOffset]::MinValue } } } -Descending)
    $inboxUrl = ConvertTo-DtsFileUrl $InboxDir
    $data = [pscustomobject]@{
        generatedAt = $now.ToString('yyyy-MM-dd HH:mm:ss')
        inboxDir = $InboxDir
        inboxUrl = $inboxUrl
        statePath = $StatePath
        appUrl = $AppUrl
        defaultDest = (Join-Path $env:USERPROFILE 'Downloads')
        lastCheck = [string]$snap['LastCheck']
        counts = $counts
        pending = $pendingSorted
        history = $historySorted
        baseline = $baselineSorted
    }
    $json = $data | ConvertTo-Json -Depth 8
    $json = $json.Replace('<', '\u003c').Replace('>', '\u003e').Replace('&', '\u0026')
    $iconSvg = @'
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#5b95ff"/>
      <stop offset="1" stop-color="#1d4ed8"/>
    </linearGradient>
  </defs>
  <rect width="64" height="64" rx="14" fill="url(#g)"/>
  <path d="M32 12v22" stroke="#fff" stroke-width="7" stroke-linecap="round"/>
  <path d="M21 27l11 11 11-11" stroke="#fff" stroke-width="7" stroke-linecap="round" stroke-linejoin="round" fill="none"/>
  <path d="M11 38h14c1.5 4.5 3.8 7 7 7s5.5-2.5 7-7h14v5a11 11 0 0 1-11 11H22a11 11 0 0 1-11-11z" fill="#fff"/>
</svg>
'@
    $iconUri = 'data:image/svg+xml;base64,' + [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($iconSvg))
    $html = @'
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>DTS 收件箱</title>
<link rel="icon" type="image/svg+xml" href="__ICON_DATA_URI__">
<style>
:root { --bg:#f4f5f7; --card:#ffffff; --ink:#1f2328; --muted:#6b7280; --line:#e5e7eb; --accent:#2563eb; --accent-soft:#eff6ff; --ok:#15803d; --ok-soft:#ecfdf5; --warn:#b45309; --warn-soft:#fffbeb; --danger:#b91c1c; --danger-soft:#fef2f2; --chip:#f3f4f6; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#111418; --card:#1a1f26; --ink:#e6e8eb; --muted:#9aa4b2; --line:#2a313b; --accent:#7aa7ff; --accent-soft:#17233a; --ok:#4ade80; --ok-soft:#12261a; --warn:#fbbf24; --warn-soft:#2a2210; --danger:#f87171; --danger-soft:#2c1414; --chip:#222a33; }
}
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--ink); font: 14px/1.55 "Segoe UI", "Microsoft YaHei", "PingFang SC", system-ui, sans-serif; }
.wrap { max-width: 980px; margin: 0 auto; padding: 26px 18px 40px; }
header.top { display:flex; align-items:flex-start; justify-content:space-between; gap:14px; flex-wrap:wrap; }
h1 { font-size: 24px; margin: 0 0 4px; letter-spacing: .3px; }
.brand { display: inline-flex; align-items: center; gap: 10px; }
.logo { width: 34px; height: 34px; border-radius: 9px; display: block; box-shadow: 0 1px 3px rgba(0,0,0,.18); }
h2 { font-size: 16px; margin: 26px 0 10px; display:flex; align-items:center; gap:8px; }
h2 .count { font-size:12px; font-weight:600; color:var(--muted); background:var(--chip); border-radius: 10px; padding: 1px 8px; }
.sub { color:var(--muted); font-size: 12.5px; }
.actions { display:flex; gap:8px; align-items:center; }
.btn { display:inline-flex; align-items:center; justify-content:center; font: inherit; font-size: 13px; padding: 6px 12px; border-radius: 8px; border: 1px solid var(--accent); background: var(--accent); color: #fff; text-decoration: none; cursor: pointer; }
.btn:hover { filter: brightness(1.06); }
.btn.ghost { background: transparent; color: var(--accent); }
.btn[disabled] { opacity: .55; cursor: default; }
button.btn { line-height: 1.3; }
.stats { display:flex; gap:10px; flex-wrap:wrap; margin-top: 18px; }
.stat { flex: 1 1 130px; min-width: 120px; background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 10px 14px; }
.stat .num { font-size: 22px; font-weight: 700; font-variant-numeric: tabular-nums; }
.stat .lab { color: var(--muted); font-size: 12px; }
.stat.warn .num { color: var(--warn); }
.stat.danger .num { color: var(--danger); }
.hint { margin-top: 14px; background: var(--accent-soft); border: 1px solid var(--line); border-radius: 10px; padding: 9px 14px; font-size: 13px; color: var(--ink); }
.hint code, .footer code { font-family: Consolas, "Cascadia Mono", monospace; font-size: 12px; background: var(--chip); padding: 1px 5px; border-radius: 4px; }
.panel { margin-top: 14px; background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 14px 16px; }
.panel-title { font-size: 13px; font-weight: 650; margin-bottom: 8px; }
.formline { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-bottom: 8px; }
input[type=text] { font: inherit; font-size: 13px; padding: 6px 10px; border: 1px solid var(--line); border-radius: 8px; background: var(--bg); color: var(--ink); min-width: 200px; flex: 1 1 200px; outline: none; }
input[type=text]:focus { border-color: var(--accent); }
input[type=file] { font-size: 12.5px; color: var(--ink); }
.chk { display: inline-flex; align-items: center; gap: 4px; font-size: 13px; color: var(--ink); cursor: pointer; }
.tip { color: var(--muted); font-size: 12px; }
.msg { font-size: 12.5px; color: var(--muted); }
.msg.ok { color: var(--ok); }
.msg.err { color: var(--danger); }
.empty { background: var(--card); border: 1px dashed var(--line); border-radius: 12px; padding: 22px; color: var(--muted); }
.empty.small { padding: 14px; }
.cards { display:grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 12px; }
.card { background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 14px 16px; display:flex; flex-direction: column; gap: 6px; }
.card .file { font-size: 15px; font-weight: 650; word-break: break-all; }
.card .meta { color: var(--muted); font-size: 12.5px; }
.card .links { display:flex; gap:8px; margin-top: 6px; flex-wrap: wrap; }
.badge { display:inline-block; font-size: 11.5px; padding: 1px 7px; border-radius: 10px; background: var(--chip); color: var(--muted); margin-left: 4px; }
.badge.warn { color: var(--warn); background: var(--warn-soft); }
.badge.danger { color: var(--danger); background: var(--danger-soft); }
.badge.ok { color: var(--ok); background: var(--ok-soft); }
table { width: 100%; border-collapse: collapse; background: var(--card); border: 1px solid var(--line); border-radius: 12px; overflow: hidden; }
th, td { text-align: left; padding: 8px 12px; border-bottom: 1px solid var(--line); font-size: 12.8px; vertical-align: top; }
th { color: var(--muted); font-weight: 600; background: var(--chip); white-space: nowrap; }
tr:last-child td { border-bottom: none; }
td.mono, .mono { font-family: Consolas, "Cascadia Mono", monospace; font-size: 12px; word-break: break-all; }
details { margin-top: 24px; }
summary { cursor: pointer; color: var(--muted); font-size: 13px; user-select: none; }
.footer { margin-top: 26px; color: var(--muted); font-size: 12px; line-height: 1.8; word-break: break-all; }
</style>
</head>
<body>
<div class="wrap">
  <header class="top">
    <div>
      <h1><span class="brand"><img class="logo" src="__ICON_DATA_URI__" alt=""><span>DTS 收件箱</span></span></h1>
      <div class="sub" id="subline">加载中…</div>
    </div>
    <div class="actions">
      <button class="btn ghost" id="btn-refresh" type="button">刷新页面</button>
      <a class="btn ghost" id="link-inbox" href="#">打开临时文件夹</a>
    </div>
  </header>
  <section class="stats" id="stats"></section>
  <div class="hint" id="filemode-hint" style="display:none">当前是离线只读页面。取文件、传文件、立即检查等交互操作请打开本地控制台：<a id="app-link" href="http://127.0.0.1:18790/">http://127.0.0.1:18790/</a>（由 dts-server.ps1 提供）。</div>
  <section class="panel" id="actions" style="display:none">
    <div class="panel-title">取走文件</div>
    <div class="formline">
      <input id="dest" type="text" placeholder="目标目录，例如 D:\收件" autocomplete="off">
      <button class="btn ghost" id="btn-dest-downloads" type="button">用 Downloads</button>
      <button class="btn" id="btn-take-all" type="button">取走全部待取</button>
    </div>
    <div class="tip">取走即移动到指定目录：目标已有同名文件会自动加 _1 后缀不覆盖；每个卡片上也有「取走此文件」。24 小时未取的文件自动删除。</div>
    <div class="panel-title" style="margin-top:14px; border-top:1px solid var(--line); padding-top:12px">传文件到 DTS</div>
    <div class="formline">
      <input id="send-file" type="file" multiple>
    </div>
    <div class="formline">
      <input id="send-desc" type="text" placeholder="描述（可选，默认用文件名）" autocomplete="off">
      <input id="send-recipient" type="text" placeholder="接收人 loginName（留空 = 自己）" autocomplete="off">
    </div>
    <div class="formline">
      <label class="chk"><input type="checkbox" id="zone-13" checked> 开发网</label>
      <label class="chk"><input type="checkbox" id="zone-12"> 安全桌面</label>
      <label class="chk"><input type="checkbox" id="zone-10"> 终端区</label>
      <label class="chk"><input type="checkbox" id="zone-11"> 研发网_EDA</label>
      <button class="btn" id="btn-send" type="button">发送</button>
    </div>
    <div class="tip">选多个文件时每个文件单独建工单；每个勾选的保护区各建一张工单。上传经本地服务转 DTS（纯 HTTP 发送申请），文件不落其他位置。</div>
    <div class="formline" style="margin-top:12px; border-top:1px solid var(--line); padding-top:12px">
      <button class="btn ghost" id="btn-check" type="button">立即检查收件</button>
      <button class="btn ghost" id="btn-open-inbox" type="button">打开临时文件夹</button>
      <span class="msg" id="action-msg"></span>
    </div>
  </section>
  <section>
    <h2>待取文件 <span class="count" id="pending-count"></span></h2>
    <div id="pending"></div>
  </section>
  <section>
    <h2>取件记录 <span class="count" id="history-count"></span></h2>
    <div id="history"></div>
  </section>
  <section>
    <details id="baseline-wrap">
      <summary id="baseline-summary">之前已见（基线）</summary>
      <div id="baseline" style="margin-top:10px"></div>
    </details>
  </section>
  <div class="footer" id="footer"></div>
</div>
<script id="dts-data" type="application/json">__DATA_JSON__</script>
<script>
(function () {
  var data = JSON.parse(document.getElementById('dts-data').textContent || '{}');
  var isServer = location.protocol === 'http:';
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c];
    });
  }
  function fmtSize(n) {
    n = Number(n) || 0;
    if (n < 1024) return n + ' B';
    if (n < 1048576) return (n / 1024).toFixed(1) + ' KB';
    if (n < 1073741824) return (n / 1048576).toFixed(2) + ' MB';
    return (n / 1073741824).toFixed(2) + ' GB';
  }
  function pad(x) { return x < 10 ? '0' + x : '' + x; }
  function fmtTime(iso) {
    if (!iso) return '';
    var d = new Date(iso);
    if (isNaN(d.getTime())) return String(iso);
    return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()) + ' ' + pad(d.getHours()) + ':' + pad(d.getMinutes());
  }
  function fmtRemain(iso) {
    if (!iso) return { text: '', cls: '' };
    var t = new Date(iso).getTime();
    if (isNaN(t)) return { text: '', cls: '' };
    var remain = t - Date.now();
    if (remain <= 0) return { text: '已到期，等待下次清理', cls: 'danger' };
    var m = Math.floor(remain / 60000);
    if (m < 60) return { text: '剩 ' + m + ' 分钟', cls: m <= 120 ? 'danger' : 'warn' };
    var h = Math.floor(m / 60);
    if (h < 24) return { text: '剩 ' + h + ' 小时 ' + (m % 60) + ' 分', cls: h <= 2 ? 'danger' : (h <= 6 ? 'warn' : '') };
    return { text: '剩 ' + Math.floor(h / 24) + ' 天 ' + (h % 24) + ' 小时', cls: '' };
  }
  var c = data.counts || {};
  document.getElementById('subline').textContent = '更新于 ' + (data.generatedAt || '') + ' · 最近检查 ' + fmtTime(data.lastCheck) + (isServer ? ' · 本地控制台' : ' · 离线快照');
  document.getElementById('btn-refresh').addEventListener('click', function () { location.reload(); });

  var statDefs = [
    ['pending', '待取文件', '', ''],
    ['expiringSoon', '2 小时内到期', c.expiringSoon > 0 ? 'warn' : '', ''],
    ['taken', '已取走', '', ''],
    ['expired', '已过期删除', '', ''],
    ['error', '下载失败/丢失', (c.error || 0) + (c.missing || 0) > 0 ? 'danger' : '', ''],
    ['baseline', '基线已见', '', '']
  ];
  var statHtml = '';
  statDefs.forEach(function (d) {
    var val = c[d[0]];
    if (d[0] === 'error') { val = (c.error || 0) + (c.missing || 0); }
    statHtml += '<div class="stat ' + d[2] + '"><div class="num">' + esc(val == null ? 0 : val) + '</div><div class="lab">' + esc(d[1]) + '</div></div>';
  });
  document.getElementById('stats').innerHTML = statHtml;

  var linkInbox = document.getElementById('link-inbox');
  var actions = document.getElementById('actions');
  var msgEl = document.getElementById('action-msg');
  function setMsg(text, isErr) {
    if (!msgEl) return;
    msgEl.textContent = text || '';
    msgEl.className = 'msg' + (text ? (isErr ? ' err' : ' ok') : '');
    if (text) { try { sessionStorage.setItem('dtsFlash', text); } catch (e) { } }
  }
  function disable(on) {
    if (!isServer) return;
    ['btn-take-all', 'btn-send', 'btn-check', 'btn-open-inbox', 'btn-dest-downloads'].forEach(function (id) {
      var b = document.getElementById(id);
      if (b) b.disabled = !!on;
    });
  }
  function reveal(name) {
    fetch('/api/reveal', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-DTS-UI': '1' }, body: JSON.stringify(name ? { name: name } : {}) })
      .then(function (r) { return r.json(); })
      .then(function (j) { if (!j.ok) { setMsg(j.error || '打开失败', true); } })
      .catch(function (e) { setMsg('请求失败: ' + e.message, true); });
  }
  function take(name) {
    var destEl = document.getElementById('dest');
    var dest = (destEl.value || '').trim();
    if (!dest) { setMsg('请先填写目标目录（或点「用 Downloads」）', true); return; }
    try { localStorage.setItem('dtsInboxDest', dest); } catch (e) { }
    var payload = { dest: dest };
    if (name) payload.name = name;
    setMsg('正在取文件…', false);
    disable(true);
    fetch('/api/take', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-DTS-UI': '1' }, body: JSON.stringify(payload) })
      .then(function (r) { return r.json(); })
      .then(function (j) {
        if (j.ok && j.moved && j.moved.length) {
          var lines = j.moved.map(function (m) { return m.name + ' -> ' + m.to + (m.renamed ? '（已改名）' : ''); });
          sessionStorage.setItem('dtsFlash', '已取走 ' + lines.length + ' 个文件：' + lines.join('；'));
          location.reload();
          return;
        }
        if (j.ok && !name && j.message) { setMsg(j.message, false); disable(false); return; }
        var errs = (j.errors || []).join('；');
        setMsg(errs || j.error || j.message || '取件失败', true);
        disable(false);
      })
      .catch(function (e) { setMsg('请求失败: ' + e.message, true); disable(false); });
  }
  if (isServer) {
    actions.style.display = '';
    document.getElementById('filemode-hint').style.display = 'none';
    linkInbox.addEventListener('click', function (ev) { ev.preventDefault(); reveal(''); });
    var destEl = document.getElementById('dest');
    try { var savedDest = localStorage.getItem('dtsInboxDest') || ''; if (savedDest) destEl.value = savedDest; } catch (e) { }
    destEl.addEventListener('input', function () { try { localStorage.setItem('dtsInboxDest', destEl.value.trim()); } catch (e) { } });
    document.getElementById('btn-dest-downloads').addEventListener('click', function () { destEl.value = data.defaultDest || ''; try { localStorage.setItem('dtsInboxDest', destEl.value); } catch (e) { } });
    document.getElementById('btn-take-all').addEventListener('click', function () { take(''); });
    document.getElementById('btn-open-inbox').addEventListener('click', function () { reveal(''); });
    document.getElementById('btn-check').addEventListener('click', function () {
      setMsg('正在检查 DTS 收件…', false);
      disable(true);
      fetch('/api/check', { method: 'POST', headers: { 'X-DTS-UI': '1' } }).then(function (r) { return r.json(); }).then(function (j) {
        if (!j.ok) { setMsg('检查失败: ' + (j.error || '未知错误'), true); disable(false); return; }
        var msg = '检查完成：新增 ' + (j.new ? j.new.length : 0) + '，过期 ' + (j.expired ? j.expired.length : 0) + '，错误 ' + (j.errors ? j.errors.length : 0) + '，待取 ' + (j.pending || 0);
        sessionStorage.setItem('dtsFlash', msg);
        location.reload();
      }).catch(function (e) { setMsg('请求失败: ' + e.message, true); disable(false); });
    });
    document.getElementById('btn-send').addEventListener('click', function () {
      var inp = document.getElementById('send-file');
      var files = Array.prototype.slice.call(inp.files || []);
      if (!files.length) { setMsg('请先选择要发送的文件', true); return; }
      var zones = [];
      ['13', '12', '10', '11'].forEach(function (z) { var cb = document.getElementById('zone-' + z); if (cb && cb.checked) zones.push(z); });
      if (!zones.length) { setMsg('请至少勾选一个目标保护区', true); return; }
      var desc = document.getElementById('send-desc').value;
      var recipient = document.getElementById('send-recipient').value.trim();
      disable(true);
      var doneTickets = [];
      var errors = [];
      var idx = 0;
      function next() {
        if (idx >= files.length) {
          var msg = '发送完成：' + doneTickets.length + ' 张工单' + (doneTickets.length ? '（' + doneTickets.join('，') + '）' : '');
          if (errors.length) { msg += '；失败：' + errors.join('；'); }
          sessionStorage.setItem('dtsFlash', msg);
          setMsg(msg, errors.length > 0);
          if (errors.length) { disable(false); }
          else { setTimeout(function () { location.reload(); }, 1500); }
          return;
        }
        var f = files[idx++];
        setMsg('正在发送 ' + f.name + '（' + idx + '/' + files.length + '）…', false);
        var qs = '?name=' + encodeURIComponent(f.name) + '&desc=' + encodeURIComponent(desc) + '&zones=' + encodeURIComponent(zones.join(',')) + '&recipient=' + encodeURIComponent(recipient);
        fetch('/api/send' + qs, { method: 'POST', headers: { 'Content-Type': 'application/octet-stream', 'X-DTS-UI': '1' }, body: f })
          .then(function (r) { return r.json(); })
          .then(function (j) {
            if (j.tickets && j.tickets.length) {
              j.tickets.forEach(function (t) { doneTickets.push('#' + t.ticketId + '@' + (t.zoneName || t.zoneId)); });
            }
            if (j.errors && j.errors.length) { j.errors.forEach(function (e) { errors.push(f.name + ': ' + e); }); }
            if (!j.ok && j.error) { errors.push(f.name + ': ' + j.error); }
            next();
          })
          .catch(function (e) { errors.push(f.name + ': ' + e.message); next(); });
      }
      next();
    });
  } else {
    document.getElementById('filemode-hint').style.display = '';
    var appLink = document.getElementById('app-link');
    appLink.href = data.appUrl || 'http://127.0.0.1:18790/';
    appLink.textContent = data.appUrl || 'http://127.0.0.1:18790/';
    linkInbox.href = data.inboxUrl || '#';
    linkInbox.target = '_blank';
  }
  try {
    var flash = sessionStorage.getItem('dtsFlash');
    if (flash && msgEl) {
      msgEl.textContent = flash;
      msgEl.className = 'msg ok';
      sessionStorage.removeItem('dtsFlash');
    }
  } catch (e) { }

  var p = data.pending || [];
  document.getElementById('pending-count').textContent = p.length + ' 个';
  var pbox = document.getElementById('pending');
  if (!p.length) {
    pbox.innerHTML = '<div class="empty">现在没有待取文件。新收件会自动下载到临时文件夹并弹出桌面通知；' + (isServer ? '点「立即检查收件」或稍候刷新' : '刷新本页') + '即可看到。</div>';
  } else {
    var html = '<div class="cards">';
    p.forEach(function (it) {
      var rem = fmtRemain(it.expiresAt);
      var openUrl = isServer ? ('/api/file?name=' + encodeURIComponent(it.savedName)) : it.fileUrl;
      var folderBtn = isServer
        ? (isServer ? '<button class="btn ghost js-reveal" type="button" data-name="' + esc(it.savedName) + '">所在文件夹</button>' : '')
        : (it.dirUrl ? '<a class="btn ghost" href="' + esc(it.dirUrl) + '">所在文件夹</a>' : '');
      var takeBtn = isServer ? '<button class="btn js-take" type="button" data-name="' + esc(it.savedName) + '">取走此文件</button>' : '';
      html += '<article class="card">' +
        '<div class="file"><a href="' + esc(openUrl) + '" target="_blank" rel="noopener" style="color:inherit">' + esc(it.savedName) + '</a></div>' +
        '<div class="meta">工单 #' + esc(it.ticketId) + ' · ' + fmtSize(it.size) + ' · 下载于 ' + fmtTime(it.downloadedAt) + '</div>' +
        '<div class="meta">到期 ' + fmtTime(it.expiresAt) + ' <span class="badge ' + rem.cls + '">' + esc(rem.text) + '</span>' + (it.exists ? '' : ' <span class="badge danger">临时文件缺失</span>') + '</div>' +
        '<div class="links"><a class="btn" href="' + esc(openUrl) + '" target="_blank" rel="noopener">打开文件</a>' + folderBtn + takeBtn + '</div>' +
        '</article>';
    });
    html += '</div>';
    pbox.innerHTML = html;
    pbox.addEventListener('click', function (ev) {
      var t = ev.target;
      if (!t || !t.classList) return;
      if (t.classList.contains('js-take')) { take(t.getAttribute('data-name') || ''); }
      if (t.classList.contains('js-reveal')) { reveal(t.getAttribute('data-name') || ''); }
    });
  }

  var h = data.history || [];
  document.getElementById('history-count').textContent = h.length + ' 条';
  var hbox = document.getElementById('history');
  if (!h.length) {
    hbox.innerHTML = '<div class="empty small">还没有取件记录。</div>';
  } else {
    var cls = { taken: 'ok', expired: 'warn', missing: 'danger', error: 'danger' };
    var hh = '<table><thead><tr><th>状态</th><th>文件</th><th>工单</th><th>大小</th><th>时间</th><th>备注</th></tr></thead><tbody>';
    h.forEach(function (it) {
      hh += '<tr><td><span class="badge ' + (cls[it.status] || '') + '">' + esc(it.statusText) + '</span></td>' +
        '<td>' + esc(it.savedName || it.name) + '</td>' +
        '<td>#' + esc(it.ticketId) + '</td>' +
        '<td>' + fmtSize(it.size) + '</td>' +
        '<td>' + fmtTime(it.time) + '</td>' +
        '<td class="mono">' + esc(it.detail) + '</td></tr>';
    });
    hh += '</tbody></table>';
    hbox.innerHTML = hh;
  }

  var b = data.baseline || [];
  document.getElementById('baseline-summary').textContent = '之前已见（基线，无本地文件） ' + b.length + ' 条';
  var bbox = document.getElementById('baseline');
  if (!b.length) {
    bbox.innerHTML = '<div class="empty small">无。</div>';
  } else {
    var bh = '<table><thead><tr><th>文件名</th><th>工单</th><th>大小</th><th>首次见到</th></tr></thead><tbody>';
    b.forEach(function (it) {
      bh += '<tr><td>' + esc(it.name) + '</td><td>#' + esc(it.ticketId) + '</td><td>' + fmtSize(it.size) + '</td><td>' + fmtTime(it.seenAt) + '</td></tr>';
    });
    bh += '</tbody></table>';
    bbox.innerHTML = bh;
  }

  document.getElementById('footer').innerHTML =
    '临时文件夹：<code>' + esc(data.inboxDir || '') + '</code><br>' +
    '状态清单：<code>' + esc(data.statePath || '') + '</code><br>' +
    '页面由 dts-inbox.ps1 / dts-take.ps1 / dts-watch.ps1 自动重新生成；交互操作经本地控制台 <code>' + esc(data.appUrl || '') + '</code> 执行。';

  setTimeout(function () {
    if (!isServer) { return; }
    var active = document.activeElement;
    var typing = active && (active.tagName === 'INPUT' || active.tagName === 'TEXTAREA');
    var fi = document.getElementById('send-file');
    var hasFiles = fi && fi.files && fi.files.length > 0;
    var pendingMsg = msgEl && msgEl.textContent && msgEl.textContent.indexOf('正在') === 0;
    if (!typing && !hasFiles && !pendingMsg) { location.reload(); }
  }, 60000);
})();
</script>
</body>
</html>
'@
    $html = $html.Replace('__DATA_JSON__', $json)
    $html = $html.Replace('__ICON_DATA_URI__', $iconUri)
    $dir = Split-Path -Parent $OutPath
    if ($dir -and -not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    $tmp = $OutPath + '.tmp'
    [System.IO.File]::WriteAllText($tmp, $html, (New-Object System.Text.UTF8Encoding($false)))
    if (Test-Path -LiteralPath $OutPath) { Remove-Item -LiteralPath $OutPath -Force -ErrorAction SilentlyContinue }
    Move-Item -LiteralPath $tmp -Destination $OutPath -Force
    return $OutPath
}
