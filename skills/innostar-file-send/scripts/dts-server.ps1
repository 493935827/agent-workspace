# dts-server.ps1 - DTS 收件箱本地 Web 控制台（默认 http://127.0.0.1:18790/）
# 提供交互页面 + API：/api/check 立即检查、/api/take 取走文件、/api/file 下载/打开待取文件、
# /api/reveal 打开资源管理器、/api/send 传文件到 DTS（纯 HTTP 发送申请）。
# 单实例（Local\DTS-Inbox-Server 互斥量）；状态变更接口要求请求头 X-DTS-UI: 1（防跨站表单）。
param(
    [int]$Port = 18790,
    [string]$InboxDir = '',
    [string]$StatePath = '',
    [string]$LogPath = '',
    [string]$SendBaseUrl = 'https://172.16.15.88',
    [string]$AppUrl = ''
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'dts-inbox-lib.ps1')
. (Join-Path $PSScriptRoot 'dts-html-lib.ps1')
. (Join-Path $PSScriptRoot 'dts-send-lib.ps1')
if (-not $InboxDir) { $InboxDir = $script:DtsDefaultInboxDir }
if (-not $StatePath) { $StatePath = $script:DtsDefaultStatePath }
if (-not $LogPath) { $LogPath = $script:DtsDefaultLogPath }
if (-not $AppUrl) { $AppUrl = ('http://127.0.0.1:' + $Port + '/') }
if (-not $AppUrl.EndsWith('/')) { $AppUrl = $AppUrl + '/' }
if (-not (Test-Path -LiteralPath $InboxDir)) { New-Item -ItemType Directory -Force -Path $InboxDir | Out-Null }
$script:DtsServeMutex = New-Object System.Threading.Mutex($false, 'Local\DTS-Inbox-Server')
$gotServe = $false
try { $gotServe = $script:DtsServeMutex.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $gotServe = $true }
if (-not $gotServe) { exit 0 }

function LogSrv([string]$m) { Write-DtsLog -LogPath $LogPath -Message ('[web] ' + $m) }
function Get-ZoneName([string]$z) {
    switch ($z) { '10' { return '终端区' } '11' { return '研发网_EDA' } '12' { return '安全桌面' } '13' { return '开发网' } default { return $z } }
}
function Send-Json([System.Net.HttpListenerContext]$ctx, [int]$code, $obj) {
    $json = $obj | ConvertTo-Json -Depth 8 -Compress
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($json)
    $ctx.Response.StatusCode = $code
    $ctx.Response.ContentType = 'application/json; charset=utf-8'
    $ctx.Response.Headers['Cache-Control'] = 'no-store'
    $ctx.Response.ContentLength64 = $bytes.Length
    $ctx.Response.OutputStream.Write($bytes, 0, $bytes.Length)
    $ctx.Response.Close()
}
function Send-Text([System.Net.HttpListenerContext]$ctx, [int]$code, [string]$text, [string]$type = 'text/plain; charset=utf-8') {
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($text)
    $ctx.Response.StatusCode = $code
    $ctx.Response.ContentType = $type
    $ctx.Response.Headers['Cache-Control'] = 'no-store'
    $ctx.Response.ContentLength64 = $bytes.Length
    $ctx.Response.OutputStream.Write($bytes, 0, $bytes.Length)
    $ctx.Response.Close()
}
function Read-JsonBody([System.Net.HttpListenerContext]$ctx) {
    $reader = New-Object System.IO.StreamReader($ctx.Request.InputStream, [System.Text.Encoding]::UTF8)
    $text = $reader.ReadToEnd()
    $reader.Close()
    if (-not $text -or -not $text.Trim()) { return @{} }
    return ($text | ConvertFrom-Json)
}
function Get-Prop($b, [string]$name) {
    if ($null -eq $b) { return '' }
    if ($b -is [hashtable]) { if ($b.ContainsKey($name)) { return [string]$b[$name] } else { return '' } }
    if ($b.PSObject.Properties[$name]) { $v = $b.$name; if ($null -eq $v) { return '' }; return [string]$v }
    return ''
}

$listener = New-Object System.Net.HttpListener
$listener.Prefixes.Add($AppUrl)
try { $listener.Start() } catch { LogSrv ('Web 控制台启动失败: ' + $_.Exception.Message); exit 1 }
LogSrv ('Web 控制台已启动: ' + $AppUrl)

