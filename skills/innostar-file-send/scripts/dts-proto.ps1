# dts-proto.ps1 - DTS 收件箱协议库：登录 / 收件列表 / 文件与文件夹下载
# 登录链复用 update-aws.ps1 的实测协议（ZS-ISP portal gapi + Seafile 风格 zxfile 后端）。
# 被 dts-inbox-lib.ps1 点源引用，不单独执行。

$ErrorActionPreference = 'Stop'
[System.Net.ServicePointManager]::SecurityProtocol = [System.Net.SecurityProtocolType]::Tls12

# 编译好的证书放行委托：同步 HTTP 与 ClientWebSocket 都能用（脚本块回调在异步线程里会挂）
if (-not ('DtsCertBypass' -as [type])) {
    Add-Type -TypeDefinition 'public class DtsCertBypass { public static bool Validate(object s, System.Security.Cryptography.X509Certificates.X509Certificate c, System.Security.Cryptography.X509Certificates.X509Chain ch, System.Net.Security.SslPolicyErrors e){ return true; } }'
}
try {
    $dtsCbMethod = [DtsCertBypass].GetMethod('Validate')
    $dtsCbDel = [System.Delegate]::CreateDelegate([System.Net.Security.RemoteCertificateValidationCallback], $dtsCbMethod)
    [System.Net.ServicePointManager]::ServerCertificateValidationCallback = $dtsCbDel
} catch { }

if (-not $script:DtsBaseUrl) { $script:DtsBaseUrl = 'https://172.16.31.88' }
if (-not $script:DtsDomain) { $script:DtsDomain = 'innostar-ic' }
$script:XrwValue = 'X-Requested-WithX-Requested-With'
$script:IspToken = ''
$script:TempToken = ''
$script:Csrf = ''
$script:SignRequired = $false
$script:SignKey = ''
$script:Enkey = ''
$script:Cookies = New-Object System.Net.CookieContainer
$script:UserId = $null
$script:LoginToken = ''
$script:DtsConnected = $false
$script:DtsUser = ''
$script:DtsPassword = ''

function ConvertTo-AesEverywhere([string]$Value, [string]$Passphrase) {
    # OpenSSL Salted__ 格式，EVP_BytesToKey(MD5)，AES-256-CBC/PKCS7
    $salt = New-Object byte[] 8
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($salt)
    $passBytes = [System.Text.Encoding]::UTF8.GetBytes($Passphrase)
    $dk = New-Object byte[] 48
    $prev = $null
    $offset = 0
    $md5 = [System.Security.Cryptography.MD5]::Create()
    while ($offset -lt 48) {
        $ms = New-Object System.IO.MemoryStream
        if ($prev) { $ms.Write($prev, 0, $prev.Length) }
        $ms.Write($passBytes, 0, $passBytes.Length)
        $ms.Write($salt, 0, $salt.Length)
        $prev = $md5.ComputeHash($ms.ToArray())
        $n = [Math]::Min(16, 48 - $offset)
        [Array]::Copy($prev, 0, $dk, $offset, $n)
        $offset += $n
    }
    $key = New-Object byte[] 32
    $iv = New-Object byte[] 16
    [Array]::Copy($dk, 0, $key, 0, 32)
    [Array]::Copy($dk, 32, $iv, 0, 16)
    $aes = [System.Security.Cryptography.Aes]::Create()
    $aes.Key = $key; $aes.IV = $iv; $aes.Mode = 'CBC'; $aes.Padding = 'PKCS7'
    $enc = $aes.CreateEncryptor()
    $in = [System.Text.Encoding]::UTF8.GetBytes($Value)
    $ct = $enc.TransformFinalBlock($in, 0, $in.Length)
    $out = New-Object byte[] (16 + $ct.Length)
    [Array]::Copy([System.Text.Encoding]::ASCII.GetBytes('Salted__'), 0, $out, 0, 8)
    [Array]::Copy($salt, 0, $out, 8, 8)
    [Array]::Copy($ct, 0, $out, 16, $ct.Length)
    return [Convert]::ToBase64String($out)
}

