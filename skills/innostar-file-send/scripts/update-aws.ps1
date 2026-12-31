# update-aws.ps1 - pull the latest agent-workspace offline package from the
# innostar file-send system (ZS-ISP portal + Seafile backend) via pure HTTP.
# No browser needed. Requires Windows PowerShell 5.1+ (uses .NET crypto).
#
# Reverse-engineered protocol (verified 2026-11-13 against 172.16.31.88;
# login-signature layer added by portal upgrade ~2026-11-26, RE'd from
# /js/app.53edfd28.js + /js/vendors~app.69113b50.js and verified live):
#   1. GET  /gapi/temptoken?random=AES256("asdfghytfcvbnkhgfcv","PONG") -> msg = tempKey
#      (temp pipeline bypasses the request interceptor - unsigned)
#   2. GET  /gapi/new/encryption (Token: tempKey) -> {sign:true, status:true, ...}
#      sign=true  => every interceptor-pipeline gapi request must be signed
#   3. GET  /gapi/publickey -> X.509 SPKI PEM (RSA-2048)
#      generate random key (mimics JS Math.random()+""), RSA-PKCS1v1.5-encrypt
#      (mimics JSEncrypt), POST /gapi/synckey {"enkey": <base64 blob>}
#   4. POST /gapi/login  headers: Token: tempKey, isp-token-enkey: <RSA blob>,
#      md5data: <ms>, sign: AES256("key=<md5hex>&r=<rand>&t=<ms>", <raw key>)
#        string-to-sign = "post\n/login\n" + JSON body + "\n"  (path after /gapi)
#        md5hex = md5(string-to-sign) lowercase
#        body: { username: AES256("<domain>.<user>","PONG"),
#                password: AES256("<pass>","PONG"), captchaId: null, captchaValue: null }
#        -> { status:true, user:{ token:"..." } };  isp-token = LAST dot segment
#        NOTE: username WITHOUT "<domain>." prefix makes the server 500 (empty body).
#   5. GET /zxfile/accounts/isptlogin/?isp-token=<t>&schema=<origin>/  -> sessionid cookie
#   6. GET /zxfile/   -> sets sfcsrftoken cookie (needed for POSTs as X-CSRFToken)
#   7. POST /zxfile/ticket/search/recv/   (cookie sessionid + sfcsrftoken, X-CSRFToken,
#        isp-token header) -> { result: [ {name, repo_id, size, mtime, ticket_id, ...} ] }
#   8. GET /zxfile/lib/<repo_id>/file/<name>?dl=1  -> 302 -> file stream
#
# AES256(name, pass) = OpenSSL "Salted__" format: EVP_BytesToKey(MD5) KDF,
#   AES-256-CBC/PKCS7, random 8-byte salt, base64("Salted__"+salt+ciphertext).
#   (aes256.js "AES Everywhere" as bundled in the portal vendors.js, module f023)
#
# Credentials come from params or user-level env vars INNOSTAR_IC_USER / INNOSTAR_IC_PASS.
#
# Usage:
#   powershell -NoProfile -ExecutionPolicy Bypass -File update-aws.ps1 -Probe     # dump raw steps
#   powershell -NoProfile -ExecutionPolicy Bypass -File update-aws.ps1 -ListOnly  # report latest only
#   powershell -NoProfile -ExecutionPolicy Bypass -File update-aws.ps1            # download latest
#
param(
    [string]$BaseUrl = 'https://172.16.31.88',
    [string]$User = '',
    [string]$Password = '',
    [string]$Domain = 'innostar-ic',
    [switch]$ListOnly,
    [switch]$Probe,
    [switch]$Force,
    [string]$OutDir = ''
)

$ErrorActionPreference = 'Stop'
[System.Net.ServicePointManager]::SecurityProtocol = [System.Net.SecurityProtocolType]::Tls12
[System.Net.ServicePointManager]::ServerCertificateValidationCallback = { $true }

$script:XrwValue = 'X-Requested-WithX-Requested-With'
$script:IspToken = ''
$script:TempToken = ''
$script:Csrf = ''
$script:Cookies = New-Object System.Net.CookieContainer
# --- websecure (zshield encrypt) state ---
$script:SignRequired = $false    # /gapi/new/encryption -> sign
$script:SignKey = ''             # raw random key shared via /gapi/synckey
$script:Enkey = ''               # RSA(key) blob, sent as isp-token-enkey header

function ConvertTo-AesEverywhere([string]$Value, [string]$Passphrase) {
    # OpenSSL Salted__ format, EVP_BytesToKey(MD5), AES-256-CBC/PKCS7
    $salt = New-Object byte[] 8
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($salt)
    $passBytes = [System.Text.Encoding]::UTF8.GetBytes($Passphrase)
    $dk = New-Object byte[] 48          # 32B key + 16B IV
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
    # mimic JS Math.random()+"" e.g. "0.4711..."
    $rng = [System.Random]::new()
    $digits = ''
    for ($i = 0; $i -lt 17; $i++) { $digits += $rng.Next(0, 10) }
    return '0.' + $digits
}

