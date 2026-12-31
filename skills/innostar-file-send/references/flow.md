# 发送文件申请 — 实测全流程与排错

以下 ref 编号来自 2026-11 实测会话，**每次会话都会变**，执行时必须以当次 `snapshot -i` 的输出为准；命令形态和顺序是稳定的。

## 0. 环境准备（新机器一次性）

```powershell
# agent-browser（官方源慢就加镜像）
npm install -g agent-browser --registry=https://registry.npmmirror.com
agent-browser --version          # 实测 v0.42.0

# 凭据环境变量（用户级，注册表明文存储，防的是命令行/脚本/历史散落）
[Environment]::SetEnvironmentVariable('INNOSTAR_IC_USER',$env:USERNAME,'User')
[Environment]::SetEnvironmentVariable('INNOSTAR_IC_PASS','<密码>','User')
```

浏览器内核不用额外下载：agent-browser 会按固定顺序发现本机 Chrome
（`C:\Program Files\Google\Chrome\Application\chrome.exe` 在列表内），`agent-browser install` 可跳过。

## 1. 启动 + 登录

```powershell
& "$PSHOME\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File <skill>/scripts/login.ps1
```

等价手工命令（登录页在**主文档**，CSS 可用）：

```powershell
agent-browser close                                        # 旧会话必须关（证书参数只在启动时生效）
agent-browser --ignore-https-errors open https://172.16.15.88/#/login
agent-browser type 'input[placeholder="请输入用户名"]' --clear -- $env:INNOSTAR_IC_USER
agent-browser type 'input[placeholder="请输入密码"]' --clear -- $env:INNOSTAR_IC_PASS
agent-browser find role button click --name '登录'
```

实测（ref 形态，登录页主文档）：textbox「请输入用户名」e6、textbox「请输入密码」e4、button「登录」e2。

登录页会先被 Chrome 证书警告页拦住（`NET::ERR_CERT_COMMON_NAME_INVALID`，自签证书 IP 不匹配）——
这是正常的，带 `--ignore-https-errors`（或 `--args "--ignore-certificate-errors"`）启动即可，不要去点「高级→继续」。

## 2. 进入文件页

```powershell
agent-browser open https://172.16.15.88/#/zxfile
agent-browser snapshot -i
```

应用是 SPA + 主文档套一层 iframe（src 带 `isp-token`，会话过期会失效）。确认 iframe 下出现
heading「文件收发」和 button「 发送文件申请」。

## 3. 打开「发送文件申请」弹窗

snapshot 找 button「发送文件申请」的 ref，实测为 e20：

```powershell
agent-browser click '@e20'
agent-browser snapshot -i
```

弹窗内元素（实测 ref）：目标保护区 combobox e245、审批流程 e246、接收用户 e247、
描述 textbox e244（填字后重渲染会漂移成 e251）、隐藏 file input e239（a11y 显示为
button「选择文件: 未选择任何文件」）、上传提交 e243（初始 disabled）。

## 4. 目标保护区 → 开发网

**不要 click combobox**：会被 `span.ant-select-selection-item` 盖住，报
"Element is covered ... input would land on that element instead"。
下拉选项也一样会被 `div.ant-select-item` 盖住。这个 Select 不可搜索（type 打字无效），走键盘：

```powershell
agent-browser focus '@e245'        # combobox ref
agent-browser press ArrowDown      # 展开，snapshot 出现 listbox：option 安全桌面 [selected] / option 开发网
agent-browser press ArrowDown      # 焦点从「安全桌面」移到「开发网」
agent-browser press Enter          # 选中
```

选中后审批流程自动联动为「终端区-开发网」。截图或 snapshot 确认。

## 5. 注入本地文件（关键步骤）

先试过 `agent-browser upload @e239 <file>`：返回 ✓ Done 但 iframe 里的
`input.upload-input`（webkitdirectory，随模式切换）files 始终为空——upload 命令对
iframe 内 input 无效。CSS 选择器（`.upload-input`）也只在主文档找，报 Element not found。

唯一可靠路径 = 同源 eval + iframe realm 注入，已封装成脚本：

```powershell
& "$PSHOME\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File <skill>/scripts/inject-upload.ps1 -File D:\path\to\file.zip
```

成功后弹窗出现文件列表行（文件名 + 大小 + 删除图标），「上传提交」由灰变蓝。
注意：

- change 事件被应用处理后 **input 会被立刻清空**（上传组件惯例），`input.files` 读回空是正常的，以列表 UI 为准；
- 同一弹窗内按文件名去重，重复注入同名文件报 toast「文件名xxx已存在，请勿重复上传」——换名或点行尾垃圾桶删除后再注入；
- iframe 未加载完时 eval 查不到元素，等 1–2 秒重试。

