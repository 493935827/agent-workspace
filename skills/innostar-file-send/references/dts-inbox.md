# DTS 收件箱自动收 / 固定取（dts-inbox 工具）

2026-12-29 实现并上线。目标：自动看 DTS（https://172.16.31.88，开发网）「我收到的」有没有新东西；有新条目就先下载到临时文件夹；取件走固定流程（用户指定路径 -> 移出去）；落盘 24 小时未取自动删除。

## 默认路径（可用参数覆盖）

| 用途 | 默认路径 |
|---|---|
| 临时文件夹（待取文件） | `C:\Users\E0465\dts-inbox` |
| 状态清单 | `C:\Users\E0465\dts-inbox-state.json` |
| 日志 | `C:\Users\E0465\dts-inbox.log` |
| 收件箱页面（HTML） | `C:\Users\E0465\dts-inbox.html` |
| 登录自启脚本（非管理员回退） | `C:\Users\E0465\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Startup\DTS-Inbox-Watch.vbs`、`...\Startup\DTS-Inbox-Server.vbs` |
| 本地 Web 控制台（交互操作） | `http://127.0.0.1:18790/`（由 `dts-server.ps1` 提供） |

凭据沿用用户级环境变量 `INNOSTAR_IC_USER` / `INNOSTAR_IC_PASS`（进程环境读不到时回退读 User 级注册表）。

## 脚本（scripts/）

| 文件 | 作用 |
|---|---|
| `dts-proto.ps1` | 纯 .NET HTTP 登录链（复用 update-aws.ps1 协议）+ 收件列表 + 文件下载 + 文件夹 zip-task 下载 |
| `dts-inbox-lib.ps1` | 状态清单（命名互斥量保护）、增量检查、24h 过期清理、取出（移动）、桌面通知 |
| `dts-inbox.ps1` | 单次检查：拉列表 -> 新条目下载 -> 清理过期 -> 通知 |
| `dts-take.ps1` | 固定取件流程：`-Dest <路径> [-Name <文件>] [-Ticket <工单号>]` |
| `dts-list.ps1` | 查看待取条目与到期时间；`-All` 看各状态计数与明细 |
| `dts-watch.ps1` | 常驻监听：DTS 推送 WebSocket（事件驱动）+ 2 分钟兜底轮询（`-FallbackMinutes` 可调）；单实例（`Local\DTS-Inbox-Watch` 互斥量） |
| `dts-setup.ps1` | 注册登录自启并启动监听 + Web 控制台；`-Uninstall` 移除自启并停止相关进程 |
| `dts-html-lib.ps1` | 状态清单 -> 单文件 HTML 渲染（`Write-DtsInboxHtml`） |
| `dts-html.ps1` | 手动重新生成收件箱 HTML |
| `dts-send-lib.ps1` | 纯 HTTP 发件（发送文件申请：pre/do/上传/提交，逆向自门户前端） |
| `dts-server.ps1` | 本地 Web 控制台（HttpListener `127.0.0.1:18790`）：页面 + /api/check /api/take /api/file /api/reveal /api/send |

## 行为规则