function Get-Md5Hex([string]$Value) {
    $md5 = [System.Security.Cryptography.MD5]::Create()
    $bytes = $md5.ComputeHash([System.Text.Encoding]::UTF8.GetBytes($Value))
    return (([System.BitConverter]::ToString($bytes)) -replace '-', '').ToLower()
}

function New-WebKey {
    $rng = [System.Random]::new()
    $digits = ''
    for ($i = 0; $i -lt 17; $i++) { $digits += $rng.Next(0, 10) }
    return '0.' + $digits
}

function ConvertFrom-SpkiPem([string]$Pem) {
    $b64 = ($Pem -replace '-----BEGIN PUBLIC KEY-----', '') -replace '-----END PUBLIC KEY-----', ''
    $b64 = ($b64 -replace '\s', '')
    $der = [Convert]::FromBase64String($b64)
    $pos = 0
    function Read-DerLen([byte[]]$d, [ref]$p) {
        $b = $d[$p.Value]; $p.Value++
        if ($b -lt 0x80) { return $b }
        $n = $b -band 0x7F
        $len = 0
        for ($i = 0; $i -lt $n; $i++) { $len = $len * 256 + $d[$p.Value]; $p.Value++ }
        return $len
    }
    if ($der[$pos] -ne 0x30) { throw 'SPKI: outer SEQUENCE expected' }
    $pos++
    $null = Read-DerLen $der ([ref]$pos)
    if ($der[$pos] -ne 0x30) { throw 'SPKI: algId SEQUENCE expected' }
    $pos++
    $algLen = Read-DerLen $der ([ref]$pos)
    $pos += $algLen
    if ($der[$pos] -ne 0x03) { throw 'SPKI: BIT STRING expected' }
    $pos++
    $bsLen = Read-DerLen $der ([ref]$pos)
    $pos++
    $bsLen--
    if ($der[$pos] -ne 0x30) { throw 'SPKI: RSAPublicKey SEQUENCE expected' }
    $pos++
    $null = Read-DerLen $der ([ref]$pos)
    if ($der[$pos] -ne 0x02) { throw 'SPKI: modulus INTEGER expected' }
    $pos++
    $mLen = Read-DerLen $der ([ref]$pos)
    $mod = New-Object byte[] $mLen
    [Array]::Copy($der, $pos, $mod, 0, $mLen)
    $pos += $mLen
    if ($mod.Length -gt 1 -and $mod[0] -eq 0) { $mod = $mod[1..($mod.Length - 1)] }
    if ($der[$pos] -ne 0x02) { throw 'SPKI: exponent INTEGER expected' }
    $pos++
    $eLen = Read-DerLen $der ([ref]$pos)
    $exp = New-Object byte[] $eLen
    [Array]::Copy($der, $pos, $exp, 0, $eLen)
    if ($exp.Length -gt 1 -and $exp[0] -eq 0) { $exp = $exp[1..($exp.Length - 1)] }
    $rp = New-Object System.Security.Cryptography.RSAParameters
    $rp.Modulus = $mod
    $rp.Exponent = $exp
    return $rp
}

function Protect-RsaBlob([string]$Plain, [System.Security.Cryptography.RSAParameters]$RsaParams) {
    $rsa = [System.Security.Cryptography.RSA]::Create()
    try {
        $rsa.ImportParameters($RsaParams)
        $ct = $rsa.Encrypt([System.Text.Encoding]::UTF8.GetBytes($Plain), [System.Security.Cryptography.RSAEncryptionPadding]::Pkcs1)
        return [Convert]::ToBase64String($ct)
    } finally { $rsa.Dispose() }
}