## 6. 描述 + 提交

```powershell
agent-browser fill '@e251' 'agent-browser 自动化流程验证：本地测试文件自发自收（开发网）'
agent-browser snapshot -i          # 确认「上传提交」已 enabled，ref 以当次为准
agent-browser click '@e243'
Start-Sleep 3
agent-browser screenshot after-submit.png
```

成功标志：绿色 toast **「TICKET <id> 提交成功」**，弹窗自动关闭回到「我发送的」列表，
列表顶部新增一行（申请号 = toast 里的 id）。实测 TICKET 14045。

**提交是异步上传**（右下角「文件上传中…」进度面板，7MB 级数秒）：
- 点提交前先 `agent-browser is enabled @上传提交ref` 确认按钮已亮（注入后 React 启用有延迟，盲点会静默丢失整次提交——实测踩过：HTTP 全 200 但工单没建出来）；
- toast 稍纵即逝，可靠完成信号 = network 里出现 finalize `ticket/submit` 200 + `search/send`，然后列表顶部出现新申请号；同一文件名连发两区完全可行（实测 14117 安全桌面 + 14118 开发网）。

## 7. 收尾

```powershell
agent-browser close    # 杀掉 headless Chrome；守护进程闲置 1h 也会自动退出
```

## 8. 「我收到的」下载（实测 2026-11-12）

操作图标是**行悬停时 React 注入**的：`<div class="operation-group">` 内
`i.op-icon.far.fa-arrow-to-bottom[title=下载]` 与 `i.op-icon.far.fa-trash-alt[title=删除]`。
`<i>` 无 a11y role → snapshot 拿不到 ref；CSS 选择器不穿 iframe → 只能主文档 eval 钻进去 JS 点击。
**只按 `title === '下载'` 匹配，永不匹配/点击 `title === '删除'` 或 `fa-trash-alt`**：

```js
const link = Array.from(d.querySelectorAll('.ant-table-tbody a')).find(a => a.title === '<文件名>');
const icon = Array.from(link.closest('tr').querySelectorAll('i.op-icon')).find(i => i.title === '下载');
icon.dispatchEvent(new w.MouseEvent('click', { bubbles: true, cancelable: true, view: w }));
```

两条落盘路径（均存到 Chrome 默认下载目录 `C:\Users\<user>\Downloads`）：

- **文件行**：GET `/zxfile/lib/<repo>/file/<名>?dl=1` → 302 → `/zxfile/fs/files/<uuid>/<名>`，原文件名直接落盘。
- **文件夹行**：POST `/zxfile/api/v2.1/repos/<repo>/zip-task/` → 轮询 `query-zip-progress/?token=...` → GET `/zxfile/fs/zip/<uuid>`；落盘名为时间戳 `yyyyMMddHHmmss.zip`（**不是**文件夹名），zip 内带 `<文件夹名>/` 前缀。
- eval 的 JS 里不要写双引号（经 PowerShell→exe 传参会被剥掉），属性匹配一律 `.find(el => el.title === '...')`。

## 9. 浏览器兜底路径（eval 直驱，2026-11-24 实测 TICKET 14336）

发送首选已是直连 HTTP 的 `scripts/send-fast.mjs`（见 §10）。本节只在快路径失败、需要人工确认
页面元素或调试 UI 时使用。**兜底脚本**：`scripts/send-file.ps1 -File <路径> [-Description 描述] [-Zones 安全桌面,开发网]`
——2026-11-25 实测小文件双区 **15.4s**（14382/14383），2026-12-28 当前环境实测 **27.5s**，含登录恢复、CORS 服务生命周期、
XHR 补丁捕获工单号（免刷新）。注意 agent 侧调用姿势：分离启动+日志轮询，勿管道捕获
嵌套 powershell 输出（孙进程句柄继承会挂死）；脚本断言用无引号纯字符串协议（eval 返回值
会被 agent-browser 再 JSON 编码一层，带引号的匹配必炸）。PS5.1 下保持 `$ErrorActionPreference='Continue'`
并显式校验，`Stop` 会被 agent-browser 的 stderr 噪声炸掉或挂住。若 `Start-Process` 因
`NO_PROXY`/`no_proxy` 重复键报错，改用 Python `subprocess` 重定向到日志文件，或先清理当前
进程的重复环境变量。以下 S1–S4 为手动等价路径（调试用）。

