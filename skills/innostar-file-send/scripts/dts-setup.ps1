# dts-setup.ps1 - 注册/移除 DTS 收件监听(dts-watch.ps1)与本地 Web 控制台(dts-server.ps1)的登录自启，并立即启动
# 用法: powershell -NoProfile -ExecutionPolicy Bypass -File dts-setup.ps1 [-NoStart]   |   -Uninstall
param(
    [switch]$NoStart,
    [switch]$Uninstall
)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
$ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$startup = [Environment]::GetFolderPath('Startup')
$pairs = @(
    @{ Name = 'DTS-Inbox-Watch'; Script = (Join-Path $PSScriptRoot 'dts-watch.ps1'); Mutex = 'Local\DTS-Inbox-Watch'; Vbs = (Join-Path $startup 'DTS-Inbox-Watch.vbs') },
    @{ Name = 'DTS-Inbox-Server'; Script = (Join-Path $PSScriptRoot 'dts-server.ps1'); Mutex = 'Local\DTS-Inbox-Server'; Vbs = (Join-Path $startup 'DTS-Inbox-Server.vbs') }
)
function Test-ProcRunning([string]$mutexName) {
    $m = $null
    try {
        $ok = [System.Threading.Mutex]::TryOpenExisting($mutexName, [ref]$m)
        if ($ok -and $m) { $m.Dispose(); return $true }
        return $false
    } catch { return $false }
}
function Get-MatchedProcs([string]$leaf) {
    $rx = '-File\s+"?[^"]*' + [regex]::Escape($leaf)
    return @(Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" | Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -and ($_.CommandLine -match $rx) })
}
if ($Uninstall) {
    foreach ($p in $pairs) {
        & schtasks.exe /Delete /TN $p.Name /F 2>&1 | Out-Null
        if (Test-Path -LiteralPath $p.Vbs) { Remove-Item -LiteralPath $p.Vbs -Force -ErrorAction SilentlyContinue }
        foreach ($pr in (Get-MatchedProcs ([System.IO.Path]::GetFileName($p.Script)))) { try { Stop-Process -Id $pr.ProcessId -Force -ErrorAction SilentlyContinue } catch { } }
    }
    Write-Host '已移除 DTS 监听/控制台自启并停止相关进程'
    exit 0
}
foreach ($p in $pairs) {
    $tr = '"' + $ps + '" -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + $p.Script + '"'
    $taskOk = $false
    try {
        & schtasks.exe /Create /TN $p.Name /TR $tr /SC ONLOGON /RL LIMITED /F 2>&1 | Out-Null
        if ($LASTEXITCODE -eq 0) { $taskOk = $true }
    } catch { }
    if ($taskOk) {
        if (Test-Path -LiteralPath $p.Vbs) { Remove-Item -LiteralPath $p.Vbs -Force -ErrorAction SilentlyContinue }
        Write-Host ('已注册登录计划任务 ' + $p.Name)
    } else {
        $runArg = '"powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""' + $p.Script + '"""'
        $vbsBody = 'CreateObject("WScript.Shell").Run ' + $runArg + ', 0, False'
        [System.IO.File]::WriteAllText($p.Vbs, $vbsBody, [System.Text.Encoding]::ASCII)
        Write-Host ('计划任务不可用（非管理员），已写启动脚本: ' + $p.Vbs)
    }
    if (-not $NoStart) {
        if (Test-ProcRunning $p.Mutex) {
            $cur = Get-MatchedProcs ([System.IO.Path]::GetFileName($p.Script)) | Select-Object -First 1
            if ($cur) { Write-Host ($p.Name + ' 已在运行 PID=' + $cur.ProcessId) } else { Write-Host ($p.Name + ' 已在运行') }
        } else {
            $argLine = '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + $p.Script + '"'
            Start-Process -FilePath $ps -ArgumentList $argLine -WindowStyle Hidden
            Start-Sleep -Seconds 3
            if (Test-ProcRunning $p.Mutex) {
                $cur = Get-MatchedProcs ([System.IO.Path]::GetFileName($p.Script)) | Select-Object -First 1
                if ($cur) { Write-Host ($p.Name + ' 已启动 PID=' + $cur.ProcessId) } else { Write-Host ($p.Name + ' 已启动') }
            } else { Write-Host ($p.Name + ' 启动失败，请检查日志') }
        }
    }
}