function Get-WebRequestSign([string]$Method, [string]$Url, [string]$Body) {
    $path = $Url
    $i = $path.IndexOf('/gapi')
    if ($i -ge 0) { $path = $path.Substring($i + 5) }
    $path = $path.Trim()
    $sts = "$Method" + [char]10 + $path + [char]10 + $Body + [char]10
    $md5hex = Get-Md5Hex $sts
    $r = New-WebKey
    $t = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
    $preSign = "key=$md5hex&r=$r&t=$t"
    $sign = ConvertTo-AesEverywhere $preSign $script:SignKey
    return @{ sign = $sign; md5data = "$t" }
}

function Invoke-Http([string]$Url, [string]$Method, [string]$JsonBody, [switch]$WithIspToken, [switch]$WithTempToken, [switch]$WithCsrf, [switch]$AllowRedirect, [switch]$Sign) {
    $req = [System.Net.HttpWebRequest]::Create($Url)
    $req.Method = $Method
    $req.Timeout = 60000
    $req.ReadWriteTimeout = 600000
    $req.UserAgent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36'
    $req.Accept = 'application/json, text/plain, */*'
    $req.Headers.Add('X-Requested-With', $script:XrwValue)
    $req.CookieContainer = $script:Cookies
    $req.KeepAlive = $false
    $req.Referer = "$script:DtsBaseUrl/zxfile/"
    if (-not $AllowRedirect) { $req.AllowAutoRedirect = $false }
    if ($WithIspToken -and $script:IspToken) { $req.Headers.Add('isp-token', $script:IspToken) }
    if ($WithTempToken -and $script:TempToken) { $req.Headers.Add('Token', $script:TempToken) }
    if ($WithCsrf -and $script:Csrf) { $req.Headers.Add('X-CSRFToken', $script:Csrf) }
    if ($script:Enkey) { $req.Headers.Add('isp-token-enkey', $script:Enkey) }
    if ($Sign -and $script:SignRequired -and $script:SignKey -and $script:Enkey) {
        $sg = Get-WebRequestSign $Method.ToLower() $Url $JsonBody
        $req.Headers.Add('sign', $sg.sign)
        $req.Headers.Add('md5data', $sg.md5data)
    }
    if ($JsonBody) { $req.ContentType = 'application/json' }
    if ($JsonBody) {
        $bytes = [System.Text.Encoding]::UTF8.GetBytes($JsonBody)
        $req.ContentLength = $bytes.Length
        $rs = $req.GetRequestStream(); $rs.Write($bytes, 0, $bytes.Length); $rs.Close()
    }
    try {
        $resp = $req.GetResponse()
        $code = [int]$resp.StatusCode
        $sr = New-Object IO.StreamReader($resp.GetResponseStream())
        $body = $sr.ReadToEnd()
        $finalUrl = $resp.ResponseUri.AbsoluteUri
        $loc = $resp.Headers['Location']
        $ct = $resp.ContentType
        $resp.Close()
    } catch [System.Net.WebException] {
        $code = 0; $body = ''; $finalUrl = ''; $loc = ''; $ct = ''
        if ($_.Exception.Response) {
            $code = [int]$_.Exception.Response.StatusCode
            $finalUrl = $_.Exception.Response.ResponseUri.AbsoluteUri
            $loc = $_.Exception.Response.Headers['Location']
            $ct = $_.Exception.Response.ContentType
            try {
                $sr = New-Object IO.StreamReader($_.Exception.Response.GetResponseStream())
                $body = $sr.ReadToEnd()
            } catch { $body = '' }
        } else {
            $body = $_.Exception.Message
        }
    }
    return @{ code = $code; body = $body; finalUrl = $finalUrl; loc = $loc; ct = $ct }
}

function Step-TempToken {
    $random = ConvertTo-AesEverywhere 'asdfghytfcvbnkhgfcv' 'PONG'
    $enc = [System.Uri]::EscapeDataString($random)
    $r = Invoke-Http "$script:DtsBaseUrl/gapi/temptoken?random=$enc" 'GET' $null
    if ($r.code -ne 200) { throw "temptoken failed: HTTP $($r.code)" }
    if ($r.body -match '"msg":"([^"]*)"') { $script:TempToken = $Matches[1] }
    if (-not $script:TempToken) { throw 'temptoken: no msg in response' }
}