整页 `snapshot -i` 会 dump 整个「我发送的」列表（几十行 × 8 列 refs，几十 KB），是流程最大耗时源。
同源 iframe 可从主文档 eval 钻入（`document.querySelector('iframe').contentDocument`），
原生 `.click()`/事件派发对 React 全部有效 → 弹窗交互全程免 snapshot、免 ref。
JS 一律不写双引号（见 §8 末尾坑位），PS 侧用双引号包整段；Promise 由 eval 自动 await。

**S1 打开弹窗**（点按钮 + 700ms 后回读弹窗存在性）：

```powershell
agent-browser eval "var d=document.querySelector('iframe').contentDocument;var btn=[].slice.call(d.querySelectorAll('button')).find(function(b){return b.innerText.indexOf('发送文件申请')>=0});if(!btn){'NO-BUTTON'}else{btn.click();new Promise(function(res){setTimeout(function(){res('modal='+!!d.querySelector('.ant-modal'));},700);})}"
```

**S2 下拉选开发网**（mousedown/mouseup/click 展开 Ant Select → 点 option → 回读三个 select 值）：

```powershell
agent-browser eval "var d=document.querySelector('iframe').contentDocument;var fi=[].slice.call(d.querySelectorAll('.ant-modal .ant-form-item')).find(function(x){var l=x.querySelector('.ant-form-item-label label');return l&&l.innerText.indexOf('目标保护区')>=0});var sel=fi.querySelector('.ant-select');var se=sel.querySelector('.ant-select-selector');se.dispatchEvent(new MouseEvent('mousedown',{bubbles:true}));se.dispatchEvent(new MouseEvent('mouseup',{bubbles:true}));se.click();new Promise(function(res){setTimeout(function(){var hit=[].slice.call(d.querySelectorAll('.ant-select-dropdown .ant-select-item-option')).find(function(o){return o.getAttribute('title')==='开发网'});if(!hit){res('NO-OPTION');return;}hit.dispatchEvent(new MouseEvent('mousedown',{bubbles:true}));hit.click();setTimeout(function(){var vs=[].slice.call(d.querySelectorAll('.ant-modal .ant-form-item')).filter(function(x){return x.querySelector('.ant-select')}).map(function(x){return (x.querySelector('.ant-form-item-label label')||{innerText:'?'}).innerText.trim()+'='+((x.querySelector('.ant-select-selection-item')||{innerText:''}).innerText)});res(JSON.stringify(vs));},500);},500);})"
```

期望回读 `["目标保护区=开发网","审批流程=终端区-开发网","文件来源=本地文件"]`。
选「安全桌面」同款，把匹配串换掉即可；§4 键盘路径仍是等价 fallback。

**S3 大文件注入（>1MB 直接走这条，别先试直注入）**：

```powershell
# 后台起 CORS 服务
python <skill>/scripts/serve-cors.py "<文件所在目录>" 18731
agent-browser eval "var fr=document.querySelector('iframe');var w=fr.contentWindow;var d=w.document;fetch('http://127.0.0.1:18731/<文件名>').then(function(r){return r.arrayBuffer()}).then(function(buf){var f=new w.File([new w.Uint8Array(buf)],'<文件名>');var dt=new w.DataTransfer();dt.items.add(f);var inp=d.querySelector('input.upload-input');inp.files=dt.files;inp.dispatchEvent(new w.Event('input',{bubbles:true}));inp.dispatchEvent(new w.Event('change',{bubbles:true}));return new Promise(function(res){setTimeout(function(){var names=[].slice.call(d.querySelectorAll('.ant-modal *')).filter(function(e){return e.children.length===0&&e.innerText&&e.innerText.indexOf('<文件名>')>=0}).map(function(e){return e.innerText.trim()});var sb=[].slice.call(d.querySelectorAll('.ant-modal button')).find(function(b){return b.innerText.indexOf('上传提交')>=0});res(JSON.stringify({fileRows:names,submitDisabled:sb?sb.disabled:'no-btn'}));},1500);});})"
```

回读 `submitDisabled:false` 即按钮已亮。**注入目标注意**：`input[type=file]`
（`input.upload-input`）**不在 `.ant-modal` 里**——它是页面级隐藏上传器
（parentCls=file-uploader），弹窗「选择文件」按钮触发的就是它；往弹窗里找会拿 null。
67MB 文件 fetch→注入→列表出现全程约 3 秒。

**S4 描述 + 提交 + 拿工单号（关键：提交后绝不马上 reload）**：

