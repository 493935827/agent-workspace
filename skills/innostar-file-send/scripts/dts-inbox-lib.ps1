# dts-inbox-lib.ps1 - DTS 收件箱本地逻辑：状态清单 / 增量检查 / 过期清理 / 取出 / 桌面通知
. (Join-Path $PSScriptRoot 'dts-proto.ps1')

$script:DtsDefaultInboxDir = (Join-Path $env:USERPROFILE 'dts-inbox')
$script:DtsDefaultStatePath = (Join-Path $env:USERPROFILE 'dts-inbox-state.json')
$script:DtsDefaultLogPath = (Join-Path $env:USERPROFILE 'dts-inbox.log')

function Write-DtsLog {
    param([string]$LogPath, [string]$Message)
    if (-not $LogPath) { return }
    try {
        $dir = Split-Path -Parent $LogPath
        if ($dir -and -not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
        if (Test-Path -LiteralPath $LogPath) {
            $fi = Get-Item -LiteralPath $LogPath
            if ($fi.Length -gt 4194304) { Move-Item -LiteralPath $LogPath -Destination ($LogPath + '.1') -Force -ErrorAction SilentlyContinue }
        }
        $line = ('[' + [DateTimeOffset]::Now.ToString('yyyy-MM-dd HH:mm:ss zzz') + '] ' + $Message) + [Environment]::NewLine
        [System.IO.File]::AppendAllText($LogPath, $line, (New-Object System.Text.UTF8Encoding($false)))
    } catch { }
}

function Send-DtsToast {
    param([string]$Title, [string]$Message)
    try {
        $null = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
        $null = [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime]
        $tpl = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
        $nodes = $tpl.GetElementsByTagName('text')
        $nodes.Item(0).AppendChild($tpl.CreateTextNode($Title)) | Out-Null
        $nodes.Item(1).AppendChild($tpl.CreateTextNode($Message)) | Out-Null
        $toast = [Windows.UI.Notifications.ToastNotification]::new($tpl)
        $appId = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
        $notifier = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId)
        $notifier.Show($toast)
        return $true
    } catch { return $false }
}

function Invoke-DtsStateLock {
    param([scriptblock]$Action, [int]$TimeoutMs = 15000)
    $mutex = New-Object System.Threading.Mutex($false, 'Local\DTS-Inbox-State')
    $acquired = $false
    try {
        try { $acquired = $mutex.WaitOne($TimeoutMs) } catch [System.Threading.AbandonedMutexException] { $acquired = $true }
        if (-not $acquired) { throw '状态文件被占用（等待锁超时）' }
        return (& $Action)
    } finally {
        if ($acquired) { try { $mutex.ReleaseMutex() } catch { } }
        $mutex.Dispose()
    }
}

function Read-DtsState {
    param([string]$StatePath)
    $state = @{ version = 1; initialized = $false; lastCheck = $null; items = @{} }
    if (Test-Path -LiteralPath $StatePath) {
        $raw = [System.IO.File]::ReadAllText($StatePath, [System.Text.Encoding]::UTF8)
        if ($raw.Trim()) {
            $j = $raw | ConvertFrom-Json
            if ($j.PSObject.Properties['version'] -and $j.version) { $state.version = [int]$j.version }
            if ($j.PSObject.Properties['initialized']) { $state.initialized = [bool]$j.initialized }
            if ($j.PSObject.Properties['lastCheck'] -and $j.lastCheck) { $state.lastCheck = [string]$j.lastCheck }
            if ($j.PSObject.Properties['items'] -and $j.items) {
                foreach ($p in $j.items.PSObject.Properties) {
                    $e = @{}
                    foreach ($q in $p.Value.PSObject.Properties) { $e[$q.Name] = $q.Value }
                    $state.items[$p.Name] = $e
                }
            }
        }
    }
    return $state
}

