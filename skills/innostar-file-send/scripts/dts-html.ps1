# dts-html.ps1 - 把 DTS 收件箱状态重新生成单文件 HTML（默认 C:\Users\E0465\dts-inbox.html）
param(
    [string]$StatePath = '',
    [string]$InboxDir = '',
    [string]$OutPath = ''
)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
. (Join-Path $PSScriptRoot 'dts-inbox-lib.ps1')
. (Join-Path $PSScriptRoot 'dts-html-lib.ps1')
if (-not $StatePath) { $StatePath = $script:DtsDefaultStatePath }
if (-not $InboxDir) { $InboxDir = $script:DtsDefaultInboxDir }
$p = Write-DtsInboxHtml -StatePath $StatePath -InboxDir $InboxDir -OutPath $OutPath
Write-Host ('HTML 已生成: ' + $p)