function ConvertFrom-SpkiPem([string]$Pem) {
    # parse X.509 SubjectPublicKeyInfo PEM -> RSAParameters (Modulus+Exponent)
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
    function Read-DerInt([byte[]]$d, [ref]$p) {
        $null = Read-DerLen $d $p   # tag already consumed by caller pattern below
    }
    # outer SEQUENCE
    if ($der[$pos] -ne 0x30) { throw 'SPKI: outer SEQUENCE expected' }
    $pos++
    $null = Read-DerLen $der ([ref]$pos)
    # AlgorithmIdentifier SEQUENCE
    if ($der[$pos] -ne 0x30) { throw 'SPKI: algId SEQUENCE expected' }
    $pos++
    $algLen = Read-DerLen $der ([ref]$pos)
    $pos += $algLen
    # BIT STRING
    if ($der[$pos] -ne 0x03) { throw 'SPKI: BIT STRING expected' }
    $pos++
    $bsLen = Read-DerLen $der ([ref]$pos)
    $pos++                 # unused-bits byte
    $bsLen--
    # inner SEQUENCE (RSAPublicKey)
    if ($der[$pos] -ne 0x30) { throw 'SPKI: RSAPublicKey SEQUENCE expected' }
    $pos++
    $null = Read-DerLen $der ([ref]$pos)
    # INTEGER modulus
    if ($der[$pos] -ne 0x02) { throw 'SPKI: modulus INTEGER expected' }
    $pos++
    $mLen = Read-DerLen $der ([ref]$pos)
    $mod = New-Object byte[] $mLen
    [Array]::Copy($der, $pos, $mod, 0, $mLen)
    $pos += $mLen
    if ($mod.Length -gt 1 -and $mod[0] -eq 0) { $mod = $mod[1..($mod.Length - 1)] }
    # INTEGER exponent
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
    # JSEncrypt equivalent: RSAES-PKCS1-v1_5
    $rsa = [System.Security.Cryptography.RSA]::Create()
    try {
        $rsa.ImportParameters($RsaParams)
        $ct = $rsa.Encrypt([System.Text.Encoding]::UTF8.GetBytes($Plain), [System.Security.Cryptography.RSAEncryptionPadding]::Pkcs1)
        return [Convert]::ToBase64String($ct)
    } finally { $rsa.Dispose() }
}

function Get-WebRequestSign([string]$Method, [string]$Url, [string]$Body) {
    # portal module 6f36: v() + k() + b() + j()
    $path = $Url
    $i = $path.IndexOf('/gapi')
    if ($i -ge 0) { $path = $path.Substring($i + 5) }
    $path = $path.Trim()
    $sts = "$Method`n$path`n$Body`n"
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
    $req.Referer = "$BaseUrl/zxfile/"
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
    $r = Invoke-Http "$BaseUrl/gapi/temptoken?random=$enc" 'GET' $null
    if ($r.code -ne 200) { throw "temptoken failed: HTTP $($r.code) $($r.body)" }
    if ($r.body -match '"msg":"([^"]*)"') { $script:TempToken = $Matches[1] }
    if (-not $script:TempToken) { throw "temptoken: no msg in response: $($r.body)" }
    Write-Host ("[1/6] temptoken OK  ({0}...)" -f $script:TempToken.Substring(0, 12))
    if ($Probe) { Write-Host $r.body }
}

function Step-WebSecure {
    # mirrors the SPA login-page bootstrap: getEncryption -> (sign?) publickey -> synckey
    $r = Invoke-Http "$BaseUrl/gapi/new/encryption" 'GET' $null -WithTempToken
    if ($Probe) { Write-Host ("new/encryption raw: HTTP {0} {1}" -f $r.code, $r.body) }
    if ($r.code -ne 200) { throw "new/encryption failed: HTTP $($r.code) $($r.body)" }
    $json = $null
    try { $json = $r.body | ConvertFrom-Json } catch { throw "new/encryption: bad JSON: $($r.body)" }
    if ($json.sign) {
        $script:SignRequired = $true
        $r2 = Invoke-Http "$BaseUrl/gapi/publickey" 'GET' $null -WithTempToken
        if ($r2.code -ne 200) { throw "publickey failed: HTTP $($r2.code) $($r2.body)" }
        $json2 = $null
        try { $json2 = $r2.body | ConvertFrom-Json } catch { throw "publickey: bad JSON" }
        $pem = $json2.result
        if (-not $pem) { throw "publickey: no result PEM" }
        $params = ConvertFrom-SpkiPem $pem
        $script:SignKey = New-WebKey
        $script:Enkey = Protect-RsaBlob $script:SignKey $params
        $body = '{"enkey":"' + $script:Enkey + '"}'
        $r3 = Invoke-Http "$BaseUrl/gapi/synckey" 'POST' $body -WithTempToken
        if ($Probe) { Write-Host ("synckey raw: HTTP {0} {1}" -f $r3.code, $r3.body) }
        if ($r3.code -ne 200) { throw "synckey failed: HTTP $($r3.code) $($r3.body)" }
        $json3 = $null
        try { $json3 = $r3.body | ConvertFrom-Json } catch { }
        if ($json3 -and -not $json3.status) { throw ("synckey rejected: {0}" -f $json3.msg) }
        Write-Host ("[2/6] websecure OK  sign=enforced  key synced ({0}B rsa blob)" -f $script:Enkey.Length)
    } else {
        Write-Host '[2/6] websecure OK  sign=off (server does not enforce signatures)'
    }
}