```powershell
# 描述（React 受控 textarea：原生 setter + input 事件）
agent-browser eval "var fr=document.querySelector('iframe');var w=fr.contentWindow;var d=w.document;var ta=d.querySelector('.ant-modal textarea');var setter=Object.getOwnPropertyDescriptor(w.HTMLTextAreaElement.prototype,'value').set;setter.call(ta,'<描述>');ta.dispatchEvent(new w.Event('input',{bubbles:true}));ta.value.length"
# 提交
agent-browser eval "var d=document.querySelector('iframe').contentDocument;var sb=[].slice.call(d.querySelectorAll('.ant-modal button')).find(function(b){return b.innerText.indexOf('上传提交')>=0});sb.click();'clicked'"
```

**提交后轮询完成信号（不刷新页面！）**，每 6s 一次 eval：

```powershell
agent-browser eval "var d=document.querySelector('iframe').contentDocument;var t=(d.body.innerText||'');var m=/TICKET\s*\d+/.exec(t);JSON.stringify({modal:!!d.querySelector('.ant-modal'),uploading:(t.indexOf('上传中')>=0||t.indexOf('上传进度')>=0),ticket:m?m[0]:''})"
```

- 完成 = `modal:false && uploading:false`（toast TICKET 常 3 秒即逝抓不到，以弹窗关闭+进度消失为准）；
- **为什么不能提前 reload**：`ticket/submit` 200 只是建单，文件本体随后以 `upload-file-aj`
  分块 POST 上传（35MB≈3 块、12s；64MB 更久）。提交后马上 reload 会**掐断在途分块**——
  工单存在但文件没传完，**永远不入列**，表象像「安全桌面区滞后 5–7 分钟」。
  2026-11-24 实测踩坑：sleep 2 就 reload 的 64MB/35MB 单全部失踪，改为轮询后 4 单全成
  （14336/14358/14359/14360）；
- 完成后**再** `location.reload()` 一次，读「我发送的」顶部行拿申请号。

**双区发送（默认）**：S1–S4 走完一区后，重新 S1 开弹窗 → S2 换匹配串选另一区
（安全桌面 = `o.getAttribute('title')==='安全桌面'`，审批流程自动联动 终端区-安全桌面）
→ S3 重新注入（弹窗列表按区独立，同名文件跨区不冲突）→ S4 描述标注区名便于区分。
同区同名文件的重发不与旧单去重：若上一单因提前 reload 被掐断（列表查无此单），
直接重发一单新号即可，被掐断的幽灵单不会入列。

## 10. 直连 API 快路径（2026-12-28）

`scripts/send-fast.mjs` 不启动浏览器，直接调用站点 API；会话缓存在
`%LOCALAPPDATA%\innostar-file-send\session.json`（约 50 分钟有效）。删掉该文件即可强制重新登录。
登录用环境变量 `INNOSTAR_IC_USER` / `INNOSTAR_IC_PASS`；账号不带域时用
`INNOSTAR_IC_DOMAIN`（默认 `innostar-ic`）。

服务端调用顺序：

1. `GET /gapi/publickey` → `POST /gapi/synckey`（生成随机 `sessionKey`，RSA PKCS#1 v1.5 加密成
   `enkey`）→ `POST /gapi/login`（用户名/密码各用 AES `PONG` 加密）→
   `GET /zxfile/accounts/isptlogin/?isp-token=<token>&schema=...` → `GET /zxfile/` 取 `sfcsrftoken`。
2. 用 `sessionKey` 做 AES-256-CBC（CryptoJS/OpenSSL `Salted__` 格式）请求体字段加密；签名串是
   `小写 method\n去掉 /gapi 或 /zxfile 前缀的 path\nJSON body\n`，取 md5 后写成
   `key=<md5>&r=<random>&t=<timestamp>` 再 AES 加密，请求头 `sign` 带密文、`md5data` 带时间戳。
   `/gapi` 用毫秒时间戳，`/zxfile` 用秒；`isp-token`、`isp-token-enkey`、`X-CSRFToken` 均需带齐。
3. 保护区映射取 `POST /gapi/api/ticket/chain`：终端区源区 10，安全桌面=12（chain 2），
   开发网=13（chain 3）。发送每区依次：
   `POST /zxfile/ticket/submit/ {op:'pre'}` → 拿 `repo_id`/`ticket_uuid`；
   `{op:'do', repo_id}` → 拿 `upload_link`；
   `POST <upload_link>?ret-json=1`，请求头带 `Content-Range: bytes start-end/total`、
   `Content-Disposition: attachment; filename="..."`、`Isp-Token`，文件按 8MB 分块；
   `{op:'fin', repo_id, ticket_uuid, msg:{...}}` → `result` 即工单号。