- **首次运行建立基线**：状态清单不存在时，把当前「我收到的」全部条目标记为已见（`baseline`），不下载。之后只把清单里没见过的条目自动收。`-IncludeExisting` 或 `-Ticket <工单号>` 可手动补收历史条目（`-Ticket` 只补 baseline/error 状态的对应工单）。
- **条目键**：接口返回的 `id` 是文件内容哈希，同内容不同工单的条目 `id` 相同（实测 `speed-fast-large.bin` 15128/15124、`ATOM_HTOL.7z` 14938/14937 的 id 完全一样），所以本地键用 `ticket_id + '|' + uuid`（uuid 逐条唯一）。
- **落盘**：文件保留原名；文件夹条目由服务端 zip-task 打包后存为 `<文件夹名>.zip`；重名（临时文件夹里已有同名文件）自动改成 `<名>__t<工单号>[.ext]`，再冲突加 `_2` 等；清单里 `name` 记原文件名、`savedName` 记落盘名。下载先写 `.part`，大小与接口 `size` 一致才改名落盘。
- **过期**：自落盘时刻起满 24 小时（`-ExpireHours` 可改）未取 -> 下一次检查运行时删除本地文件并标 `expired`；之后不会重新自动下载。逐条独立计时。若待取文件在临时文件夹里已丢失 -> 标 `missing`。
- **取出**：默认取走全部 `pending`；`-Name`（匹配落盘名或原文件名，不区分大小写）/`-Ticket` 可指定。目标目录不存在自动创建；目标已有同名文件不覆盖，自动 `<名>_1`、`_2`... 并提示；同盘直接移动，跨盘先复制校验大小再删源；源文件大小与记录不符则拒取并保持待取；源路径必须在临时文件夹内。成功的条目标 `taken` 并记 `takenTo`；失败保持 `pending`。
- **服务端**：只读「我收到的」列表和下载，绝不触碰 DTS 服务的删除（沿用「永不点删除」规则）；过期清理只删本地临时文件。
- **通知**：每发现新条目弹一次 Windows 桌面通知（WinRT toast，以 Windows PowerShell AUMID 展示），内容带文件名与取件提示；不弹过期提醒（到期直接删）。

## 触发机制（为什么是事件驱动 + 兜底）

- 门户前端自带服务端推送 WebSocket：`wss://172.16.31.88/gapi/connect?uid=<用户id>`，登录 token 作为 WebSocket subprotocol；连上后发 `{"sender":"<uid>","event":"SAFETY_NOTIFY"}` 订阅。实测能收到 `连接服务端成功通知`、`SAFETY_NOTIFY`（告警/待办快照）等消息，事件类型还包括 `TICKET_NOTIFY`、`REFRESH_FLAG`、`LOGOUT`。
- `dts-watch.ps1` 收到 `TICKET_NOTIFY` / `REFRESH_FLAG` / `SAFETY_NOTIFY` 后去抖 0.8s 触发一次检查；每 2 分钟兜底检查一次（2026-12-30 由 30 分钟改短：实测新收件到达本身不一定会推事件，ticket 15184 10:57:46 到达后约 3 分钟无任何 WS 消息，而 15182 是碰巧借另一 socket 连接引发的 SAFETY_NOTIFY 被立即检出）；WS 断开按 5->60s 退避重连并立即补查；启动时先查一次。
- 实测：常驻进程连上 WS 后持续在线，收到服务端 `SAFETY_NOTIFY` 推送并触发了检查（日志 `检查完成(推送事件)`）。
- 注意：.NET Framework 的 ClientWebSocket 取消挂起的 ReceiveAsync 会直接 abort 连接，所以接收用长驻任务 + 等待超时（不取消），超时继续等同一任务。

## 自启

- 本机非管理员，`schtasks /SC ONLOGON` 创建失败（Access denied），`dts-setup.ps1` 自动回退写登录启动脚本 `...\Startup\DTS-Inbox-Watch.vbs`（WScript 隐藏窗口启动 `dts-watch.ps1`）与 `...\Startup\DTS-Inbox-Server.vbs`（启动 `dts-server.ps1`），并立即以隐藏窗口启动两者。计划任务若可用则优先用计划任务 `DTS-Inbox-Watch` / `DTS-Inbox-Server` 并清掉对应启动脚本。
- 卸载：`powershell -NoProfile -ExecutionPolicy Bypass -File <skill目录>\scripts\dts-setup.ps1 -Uninstall`（删启动脚本/计划任务并结束监听与控制台进程）。

## 常用命令

```powershell
$S = '<skill目录>\scripts'   # 例: C:\Users\E0465\.agents\skills\innostar-file-send\scripts

# 手动检查一次（不含通知）
powershell -NoProfile -ExecutionPolicy Bypass -File $S\dts-inbox.ps1 -NoNotify

# 看待取清单 / 到期时间
powershell -NoProfile -ExecutionPolicy Bypass -File $S\dts-list.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File $S\dts-list.ps1 -All

# 固定取件流程（用户指定路径）
powershell -NoProfile -ExecutionPolicy Bypass -File $S\dts-take.ps1 -Dest 'D:\收件'
powershell -NoProfile -ExecutionPolicy Bypass -File $S\dts-take.ps1 -Dest 'D:\收件' -Name 'report.zip'

# 补收基线里的历史条目
powershell -NoProfile -ExecutionPolicy Bypass -File $S\dts-inbox.ps1 -Ticket 15131
```