function Step-Login {
    $fullUser = "$Domain.$User"
    $encUser = ConvertTo-AesEverywhere $fullUser 'PONG'
    $encPass = ConvertTo-AesEverywhere $Password 'PONG'
    $body = '{"username":"' + $encUser + '","password":"' + $encPass + '","captchaId":null,"captchaValue":null}'
    $r = Invoke-Http "$BaseUrl/gapi/login" 'POST' $body -WithTempToken -Sign
    if ($Probe) { Write-Host ("login raw: HTTP {0} {1}" -f $r.code, $r.body) }
    if ($r.code -ne 200) { throw "login failed: HTTP $($r.code) $($r.body)" }
    $json = $null
    try { $json = $r.body | ConvertFrom-Json } catch { throw "login: bad JSON: $($r.body)" }
    if (-not $json.status) { throw ("login rejected: {0}" -f $json.msg) }
    if ($json.use_sms) { throw "login requires SMS factor (use_sms=true) - automation not supported" }
    $tokenFull = $json.user.token
    if (-not $tokenFull) { throw "login: no user.token in response" }
    $parts = $tokenFull.Split('.')
    $script:IspToken = $parts[$parts.Length - 1]
    Write-Host ("[3/6] login OK  user={0}  zone={1}" -f $json.user.loginName, $json.user.currentZone.zoneName)
    if ($json.msg) { Write-Host ("      server msg: {0}" -f $json.msg) }
}

function Step-ZxSession {
    $origin = $BaseUrl.TrimEnd('/') + '/'
    $r = Invoke-Http "$BaseUrl/zxfile/accounts/isptlogin/?isp-token=$script:IspToken&schema=$([System.Uri]::EscapeDataString($origin))" 'GET' $null -WithIspToken
    if ($Probe) { Write-Host ("isptlogin raw: HTTP {0} {1}" -f $r.code, $r.body) }
    if ($r.code -ne 200) { throw "isptlogin failed: HTTP $($r.code) $($r.body)" }
    # load the zxfile SPA page - this sets the sfcsrftoken cookie needed for POSTs
    $r2 = Invoke-Http "$BaseUrl/zxfile/" 'GET' $null -WithIspToken
    if ($r2.code -ne 200) { throw "GET /zxfile/ failed: HTTP $($r2.code)" }
    $ck = $script:Cookies.GetCookies($BaseUrl) | Where-Object { $_.Name -eq 'sfcsrftoken' }
    if ($ck) { $script:Csrf = $ck.Value }
    Write-Host ("[4/6] zxfile session OK  cookies=[{0}]  csrf={1}" -f (($script:Cookies.GetCookies($BaseUrl) | ForEach-Object { $_.Name }) -join ','), $(if ($script:Csrf) { 'have' } else { 'missing' }))
}

function Step-FindLatest {
    $r = Invoke-Http "$BaseUrl/zxfile/ticket/search/recv/" 'POST' '{}' -WithIspToken -WithCsrf
    if ($Probe) {
        $show = $r.body
        if ($show.Length -gt 3000) { $show = $show.Substring(0, 3000) + ' ...<truncated>' }
        Write-Host ("search/recv raw: HTTP {0}`n{1}" -f $r.code, $show)
    }
    if ($r.code -ne 200) { throw "ticket/search/recv failed: HTTP $($r.code) $($r.body)" }
    $json = $null
    try { $json = $r.body | ConvertFrom-Json } catch { throw "search/recv: bad JSON" }
    if ($json.err_code -ne 0) { throw ("search/recv error: {0}" -f $json.err_msg) }
    $items = @($json.result)
    Write-Host ("[5/6] inbox list OK  entries={0}" -f $items.Count)
    $pkgs = @($items | Where-Object { $_.name -match '^agent-workspace-.*\.zip$' -and $_.type -eq 'file' })
    if ($pkgs.Count -eq 0) {
        Write-Host '      no agent-workspace*.zip in inbox'
        return $null
    }
    $latest = $pkgs | Sort-Object -Property @{ Expression = { [double]$_.mtime } } -Descending | Select-Object -First 1
    $lt = [DateTimeOffset]::FromUnixTimeSeconds([long]$latest.mtime).LocalDateTime
    Write-Host ("      latest: {0}  ticket={1}  {2}  size={3}" -f $latest.name, $latest.ticket_id, $lt, $latest.size)
    foreach ($p in ($pkgs | Sort-Object -Property @{ Expression = { [double]$_.mtime } } -Descending | Select-Object -First 5)) {
        $pt = [DateTimeOffset]::FromUnixTimeSeconds([long]$p.mtime).LocalDateTime
        Write-Host ("      cand: {0}  ticket={1}  {2}  {3}B" -f $p.name, $p.ticket_id, $pt, $p.size)
    }
    Write-Host ("LATEST|{0}|{1}|{2}|repo={3}" -f $latest.name, $latest.mtime, $latest.size, $latest.repo_id)
    return $latest
}