4. `fin` 的 `result` 是权威工单号，不再从响应其它 id 正则抓。脚本默认再调
   `POST /gapi/api/ticket/detail`（`ticket_id` + `role:'standard'` + `source:'own-ticket'`）
   校验票号、文件名/大小和目标区。`--verify` 额外查列表，但列表索引有 1–2s 以上滞后，
   安全桌面可能滞后数分钟；`--check-ticket <id>` 可单独按 detail 核对。

改脚本后至少验证：热缓存小文件单区/双区、冷登录（删除 session.json）、>8MB 文件分块。

## 排错表

| 症状 | 原因 | 处理 |
| --- | --- | --- |
| 证书警告页 / `net::ERR_CERT_COMMON_NAME_INVALID` | 启动没带证书放行 | `agent-browser close` 后带 `--ignore-https-errors` 重开 |
| 命令报 browser not running / 连接失败 | 守护进程闲置 1h 自动退出 | 重跑 login.ps1 |
| 登录后操作被弹回登录页 | isp-token 会话过期 | 重跑 login.ps1 |
| click 报 "Element is covered" | Ant 组件内层元素盖住点击点 | 换键盘路径（focus/press），或点未被盖的相邻元素 |
| eval 返回 `[]` / CSS 报 not found | 目标在 iframe 里，eval/CSS 只看主文档 | 用 `document.querySelector('iframe').contentDocument` 钻进去，或改用 ref |
| upload 命令 Done 但文件没进列表 | upload 对 iframe 内 input 无效 | 用 scripts/inject-upload.ps1 |
| inject-upload.ps1 报 `The filename or extension is too long` | 脚本把文件 base64 塞进 eval 命令行，Windows argv 上限约 32K 字符——实测 98.4MB 文件必炸（TICKET 14045 的小文件没事） | 大文件走「本地 CORS 服务 + 页面 fetch 注入」：后台起 `python <skill目录>/scripts/serve-cors.py <文件目录> 18731`（http.server + CORS + `Access-Control-Allow-Private-Network: true`，2026-11-12 起脚本随 skill 分发；当时用的 `_serve_packages.py` 是临时件未留存），再主文档 eval：(async)→`fetch('http://127.0.0.1:18731/<file>')`→`new w.File([new w.Uint8Array(buf)], name)`→DataTransfer→`el.files=dt.files`→派发 input/change。eval 脚本本身 ~1.4KB，字节走浏览器网络栈不进命令行；inject 后快照核对列表行文件名+大小 |
| toast「文件名xxx已存在」 | 弹窗内按文件名去重 | 换文件名，或删列表行后重注入 |
| 「上传提交」一直灰 | 文件未进列表或有必填项没填 | snapshot 检查弹窗各字段 |
| 提交链路全 200 但「我发送的」列表不见新行 | search/send 200 只代表请求成功，列表未必重渲染；且 `open` 同 URL 是 hash 空导航不刷新 | `agent-browser eval 'location.reload()'` 强刷页面后核对顶部新申请号（2026-11-18 TICKET 14205 实测：ticket/submit + upload-file-aj + search/send 全 200，强刷前列表仍停在 14119） |
| 提交后列表查无此单（大文件尤其） | 提交后马上 reload 掐断了在途 `upload-file-aj` 分块：工单已建但文件没传完，永不入列，表象像「滞后」 | 先 `agent-browser network requests --filter upload` 看最后一个分块有无状态码；缺=被掐断，直接重发一单（幽灵单不入列不冲突）；以后提交后按 §9 S4 轮询「弹窗关闭+无上传进度」，不刷新页面 |
| 强刷后「我发送的」仍无新行 | 见上行；若最后一个分块 200 完整，才是真入列滞后 | 等几分钟再强刷或用列表搜索框按文件名查，**别重发**——急于重试会造重复工单 |
| 流程慢：整页 snapshot 输出几十 KB | `snapshot -i` 会 dump 整个「我发送的」列表表格 | 弹窗交互全程用 §9 eval 直驱（免 snapshot 免 ref）；refs/键盘路径仅作 fallback |
| `.ant-modal` 里找不到 `input[type=file]`（null） | file input 不在弹窗 DOM 内，是页面级隐藏上传器 | 直接 `d.querySelector('input.upload-input')` 注入（§9 S3） |
| 提交后轮询 TICKET toast 扑空 | toast 3 秒即逝，4 秒后查已消失 | `Start-Sleep 2` → `location.reload()` → 读列表顶部行拿申请号（§9 S4），别轮询 |
| tab 变 about:blank / 打开站点报证书警告页 | daemon 丢了带证书放行参数的浏览器（空闲重启/跨会话后常见） | `agent-browser close` + 重跑 login.ps1（幂等，已登录时快速通过） |