## 收件箱页面（HTML）

- `C:\Users\E0465\dts-inbox.html`：单文件离线页面，浏览器直接打开。顶部统计（待取 / 2 小时内到期 / 已取走 / 已过期 / 失败或丢失 / 基线已见）；待取卡片显示文件名、工单、大小、下载时间、到期时间与剩余倒计时，「打开文件」「所在文件夹」用 file:// 链接直达本地；取件记录表（已取走 / 过期删除 / 文件丢失 / 下载失败）；折叠的基线已见清单。
- 刷新：`dts-inbox.ps1`、`dts-take.ps1`、常驻监听每次检查后都会自动重写该 HTML；页面每 60 秒自动刷新；也可手动跑 `dts-html.ps1` 立即重生成。页面图标（蓝底白色收件托盘+向下箭头）以内联 SVG data URI 嵌入，同时用作 favicon 和标题旁 logo，单文件仍自包含。
- 渲染验证（2026-12-30）：临时状态（2 个待取含中文/空格/括号文件名、1 个缺失、1 个已取走、1 个过期、1 个失败、1 条基线）生成测试页，Chrome 131 headless dump-dom 渲染通过：2 张待取卡，统计 2/1/1/1/1/1，记录与基线表齐全，中文/空格文件名 file:// 链接百分号编码正确。

## 本地 Web 控制台（交互操作，2026-12-30）

- 地址 `http://127.0.0.1:18790/`（`dts-server.ps1` 常驻；由 `dts-setup.ps1` 一并注册自启并启动；单实例互斥量 `Local\DTS-Inbox-Server`；仅监听 127.0.0.1）。页面由服务器每次请求实时生成（与 `C:\Users\E0465\dts-inbox.html` 同一模板）：以 http 打开时显示交互区，file:// 离线打开仍是只读快照并提示控制台地址。
- 页面能做的操作：
  - 取走文件：输入目标目录（自动记住上次值，可一键填 Downloads）→「取走全部待取」，或卡片上「取走此文件」；「打开文件」经 `/api/file?name=`（txt/log/md/csv/json/png/jpg/gif/webp/pdf/html 内联，html 带 CSP sandbox，其余按附件下载；核验路径必须在临时目录内）；「所在文件夹」调 explorer 选中该文件。
  - 传文件到 DTS：选择 1..N 个文件 + 描述（可选）+ 接收人（留空=当前账号）+ 目标保护区（开发网/安全桌面/终端区/研发网_EDA 可多选）→ 逐文件逐保护区建工单（每个文件×每个保护区各一张），完成后显示工单号。
  - 立即检查收件（`/api/check`，等价 dts-inbox.ps1）、打开临时文件夹。
- 安全：状态变更接口（`/api/take`、`/api/check`、`/api/reveal`、`/api/send`）要求请求头 `X-DTS-UI: 1`（跨站表单/请求无法带自定义头，缺头返回 403）。
- 纯 HTTP 发件流程（`dts-send-lib.ps1` 的 `Send-DtsFileToZones`）：
  1. `POST /gapi/api/ticket/chain` `{src_zone_id:<当前区>,use_scope:1}` 取目标保护区可用审批流程（chain_id 与 tab_info.custom 描述字段）；
  2. `POST /zxfile/ticket/submit/` `{op:'pre'}` → repo_id, ticket_uuid；
  3. `{op:'do',repo_id}` → upload_link, ticket_uuid；
  4. `POST <upload_link>?ret-json=1&parent_dir=/&relative_path=&uuid=..&filelist=..&resumable*..` 以 octet-stream 分块上传（1MB/块；头 Isp-Token / Content-Disposition / Content-Range / X-Custom-Relative-Path；0 字节文件 Content-Range 用 `bytes 0-0/1`）；
  5. `{op:'fin',repo_id,ticket_uuid,msg}`，msg 含 src_zone_id/dst_zone_id/files(='/上传名')/chain_id/zg_id/zg_node_id/zone_flag/src_type='local'/rcv_type=['user']/custom_list/custom_list_en（按流程 custom 字段生成，描述 formId=5）/designated_review=[]/recipient_user=[{node_id:'',zone_id:0,ou:[],group:[],users:<loginName 逗号分隔>,server:''}]。
