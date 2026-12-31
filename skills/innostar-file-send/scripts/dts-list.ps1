# dts-list.ps1 - 查看 DTS 收件箱待取条目与到期时间
param(
    [switch]$All,
    [string]$StatePath = ''
)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
. (Join-Path $PSScriptRoot 'dts-inbox-lib.ps1')
if (-not $StatePath) { $StatePath = $script:DtsDefaultStatePath }
$data = Get-DtsListData -StatePath $StatePath
$c = $data['Counts']
$pend = @($data['Pending'])
Write-Host ('待取 ' + $pend.Count + ' 个')
if ($pend.Count -gt 0) {
    $now = [DateTimeOffset]::Now
    foreach ($p in $pend) {
        $expTxt = ''
        $remainTxt = ''
        if ($p['expiresAt']) {
            try {
                $exp = [DateTimeOffset]::Parse([string]$p['expiresAt']).ToLocalTime()
                $expTxt = $exp.ToString('yyyy-MM-dd HH:mm')
                $mins = [int][Math]::Floor(($exp - $now).TotalMinutes)
                if ($mins -lt 0) { $mins = 0 }
                $remainTxt = $mins.ToString() + ' 分钟'
            } catch { }
        }
        $sizeTxt = ''
        if ($null -ne $p['size'] -and [string]$p['size'] -ne '') { $sizeTxt = [Math]::Round(([double]$p['size'] / 1MB), 2).ToString() + ' MB' }
        Write-Host ('  ' + [string]$p['savedName'] + '  ticket=' + [string]$p['ticketId'] + '  ' + $sizeTxt + '  到期 ' + $expTxt + '（剩 ' + $remainTxt + '）')
    }
}
if ($All) {
    Write-Host ('全部状态: baseline=' + $c['baseline'] + ' pending=' + $c['pending'] + ' taken=' + $c['taken'] + ' expired=' + $c['expired'] + ' missing=' + $c['missing'] + ' error=' + $c['error'])
    Write-Host ('最近检查: ' + [string]$data['LastCheck'])
    foreach ($e in @($data['All'])) {
        $st = [string]$e['status']
        if ($st -eq 'baseline') { continue }
        Write-Host ('  [' + $st + '] ' + [string]$e['savedName'] + '  ticket=' + [string]$e['ticketId'] + '  ' + [string]$e['name'])
    }
}
