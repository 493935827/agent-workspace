# dts-inbox.ps1 - DTS 收件箱单次检查：拉「我收到的」列表，新条目自动下载到临时文件夹，24 小时未取的条目自动删除
# 首次运行（本地清单不存在）只建立基线：把现有条目记为已见、不下载；-IncludeExisting 或 -Ticket 可手动补收。
param(
    [string]$InboxDir = '',
    [string]$StatePath = '',
    [string]$LogPath = '',
    [switch]$IncludeExisting,
    [string]$Ticket = '',
    [int]$ExpireHours = 24,
    [switch]$NoNotify,
    [switch]$NoLog,
    [string]$BaseUrl = 'https://172.16.31.88',
    [string]$User = '',
    [string]$Password = ''
)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
. (Join-Path $PSScriptRoot 'dts-inbox-lib.ps1')
. (Join-Path $PSScriptRoot 'dts-html-lib.ps1')
if (-not $InboxDir) { $InboxDir = $script:DtsDefaultInboxDir }
if (-not $StatePath) { $StatePath = $script:DtsDefaultStatePath }
if (-not $LogPath) { $LogPath = $script:DtsDefaultLogPath }
try {
    Connect-Dts -BaseUrl $BaseUrl -User $User -Password $Password
    $r = Invoke-DtsCheck -InboxDir $InboxDir -StatePath $StatePath -LogPath $LogPath -IncludeExisting:$IncludeExisting -TicketId $Ticket -ExpireHours $ExpireHours -NoNotify:$NoNotify -NoLog:$NoLog
} catch {
    Write-Host ('ERROR: ' + $_.Exception.Message)
    exit 1
}
try { $null = Write-DtsInboxHtml -StatePath $StatePath -InboxDir $InboxDir } catch { Write-Host ('WARN html: ' + $_.Exception.Message) }
foreach ($e in $r.New) { Write-Host ('NEW  ' + [string]$e['savedName'] + '  ticket=' + [string]$e['ticketId'] + '  ' + [string]$e['size'] + 'B  -> ' + [string]$e['savePath']) }
if ($r.New.Count -eq 0) { Write-Host '没有新条目' }
foreach ($e in $r.Expired) { Write-Host ('EXPIRE  ' + [string]$e['savedName']) }
foreach ($m in $r.Errors) { Write-Host ('ERR  ' + [string]$m) }
if ($r.Baseline -gt 0) { Write-Host ('BASELINE  ' + $r.Baseline + ' 条既有条目已记为已见（不下载）') }
Write-Host ('PENDING  ' + $r.Pending)
exit 0