function Step-WebSecure {
    $r = Invoke-Http "$script:DtsBaseUrl/gapi/new/encryption" 'GET' $null -WithTempToken
    if ($r.code -ne 200) { throw "new/encryption failed: HTTP $($r.code)" }
    $json = $null
    try { $json = $r.body | ConvertFrom-Json } catch { throw 'new/encryption: bad JSON' }
    if ($json.sign) {
        $script:SignRequired = $true
        $r2 = Invoke-Http "$script:DtsBaseUrl/gapi/publickey" 'GET' $null -WithTempToken
        if ($r2.code -ne 200) { throw "publickey failed: HTTP $($r2.code)" }
        $json2 = $null
        try { $json2 = $r2.body | ConvertFrom-Json } catch { throw 'publickey: bad JSON' }
        $pem = $json2.result
        if (-not $pem) { throw 'publickey: no result PEM' }
        $params = ConvertFrom-SpkiPem $pem
        $script:SignKey = New-WebKey
        $script:Enkey = Protect-RsaBlob $script:SignKey $params
        $body = '{"enkey":"' + $script:Enkey + '"}'
        $r3 = Invoke-Http "$script:DtsBaseUrl/gapi/synckey" 'POST' $body -WithTempToken
        if ($r3.code -ne 200) { throw "synckey failed: HTTP $($r3.code)" }
        $json3 = $null
        try { $json3 = $r3.body | ConvertFrom-Json } catch { }
        if ($json3 -and -not $json3.status) { throw ("synckey rejected: " + [string]$json3.msg) }
    }
}

function Step-Login {
    $fullUser = "$($script:DtsDomain).$($script:DtsUser)"
    $encUser = ConvertTo-AesEverywhere $fullUser 'PONG'
    $encPass = ConvertTo-AesEverywhere $script:DtsPassword 'PONG'
    $body = '{"username":"' + $encUser + '","password":"' + $encPass + '","captchaId":null,"captchaValue":null}'
    $r = Invoke-Http "$script:DtsBaseUrl/gapi/login" 'POST' $body -WithTempToken -Sign
    if ($r.code -ne 200) { throw "login failed: HTTP $($r.code)" }
    $json = $null
    try { $json = $r.body | ConvertFrom-Json } catch { throw 'login: bad JSON' }
    if (-not $json.status) { throw ("login rejected: " + [string]$json.msg) }
    if ($json.use_sms) { throw 'login requires SMS factor - automation not supported' }
    $tokenFull = $json.user.token
    if (-not $tokenFull) { throw 'login: no user.token in response' }
    $script:LoginToken = [string]$tokenFull
    $parts = $tokenFull.Split('.')
    $script:IspToken = $parts[$parts.Length - 1]
    $script:UserId = $json.user.id
    $script:LoginName = [string]$json.user.loginName
    $script:CurrentZone = [string]$json.user.currentZone.zoneName
    $script:CurrentZoneId = [int]$json.user.currentZone.zoneId
}

function Step-ZxSession {
    $origin = $script:DtsBaseUrl.TrimEnd('/') + '/'
    $r = Invoke-Http "$script:DtsBaseUrl/zxfile/accounts/isptlogin/?isp-token=$script:IspToken&schema=$([System.Uri]::EscapeDataString($origin))" 'GET' $null -WithIspToken
    if ($r.code -ne 200) { throw "isptlogin failed: HTTP $($r.code)" }
    $r2 = Invoke-Http "$script:DtsBaseUrl/zxfile/" 'GET' $null -WithIspToken
    if ($r2.code -ne 200) { throw "GET /zxfile/ failed: HTTP $($r2.code)" }
    $ck = $script:Cookies.GetCookies($script:DtsBaseUrl) | Where-Object { $_.Name -eq 'sfcsrftoken' }
    if ($ck) { $script:Csrf = $ck.Value }
}

