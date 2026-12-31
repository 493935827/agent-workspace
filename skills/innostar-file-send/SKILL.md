---
name: innostar-file-send
description: Automate the innostar-ic 文件收发 system at https://172.16.15.88 via direct HTTP (fast path) with agent-browser fallback — log in with env-var credentials, submit 发送文件申请 (目标保护区默认开发网), download files from 我收到的 (never click 删除), and pack arbitrary resources to 7z offline archives (pack-to-dts merged — pip/npm/URL/本地目录/VSIX) then upload them to 开发网. Use when the user asks to send/transfer files via the innostar-ic system, log into 172.16.15.88, download from 我收到的, or says 打包到DTS/下到DTS/放到DTS/离线包/离线安装/打包传上去, or says 发布aws to export the agent-workspace offline package and distribute it to both 安全桌面 and 开发网.
---

# Innostar 文件收发 + 打包上传自动化（直连 API 优先）

优先用直连 HTTP 完成发送，agent-browser 仅作兜底与调试，在 innostar-ic 内网文件系统完成三件事：

1. **发送**：登录 +「发送文件申请」提交（**默认双区：安全桌面 + 开发网各一 TICKET**，2026-11-24 用户规则；仅当用户明确点名单区/其他接收人才减改）
2. **接收**：从「我收到的」列表下载文件/文件夹（服务端打 zip），**绝不触碰删除按钮**
3. **打包上传管线**（pack-to-dts 已于 2026-11-12 合并入本 skill）：任意资源 → 7z 离线包 → 直接传上开发网

实测记录：发送 TICKET 14045/14048（2026-11）；下载两条落盘路径 2026-11-12 走通。

## 前提

- Node.js 18+（快路径；本机 `node` 可用）
- `agent-browser` 全局可用（仅浏览器兜底需要；`npm i -g agent-browser`，官方源超时可加 `--registry=https://registry.npmmirror.com`）；本机装有系统版 Chrome（agent-browser 自动发现，无需 `agent-browser install`）
- 用户级环境变量已配好凭据（凭据永不进命令行/脚本/历史）：

  ```powershell
  [Environment]::SetEnvironmentVariable('INNOSTAR_IC_USER','<账号>','User')
  [Environment]::SetEnvironmentVariable('INNOSTAR_IC_PASS','<密码>','User')
  ```

- 打包脚本需 Python 3 与 7-Zip（`C:\Program Files\7-Zip\7z.exe`）

## 发送流程（摘要）

**首选 = 直连 HTTP `scripts/send-fast.mjs`**（无浏览器、无固定 sleep；会话缓存在 `%LOCALAPPDATA%\innostar-file-send\session.json`，约 50 分钟有效；过期自动用环境变量重新登录）：

```powershell
node <skill目录>\scripts\send-fast.mjs --file "D:\path\to\file.exe" [--description "描述"] [--zones 安全桌面,开发网]
```

- 默认双区各一 TICKET，两区并行；工单号取自 `op=fin` 返回的 `result`（权威值，不再用正则从多个 id 字段里抓），随后用 `ticket/detail` 校验票号、文件名/大小和目标区
- 实测（2026-12-28）：热缓存小文件单区约 0.7s、双区约 0.9s（含 detail 校验）；冷登录单区约 2.1s；9MB 单区约 1.4–2.2s。小文件比旧浏览器路径快约 15–30x；**100x 不可达**，每次发送至少需要 `pre → do → upload → fin` 四段串行请求，大文件仍受内网 3–5MB/s 限制
- 默认已校验 ticket detail；`--verify` 额外查「我发送的」列表（列表索引滞后，可能等数秒，安全桌面更久），`--check-ticket <id>` 可单独按 detail 核对。`--json` 输出结构化结果，`--debug` 打印每阶段耗时
- 上传按 8MB 分块发送，`Content-Range` 连续；改分块逻辑后至少用 >8MB 文件实测
- 失败时先看 stderr；会话失效或报错时删 `%LOCALAPPDATA%\innostar-file-send\session.json` 再重跑（会自动重新登录）

