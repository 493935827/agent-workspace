# dts-send-lib.ps1 - 纯 HTTP 发送文件到 DTS（发送文件申请：预上传 / 上传 / 提交）
# 流程逆向自门户 zxfile 前端（2026-12-30 实测 ticket 15182）：
#   POST /zxfile/ticket/submit/ {op:'pre'}            -> repo_id, ticket_uuid
#   POST /zxfile/ticket/submit/ {op:'do', repo_id}    -> upload_link, ticket_uuid
#   POST <upload_link>?ret-json=1&...   octet-stream 分块（headers: Isp-Token, Content-Disposition,
#        Content-Range, X-Custom-Relative-Path；查询参数 resumable* + parent_dir + relative_path + uuid + filelist）
#   POST /zxfile/ticket/submit/ {op:'fin', repo_id, ticket_uuid, msg}
# 依赖 dts-proto.ps1 的登录会话与 Invoke-Http（先点源 dts-proto.ps1 并 Connect-Dts）。

function Get-DtsChainList {
    param([int]$ZoneId = 0)
    if (-not $ZoneId) { $ZoneId = [int]$script:CurrentZoneId }
    $body = (@{ src_zone_id = $ZoneId; use_scope = 1 } | ConvertTo-Json -Compress)
    $r = Invoke-Http ($script:DtsBaseUrl + '/gapi/api/ticket/chain') 'POST' $body -WithIspToken -WithCsrf -Sign
    if ($r.code -ne 200) { throw ("获取审批流程失败: HTTP " + $r.code) }
    $j = $null
    try { $j = $r.body | ConvertFrom-Json } catch { throw '审批流程返回非 JSON' }
    if ($j.code -ne 0) { throw ("获取审批流程失败: " + [string]$j.msg) }
    return @($j.result)
}

function New-DtsTicketRequest {
    param([string]$Op, [hashtable]$Extra = @{})
    $obj = @{ op = $Op }
    foreach ($k in $Extra.Keys) { $obj[$k] = $Extra[$k] }
    $json = $obj | ConvertTo-Json -Depth 8 -Compress
    $r = Invoke-Http ($script:DtsBaseUrl + '/zxfile/ticket/submit/') 'POST' $json -WithIspToken -WithCsrf
    if ($r.code -ne 200) { throw ("ticket/submit 失败: HTTP " + $r.code) }
    $j = $null
    try { $j = $r.body | ConvertFrom-Json } catch { throw 'ticket/submit 返回非 JSON' }
    if ($j.err_code -ne 0) { throw ("ticket/submit 错误 " + $j.err_code + ": " + [string]$j.err_msg) }
    return $j
}