function Connect-Dts {
    param([string]$BaseUrl = '', [string]$User = '', [string]$Password = '', [string]$Domain = '')
    if ($BaseUrl) { $script:DtsBaseUrl = $BaseUrl.TrimEnd('/') }
    if ($Domain) { $script:DtsDomain = $Domain }
    if (-not $User) { $User = $script:DtsUser }
    if (-not $User) { $User = [Environment]::GetEnvironmentVariable('INNOSTAR_IC_USER'); if (-not $User) { $User = [Environment]::GetEnvironmentVariable('INNOSTAR_IC_USER', 'User') } }
    if (-not $Password) { $Password = $script:DtsPassword }
    if (-not $Password) { $Password = [Environment]::GetEnvironmentVariable('INNOSTAR_IC_PASS'); if (-not $Password) { $Password = [Environment]::GetEnvironmentVariable('INNOSTAR_IC_PASS', 'User') } }
    if (-not $User -or -not $Password) { throw '缺少 DTS 凭据：请设置用户级环境变量 INNOSTAR_IC_USER / INNOSTAR_IC_PASS' }
    $script:DtsUser = $User
    $script:DtsPassword = $Password
    $script:IspToken = ''; $script:TempToken = ''; $script:Csrf = ''
    $script:SignRequired = $false; $script:SignKey = ''; $script:Enkey = ''
    $script:LoginToken = ''; $script:UserId = $null
    $script:Cookies = New-Object System.Net.CookieContainer
    Step-TempToken
    Step-WebSecure
    Step-Login
    Step-ZxSession
    $script:DtsConnected = $true
}

function Ensure-DtsSession {
    param([switch]$Force)
    if ($Force -or -not $script:DtsConnected) { Connect-Dts }
}

function Get-DtsInboxItems {
    Ensure-DtsSession
    $r = Invoke-Http "$script:DtsBaseUrl/zxfile/ticket/search/recv/" 'POST' '{}' -WithIspToken -WithCsrf
    if ($r.code -ne 200) { throw ("收件列表请求失败: HTTP " + $r.code) }
    $json = $null
    try { $json = $r.body | ConvertFrom-Json } catch { throw '收件列表返回非 JSON（可能登录态失效）' }
    if ($null -eq $json) { throw '收件列表返回空' }
    if ($json.PSObject.Properties['err_code'] -and $json.err_code -ne 0) { throw ("收件列表返回错误: " + [string]$json.err_msg) }
    return @($json.result)
}

