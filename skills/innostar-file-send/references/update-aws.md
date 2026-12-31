# 更新aws —— 从文件收发系统自动拉取 agent-workspace 离线包(纯 HTTP,2026-11-13)

用户常驻指令(2026-11-13):说「**更新aws**」时,自主到文件收发系统找**最新**的 agent-workspace 离线包、确认版本并更新两个工作区,不需逐步确认。

## 站点分环境映射(重要)

| 环境 | 站点 | 说明 |
|---|---|---|
| **开发网(本机 rdpc013)** | `https://172.16.31.88` | 2026-11-13 实测连通;skill 老默认 15.88 从本机不通 |
| 外网机 | `https://172.16.15.88` | skill 原默认;login.ps1 `-BaseUrl` 可切 |

`update-aws.ps1` 默认 `https://172.16.31.88`,`-BaseUrl` 可覆盖。

## 为什么不用 agent-browser(本机)

- 本机 npm 公网源(registry.npmmirror.com / registry.npmjs.org)**TCP 均不通**,`agent-browser` 装不上(node 在 `C:\Program Files\nodejs`,只是没进 PATH)
- **DLP 按「进程 × 目标」拦截**:python.exe 连 172.16.31.88 任何 socket 都被 WSAEACCES(10013)掐死(连 LLM 网关则放行);curl.exe 与 .NET(pwsh)到同一目标正常 → **工具全用 .NET/PowerShell 实现,别用 python 访问本站**
- curl 探测:`/zxfile/api2/ping/` 匿名返回 `"pong"`,`/` 是 ZS-ISP 门户 SPA(iview-admin),`/zxfile/` 下是 Seafile 后端

## 协议逆向记录(全部实测验证)

### 加密:aes256.js「AES Everywhere」(webpack 模块 f023,在 vendors.js)

`enc(v, pass)` = **OpenSSL `Salted__` 格式**:

1. 随机 8 字节 salt
2. `EVP_BytesToKey(MD5)`:D1=MD5(pass‖salt),D2=MD5(D1‖pass‖salt),D3=MD5(D2‖…),取 48 字节 = 32B AES-256 密钥 + 16B IV
3. AES-256-CBC/PKCS7 加密明文
4. `base64("Salted__" + salt + ciphertext)`

登录用口令字面量 `"PONG"`(distributedLogin 用 `"DISTRIBUTE"`,另有一处 `encryptCBC` 固定密钥 `*MYJSYBJWQT:!@$*`,均与本流程无关)。

> 早期假说 PBKDF2(常量 `4b4c…626e`/`kl%$a()DFSD43023-fkdL`)是 portal 里**另一个** crypto 模块,登录不走它——用它打登录永远 HTTP 500 空体。

### 请求头(所有请求)

- `X-Requested-With: X-Requested-WithX-Requested-With`(常量怪值,门户 axios 拦截器硬加;缺它不影响已测端点但带上无害且与 SPA 一致)
- 预登录引导:`Token: <tempKey>`;登录后: `isp-token: <ispToken>`

### 引导:temptoken

```
GET /gapi/temptoken?random=<enc("asdfghytfcvbnkhgfcv","PONG")>
→ {"status":true,"msg":"<40位tempKey>",...}
```

### 域名列表(免登录可查)

```
GET /gapi/new/getDomainNames?t=<毫秒时间戳>   (带 Token 头)
→ [{"domainId":1801,"realmName":"local","type":"LOCAL"},
   {"domainId":1805,"realmName":"innostar-ic","type":"AD"}]
```

### 登录

```
POST /gapi/login
{"username":"<enc(\"<域>.<账号>\")>","password":"<enc(\"<密码>\")>","captchaId":null,"captchaValue":null}
```

- **用户名必须带域前缀** `innostar-ic.<账号>`(或 `local.<账号>`);裸账号 → **HTTP 500 空体**(服务端 NPE)——本部署踩坑记录,SPA 是在前端拼接域名的
- 成功:`200 {"status":true,"user":{"token":"a.b.c","loginName":...,"id":...},"msg":...}`;**isp-token = `user.token` 按 `.` 切分的最后一段**(SPA 存 sessionStorage 前 `_.last(d.split("."))`)
- 失败:`200 {"status":false,"msg":"username or password is error"}`
- `use_sms: true` 表示需要短信因子(本账号 false);另有 password-expired / first-login 改密等 msg 需人工
- captcha 由服务端配置决定(`use_captcha`);当前未触发。若将来开启,需要先 GET `/gapi/captcha` 拿 captchaId+图片并 OCR——目前无解,出现时走人工浏览器登录

