# dts-watch.ps1 - DTS 收件箱常驻监听：服务端推送 WebSocket（事件驱动）+ 低频兜底轮询
# 启动方式：登录时由计划任务/启动目录脚本以隐藏窗口运行；单实例（命名互斥量）。
param(
    [int]$FallbackMinutes = 2,
    [int]$ExpireHours = 24,
    [string]$InboxDir = '',
    [string]$StatePath = '',
    [string]$LogPath = '',
    [string]$BaseUrl = 'https://172.16.31.88',
    [string]$User = '',
    [string]$Password = '',
    [switch]$NoNotify
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'dts-inbox-lib.ps1')
. (Join-Path $PSScriptRoot 'dts-html-lib.ps1')
if (-not $InboxDir) { $InboxDir = $script:DtsDefaultInboxDir }
if (-not $StatePath) { $StatePath = $script:DtsDefaultStatePath }
if (-not $LogPath) { $LogPath = $script:DtsDefaultLogPath }
if ($BaseUrl) { $script:DtsBaseUrl = $BaseUrl.TrimEnd('/') }
$script:DtsWatchMutex = New-Object System.Threading.Mutex($false, 'Local\DTS-Inbox-Watch')
$gotWatch = $false
try { $gotWatch = $script:DtsWatchMutex.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $gotWatch = $true }
if (-not $gotWatch) { exit 0 }

function LogMsg([string]$m) { Write-DtsLog -LogPath $LogPath -Message $m }
$script:lastCheckUtc = [DateTime]::MinValue

function Do-Check([string]$why) {
    try {
        $r = Invoke-DtsCheck -InboxDir $InboxDir -StatePath $StatePath -LogPath $LogPath -ExpireHours $ExpireHours -NoNotify:$NoNotify
        try { $null = Write-DtsInboxHtml -StatePath $StatePath -InboxDir $InboxDir } catch { LogMsg ('HTML 更新失败: ' + $_.Exception.Message) }
        $script:lastCheckUtc = [DateTime]::UtcNow
        LogMsg ('检查完成(' + $why + '): 新增=' + $r.New.Count + ' 过期=' + $r.Expired.Count + ' 错误=' + $r.Errors.Count + ' 待取=' + $r.Pending)
        return $true
    } catch {
        $script:lastCheckUtc = [DateTime]::UtcNow
        $script:DtsConnected = $false
        LogMsg ('检查失败(' + $why + '): ' + $_.Exception.Message)
        return $false
    }
}

function Connect-PushSocket {
    Ensure-DtsSession
    $ws = New-Object System.Net.WebSockets.ClientWebSocket
    $b = $script:DtsBaseUrl.TrimEnd('/')
    $w = 'wss://' + ($b -replace '^https?://', '')
    $uri = [Uri]($w + '/gapi/connect?uid=' + [string]$script:UserId)
    $ws.Options.AddSubProtocol($script:LoginToken)
    $ct = [System.Threading.CancellationToken]::None
    $task = $ws.ConnectAsync($uri, $ct)
    if (-not $task.Wait(15000)) { $ws.Dispose(); throw 'WS 连接超时' }
    $sub = '{"sender":"' + [string]$script:UserId + '","event":"SAFETY_NOTIFY"}'
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($sub)
    $ws.SendAsync((New-Object 'System.ArraySegment[byte]' -ArgumentList @(,$bytes)), [System.Net.WebSockets.WebSocketMessageType]::Text, $true, $ct).Wait(5000) | Out-Null
    return $ws
}

LogMsg ('DTS 监听启动（兜底轮询 ' + $FallbackMinutes + ' 分钟）')
$fallbackSec = [Math]::Max(1, $FallbackMinutes) * 60
$backoff = 5
$first = $true
while ($true) {
    if ($first) {
        $first = $false
        [void](Do-Check '启动')
    } elseif ((([DateTime]::UtcNow - $script:lastCheckUtc).TotalSeconds -ge $fallbackSec)) {
        [void](Do-Check '定时兜底')
    }
    $ws = $null
    try {
        $ws = Connect-PushSocket
        LogMsg ('WS 已连接 uid=' + [string]$script:UserId)
        $backoff = 5
        $pendingEvent = $false
        $eventAt = [DateTime]::MinValue
        $buf = New-Object byte[] 65536
        $seg = New-Object 'System.ArraySegment[byte]' -ArgumentList @(,$buf)
        $recvTask = $null
        while ($ws.State -eq [System.Net.WebSockets.WebSocketState]::Open) {
            $nowUtc = [DateTime]::UtcNow
            if (($nowUtc - $script:lastCheckUtc).TotalSeconds -ge $fallbackSec) {
                [void](Do-Check '定时兜底')
            }
            if ($pendingEvent -and (($nowUtc - $eventAt).TotalSeconds -ge 0.8)) {
                $pendingEvent = $false
                [void](Do-Check '推送事件')
            }
            # 注意：.NET Framework 的 ClientWebSocket 取消挂起的 ReceiveAsync 会直接把连接 abort，
            # 所以这里不取消接收任务，只等它完成/超时（超时后继续等同一个任务）。
            if ($null -eq $recvTask) { $recvTask = $ws.ReceiveAsync($seg, [System.Threading.CancellationToken]::None) }
            if (-not $recvTask.IsCompleted) {
                try { [void]$recvTask.Wait(300) } catch { }
                if (-not $recvTask.IsCompleted) { continue }
            }
            if ($recvTask.IsFaulted -or $recvTask.IsCanceled) { throw 'WS 接收失败' }
            $r = $recvTask.Result
            $recvTask = $null
            if ($r.MessageType -eq [System.Net.WebSockets.WebSocketMessageType]::Close) { break }
            $ms = New-Object System.IO.MemoryStream
            $ms.Write($buf, 0, $r.Count)
            while (-not $r.EndOfMessage) {
                $t2 = $ws.ReceiveAsync($seg, [System.Threading.CancellationToken]::None)
                if (-not $t2.Wait(15000)) { throw 'WS 分片接收超时' }
                $r = $t2.Result
                $ms.Write($buf, 0, $r.Count)
            }
            $text = [System.Text.Encoding]::UTF8.GetString($ms.ToArray())
            $ms.Dispose()
            $evt = ''
            try { $jj = $text | ConvertFrom-Json; if ($jj.PSObject.Properties['Event']) { $evt = [string]$jj.Event } } catch { }
            if ($evt) { LogMsg ('WS 事件: ' + $evt) } else { LogMsg ('WS 消息: ' + $text.Substring(0, [Math]::Min(160, $text.Length))) }
            if ($evt -eq 'TICKET_NOTIFY' -or $evt -eq 'REFRESH_FLAG' -or $evt -eq 'SAFETY_NOTIFY') {
                $pendingEvent = $true
                $eventAt = [DateTime]::UtcNow
            }
        }
    } catch {
        LogMsg ('WS 异常: ' + $_.Exception.Message)
    } finally {
        if ($ws) { try { $ws.Dispose() } catch { } }
    }
    $script:DtsConnected = $false
    LogMsg ('WS 断开，' + $backoff + ' 秒后重连')
    Start-Sleep -Seconds $backoff
    $backoff = [Math]::Min(60, $backoff * 2)
    [void](Do-Check '重连补查')
}