function Save-DtsItemFile {
    param([object]$Item, [string]$DestPath)
    $nameEnc = [System.Uri]::EscapeDataString([string]$Item.name)
    $url = "$script:DtsBaseUrl/zxfile/lib/$($Item.repo_id)/file/$nameEnc" + '?dl=1'
    $req = [System.Net.HttpWebRequest]::Create($url)
    $req.Method = 'GET'
    $req.Timeout = 60000
    $req.ReadWriteTimeout = 600000
    $req.UserAgent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36'
    $req.Headers.Add('X-Requested-With', $script:XrwValue)
    $req.Referer = "$script:DtsBaseUrl/zxfile/"
    $req.CookieContainer = $script:Cookies
    $req.KeepAlive = $false
    if ($script:IspToken) { $req.Headers.Add('isp-token', $script:IspToken) }
    $partPath = $DestPath + '.part'
    if (Test-Path -LiteralPath $partPath) { Remove-Item -LiteralPath $partPath -Force -ErrorAction SilentlyContinue }
    $resp = $null; $stream = $null; $fs = $null
    try {
        $resp = $req.GetResponse()
        $ct = [string]$resp.ContentType
        if ($ct -match 'text/html') { throw '下载返回 HTML（登录态失效？）' }
        $stream = $resp.GetResponseStream()
        $fs = [System.IO.File]::Create($partPath)
        $buf = New-Object byte[] 262144
        $total = 0L
        while (($n = $stream.Read($buf, 0, $buf.Length)) -gt 0) { $fs.Write($buf, 0, $n); $total += $n }
        $fs.Close(); $fs = $null
        $stream.Close(); $stream = $null
        $resp.Close(); $resp = $null
        if ($null -ne $Item.size -and [string]$Item.size -ne '' -and [long]$Item.size -gt 0 -and $total -ne [long]$Item.size) {
            throw ("下载大小不符: 期望 " + $Item.size + " 实际 " + $total)
        }
        if (Test-Path -LiteralPath $DestPath) { Remove-Item -LiteralPath $DestPath -Force -ErrorAction SilentlyContinue }
        Move-Item -LiteralPath $partPath -Destination $DestPath -Force
        return $total
    } finally {
        if ($fs) { try { $fs.Close() } catch { } }
        if ($stream) { try { $stream.Close() } catch { } }
        if ($resp) { try { $resp.Close() } catch { } }
        if (Test-Path -LiteralPath $partPath) { Remove-Item -LiteralPath $partPath -Force -ErrorAction SilentlyContinue }
    }
}