**兜底 = 浏览器脚本 `scripts/send-file.ps1`**（直连脚本失败或需要人工确认页面元素时用；实测当前环境小文件双区 27.5s，历史记录 15.4s）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File <skill目录>\scripts\send-file.ps1 -File "D:\path\to\file.exe" [-Description "描述"] [-Zones 安全桌面,开发网]
```

- 该路径工单号**仍需和「我发送的」列表核对一次**；响应里其它 id 字段曾致误抓（实测脚本报 14213 而列表真号 14385/14386）
- **agent 调用姿势**：分离启动 + 日志轮询（`Start-Process -RedirectStandardOutput out.log ... -PassThru` 后轮询日志出现 `TOTAL`）；不要在工具会话里管道捕获嵌套 powershell 的输出（孙进程继承 stdout 句柄不释放，`| Out-String` 会永久挂死）
- 浏览器脚本保持在 PS5.1 下 `EAP=Continue` + 显式校验；`agent-browser eval` 返回值会被再 JSON 编码一层，断言用无引号纯字符串协议（`ses=true` / `armed=true` / `modal=false up=false`）

**手动 eval 路径**（仅调试/脚本失效时用）和浏览器兜底步骤见 [flow.md §9](references/flow.md)。不要整页 `snapshot -i`——它会 dump 整个列表表格（几十 KB），是流程最大耗时源。

## 接收下载流程（摘要，实测 2026-11-12）

- 操作图标是**行悬停时 React 注入**的 `<i class="op-icon">`，snapshot 拿不到 ref、CSS 不穿 iframe → 唯一路径是主文档 eval 钻 iframe JS 点击
- **只匹配 `title === '下载'`（fa-arrow-to-bottom），永不匹配/点击 `title === '删除'`（fa-trash-alt）**
- 文件行：GET `/zxfile/lib/<repo>/file/<名>?dl=1` → 302 → `/zxfile/fs/files/<uuid>/<名>`，**原文件名**落盘
- 文件夹行：POST `zip-task/` → 轮询 `query-zip-progress` → GET `/zxfile/fs/zip/<uuid>`，落盘名是**时间戳 `yyyyMMddHHmmss.zip`**（不是文件夹名），zip 内带 `<文件夹名>/` 前缀
- 落盘目录：Chrome 默认 `C:\Users\<user>\Downloads`

逐条命令与 eval 模板见 [flow.md §8](references/flow.md)。

## 通用打包（pack-to-dts 合并，脚本在 scripts/pack/）

场景判断：pip 包 → `pack-pip.py`；npm 包 → `pack-npm.py`；URL/GitHub Release/安装包 → `pack-url.py`；本地路径/git clone → `pack-local.py`；VS Code 扩展 → `pack-vsix.py`。不确定时先问用户。

```powershell
python <skill目录>/scripts/pack/pack-pip.py  --packages "pandas"        --output-dir <目标目录>
python <skill目录>/scripts/pack/pack-npm.py  --packages "react"        --output-dir <目标目录>
python <skill目录>/scripts/pack/pack-url.py  --urls "https://..."      --output-dir <目标目录>
python <skill目录>/scripts/pack/pack-local.py --paths "D:\config"      --output-dir <目标目录>
python <skill目录>/scripts/pack/pack-vsix.py --extensions "ms-python.python" --output-dir <目标目录>
```

统一约定：7z 根目录包一层 `<包名>/`，内含下载物 + `使用说明.txt`；**Python 包默认目标 3.10 + win_amd64**（`--python-version` 可覆盖）；VSIX 输入 `publisher.extension`，多个用 `|` 分隔。

## 打包 → 上传管线（默认双区）

用户说「打包传上去 / 打包到开发网 / 下到 DTS」时：`pack-*.py` 出包 → `send-fast.mjs` 发送，**默认双区：安全桌面 + 开发网各一 TICKET，都要报给用户**（2026-11-24 用户规则，与发布aws一致）；接收用户默认当前账号；仅当用户明确点名单区或其他接收人才减改。安全桌面区工单入列滞后 5–7 分钟，别因列表暂无新行而重发。

## 发布 agent-workspace（触发词「发布aws」）

用户说「发布aws / 发布 agent-workspace 版本」时，**先 export、再分发**，顺序固定。**agent-workspace 离线包默认双区（安全桌面 + 开发网）各一 TICKET——用户说「传一份 / 传到 dts」也不减区，仅当明确点名只发某区才单区**（2026-11-18 用户规则）：

1. **先 export 出包**：`agentctl export`（可选 `--with-wheels`/`--with-npm`）重打 agent-workspace 离线包，默认产物 `dist/agent-workspace-v<版本>-offline.zip`（自动排除 .env/local.yaml 机密、生成清单与 SHA-256 校验）。先看 dist/ 实际产物名与时间戳，必要时 `--dry-run` 预演。
2. **再双区分发**：用 `send-fast.mjs` 对导出的 zip 一次发双区，**两个区各一个 TICKET，都要报给用户**；描述注明「agent-workspace 离线包 <版本/commit>」。包体 7 MB 级直接走快路径的 8MB 分块上传，不再受浏览器注入 argv 上限限制。

## DTS 收件箱自动收 / 固定取（dts-*.ps1，2026-12-29）

自动看 DTS「我收到的」有没有新东西：新条目先下载到临时文件夹，24 小时未取自动删除；取件走固定流程（用户指定路径移出）。

- 脚本：`scripts/dts-inbox.ps1`（单次检查）、`dts-take.ps1`（固定取件）、`dts-list.ps1`（查待取）、`dts-watch.ps1`（常驻监听：推送 WS + 2 分钟兜底）、`dts-setup.ps1`（登录自启/启动，`-Uninstall` 卸载）、`dts-server.ps1`（本地 Web 控制台）、`dts-send-lib.ps1`（纯 HTTP 发件）；公共库 `dts-proto.ps1` / `dts-inbox-lib.ps1`。
- 默认路径：临时文件夹 `C:\Users\E0465\dts-inbox`、状态 `C:\Users\E0465\dts-inbox-state.json`、日志 `C:\Users\E0465\dts-inbox.log`。首次运行只建基线（既有条目标已见、不下载）；之后新条目自动下载（重名加 `__t<工单号>` 后缀），满 24h 未取自动删文件并标 expired；服务端「我收到的」不动（永不点删除）。
- 取件（用户说「取 dts 到 <路径>」时跑这条固定流程）：
  `powershell -NoProfile -ExecutionPolicy Bypass -File <skill目录>\scripts\dts-take.ps1 -Dest "<路径>" [-Name <文件>] [-Ticket <工单号>]`
  默认取全部待取；目标同名自动 `_1` 改名不覆盖；失败保持待取。
- 新条目桌面通知；`dts-list.ps1` 看待取与到期；`-IncludeExisting` / `-Ticket <id>` 手动补收基线历史。
- 自启：非管理员下 `schtasks ONLOGON` 不可用，`dts-setup.ps1` 回退写 `Startup\DTS-Inbox-Watch.vbs` 并隐藏窗口启动监听；单实例互斥量。
- 本地 Web 控制台（可交互）：`http://127.0.0.1:18790/`（`dts-server.ps1`，由 `dts-setup.ps1` 一并自启/启动）。页面里可直接取走文件（填目标目录，或一键用 Downloads；卡片上「取走此文件」）、传文件到 DTS（多选文件、描述、接收人留空=自己、目标保护区可多选；每个文件×每个保护区各一张工单）、立即检查收件、打开临时文件夹/所在文件夹；状态接口要求请求头 `X-DTS-UI: 1`。发往其他保护区的工单不会出现在开发网「我收到的」。
- 收件箱页面：`C:\Users\E0465\dts-inbox.html`（浏览器打开；每次检查/取件后自动重写，60 秒自动刷新；也可运行 `dts-html.ps1` 手动重生成），显示待取卡片、到期倒计时、取件记录与基线清单；file:// 打开是只读快照。
- 细则、状态清单、实测记录与未验证边界见 [references/dts-inbox.md](references/dts-inbox.md)。

## 硬性坑位（实测结论）

- **不要为提速加 sleep/轮询**：快路径的延迟下限是服务端四段串行 API；加固定等待只会变慢。
- **会话缓存敏感**：`%LOCALAPPDATA%\innostar-file-send\session.json` 含登录 token，不要提交/外传；删除它即可强制重新登录。
- **账号域名**：`INNOSTAR_IC_USER` 可带域（`innostar-ic.<user>`）或不带（当前 Windows 用户）；不带时用 `INNOSTAR_IC_DOMAIN`，默认 `innostar-ic`。密码只从环境变量读取，不落盘。
- **工单号**：直连路径以 `op=fin` 返回的 `result` 为准，不要再用响应中其它 id 正则抓。
- **大文件**：8MB 分块、`Content-Range` 必须连续；超过 8MB 的改动至少用真实大文件走通一次。
- **浏览器兜底**：iframe 边界、Ant Select 遮挡、同名去重、自签证书、agent-browser 会话过期、手动 eval 双引号问题等约束见 [flow.md](references/flow.md)；只在快路径失败时处理。

逐条命令、实测 ref 示例与排错表见 [references/flow.md](references/flow.md)。