function Write-DtsState {
    param([string]$StatePath, [hashtable]$State)
    $dir = Split-Path -Parent $StatePath
    if ($dir -and -not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    $json = $State | ConvertTo-Json -Depth 8
    $tmp = $StatePath + '.tmp'
    [System.IO.File]::WriteAllText($tmp, $json, (New-Object System.Text.UTF8Encoding($false)))
    if (Test-Path -LiteralPath $StatePath) { Remove-Item -LiteralPath $StatePath -Force -ErrorAction SilentlyContinue }
    Move-Item -LiteralPath $tmp -Destination $StatePath -Force
}

function Get-DtsItemKey {
    param([object]$Item)
    # 接口返回的 id 是文件内容哈希：同内容不同 ticket 的条目 id 相同，不能当条目键；uuid 逐条唯一
    if ($Item.uuid) { return ([string]$Item.ticket_id + '|' + [string]$Item.uuid) }
    return ([string]$Item.ticket_id + '|' + [string]$Item.repo_id + '|' + [string]$Item.name + '|' + [string]$Item.id)
}

function Resolve-DtsSaveName {
    param([object]$Item, [string]$InboxDir)
    $orig = [string]$Item.name
    if (-not $orig) { $orig = 'unnamed' }
    $isFile = ([string]$Item.type -eq 'file')
    $safe = $orig
    if (-not $isFile) { $safe = $orig + '.zip' }
    foreach ($ch in [System.IO.Path]::GetInvalidFileNameChars()) { $safe = $safe.Replace([string]$ch, '_') }
    $safe = $safe.Trim()
    if (-not $safe) { $safe = 'unnamed' }
    $ext = ''
    $stem = $safe
    $dot = $safe.LastIndexOf('.')
    if ($dot -gt 0) { $stem = $safe.Substring(0, $dot); $ext = $safe.Substring($dot) }
    $ticket = [string]$Item.ticket_id
    $candidate = $safe
    $i = 0
    while (Test-Path -LiteralPath (Join-Path $InboxDir $candidate)) {
        $i++
        if ($i -eq 1) { $candidate = $stem + '__t' + $ticket + $ext }
        else { $candidate = $stem + '__t' + $ticket + '_' + $i + $ext }
    }
    return $candidate
}

function Invoke-DtsCheck {
    param(
        [string]$InboxDir = $script:DtsDefaultInboxDir,
        [string]$StatePath = $script:DtsDefaultStatePath,
        [string]$LogPath = $script:DtsDefaultLogPath,
        [switch]$IncludeExisting,
        [string]$TicketId = '',
        [int]$ExpireHours = 24,
        [switch]$NoNotify,
        [switch]$NoLog
    )
    if (-not (Test-Path -LiteralPath $InboxDir)) { New-Item -ItemType Directory -Force -Path $InboxDir | Out-Null }
    $items = $null
    try {
        $items = Get-DtsInboxItems
    } catch {
        $script:DtsConnected = $false
        try {
            Ensure-DtsSession -Force
            $items = Get-DtsInboxItems
        } catch {
            $msg = '收件列表拉取失败: ' + $_.Exception.Message
            if (-not $NoLog) { Write-DtsLog -LogPath $LogPath -Message $msg }
            throw $msg
        }
    }
    $items = @($items)
    $now = [DateTimeOffset]::UtcNow
    $work = {
        $state = Read-DtsState -StatePath $StatePath
        $firstRun = -not [bool]$state.initialized
        $newToDownload = New-Object System.Collections.ArrayList
        $newlyDownloaded = New-Object System.Collections.ArrayList
        $expiredList = New-Object System.Collections.ArrayList
        $errorList = New-Object System.Collections.ArrayList
        $baselineCount = 0
        foreach ($it in $items) {
            $key = Get-DtsItemKey $it
            $matchTicket = ($TicketId -and ([string]$it.ticket_id -eq $TicketId))
            $want = $false
            if (-not $state.items.ContainsKey($key)) {
                if ($firstRun -and -not $IncludeExisting -and -not $matchTicket) {
                    $state.items[$key] = @{
                        itemId = $key; ticketId = $it.ticket_id; name = [string]$it.name; type = [string]$it.type;
                        size = $it.size; repoId = $it.repo_id; uuid = $it.uuid; status = 'baseline';
                        seenAt = $now.ToString('o')
                    }
                    $baselineCount++
                } else {
                    $want = $true
                }
            } else {
                $st = [string]$state.items[$key]['status']
                if ($st -eq 'error') { $want = $true }
                if ($matchTicket -and ($st -eq 'baseline' -or $st -eq 'error')) { $want = $true }
            }
            if ($want) { [void]$newToDownload.Add($it) }
        }
        foreach ($it in $newToDownload) {
            $key = Get-DtsItemKey $it
            $isFile = ([string]$it.type -eq 'file')
            $saveName = Resolve-DtsSaveName -Item $it -InboxDir $InboxDir
            $dest = Join-Path $InboxDir $saveName
            try {
                if ($isFile) { $null = Save-DtsItemFile -Item $it -DestPath $dest }
                else { $null = Save-DtsItemFolder -Item $it -DestPath $dest }
                $dl = [DateTimeOffset]::UtcNow
                $state.items[$key] = @{
                    itemId = $key; ticketId = $it.ticket_id; name = [string]$it.name; type = [string]$it.type;
                    size = $it.size; mtime = $it.mtime; repoId = $it.repo_id; uuid = $it.uuid;
                    status = 'pending'; savedName = $saveName; savePath = $dest;
                    downloadedAt = $dl.ToString('o'); expiresAt = $dl.AddHours($ExpireHours).ToString('o')
                }
                [void]$newlyDownloaded.Add($state.items[$key])
            } catch {
                $em = [string]$_.Exception.Message
                $state.items[$key] = @{
                    itemId = $key; ticketId = $it.ticket_id; name = [string]$it.name; type = [string]$it.type;
                    size = $it.size; repoId = $it.repo_id; uuid = $it.uuid; status = 'error';
                    lastError = $em; attemptedAt = $now.ToString('o')
                }
                [void]$errorList.Add(('下载失败 [' + [string]$it.name + '] ticket=' + [string]$it.ticket_id + ': ' + $em))
            }
        }
        $inboxFull = [System.IO.Path]::GetFullPath($InboxDir).TrimEnd('\') + '\'
        foreach ($k in @($state.items.Keys)) {
            $e = $state.items[$k]
            if ([string]$e['status'] -ne 'pending') { continue }
            $p = [string]$e['savePath']
            $exists = ($p -and (Test-Path -LiteralPath $p))
            $expires = $null
            if ($e['expiresAt']) { try { $expires = [DateTimeOffset]::Parse([string]$e['expiresAt']) } catch { } }
            if ($expires -and $expires -le $now) {
                if ($exists) {
                    $full = [System.IO.Path]::GetFullPath($p)
                    if ($full.StartsWith($inboxFull, [System.StringComparison]::OrdinalIgnoreCase)) {
                        Remove-Item -LiteralPath $full -Force -ErrorAction SilentlyContinue
                    }
                }
                $e['status'] = 'expired'
                $e['expiredAt'] = $now.ToString('o')
                $state.items[$k] = $e
                [void]$expiredList.Add($e)
            } elseif (-not $exists) {
                $e['status'] = 'missing'
                $e['missingAt'] = $now.ToString('o')
                $state.items[$k] = $e
                [void]$errorList.Add(('待取文件已不在临时目录，标记 missing: ' + [string]$e['savedName']))
            }
        }
        $pendingCount = 0
        foreach ($k in $state.items.Keys) { if ([string]$state.items[$k]['status'] -eq 'pending') { $pendingCount++ } }
        $state.initialized = $true
        $state.lastCheck = $now.ToString('o')
        Write-DtsState -StatePath $StatePath -State $state
        return @{ New = @($newlyDownloaded); Expired = @($expiredList); Errors = @($errorList); Baseline = $baselineCount; Pending = $pendingCount }
    }
    $res = Invoke-DtsStateLock -Action $work
    $out = [pscustomobject]@{
        New = @($res['New']); Expired = @($res['Expired']); Errors = @($res['Errors']);
        Baseline = [int]$res['Baseline']; Pending = [int]$res['Pending']
    }
    if (-not $NoLog) {
        if ($out.Baseline -gt 0) { Write-DtsLog -LogPath $LogPath -Message ('首次运行：把 ' + $out.Baseline + ' 条既有条目记为已见（不下载）') }
        foreach ($e in $out.New) { Write-DtsLog -LogPath $LogPath -Message ('收到新文件: ' + [string]$e['savedName'] + ' (原 ' + [string]$e['name'] + ', ticket ' + [string]$e['ticketId'] + ', ' + [string]$e['size'] + 'B) -> ' + [string]$e['savePath']) }
        foreach ($e in $out.Expired) { Write-DtsLog -LogPath $LogPath -Message ('过期删除: ' + [string]$e['savedName'] + ' (ticket ' + [string]$e['ticketId'] + ')') }
        foreach ($m in $out.Errors) { Write-DtsLog -LogPath $LogPath -Message ('错误: ' + [string]$m) }
        Write-DtsLog -LogPath $LogPath -Message ('检查完成: 新增=' + $out.New.Count + ' 过期=' + $out.Expired.Count + ' 错误=' + $out.Errors.Count + ' 待取=' + $out.Pending)
    }
    if (-not $NoNotify -and $out.New.Count -gt 0) {
        $title = 'DTS 收到 ' + $out.New.Count + ' 个新文件'
        $names = ($out.New | ForEach-Object { [string]$_['savedName'] }) -join '、'
        if ($names.Length -gt 150) { $names = $names.Substring(0, 150) + '...' }
        $body = $names + ' 已存入临时文件夹；用 dts-take.ps1 -Dest <路径> 取走，24 小时未取自动删除'
        $ok = Send-DtsToast -Title $title -Message $body
        if (-not $ok -and -not $NoLog) { Write-DtsLog -LogPath $LogPath -Message '桌面通知发送失败' }
    }
    return $out
}

function Invoke-DtsTake {
    param(
        [Parameter(Mandatory = $true)][string]$Dest,
        [string]$Name = '',
        [string]$TicketId = '',
        [string]$InboxDir = $script:DtsDefaultInboxDir,
        [string]$StatePath = $script:DtsDefaultStatePath,
        [string]$LogPath = $script:DtsDefaultLogPath
    )
    if (-not $Dest) { throw '必须指定目标目录 -Dest' }
    $destFull = [System.IO.Path]::GetFullPath($Dest)
    if (-not (Test-Path -LiteralPath $destFull)) { New-Item -ItemType Directory -Force -Path $destFull | Out-Null }
    $work = {
        $state = Read-DtsState -StatePath $StatePath
        $moved = New-Object System.Collections.ArrayList
        $errors = New-Object System.Collections.ArrayList
        $selected = New-Object System.Collections.ArrayList
        foreach ($k in @($state.items.Keys)) {
            $e = $state.items[$k]
            if ([string]$e['status'] -ne 'pending') { continue }
            if ($Name) {
                if (([string]$e['savedName'] -ine $Name) -and ([string]$e['name'] -ine $Name)) { continue }
            }
            if ($TicketId) { if ([string]$e['ticketId'] -ne $TicketId) { continue } }
            [void]$selected.Add($k)
        }
        if ($selected.Count -eq 0) { return @{ Moved = @(); Errors = @(); Message = '没有符合条件的待取条目' } }
        $inboxFull = [System.IO.Path]::GetFullPath($InboxDir).TrimEnd('\') + '\'
        foreach ($k in $selected) {
            $e = $state.items[$k]
            $src = [string]$e['savePath']
            if (-not $src -or -not (Test-Path -LiteralPath $src)) {
                $e['status'] = 'missing'
                $e['missingAt'] = [DateTimeOffset]::UtcNow.ToString('o')
                $state.items[$k] = $e
                [void]$errors.Add(('源文件不存在，已标记 missing: ' + [string]$e['savedName']))
                continue
            }
            $srcFull = [System.IO.Path]::GetFullPath($src)
            if (-not $srcFull.StartsWith($inboxFull, [System.StringComparison]::OrdinalIgnoreCase)) {
                [void]$errors.Add('源路径不在临时目录内，跳过: ' + $src)
                continue
            }
            $srcSize = (Get-Item -LiteralPath $srcFull).Length
            if ($null -ne $e['size'] -and [string]$e['size'] -ne '' -and [long]$e['size'] -gt 0) {
                if ($srcSize -ne [long]$e['size']) {
                    [void]$errors.Add('文件大小与记录不符，未取走: ' + [string]$e['savedName'] + ' (记录 ' + [string]$e['size'] + ', 实际 ' + $srcSize + ')')
                    continue
                }
            }
            $baseName = [string]$e['savedName']
            $origDest = Join-Path $destFull $baseName
            $cand = $origDest
            if (Test-Path -LiteralPath $cand) {
                $ext = [System.IO.Path]::GetExtension($baseName)
                $stem = $baseName.Substring(0, $baseName.Length - $ext.Length)
                $i = 1
                do { $cand = Join-Path $destFull ($stem + '_' + $i + $ext); $i++ } while (Test-Path -LiteralPath $cand)
            }
            try {
                $sameRoot = ([System.IO.Path]::GetPathRoot($srcFull) -ieq [System.IO.Path]::GetPathRoot($cand))
                if ($sameRoot) {
                    [System.IO.File]::Move($srcFull, $cand)
                } else {
                    [System.IO.File]::Copy($srcFull, $cand, $false)
                    $dstLen = (Get-Item -LiteralPath $cand).Length
                    if ($dstLen -ne $srcSize) {
                        Remove-Item -LiteralPath $cand -Force -ErrorAction SilentlyContinue
                        throw ('跨盘复制校验失败: ' + $dstLen + ' != ' + $srcSize)
                    }
                    Remove-Item -LiteralPath $srcFull -Force
                }
                $e['status'] = 'taken'
                $e['takenAt'] = [DateTimeOffset]::UtcNow.ToString('o')
                $e['takenTo'] = $cand
                $state.items[$k] = $e
                [void]$moved.Add(@{ name = $baseName; to = $cand; renamed = ($cand -ine $origDest) })
            } catch {
                [void]$errors.Add('取出失败: ' + $baseName + ': ' + $_.Exception.Message)
            }
        }
        Write-DtsState -StatePath $StatePath -State $state
        return @{ Moved = @($moved); Errors = @($errors); Message = '' }
    }
    $res = Invoke-DtsStateLock -Action $work
    if ($LogPath) {
        foreach ($m in @($res['Moved'])) { Write-DtsLog -LogPath $LogPath -Message ('已取走: ' + [string]$m['name'] + ' -> ' + [string]$m['to']) }
        foreach ($er in @($res['Errors'])) { Write-DtsLog -LogPath $LogPath -Message ('取出问题: ' + [string]$er) }
    }
    return $res
}

function Get-DtsListData {
    param([string]$StatePath = $script:DtsDefaultStatePath)
    $work = {
        $state = Read-DtsState -StatePath $StatePath
        $pending = New-Object System.Collections.ArrayList
        $allItems = New-Object System.Collections.ArrayList
        $counts = @{ baseline = 0; pending = 0; taken = 0; expired = 0; missing = 0; error = 0 }
        foreach ($k in @($state.items.Keys)) {
            $e = $state.items[$k]
            $st = [string]$e['status']
            if ($counts.ContainsKey($st)) { $counts[$st] = [int]$counts[$st] + 1 }
            [void]$allItems.Add($e)
            if ($st -eq 'pending') { [void]$pending.Add($e) }
        }
        return @{ Pending = @($pending); All = @($allItems); Counts = $counts; Initialized = [bool]$state.initialized; LastCheck = $state.lastCheck }
    }
    return Invoke-DtsStateLock -Action $work
}
