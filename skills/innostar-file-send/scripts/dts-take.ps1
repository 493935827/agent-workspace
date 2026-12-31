# dts-take.ps1 - 固定取件流程：把临时文件夹里的待取文件移到用户指定的目录
# 用法: powershell -NoProfile -ExecutionPolicy Bypass -File dts-take.ps1 -Dest "D:\目标目录" [-Name 文件名] [-Ticket 15166]
param(
    [Parameter(Mandatory = $true)][string]$Dest,
    [string]$Name = '',
    [string]$Ticket = '',
    [string]$InboxDir = '',
    [string]$StatePath = '',
    [string]$LogPath = ''
)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
. (Join-Path $PSScriptRoot 'dts-inbox-lib.ps1')
. (Join-Path $PSScriptRoot 'dts-html-lib.ps1')
if (-not $InboxDir) { $InboxDir = $script:DtsDefaultInboxDir }
if (-not $StatePath) { $StatePath = $script:DtsDefaultStatePath }
if (-not $LogPath) { $LogPath = $script:DtsDefaultLogPath }
try {
    $r = Invoke-DtsTake -Dest $Dest -Name $Name -TicketId $Ticket -InboxDir $InboxDir -StatePath $StatePath -LogPath $LogPath
} catch {
    Write-Host ('ERROR: ' + $_.Exception.Message)
    exit 1
}
try { $null = Write-DtsInboxHtml -StatePath $StatePath -InboxDir $InboxDir } catch { Write-Host ('WARN html: ' + $_.Exception.Message) }
if ($r['Message']) { Write-Host $r['Message'] }
foreach ($m in @($r['Moved'])) {
    $tag = ''
    if ($m['renamed']) { $tag = '  [目标已有同名，已改名]' }
    Write-Host ('MOVED  ' + [string]$m['name'] + '  ->  ' + [string]$m['to'] + $tag)
}
foreach ($er in @($r['Errors'])) { Write-Host ('ERR  ' + [string]$er) }
if (@($r['Moved']).Count -eq 0 -and @($r['Errors']).Count -eq 0 -and -not $r['Message']) { Write-Host '没有待取条目' }
if (@($r['Errors']).Count -gt 0) { exit 1 }
exit 0