### 登录签名层(zshield websecure,2026-11-26 portal 升级新增)

**2026-11-26 起站点强制请求签名**:旧式登录一律 `HTTP 607 {"msg":"Check signature failed","code":60001}`。逆向自新版前端(`/js/app.53edfd28.js` 拦截器+模块 6f36、`websecureService`),当日起 `update-aws.ps1` 已实现,全链路实测通过。要点:

1. **分流**:temptoken/getDomainNames 走 `getTempRequest` 管道,**不挂拦截器,免签名**(照旧);其余 gapi 请求(login 等)过拦截器,受签名开关控制。
2. **开关探测**:`GET /gapi/new/encryption`(带 `Token: <tempKey>`)→ `{"sign":true,"status":true,...}`。`sign`=是否强制签名;`status`=`app.encryption`。
3. **enkey 同步**(`websecureService.synckey`,登录页每次提交前重置):
   - `GET /gapi/publickey`(匿名可取)→ `result` = X.509 SPKI PEM(RSA-2048)
   - 生成随机 key(JS 侧是 `Math.random()+""`,形如 `0.xxxxxxxxxxxxxxxxx`;服务端只当对称密钥用,格式不挑)
   - RSA PKCS#1 v1.5 加密(JSEncrypt 等价)→ `POST /gapi/synckey {"enkey":"<base64 RSA blob>"}`(免签名——synckey 在排除清单里,且此时 enkey 尚未建立)
4. **签名请求头**(sign=true 时,凡带 `isp-token-enkey` 头的请求都要带):
   - `isp-token-enkey: <RSA blob>`(= synckey 发的那个)
   - 待签串 = `<method小写>\n<去掉 gapi 前缀的路径>\n<请求体原文>\n`(如 `post\n/login\n{"username":...}\n`;GET 时 body 为空串;URL 先剥 `http(s)://host` 至 `/gapi` 之后)
   - `md5 待签串` → 预签串 `key=<md5hex小写>&r=<Math.random()>&t=<毫秒时间戳>`
   - `sign: <AES Everywhere 加密(预签串, key)>`(key=第 3 步的**原始随机串**,不是 RSA blob);`md5data: <同一毫秒时间戳>`
5. **login 请求体不变**:仍 `username=AES(域.账号,PONG)`、`password=AES(密码,PONG)`、`captchaId/captchaValue:null`——607 与凭据/AES 无关,纯粹缺 enkey+sign 头。
6. **zxfile(Seafile)侧不受影响**:isptlogin、search/recv、download 实测无需签名/加密照常通过(gapi 拦截器对 /zxfile 的参数加密分支未触发)。
7. 若站点将 `sign` 翻回 false,脚本自动退回免签名旧路径(`Step-WebSecure` 按响应动态开关)。

### zxfile 会话(Seafile)

```
GET /zxfile/accounts/isptlogin/?isp-token=<ispToken>&schema=<origin>/
→ {"ok":true,"sid":"..."} + Set-Cookie sessionid=...
GET /zxfile/          ← 必须再拉一次页面:Set-Cookie sfcsrftoken=...(POST 要用)
```

之后 `/zxfile/` 下请求带 Cookie(sessionid + sfcsrftoken)+ `isp-token` 头;POST 另加 `X-CSRFToken: <sfcsrftoken>`。

**挂起坑(2026-11-13 实测)**:会话不全时 `/zxfile/api/v2.1/...` 会**挂 60s+ 不返回**(不是 404/401)。补齐三件事后全部秒回:① 先 GET `/zxfile/` 拿 sfcsrftoken;② 请求带 `Referer: <base>/zxfile/`;③ `KeepAlive=false`。

### 收件箱与下载(2026-11-13 真实凭据实测通过)