- 实测：纯 HTTP 发件工单 15182（手工链路）、15184/15185/15186/15188（库/页面 API 链路，含 安全桌面 12 区）；0 字节文件首次报 `HTTP 400 Invalid Content-Range restart`，按上改 Content-Range 后上传 200；页面 API 取件（`/api/take`）已由用户实际操作走通（11:07 把 5 个待取文件取到 Downloads）。
- 发件门户（2026-12-31）：`dts-server.ps1` 新增 `-SendBaseUrl`，默认 `https://172.16.15.88`（发件走该门户会话，发完恢复收件会话；收件箱仍用 `dts-proto.ps1` 默认的 `https://172.16.31.88` 开发网）。本机 2026-12-31 到 31.88 不可达（VPN 未连）时报 `temptoken failed: HTTP 0`，切 15.88 后经控制台 `/api/send` 发往开发区验证通过（工单 15222、15223）；其他网络环境可用 `-SendBaseUrl` 覆盖。

## 状态清单（dts-inbox-state.json）

- 根：`version`、`initialized`、`lastCheck`、`items`（键为 `ticket_id|uuid`）。
- 条目状态：`baseline`（基线已见）、`pending`（已下载待取）、`taken`（已取走）、`expired`（过期已删）、`missing`（待取文件丢失）、`error`（下载失败，下次检查重试，带 `lastError`）。
- 字段：`itemId/ticketId/name/type/size/mtime/repoId/uuid/savedName/savePath/downloadedAt/expiresAt/takenAt/takenTo/expiredAt` 等（ISO 8601 时间，UTC）。

## 实测与未验证边界（2026-12-29）

已验证：
- 协议库登录/列表/下载：真实路径首次运行建立基线（20 条已见，不下载）；临时沙盒中从基线移除一条 51B 条目后检出并下载成功；`dts-take.ps1` 移出成功并标 taken；目标同名自动改名 `conflict_1.txt` 且不覆盖旧文件；过期条目被删除并标 expired；缺失文件标 missing 且退出码 1；`-Ticket` 补收成功；`dts-list.ps1` 显示待取与剩余分钟数。
- 常驻监听：隐藏窗口启动、单实例互斥量、WS 连接 & 事件接收、事件触发检查、30 分钟兜底计时、与检查共用同一登录会话。
- 桌面通知：WinRT toast API 调用返回成功（toast ok=True）。
- 2026-12-30：纯 HTTP 发件打通（见上），ticket 15182 新建后经 SAFETY_NOTIFY 事件触发的检查自动下载到 inbox；ticket 15184 到达后 3 分钟无 WS 事件，确认新收件本身不保证推送 → 兜底轮询由 30 分钟改为 2 分钟。

未验证/边界（如实标注）：
- 新收件到达不保证有推送事件：WS 事件只见过连接/连接断开广播引发的 SAFETY_NOTIFY，未观察到收件专属的 TICKET_NOTIFY/REFRESH_FLAG；发现延迟上界 = 兜底轮询间隔（默认 2 分钟）。
- 发往 安全桌面/终端区/研发网_EDA 的工单不会出现在开发网会话的「我收到的」列表（跨区，本页收件只跟当前 开发网 区）；本机只验证了 开发网→开发网 的收件闭环与 安全桌面 工单创建。
- 文件夹条目的 zip-task 下载：收件箱 20 条全是 `file` 类型；zip-task 端点按 flow.md §8 实现，未实测，失败会记 `error` 并在下次检查重试，日志保留原因。
- 登录自启脚本的「重新登录触发」未实际注销验证（VBS 内容已检查；监听进程已由同一条隐藏启动命令跑起来并稳定在线）。