function Send-DtsUpload {
    param([string]$UploadLink, [string]$FilePath, [string]$FileName)
    $fi = Get-Item -LiteralPath $FilePath
    $size = [long]$fi.Length
    $chunkSize = 1048576
    $totalChunks = [int][Math]::Max(1, [Math]::Ceiling($size / [double]$chunkSize))
    $md5 = [System.Security.Cryptography.MD5]::Create().ComputeHash([System.Text.Encoding]::UTF8.GetBytes($FileName + '|' + [DateTime]::UtcNow.Ticks))
    $ident = ([System.BitConverter]::ToString($md5) -replace '-', '').ToLower() + $FileName
    $uuidv4 = [Guid]::NewGuid().ToString()
    $sep = '?'
    if ($UploadLink.Contains('?')) { $sep = '&' }
    $filelist = (@(@{ size = $size; relativePath = '' }) | ConvertTo-Json -Compress)
    $fs = [System.IO.File]::OpenRead($FilePath)
    try {
        $buf = $null
        for ($chunk = 0; $chunk -lt $totalChunks; $chunk++) {
            $offset = [long]$chunk * $chunkSize
            $remain = $size - $offset
            $cur = [int][Math]::Min([long]$chunkSize, $remain)
            if ($size -eq 0) { $cur = 0 }
            $data = New-Object byte[] $cur
            if ($cur -gt 0) {
                [void]$fs.Seek($offset, [System.IO.SeekOrigin]::Begin)
                $read = 0
                while ($read -lt $cur) {
                    $n = $fs.Read($data, $read, $cur - $read)
                    if ($n -le 0) { break }
                    $read += $n
                }
            }
            $qs = @(
                'ret-json=1',
                'parent_dir=' + [System.Uri]::EscapeDataString('/'),
                'relative_path=',
                'uuid=' + [System.Uri]::EscapeDataString($uuidv4),
                'filelist=' + [System.Uri]::EscapeDataString($filelist),
                'resumableChunkNumber=' + ($chunk + 1),
                'resumableChunkSize=' + $chunkSize,
                'resumableCurrentChunkSize=' + $cur,
                'resumableTotalSize=' + $size,
                'resumableType=',
                'resumableIdentifier=' + [System.Uri]::EscapeDataString($ident),
                'resumableFilename=' + [System.Uri]::EscapeDataString($FileName),
                'resumableRelativePath=' + [System.Uri]::EscapeDataString($FileName),
                'resumableTotalChunks=' + $totalChunks
            ) -join '&'
            $url = $UploadLink + $sep + $qs
            $req = [System.Net.HttpWebRequest]::Create($url)
            $req.Method = 'POST'
            $req.ContentType = 'application/octet-stream'
            $req.Accept = 'application/json; text/javascript, */*; q=0.01'
            $req.Headers.Add('Content-Disposition', 'attachment; filename="' + [System.Uri]::EscapeDataString($FileName) + '"')
            if ($size -gt 0) { $req.Headers.Add('Content-Range', 'bytes ' + $offset + '-' + ($offset + $cur - 1) + '/' + $size) }
            else { $req.Headers.Add('Content-Range', 'bytes 0-0/1') }
            $req.Headers.Add('Isp-Token', $script:IspToken)
            $req.Headers.Add('X-Custom-Relative-Path', '')
            $req.CookieContainer = $script:Cookies
            $req.Timeout = 60000
            $req.ReadWriteTimeout = 600000
            $req.KeepAlive = $false
            $req.UserAgent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36'
            $req.ContentLength = $data.Length
            $rs = $req.GetRequestStream()
            if ($data.Length -gt 0) { $rs.Write($data, 0, $data.Length) }
            $rs.Close()
            $code = 0; $body = ''
            try {
                $resp = $req.GetResponse()
                $code = [int]$resp.StatusCode
                $sr = New-Object System.IO.StreamReader($resp.GetResponseStream())
                $body = $sr.ReadToEnd(); $sr.Close(); $resp.Close()
            } catch [System.Net.WebException] {
                if ($_.Exception.Response) {
                    $code = [int]$_.Exception.Response.StatusCode
                    try { $sr = New-Object System.IO.StreamReader($_.Exception.Response.GetResponseStream()); $body = $sr.ReadToEnd() } catch { }
                } else { $body = $_.Exception.Message }
            }
            if ($code -ne 200) { throw ("上传分块失败: HTTP " + $code + " " + $body) }
            if ($chunk -eq $totalChunks - 1) {
                try {
                    $arr = $body | ConvertFrom-Json
                    $a = @($arr)
                    if ($a.Count -gt 0 -and $a[0].name) { return [string]$a[0].name }
                } catch { }
                return $FileName
            }
        }
        return $FileName
    } finally { $fs.Close() }
}