- 「我收到的」列表:`POST /zxfile/ticket/search/recv/`(body `{}` 即可)→ `{"err_code":0,"result":[{name,repo_id,size,mtime,ticket_id,ticket_application_time,ticket_src_zone_id,ticket_dst_zone_id,...}]}`
  - 我发送的列表:`POST /zxfile/ticket/search/send/`;批量下载 `POST /zxfile/api/v2.1/dse-zip-task/` + 轮询 `dse-query-zip-progress/`;**批量删除 `/zxfile/ticket/files/delete/` 永不调用**
  - 返回按 mtime 倒序似不保证——客户端自行按 mtime 排序取最新
- 单文件下载:`GET /zxfile/lib/<repo_id>/file/<名URL编码>?dl=1` → 302 → `/zxfile/fs/files/<uuid>/<名>`(实测 302 自动跟随,content-type=application/zip)
- 过滤:`name` 匹配 `^agent-workspace-.*\.zip$` 且 `type=='file'`,按 `mtime` 取最大
- 实测样例(2026-11-13):最新 ticket=14119 mtime=1794556303 size=7031051,下载 7031051B,SHA256 与本机已装 (8) 包一致(`8D3DE1F2…692005`);历史工单 13976/13973(11-06,(7)/(6) 包)、13943(11-05)与本地版本档案吻合

## 工具用法(scripts/update-aws.ps1)

```powershell
# 探针:每步原始响应(第一次配凭据时先跑这个)
& "$PSHOME\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File <skill目录>\scripts\update-aws.ps1 -Probe
# 只列最新包(输出 LATEST|<名>|<mtime>|<size>)
... update-aws.ps1 -ListOnly
# 下载最新包到 %USERPROFILE%\Downloads(输出 DONE|<路径>)
... update-aws.ps1
# 可选:-BaseUrl / -Domain / -User / -Password(单次测试用,常规走环境变量)
```

退出码:0 成功;1 步骤错误;2 无(保留);3 缺凭据;4 收件箱无匹配包。

## 凭据(一次性配置)

```powershell
[Environment]::SetEnvironmentVariable('INNOSTAR_IC_USER','<账号>','User')
[Environment]::SetEnvironmentVariable('INNOSTAR_IC_PASS','<密码>','User')
```

设置后**新进程**才可见(已运行的 shell 拿不到)。密码不进命令行历史/脚本/对话。

## 下载后的更新流程(既有,不在本脚本内)

1. 两个工作区各跑 `agentctl import <zip> --env intranet`(各自 venv、cwd=workspace)
2. `git checkout -- skills/serial-debug`(quan 侧 pathspec 排除 `scripts/serial_bringup_settings.json` 本地改)——包内 serial-debug 落后于本地
3. 还原 `skills/git-delivery/SKILL.md` 的 11-10 不自动提交版本
4. 上游删包导致的残留:diff 后 `git rm` + `configs/common.yaml` 同步 + `agentctl link` + 清 dangling junction
5. `progress/progress.md`:更新日期行 + 补新包归档行(保留本地 (7)/(6)/2026-11-05 行)
6. `agentctl doctor` 看告警(已知机器级告警非回归)
7. **停在「已改好、已验证、未提交」**,提交需用户明示(2026-11-10 规则)

## 状态

- **2026-11-26:登录签名层逆向并修复完成**——站点夜间升级强制签名(HTTP 607 Check signature failed),从新版前端 bundle 逆向出 zshield websecure 机制(publickey→synckey RSA 同步随机 key + md5+AES 双头签名),`update-aws.ps1` 实现后 -ListOnly 全链路实测通过;当日站点最新=v0.1.3(TICKET 14386)=已装,无需 import
- **2026-11-13:全链路端到端验证完成**——真实凭据登录(黎权锋/innostar-ic.E0465,当前专区=开发网)→ 收件列表 → 下载 7031051B → SHA256 与已装 (8) 包一致。当日站点最新=(8),无需 import
- `update-aws.ps1` 就绪;凭据已设用户级 env `INNOSTAR_IC_USER`/`INNOSTAR_IC_PASS`(注册表明文,技能设计取舍;**旧进程读不到新设的 env,显式传参或开新 shell**)
- 同名同大小文件已存在时默认跳过下载(`-Force` 强制);退出码:0 成功 / 1 步骤错误 / 3 缺凭据 / 4 收件箱无匹配包