while ($listener.IsListening) {
    $ctx = $null
    try { $ctx = $listener.GetContext() } catch { break }
    try {
        $path = $ctx.Request.Url.AbsolutePath
        if ($path.Length -gt 1 -and $path.EndsWith('/')) { $path = $path.TrimEnd('/') }
        $method = $ctx.Request.HttpMethod

        if ($method -eq 'POST' -and (@('/api/take', '/api/check', '/api/reveal', '/api/send') -contains $path)) {
            if ([string]$ctx.Request.Headers['X-DTS-UI'] -ne '1') {
                Send-Json $ctx 403 @{ ok = $false; error = 'forbidden: missing X-DTS-UI header' }
                continue
            }
        }

        if ($method -eq 'GET' -and ($path -eq '/' -or $path -eq '/index.html')) {
            try {
                $p = Write-DtsInboxHtml -StatePath $StatePath -InboxDir $InboxDir -AppUrl $AppUrl
                $page = [System.IO.File]::ReadAllText($p, [System.Text.Encoding]::UTF8)
                Send-Text $ctx 200 $page 'text/html; charset=utf-8'
            } catch {
                Send-Text $ctx 500 ('页面生成失败: ' + $_.Exception.Message)
            }
            continue
        }
        if ($method -eq 'GET' -and $path -eq '/favicon.ico') {
            $ctx.Response.StatusCode = 204
            $ctx.Response.Close()
            continue
        }
        if ($method -eq 'GET' -and $path -eq '/api/file') {
            $name = [string]$ctx.Request.QueryString['name']
            if (-not $name) { Send-Json $ctx 400 @{ ok = $false; error = 'missing name' }; continue }
            $ent = Invoke-DtsStateLock -Action {
                $state = Read-DtsState -StatePath $StatePath
                $found = $null
                foreach ($k in @($state.items.Keys)) {
                    $e = $state.items[$k]
                    if ([string]$e['savedName'] -ieq $name) { $found = $e; break }
                }
                if ($found) { return @{ savePath = [string]$found['savePath']; status = [string]$found['status'] } }
                return $null
            }
            if (-not $ent) { Send-Json $ctx 404 @{ ok = $false; error = 'item not found' }; continue }
            $full = [string]$ent['savePath']
            if (-not $full) { Send-Json $ctx 404 @{ ok = $false; error = 'no file path' }; continue }
            $inboxFull = [System.IO.Path]::GetFullPath($InboxDir).TrimEnd('\') + '\'
            $fullPath = [System.IO.Path]::GetFullPath($full)
            if (-not $fullPath.StartsWith($inboxFull, [System.StringComparison]::OrdinalIgnoreCase)) { Send-Json $ctx 400 @{ ok = $false; error = 'path outside inbox' }; continue }
            if (-not (Test-Path -LiteralPath $fullPath)) { Send-Json $ctx 404 @{ ok = $false; error = 'file not on disk' }; continue }
            $fi = Get-Item -LiteralPath $fullPath
            $ext = $fi.Extension.ToLower()
            $mime = 'application/octet-stream'
            $inline = $false
            switch ($ext) {
                '.txt' { $mime = 'text/plain; charset=utf-8'; $inline = $true }
                '.log' { $mime = 'text/plain; charset=utf-8'; $inline = $true }
                '.md' { $mime = 'text/plain; charset=utf-8'; $inline = $true }
                '.csv' { $mime = 'text/plain; charset=utf-8'; $inline = $true }
                '.json' { $mime = 'text/plain; charset=utf-8'; $inline = $true }
                '.html' { $mime = 'text/html; charset=utf-8'; $inline = $true }
                '.htm' { $mime = 'text/html; charset=utf-8'; $inline = $true }
                '.png' { $mime = 'image/png'; $inline = $true }
                '.jpg' { $mime = 'image/jpeg'; $inline = $true }
                '.jpeg' { $mime = 'image/jpeg'; $inline = $true }
                '.gif' { $mime = 'image/gif'; $inline = $true }
                '.webp' { $mime = 'image/webp'; $inline = $true }
                '.pdf' { $mime = 'application/pdf'; $inline = $true }
                default { $mime = 'application/octet-stream'; $inline = $false }
            }
            $dispType = 'attachment'
            if ($inline) { $dispType = 'inline' }
            $ctx.Response.StatusCode = 200
            $ctx.Response.ContentType = $mime
            $ctx.Response.Headers['X-Content-Type-Options'] = 'nosniff'
            if ($ext -eq '.html' -or $ext -eq '.htm') { $ctx.Response.Headers['Content-Security-Policy'] = 'sandbox' }
            $ctx.Response.Headers['Content-Disposition'] = $dispType + "; filename*=UTF-8''" + [System.Uri]::EscapeDataString($fi.Name)
            $ctx.Response.ContentLength64 = $fi.Length
            $fsIn = [System.IO.File]::OpenRead($fullPath)
            try {
                $buf = New-Object byte[] 131072
                while (($n = $fsIn.Read($buf, 0, $buf.Length)) -gt 0) { $ctx.Response.OutputStream.Write($buf, 0, $n) }
            } finally { $fsIn.Close() }
            $ctx.Response.Close()
            continue
        }
        if ($method -eq 'POST' -and $path -eq '/api/check') {
            try {
                Connect-Dts
                $r = Invoke-DtsCheck -InboxDir $InboxDir -StatePath $StatePath -LogPath $LogPath
                try { $null = Write-DtsInboxHtml -StatePath $StatePath -InboxDir $InboxDir -AppUrl $AppUrl } catch { }
                $newList = @()
                foreach ($e in @($r.New)) { $newList += @{ savedName = [string]$e['savedName']; name = [string]$e['name']; ticketId = [string]$e['ticketId']; size = $e['size'] } }
                $expList = @()
                foreach ($e in @($r.Expired)) { $expList += [string]$e['savedName'] }
                LogSrv ('手动检查: 新增=' + $newList.Count + ' 过期=' + $expList.Count + ' 待取=' + $r.Pending)
                Send-Json $ctx 200 @{ ok = $true; new = $newList; expired = $expList; errors = @($r.Errors); pending = $r.Pending }
            } catch {
                LogSrv ('手动检查失败: ' + $_.Exception.Message)
                Send-Json $ctx 200 @{ ok = $false; error = $_.Exception.Message }
            }
            continue
        }
        if ($method -eq 'POST' -and $path -eq '/api/take') {
            try {
                $b = Read-JsonBody $ctx
                $dest = Get-Prop $b 'dest'
                $name = Get-Prop $b 'name'
                $ticket = Get-Prop $b 'ticket'
                if (-not $dest) { Send-Json $ctx 200 @{ ok = $false; error = '请先填写目标目录' }; continue }
                $r = Invoke-DtsTake -Dest $dest -Name $name -TicketId $ticket -InboxDir $InboxDir -StatePath $StatePath -LogPath $LogPath
                try { $null = Write-DtsInboxHtml -StatePath $StatePath -InboxDir $InboxDir -AppUrl $AppUrl } catch { }
                $moved = @()
                foreach ($m in @($r['Moved'])) { $moved += @{ name = [string]$m['name']; to = [string]$m['to']; renamed = [bool]$m['renamed'] } }
                $errs = @()
                foreach ($er in @($r['Errors'])) { $errs += [string]$er }
                LogSrv ('取件: 移动=' + $moved.Count + ' 错误=' + $errs.Count + ' 目标=' + $dest)
                Send-Json $ctx 200 @{ ok = ($errs.Count -eq 0); moved = $moved; errors = $errs; message = [string]$r['Message'] }
            } catch {
                LogSrv ('取件失败: ' + $_.Exception.Message)
                Send-Json $ctx 200 @{ ok = $false; error = $_.Exception.Message }
            }
            continue
        }
        if ($method -eq 'POST' -and $path -eq '/api/reveal') {
            try {
                $b = Read-JsonBody $ctx
                $name = Get-Prop $b 'name'
                $explorer = Join-Path $env:SystemRoot 'explorer.exe'
                if ($name) {
                    $ent = Invoke-DtsStateLock -Action {
                        $state = Read-DtsState -StatePath $StatePath
                        $found = $null
                        foreach ($k in @($state.items.Keys)) {
                            $e = $state.items[$k]
                            if ([string]$e['savedName'] -ieq $name) { $found = $e; break }
                        }
                        if ($found) { return [string]$found['savePath'] }
                        return ''
                    }
                    $inboxFull = [System.IO.Path]::GetFullPath($InboxDir).TrimEnd('\') + '\'
                    if (-not $ent) { Send-Json $ctx 200 @{ ok = $false; error = '找不到条目' }; continue }
                    $fullPath = [System.IO.Path]::GetFullPath($ent)
                    if (-not $fullPath.StartsWith($inboxFull, [System.StringComparison]::OrdinalIgnoreCase)) { Send-Json $ctx 200 @{ ok = $false; error = '路径不在临时目录内' }; continue }
                    if (-not (Test-Path -LiteralPath $fullPath)) { Send-Json $ctx 200 @{ ok = $false; error = '文件不在临时目录' }; continue }
                    Start-Process -FilePath $explorer -ArgumentList ('/select,"' + $fullPath + '"')
                } else {
                    Start-Process -FilePath $explorer -ArgumentList ('"' + $InboxDir + '"')
                }
                Send-Json $ctx 200 @{ ok = $true }
            } catch {
                Send-Json $ctx 200 @{ ok = $false; error = $_.Exception.Message }
            }
            continue
        }
        if ($method -eq 'POST' -and $path -eq '/api/send') {
            $tmp = ''
            try {
                $name = [string]$ctx.Request.QueryString['name']
                $desc = [string]$ctx.Request.QueryString['desc']
                $zonesRaw = [string]$ctx.Request.QueryString['zones']
                $recipient = ([string]$ctx.Request.QueryString['recipient']).Trim()
                $zones = @()
                foreach ($z in ($zonesRaw -split ',')) {
                    $zi = 0
                    if ([int]::TryParse($z.Trim(), [ref]$zi)) { $zones += $zi }
                }
                if ($zones.Count -eq 0) { $zones = @(13) }
                if (-not $name) { Send-Json $ctx 200 @{ ok = $false; error = '缺少文件名' }; continue }
                $fname = [System.IO.Path]::GetFileName($name)
                foreach ($ch in [System.IO.Path]::GetInvalidFileNameChars()) { $fname = $fname.Replace([string]$ch, '_') }
                if (-not $fname) { $fname = 'upload.bin' }
                $stageDir = Join-Path $env:TEMP 'dts-send-staging'
                if (-not (Test-Path -LiteralPath $stageDir)) { New-Item -ItemType Directory -Force -Path $stageDir | Out-Null }
                $stageSub = Join-Path $stageDir ([Guid]::NewGuid().ToString('N'))
                New-Item -ItemType Directory -Force -Path $stageSub | Out-Null
                $tmp = Join-Path $stageSub $fname
                $fsOut = [System.IO.File]::Create($tmp)
                $inp = $ctx.Request.InputStream
                $buf = New-Object byte[] 131072
                $total = 0L
                try {
                    while (($n = $inp.Read($buf, 0, $buf.Length)) -gt 0) { $fsOut.Write($buf, 0, $n); $total += $n }
                } finally { $fsOut.Close() }
                LogSrv ('传文件: ' + $fname + ' (' + $total + 'B) -> 保护区 ' + ($zones -join ',') + ' 接收人=' + $(if ($recipient) { $recipient } else { '(自己)' }))
                # 发件走独立门户会话（默认 15.88 文件收发；收件箱仍用 dts-proto 默认的 31.88），
                # 发完恢复原会话，避免 /api/check 的收件会话被发件门户覆盖。
                $savedDts = @{
                    DtsBaseUrl = $script:DtsBaseUrl; IspToken = $script:IspToken; TempToken = $script:TempToken
                    Csrf = $script:Csrf; SignRequired = $script:SignRequired; SignKey = $script:SignKey; Enkey = $script:Enkey
                    LoginToken = $script:LoginToken; UserId = $script:UserId; LoginName = $script:LoginName
                    CurrentZone = $script:CurrentZone; CurrentZoneId = $script:CurrentZoneId
                    Cookies = $script:Cookies; DtsConnected = $script:DtsConnected
                    DtsUser = $script:DtsUser; DtsPassword = $script:DtsPassword; DtsDomain = $script:DtsDomain
                }
                try {
                    Connect-Dts -BaseUrl $SendBaseUrl
                    $res = Send-DtsFileToZones -FilePath $tmp -Description $desc -ZoneIds $zones -Recipient $recipient -NoConnect
                } finally {
                    foreach ($k in $savedDts.Keys) { Set-Variable -Name $k -Value $savedDts[$k] -Scope Script -Force }
                }
                $tickets = @()
                foreach ($t in @($res.Tickets)) { $tickets += @{ zoneId = [int]$t.zoneId; zoneName = (Get-ZoneName ([string]$t.zoneId)); ticketId = [string]$t.ticketId } }
                $errs = @()
                foreach ($er in @($res.Errors)) { $errs += [string]$er }
                $tk = ($tickets | ForEach-Object { '#' + $_.ticketId + '@' + $_.zoneName }) -join ' '
                $erTxt = ''
                if ($errs.Count -gt 0) { $erTxt = ' | ' + ($errs -join '; ') }
                LogSrv ('传文件结果: 工单=' + $tk + ' 错误=' + $errs.Count + $erTxt)
                Send-Json $ctx 200 @{ ok = ($errs.Count -eq 0 -and $tickets.Count -gt 0); tickets = $tickets; errors = $errs }
            } catch {
                LogSrv ('传文件失败: ' + $_.Exception.Message)
                Send-Json $ctx 200 @{ ok = $false; error = $_.Exception.Message }
            } finally {
                if ($tmp -and (Test-Path -LiteralPath $tmp)) { Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue }
                if ($stageSub -and (Test-Path -LiteralPath $stageSub)) { Remove-Item -LiteralPath $stageSub -Recurse -Force -ErrorAction SilentlyContinue }
            }
            continue
        }
        Send-Json $ctx 404 @{ ok = $false; error = 'not found' }
    } catch {
        try { Send-Json $ctx 500 @{ ok = $false; error = $_.Exception.Message } } catch { }
        try { LogSrv ('请求异常: ' + $_.Exception.Message) } catch { }
    }
}