function Save-DtsItemFolder {
    param([object]$Item, [string]$DestPath)
    # 文件夹条目：服务端 zip-task 打包后下载 zip。
    # 端点来自 references/flow.md §8；自动收件路径下未实测（收件箱目前全是文件条目），
    # 失败会抛错 -> 条目记 error 并在下次检查重试，日志里保留原因。
    $repo = [string]$Item.repo_id
    $parentDir = '/'
    if ($Item.parent_dir) { $parentDir = [string]$Item.parent_dir }
    if (-not $parentDir.StartsWith('/')) { $parentDir = '/' + $parentDir }
    $name = [string]$Item.name
    $url = "$script:DtsBaseUrl/zxfile/api/v2.1/repos/$repo/zip-task/"
    $boundary = [Guid]::NewGuid().ToString('N')
    $nl = [Environment]::NewLine
    $sb = New-Object System.Text.StringBuilder
    [void]$sb.Append('--' + $boundary + $nl)
    [void]$sb.Append('Content-Disposition: form-data; name="parent_dir"' + $nl + $nl)
    [void]$sb.Append($parentDir + $nl)
    [void]$sb.Append('--' + $boundary + $nl)
    [void]$sb.Append('Content-Disposition: form-data; name="dirents"' + $nl + $nl)
    [void]$sb.Append($name + $nl)
    [void]$sb.Append('--' + $boundary + '--' + $nl)
    $bodyBytes = [System.Text.Encoding]::UTF8.GetBytes($sb.ToString())
    $req = [System.Net.HttpWebRequest]::Create($url)
    $req.Method = 'POST'
    $req.Timeout = 60000
    $req.ReadWriteTimeout = 600000
    $req.UserAgent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36'
    $req.Headers.Add('X-Requested-With', $script:XrwValue)
    $req.Headers.Add('X-CSRFToken', $script:Csrf)
    $req.Referer = "$script:DtsBaseUrl/zxfile/"
    $req.CookieContainer = $script:Cookies
    $req.KeepAlive = $false
    if ($script:IspToken) { $req.Headers.Add('isp-token', $script:IspToken) }
    $req.ContentType = 'multipart/form-data; boundary=' + $boundary
    $req.ContentLength = $bodyBytes.Length
    $rs = $req.GetRequestStream(); $rs.Write($bodyBytes, 0, $bodyBytes.Length); $rs.Close()
    $resp = $req.GetResponse()
    $sr = New-Object System.IO.StreamReader($resp.GetResponseStream())
    $body = $sr.ReadToEnd(); $sr.Close(); $resp.Close()
    $j = $null
    try { $j = $body | ConvertFrom-Json } catch { throw ('zip-task 返回非 JSON: ' + $body) }
    $tok = ''
    foreach ($prop in @('zip_token', 'token', 'zipToken', 'result')) {
        if ($null -ne $j -and $j.PSObject.Properties[$prop] -and $j.$prop) { $tok = [string]$j.$prop; break }
    }
    if (-not $tok) { throw ('zip-task 未返回 token: ' + $body) }
    $deadline = [DateTime]::UtcNow.AddMinutes(3)
    $done = $false
    while ([DateTime]::UtcNow -lt $deadline) {
        $pr = Invoke-Http ("$script:DtsBaseUrl/zxfile/api/v2.1/query-zip-progress/?token=" + [System.Uri]::EscapeDataString($tok)) 'GET' $null -WithIspToken -WithCsrf
        if ($pr.code -ne 200) { throw ('query-zip-progress 失败 HTTP ' + $pr.code) }
        $pj = $null
        try { $pj = $pr.body | ConvertFrom-Json } catch { throw ('query-zip-progress 非 JSON: ' + $pr.body) }
        $zipped = 0L; $total = 0L
        if ($pj.PSObject.Properties['zipped']) { $zipped = [long]$pj.zipped }
        if ($pj.PSObject.Properties['total']) { $total = [long]$pj.total }
        if (($pj.PSObject.Properties['done'] -and $pj.done) -or ($total -gt 0 -and $zipped -ge $total)) { $done = $true; break }
        Start-Sleep -Milliseconds 800
    }
    if (-not $done) { throw 'zip-task 超时未完成' }
    $zipUrl = "$script:DtsBaseUrl/zxfile/fs/zip/" + [System.Uri]::EscapeDataString($tok)
    $partPath = $DestPath + '.part'
    if (Test-Path -LiteralPath $partPath) { Remove-Item -LiteralPath $partPath -Force -ErrorAction SilentlyContinue }
    $req2 = [System.Net.HttpWebRequest]::Create($zipUrl)
    $req2.Method = 'GET'
    $req2.Timeout = 60000
    $req2.ReadWriteTimeout = 600000
    $req2.UserAgent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36'
    $req2.Headers.Add('X-Requested-With', $script:XrwValue)
    $req2.Referer = "$script:DtsBaseUrl/zxfile/"
    $req2.CookieContainer = $script:Cookies
    $req2.KeepAlive = $false
    if ($script:IspToken) { $req2.Headers.Add('isp-token', $script:IspToken) }
    $resp2 = $null; $stream2 = $null; $fs2 = $null
    try {
        $resp2 = $req2.GetResponse()
        if ([string]$resp2.ContentType -match 'text/html') { throw 'zip 下载返回 HTML（登录态失效？）' }
        $stream2 = $resp2.GetResponseStream()
        $fs2 = [System.IO.File]::Create($partPath)
        $buf2 = New-Object byte[] 262144
        $n2 = 0L
        while (($c = $stream2.Read($buf2, 0, $buf2.Length)) -gt 0) { $fs2.Write($buf2, 0, $c); $n2 += $c }
        $fs2.Close(); $fs2 = $null
        $stream2.Close(); $stream2 = $null
        $resp2.Close(); $resp2 = $null
        if ($n2 -le 0) { throw 'zip 下载为空' }
        if (Test-Path -LiteralPath $DestPath) { Remove-Item -LiteralPath $DestPath -Force -ErrorAction SilentlyContinue }
        Move-Item -LiteralPath $partPath -Destination $DestPath -Force
        return $n2
    } finally {
        if ($fs2) { try { $fs2.Close() } catch { } }
        if ($stream2) { try { $stream2.Close() } catch { } }
        if ($resp2) { try { $resp2.Close() } catch { } }
        if (Test-Path -LiteralPath $partPath) { Remove-Item -LiteralPath $partPath -Force -ErrorAction SilentlyContinue }
    }
}