function Send-DtsFileToZones {
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [string]$Description = '',
        [int[]]$ZoneIds = @(13),
        [string]$Recipient = '',
        [switch]$NoConnect
    )
    $fi = Get-Item -LiteralPath $FilePath
    $fname = $fi.Name
    if (-not $Description) { $Description = $fname }
    if ($Description.Length -gt 1000) { $Description = $Description.Substring(0, 1000) }
    if (-not $NoConnect) { Connect-Dts }
    if (-not $script:CurrentZoneId) { throw '未获得当前保护区 ID' }
    $srcZoneId = [int]$script:CurrentZoneId
    $users = [string]$script:LoginName
    if ($Recipient) { $users = $Recipient }
    $zoneList = @(Get-DtsChainList -ZoneId $srcZoneId)
    $tickets = New-Object System.Collections.ArrayList
    $errors = New-Object System.Collections.ArrayList
    foreach ($zid in $ZoneIds) {
        $dst = [int]$zid
        $chain = $null
        foreach ($zn in $zoneList) {
            if ([int]$zn.zone_id -ne $dst) { continue }
            $cl = @($zn.chain_list)
            if ($cl.Count -gt 0) { $chain = $cl[0] }
        }
        if (-not $chain) { [void]$errors.Add('没有到保护区 ' + $dst + ' 的可用审批流程'); continue }
        try {
            $chainId = [int]$chain.chain_id
            $customCn = @()
            $customEn = @()
            try {
                $tab = ([string]$chain.tab_info) | ConvertFrom-Json
                foreach ($f in @($tab.custom)) {
                    $cfg = $f.__config__
                    if (-not $cfg) { continue }
                    $type = [string]$cfg.tagIcon
                    if ($type -eq 'explanatoryText') { continue }
                    $val = ''
                    if ([string]$f.__vModel__ -eq 'description') { $val = $Description }
                    elseif ($null -ne $f.value) { $val = [string]$f.value }
                    $nameCn = [string]$cfg.label_cn
                    if (-not $nameCn) { $nameCn = [string]$cfg.label }
                    $nameEn = [string]$cfg.label_en
                    if (-not $nameEn) { $nameEn = $nameCn }
                    $customCn += @{ type = $type; name = $nameCn; value = $val; formId = [int]$cfg.formId }
                    $customEn += @{ type = $type; name = $nameEn; value = $val; formId = [int]$cfg.formId }
                }
            } catch { }
            if ($customCn.Count -eq 0) {
                $customCn = @(@{ type = 'textarea'; name = '描述'; value = $Description; formId = 5 })
                $customEn = @(@{ type = 'textarea'; name = 'Description'; value = $Description; formId = 5 })
            }
            $pre = New-DtsTicketRequest -Op 'pre'
            $repoId = [string]$pre.result.repo_id
            $ticketUuidPre = [string]$pre.result.ticket_uuid
            if (-not $repoId) { throw 'pre 未返回 repo_id' }
            $do = New-DtsTicketRequest -Op 'do' -Extra @{ repo_id = $repoId }
            $uploadLink = [string]$do.result.upload_link
            $ticketUuid = [string]$do.result.ticket_uuid
            if (-not $ticketUuid) { $ticketUuid = $ticketUuidPre }
            if (-not $uploadLink) { throw 'do 未返回 upload_link' }
            $uploadedName = Send-DtsUpload -UploadLink $uploadLink -FilePath $fi.FullName -FileName $fname
            $msg = [ordered]@{
                src_zone_id = $srcZoneId
                dst_zone_id = $dst
                files = @('/' + [string]$uploadedName)
                chain_id = $chainId
                zg_id = 0
                zg_node_id = ''
                zone_flag = 0
                src_type = 'local'
                rcv_type = @('user')
                custom_list = $customCn
                custom_list_en = $customEn
                designated_review = @()
                recipient_user = @(@{ node_id = ''; zone_id = 0; ou = @(); group = @(); users = $users; server = '' })
            }
            $fin = New-DtsTicketRequest -Op 'fin' -Extra @{ repo_id = $repoId; ticket_uuid = $ticketUuid; msg = $msg }
            [void]$tickets.Add(@{ zoneId = $dst; ticketId = [string]$fin.result })
        } catch {
            [void]$errors.Add('保护区 ' + $dst + ' 发送失败: ' + $_.Exception.Message)
        }
    }
    return @{ Tickets = @($tickets); Errors = @($errors) }
}