function Step-Download([object]$Item, [string]$SaveDir) {
    if (-not (Test-Path $SaveDir)) { New-Item -ItemType Directory -Path $SaveDir -Force | Out-Null }
    $existing = Join-Path $SaveDir $Item.name
    if ((Test-Path $existing) -and -not $Force) {
        $fi = Get-Item $existing
        if ($fi.Length -eq $Item.size) {
            Write-Host ("[6/6] skip download: {0} already present with matching size ({1}B); use -Force to re-download" -f $Item.name, $Item.size)
            Write-Host ("DONE|{0}|skipped-existing" -f $existing)
            return $existing
        }
    }
    $nameEnc = [System.Uri]::EscapeDataString($Item.name)
    $url = "$BaseUrl/zxfile/lib/$($Item.repo_id)/file/$nameEnc" + '?dl=1'
    Write-Host ("[6/6] GET {0}" -f $url)
    $req = [System.Net.HttpWebRequest]::Create($url)
    $req.Method = 'GET'
    $req.Timeout = 60000
    $req.ReadWriteTimeout = 600000
    $req.UserAgent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36'
    $req.Headers.Add('X-Requested-With', $script:XrwValue)
    $req.Referer = "$BaseUrl/zxfile/"
    $req.CookieContainer = $script:Cookies
    $req.KeepAlive = $false
    if ($script:IspToken) { $req.Headers.Add('isp-token', $script:IspToken) }
    $resp = $req.GetResponse()
    $ct = $resp.ContentType
    Write-Host ("      HTTP {0}  content-type={1}  final={2}" -f [int]$resp.StatusCode, $ct, $resp.ResponseUri.AbsoluteUri)
    if ($ct -match 'text/html') { throw 'download endpoint returned HTML (auth lost?)' }
    $outPath = Join-Path $SaveDir $Item.name
    $stream = $resp.GetResponseStream()
    $fs = [System.IO.File]::Create($outPath)
    $buf = New-Object byte[] 262144
    $total = 0L
    while (($n = $stream.Read($buf, 0, $buf.Length)) -gt 0) { $fs.Write($buf, 0, $n); $total += $n }
    $fs.Close(); $stream.Close(); $resp.Close()
    Write-Host ("      saved {0}  ({1} bytes)" -f $outPath, $total)
    Write-Host ("DONE|{0}|downloaded" -f $outPath)
    return $outPath
}

# ---------------- main ----------------

if (-not $User) { if ($env:INNOSTAR_IC_USER) { $User = $env:INNOSTAR_IC_USER } }
if (-not $Password) { if ($env:INNOSTAR_IC_PASS) { $Password = $env:INNOSTAR_IC_PASS } }
if (-not $User -or -not $Password) {
    Write-Host 'missing credentials. set user-level env vars once:'
    Write-Host "  [Environment]::SetEnvironmentVariable('INNOSTAR_IC_USER','<user>','User')"
    Write-Host "  [Environment]::SetEnvironmentVariable('INNOSTAR_IC_PASS','<pass>','User')"
    Write-Host 'then restart the shell (or pass -User/-Password for a one-shot test).'
    exit 3
}
if (-not $OutDir) { $OutDir = Join-Path $env:USERPROFILE 'Downloads' }

Write-Host ("target: {0}  user: {1}\{2}" -f $BaseUrl, $Domain, $User)
try {
    Step-TempToken
    Step-WebSecure
    Step-Login
    Step-ZxSession
    $latest = Step-FindLatest
    if (-not $latest) { exit 4 }
    if ($ListOnly) { exit 0 }
    Step-Download $latest $OutDir | Out-Null
    exit 0
} catch {
    Write-Host ("ERROR: {0}" -f $_.Exception.Message)
    exit 1
}
