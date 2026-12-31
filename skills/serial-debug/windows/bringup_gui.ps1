<#
bringup_gui.ps1 - ATOM02 ICON die bring-up 一站式控制台 (WinForms, 零依赖)

把 ATOM02 ICON die 的日常 bring-up 入口收拢到一个窗口 (归 serial-debug 技能托管,
与串口桥同一工具家族, 可从 serial_console.ps1 菜单 11 / -Action Bringup 打开):
  - SRAM 一键重载 / 取证探针 / 交互调试窗   -> die-bringup 技能 recover_icon_sram.ps1
  - ICON die bin 直写烧录 / 探测           -> die-bringup 技能 atom_burn\icon_die_burn.py
                                               (自包含: 按住 core 复位 -> 写 LOAD bin 双岛
                                                到 SRAM (跳 16MB 零洞) -> 全量回读校验 ->
                                                释放复位起跑; 10 字节帧/32 位地址, 与 ATOM
                                                die 的 9 字节帧不同; CH347/FT232 后端随技能分发)
  - ATOM die SPI 烧录 / VECT+放行 / 探测    -> die-bringup 技能 atom_burn\atom_die_burn.py
                                              (自包含: 写 SRAM -> 设 reset vector ->
                                               释放 CPU 复位; 烧录/VECT 地址可指定;
                                               CH347/FT232 后端随技能分发, 不依赖工程仓库)
  - SPI flash 烧写 / JEDEC 探测             -> <repo>\ICON_DIE\validation\c\burn_flash\burn_flash.ps1
  - 固件编译 LOAD|BURN x Debug x clean       -> compile_without_ide (cygwin bash + make)
  - ATOM die 固件编译 LOAD|BURN|XIP          -> ATOM_DIE compile_without_ide (同 v532 wrapper,
                                               但 32 位软浮点工具链 nds32le-elf-newlib-v5)
  - ATOM die flash 烧写 (尽力而为)           -> <repo>\ATOM_DIE\validation\c\Flash Algo\
                                               target_burn_frontend.exe (--addr 真实传参,
                                               连 ICEman/OpenOCD telnet :4444; 后端不在线
                                               先明确提示「ATOM 2.0 die 不走 flash 启动」)
  - ATOM die JTAG 连接测试 / gdb 调试        -> WCH OpenOCD (CH347_Tool, CH347F 走 WCH 驱动
                                               不换驱动) + 工程 v542\gdb_wrapper_ch347.bat
                                               (独立窗口交互 gdb, 自动拉起/清理 OpenOCD)
  - 串口桥 启动/停止/状态/交互终端           -> 本目录 serial_console.ps1

设计原则: GUI 只负责拼参数、起子进程、实时转储输出 — 所有逻辑仍在既有脚本里,
脚本怎么跑这里就怎么跑, 逻辑零复制。「停止运行」= taskkill /T 杀整棵子进程树。

用法:
  双击 bringup_gui.bat (推荐), 或 powershell -File 本文件
  -SelfTest    纯函数自检, 无窗口
  -SmokeTest   开窗自检: 跑一个假动作, 6 秒后自动关窗, 日志写到
               %TEMP%\bringup_gui_smoke.txt (用于无头验证)

注意:
  - 本文件含中文注释/UI 文案, 必须保持 UTF-8 WITH BOM — PS 5.1 对无 BOM 文件按
    ANSI 解码, 中文多字节流会吞掉相邻引号/括号 = 语法错 (recover_icon_sram.ps1
    2026-10-21 踩过同一个坑)。
  - 路径与勾选项自动存到同目录 bringup_gui.config.txt (本地状态, 勿提交)。
  - ATOM die 烧录区走 die-bringup 技能的自包含 atom_die_burn.py, ICON die bin 直写
    区走同目录 icon_die_burn.py (都是 CH347/FT232 直写 SPI 从接口), 不调用工程仓库
    脚本; ICON die 其余动作 (重载/flash/编译) 仍按工程仓库脚本跑。
#>
param(
    [switch]$SelfTest,
    [switch]$SmokeTest
)

# ============== 默认配置区 (换机器改这里) ==============
$script:DefaultRepo      = "C:\QUAN\Code\ATOM02_ate"
$script:Cygbash          = "C:\Andestech\AndeSight_STD_v532\cygwin\bin\bash.exe"
$script:ToolchainCyg     = "/cygdrive/c/Andestech/AndeSight_STD_v532/toolchains/nds64le-elf-newlib-v5d/bin"
$script:AtomToolchainCyg = "/cygdrive/c/Andestech/AndeSight_STD_v532/toolchains/nds32le-elf-newlib-v5/bin"
$script:DieBringupWin    = "C:\Users\E0465\.agents\skills\die-bringup\windows"
$script:JLinkDir         = "C:\Program Files\SEGGER\JLink_V796f"     # JLinkGDBServerCL.exe 所在 (三路线之①)
$script:Ch347OocdHome    = Join-Path $env:USERPROFILE "CH347_Tool"   # WCH OpenOCD 安装根 (其下 openocd\bin)
$script:Ch347AndesRoot   = "C:\Andestech\AndeSight_STD_v532"         # gdb_wrapper_ch347.bat 的 ANDES_ROOT
$scSameDir = Join-Path $PSScriptRoot 'serial_console.ps1'
$script:SerialConsolePs1 = if (Test-Path -LiteralPath $scSameDir) { $scSameDir } else { "C:\Users\E0465\.agents\skills\serial-debug\windows\serial_console.ps1" }
$script:SkillWinDir      = $PSScriptRoot
$script:BridgeHost       = "127.0.0.1"
$script:BridgeTcp        = 8888
$script:ConfigFile       = Join-Path $PSScriptRoot "bringup_gui.config.txt"
# ======================================================

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

# 子进程输出行从线程池线程转发到 UI 线程的日志框。
# 不能用 PS scriptblock 当事件处理器: 线程池线程上没有 Runspace, 会直接炸
# ("There is no Runspace available to run scripts in this thread"), 必须用 C# 泵。
Add-Type -ReferencedAssemblies @('System.dll','System.Core.dll','System.Windows.Forms.dll') -TypeDefinition @"
using System;
using System.Windows.Forms;
public class LinePump {
    private TextBox box;
    public LinePump(TextBox b) { box = b; }
    public void OnLine(object sender, System.Diagnostics.DataReceivedEventArgs e) {
        if (String.IsNullOrEmpty(e.Data)) { return; }
        Post(e.Data);
    }
    public void Post(string s) {
        if (!box.IsHandleCreated || box.IsDisposed) { return; }
        try { box.BeginInvoke((Action)(() => Append(s))); }
        catch (ObjectDisposedException) { }
        catch (InvalidOperationException) { }
    }
    private void Append(string s) {
        if (box.TextLength > 500000) { box.Text = box.Text.Substring(box.TextLength - 250000); }
        box.AppendText(s + "\r\n");
        box.SelectionStart = box.TextLength;
        box.ScrollToCaret();
    }
}
"@

# ---------------- 纯函数 ----------------
function ConvertTo-CygwinPath([string]$WinPath) {
    if ($WinPath -match '^([A-Za-z]):[\\/](.*)$') {
        return ('/cygdrive/{0}/{1}' -f $Matches[1].ToLower(), ($Matches[2] -replace '\\', '/'))
    }
    return $WinPath
}

function Test-TcpPort([string]$HostName, [int]$Port) {
    $client = $null
    try {
        $client = New-Object System.Net.Sockets.TcpClient
        $task = $client.ConnectAsync($HostName, $Port)
        if ($task.Wait(600) -and $client.Connected) { return $true }
        return $false
    } catch { return $false }
    finally { if ($client) { $client.Dispose() } }
}

# 起一个 powershell 子进程跑指定 ps1 (强制 UTF-8 输出, 便于日志窗解码)
function New-PsChild {
    param([string]$Ps1Path, [string]$ArgLine, [string]$WorkDir)
    $inner = '[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; & ''' + $Ps1Path + ''''
    if ($ArgLine) { $inner += ' ' + $ArgLine }
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $psi.Arguments = '-NoLogo -NoProfile -ExecutionPolicy Bypass -Command "' + $inner + '"'
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
    $psi.StandardErrorEncoding = [System.Text.Encoding]::UTF8
    $psi.CreateNoWindow = $true
    if ($WorkDir) { $psi.WorkingDirectory = $WorkDir }
    return $psi
}

# 起一个 python 子进程跑自包含烧录器 (atom_die_burn.py / icon_die_burn.py,
# 脚本内部已 reconfigure UTF-8)
function New-PyPsi {
    param([string]$ScriptPath, [string]$ArgLine, [string]$WorkDir)
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = 'python'
    $psi.Arguments = '"' + $ScriptPath + '"'
    if ($ArgLine) { $psi.Arguments += ' ' + $ArgLine }
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
    $psi.StandardErrorEncoding = [System.Text.Encoding]::UTF8
    $psi.CreateNoWindow = $true
    if ($WorkDir) { $psi.WorkingDirectory = $WorkDir }
    return $psi
}

# 复刻 v532/build_wrapper.bat 的环境 (cygwin bash + nds64le 工具链), 但 make 变量可传
function New-BuildPsi {
    param([string]$Repo, [string]$Mode, [int]$Debug, [bool]$Clean)
    $srcWin = Join-Path $Repo 'ICON_DIE\validation\c\compile_without_ide'
    $srcCyg = ConvertTo-CygwinPath $srcWin
    $cmd = 'export TERM=dumb; export LANG=en_US.UTF-8; export LC_ALL=en_US.UTF-8; export PATH=' + $script:ToolchainCyg + ':$PATH; cd ''' + $srcCyg + '''; '
    if ($Clean) { $cmd += 'make clean && ' }
    $cmd += 'make -Otarget -j$(nproc) MODE=' + $Mode + ' DEBUG=' + $Debug + ' 2>&1'
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $script:Cygbash
    $psi.Arguments = '--login -c "' + $cmd + '"'
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
    $psi.StandardErrorEncoding = [System.Text.Encoding]::UTF8
    $psi.CreateNoWindow = $true
    $psi.WorkingDirectory = $srcWin
    return $psi
}

# 复刻 ATOM_DIE v532/build_wrapper.bat 的环境 (cygwin bash + 32 位软浮点 nds32le 工具链)
# MODE: LOAD=SRAM 镜像 / BURN|XIP=flash 面向 (.bootloader@0x300000 + 代码@0xEC0000)
function New-AtomBuildPsi {
    param([string]$Repo, [string]$Mode, [int]$Debug, [bool]$Clean)
    $srcWin = Join-Path $Repo 'ATOM_DIE\validation\c\compile_without_ide'
    $srcCyg = ConvertTo-CygwinPath $srcWin
    $cmd = 'export TERM=dumb; export LANG=en_US.UTF-8; export LC_ALL=en_US.UTF-8; export PATH=' + $script:AtomToolchainCyg + ':$PATH; cd ''' + $srcCyg + '''; '
    if ($Clean) { $cmd += 'make clean && ' }
    $cmd += 'make -Otarget -j$(nproc) MODE=' + $Mode + ' DEBUG=' + $Debug + ' 2>&1'
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $script:Cygbash
    $psi.Arguments = '--login -c "' + $cmd + '"'
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
    $psi.StandardErrorEncoding = [System.Text.Encoding]::UTF8
    $psi.CreateNoWindow = $true
    $psi.WorkingDirectory = $srcWin
    return $psi
}

# ATOM die flash 烧写子进程: repo 的 target_burn_frontend.exe (cygwin 构建)
# 注意: ① --addr 前端按 sscanf("0x%x") 解析 — 必须传 0x 前缀十六进制, 纯十进制会被静默忽略;
#       ② exe 依赖 cygwin1.dll — PATH 前置 v532 cygwin\bin, 否则 0xC0000135 起不来 (实测)
function New-AtomFlashPsi {
    param([string]$Frontend, [string]$ArgLine, [string]$WorkDir)
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $Frontend
    $psi.Arguments = $ArgLine
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
    $psi.StandardErrorEncoding = [System.Text.Encoding]::UTF8
    $psi.CreateNoWindow = $true
    if ($WorkDir) { $psi.WorkingDirectory = $WorkDir }
    $cygBin = Split-Path $script:Cygbash -Parent
    $psi.EnvironmentVariables['PATH'] = $cygBin + ';' + $psi.EnvironmentVariables['PATH']
    return $psi
}

function Find-RecoverPs1 {
    # GUI 归 serial-debug 后 recover 脚本仍属 die-bringup; 本目录命中时优先 (便携拷贝)
    $p = Join-Path $script:DieBringupWin 'recover_icon_sram.ps1'
    if (Test-Path -LiteralPath $p) { return $p }
    return Join-Path $script:SkillWinDir 'recover_icon_sram.ps1'
}

function Find-AtomBurnScript {
    # ATOM die 自包含烧录器 (写 SRAM + 设 VECT + 释放 CPU 复位) 也属 die-bringup
    $p = Join-Path $script:DieBringupWin 'atom_burn\atom_die_burn.py'
    if (Test-Path -LiteralPath $p) { return $p }
    return Join-Path $script:SkillWinDir 'atom_burn\atom_die_burn.py'
}

function Find-IconBurnScript {
    # ICON die 自包含直写烧录器 (按住 core 复位 -> 写 LOAD bin 双岛 -> 释放起跑)
    # 与 atom_die_burn.py 同目录, 共用 CH347/FT232 后端 + DLL
    $p = Join-Path $script:DieBringupWin 'atom_burn\icon_die_burn.py'
    if (Test-Path -LiteralPath $p) { return $p }
    return Join-Path $script:SkillWinDir 'atom_burn\icon_die_burn.py'
}

# ---------------- 自检 (无窗口) ----------------
if ($SelfTest) {
    $fail = 0
    function Assert([bool]$Cond, [string]$Msg) {
        if ($Cond) { Write-Host ('  PASS  ' + $Msg) -ForegroundColor Green }
        else { Write-Host ('  FAIL  ' + $Msg) -ForegroundColor Red; $script:fail++ }
    }
    Write-Host '== bringup_gui self-test =='
    Assert (Test-Path (Find-RecoverPs1)) ('recover_icon_sram.ps1 可达: ' + (Find-RecoverPs1))
    Assert (Test-Path (Find-AtomBurnScript)) ('atom_die_burn.py 可达: ' + (Find-AtomBurnScript))
    Assert (Test-Path (Find-IconBurnScript)) ('icon_die_burn.py 可达: ' + (Find-IconBurnScript))
    Assert (Test-Path $script:SerialConsolePs1) 'serial_console.ps1 可达'
    Assert (Test-Path $script:Cygbash) 'cygwin bash 可达'
    $c = ConvertTo-CygwinPath 'C:\QUAN\Code\ATOM02_ate\ICON_DIE\validation\c\compile_without_ide'
    Assert ($c -eq '/cygdrive/c/QUAN/Code/ATOM02_ate/ICON_DIE/validation/c/compile_without_ide') ('cygwin 路径转换: ' + $c)
    $rp = New-PsChild (Find-RecoverPs1) "-RepoPath 'C:\QUAN\Code\ATOM02_ate' -SkipProbe" 'C:\'
    Assert ($rp.Arguments -like '*-Command "*&*' -and $rp.Arguments -like '*-SkipProbe*') 'recover 子进程命令行拼接'
    Write-Host ('    ' + $rp.Arguments)
    $ip = New-PyPsi (Find-IconBurnScript) '--bin "C:\fw.bin" --addr 0x0' 'C:\'
    Assert ($ip.FileName -eq 'python' -and $ip.Arguments -like '*icon_die_burn.py*--bin*--addr 0x0*') 'icon 直写子进程命令行拼接'
    Write-Host ('    ' + $ip.Arguments)
    $bp = New-BuildPsi 'C:\QUAN\Code\ATOM02_ate' 'BURN' 0 $true
    $ap = New-AtomBuildPsi 'C:\QUAN\Code\ATOM02_ate' 'XIP' 1 $false
    Assert ($ap.FileName -eq $script:Cygbash -and $ap.Arguments -like '*nds32le-elf-newlib-v5*ATOM_DIE/validation/c/compile_without_ide*MODE=XIP DEBUG=1*') 'atom 编译子进程命令行拼接'
    Write-Host ('    ' + $ap.Arguments)
    $af = New-AtomFlashPsi 'C:\fake\target_burn_frontend.exe' '--image "C:\fw.bin" --addr 0x40000 --algorithm-bin "C:\tb.bin" --verify' 'C:\fake'
    Assert ($af.FileName -eq 'C:\fake\target_burn_frontend.exe' -and $af.Arguments -like '*--addr 0x40000*--verify*') 'atom flash 烧写子进程命令行拼接'
    Assert ($af.EnvironmentVariables['PATH'] -like '*cygwin\bin*') 'atom flash 子进程 PATH 前置 cygwin\bin (cygwin1.dll 依赖)'
    Write-Host ('    ' + $af.Arguments)
    Assert ($bp.FileName -eq $script:Cygbash) 'build 用 cygwin bash'
    Assert ($bp.Arguments -like '*MODE=BURN DEBUG=0*') 'build 传 MODE/DEBUG'
    Assert ($bp.Arguments -like '*make clean &&*') 'build clean 链'
    Write-Host ('    ' + $bp.Arguments)
    if ($fail -eq 0) { Write-Host 'SELFTEST OK' -ForegroundColor Green; exit 0 }
    exit 1
}

# ---------------- GUI 运行期函数 ----------------
function Show-Msg([string]$Text, [string]$Title = 'bringup GUI') {
    [System.Windows.Forms.MessageBox]::Show($script:form, $Text, $Title) | Out-Null
}

function Set-Status([string]$Text, [string]$ColorName) {
    $script:lbStatus.Text = $Text
    try { $script:lbStatus.ForeColor = [System.Drawing.Color]::FromName($ColorName) } catch { }
}

function Set-BusyUi([bool]$Busy) {
    foreach ($b in $script:actionButtons) { $b.Enabled = (-not $Busy) }
    $script:btnStop.Enabled = $Busy
    if ($Busy) { $script:form.Cursor = [System.Windows.Forms.Cursors]::WaitCursor }
    else { $script:form.Cursor = [System.Windows.Forms.Cursors]::Default }
}

function Interpret-Exit([string]$Kind, [int]$Code) {
    if ($Code -eq 0) { return @('✅ 成功 (退出码 0)', 'Green') }
    if ($Kind -eq 'recover') {
        switch ($Code) {
            1 { return @('⚠ 退出码1: app 已起但串口没验到 — 先看桥在不在线 (多半是桥, 不是板)', 'DarkOrange') }
            2 { return @('❌ 退出码2: load 失败 (回读不符/链路掉), 脚本已自动换新会话重试过', 'Red') }
            3 { return @('❌ 退出码3: 环境错误 (镜像/工具缺失)', 'Red') }
        }
    }
    if ($Kind -eq 'atom') {
        switch ($Code) {
            2 { return @('❌ 退出码2: SRAM 回读校验失败 (或参数用法错误) — CPU 在跑时覆写会偶发错字节, 断电冷态重烧', 'Red') }
            3 { return @('❌ 退出码3: 参数/镜像/适配器错误 (CH347 没插, 被占用等)', 'Red') }
        }
    }
    if ($Kind -eq 'icon') {
        switch ($Code) {
            2 { return @('❌ 退出码2: SRAM 回读校验失败 (或参数用法错误) — CPU 在跑时覆写会偶发错字节, 断电冷态重烧', 'Red') }
            3 { return @('❌ 退出码3: 参数/镜像/适配器错误 (CH347 没插, 被占用等)', 'Red') }
        }
    }
    return @('❌ 失败 (退出码 ' + $Code + ')', 'Red')
}

function Update-BridgeStatus {
    if (Test-TcpPort $script:BridgeHost $script:BridgeTcp) {
        $script:lbBridge.Text = '● 桥在线   ' + $script:BridgeHost + ':' + $script:BridgeTcp
        $script:lbBridge.ForeColor = [System.Drawing.Color]::Green
    } else {
        $script:lbBridge.Text = '○ 桥离线'
        $script:lbBridge.ForeColor = [System.Drawing.Color]::Firebrick
    }
}

function Start-ChildAction {
    param([string]$Name, [System.Diagnostics.ProcessStartInfo]$Psi, [string]$Kind = 'generic')
    if ($script:busy) {
        Show-Msg '有动作正在运行: 等它结束, 或先点「停止运行」。'
        return
    }
    if ($Kind -ne 'bridge') { $script:pendingPsi = $null }
    $script:manualStop = $false
    $script:busy = $true
    $script:actionName = $Name
    $script:actionKind = $Kind
    Set-BusyUi $true
    Set-Status ('▶ ' + $Name + ' ...') 'Black'
    $script:pump.Post('===== [' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + '] ' + $Name + ' =====')
    $cmdPreview = $Psi.FileName + ' ' + $Psi.Arguments
    if ($cmdPreview.Length -gt 400) { $cmdPreview = $cmdPreview.Substring(0, 400) + ' ...' }
    $script:pump.Post('[GUI] $ ' + $cmdPreview)
    try {
        $p = New-Object System.Diagnostics.Process
        $p.StartInfo = $Psi
        $handler = [System.Delegate]::CreateDelegate([System.Diagnostics.DataReceivedEventHandler], $script:pump, 'OnLine')
        $p.add_OutputDataReceived($handler)
        $p.add_ErrorDataReceived($handler)
        $null = $p.Start()
        $p.BeginOutputReadLine()
        $p.BeginErrorReadLine()
        $script:proc = $p
    } catch {
        $script:busy = $false
        $script:proc = $null
        $script:pendingPsi = $null
        Set-BusyUi $false
        $script:pump.Post('[GUI] 启动失败: ' + $_.Exception.Message)
        Set-Status '✗ 启动失败' 'Red'
    }
}

# 自动起桥成功/失败后, 接着跑挂起的 recover
function Invoke-PendingRecover {
    if (-not $script:pendingPsi) { return }
    if (Test-TcpPort $script:BridgeHost $script:BridgeTcp) {
        $script:pump.Post('[GUI] 桥已在线, 开始重载。')
    } else {
        $script:pump.Post('[GUI] WARN: 桥启动后仍离线 (串口被别的程序占?), 照常继续重载 — 串口检查多半过不去。')
    }
    $p = $script:pendingPsi
    $script:pendingPsi = $null
    Start-ChildAction '烧录 SRAM (JLink)' $p 'recover'
}

# ATOM die 烧录/放行/探测 动作 (三个按钮共用; 纯拼参数, 逻辑在 atom_die_burn.py)
function Invoke-AtomAction {
    param([bool]$ReleaseOnly = $false, [bool]$ProbeOnly = $false)
    $scriptPath = Find-AtomBurnScript
    if (-not (Test-Path -LiteralPath $scriptPath)) { Show-Msg ('找不到 atom_die_burn.py: ' + $scriptPath); return }
    $addr = $script:tbAtomAddr.Text.Trim()
    if (-not $addr) { $addr = '0xEC0000' }
    $vect = $script:tbAtomVect.Text.Trim()
    foreach ($pair in @(@('烧录地址', $addr), @('reset vector 地址', $vect))) {
        if ($pair[1]) {
            $bad = $false
            try { $null = [Convert]::ToInt64($pair[1], 0) } catch { $bad = $true }
            if ($bad) { Show-Msg ($pair[0] + '不是合法数值 (支持 0x… / 十进制): ' + $pair[1]); return }
        }
    }
    $bin = $script:tbAtomBin.Text.Trim()
    if (-not ($ReleaseOnly -or $ProbeOnly)) {
        if ($bin -and -not (Test-Path -LiteralPath $bin)) { Show-Msg ('ATOM die 镜像不存在: ' + $bin); return }
    }
    $argparts = @()
    if (-not ($ReleaseOnly -or $ProbeOnly) -and $bin) { $argparts += ('--bin "' + $bin + '"') }
    $argparts += ('--addr ' + $addr)
    if ($vect) { $argparts += ('--vect ' + $vect) }
    $dieNum = [int]$script:numAtomDie.Value
    if ($dieNum) { $argparts += ('--die ' + $dieNum) }
    $adapter = [string]$script:cbAtomAdapter.SelectedItem
    if ($adapter -and $adapter.ToLower() -ne 'ch347') { $argparts += ('--adapter ' + $adapter.ToLower()) }
    if (-not $script:ckAtomVerify.Checked) { $argparts += '--no-verify' }
    if (-not $script:ckAtomRelease.Checked) { $argparts += '--no-release' }
    if ($script:ckAtomHold.Checked) { $argparts += '--hold-reset' }
    if ($ReleaseOnly) { $argparts += '--release-only' }
    if ($ProbeOnly) { $argparts += '--probe-only' }
    $psi = New-PyPsi $scriptPath ($argparts -join ' ') (Split-Path $scriptPath)
    if ($ProbeOnly) {
        Start-ChildAction 'ATOM die 探测 (只读)' $psi 'atom'
    } elseif ($ReleaseOnly) {
        Start-ChildAction 'ATOM die 仅设 VECT + 释放复位' $psi 'atom'
    } else {
        Start-ChildAction 'ATOM die 烧录并启动' $psi 'atom'
        $script:pump.Post('[GUI] ATOM die 流程: 写 SRAM(' + $addr + ') -> ' +
            $(if ($script:ckAtomVerify.Checked) { '回读校验 -> ' } else { '跳过校验 -> ' }) +
            '设 SYS_REG_VECT(' + $(if ($vect) { $vect } else { $addr }) + ') -> 释放 CPU 复位 (SYS_REG_RST bit4)。')
        if ($script:ckAtomHold.Checked) {
            $script:pump.Post('[GUI] 提示: 烧前按住复位适合 die 正在跑的板子; 想看启动 banner 请断电冷态烧录。')
        }
    }
}

# ATOM die flash 烧写动作 (尽力而为: 前端需 ICEman/OpenOCD telnet :4444 后端, 本机未装;
# 用户已接受「不管能不能用」— 后端不在线先明确提示再放行, --addr 真实传给前端)
function Invoke-AtomFlashBurn {
    $repo = $script:tbRepo.Text.Trim()
    if (-not (Test-Path -LiteralPath $repo)) { Show-Msg ('工程目录不存在: ' + $repo); return }
    $algoDir = Join-Path $repo 'ATOM_DIE\validation\c\Flash Algo'
    $frontend = Join-Path $algoDir 'target_burn_frontend.exe'
    if (-not (Test-Path -LiteralPath $frontend)) { Show-Msg ('找不到 target_burn_frontend.exe: ' + $frontend); return }
    $algorithm = Join-Path $algoDir 'target_burn.bin'
    if (-not (Test-Path -LiteralPath $algorithm)) { Show-Msg ('找不到 flash 算法 target_burn.bin: ' + $algorithm + '  (同目录还有 evb_25M/evb_250M 变体)'); return }
    $img = $script:tbAtomFlash.Text.Trim()
    if (-not $img) {
        # 留空 = 编译产物 (BURN/XIP 模式) 的默认位置
        $img = Join-Path $repo 'ATOM_DIE\validation\c\compile_without_ide\out\atom_emulation.bin'
    }
    if (-not (Test-Path -LiteralPath $img)) { Show-Msg ('ATOM die flash 镜像不存在: ' + $img); return }
    $addr = $script:tbAtomFlashAddr.Text.Trim()
    if (-not $addr) { $addr = '0x0' }
    $addrVal = 0
    try { $addrVal = [Convert]::ToUInt32($addr, 0) }
    catch { Show-Msg ('烧写地址不是合法数值 (支持 0x… / 十进制): ' + $addr); return }
    # 后端可用性检查 (尽力而为): 前端靠 ICEman/OpenOCD 的 telnet :4444 驱动 JTAG
    if (-not (Test-TcpPort '127.0.0.1' 4444)) {
        $r = [System.Windows.Forms.MessageBox]::Show($script:form,
            "ICEman/OpenOCD telnet (127.0.0.1:4444) 不在线。`n`nATOM die flash 烧录需要 JTAG 后端 (本机未装); 且 ATOM 2.0 die 本不走 flash 启动 (1.0 支持)。`n这是「不管能不能用」的尽力而为按钮 — 仍要尝试烧录吗?",
            '后端不在线', [System.Windows.Forms.MessageBoxButtons]::YesNo, [System.Windows.Forms.MessageBoxIcon]::Warning)
        if ($r -ne [System.Windows.Forms.DialogResult]::Yes) { return }
        $script:pump.Post('[GUI] WARN: JTAG 后端不在线, 仍按用户要求尝试 — 前端大概率连不上。')
    }
    # 前端按 sscanf("0x%x") 解析 --addr: 必须传 0x 前缀十六进制
    $addrHex = '0x{0:X}' -f $addrVal
    $argparts = @('--image "' + $img + '"', '--addr ' + $addrHex, '--algorithm-bin "' + $algorithm + '"')
    if ($script:ckAtomFlashVerify.Checked) { $argparts += '--verify' }
    $argparts += '--host 127.0.0.1'
    $argparts += '--telnet 4444'
    $psi = New-AtomFlashPsi $frontend ($argparts -join ' ') $algoDir
    Start-ChildAction 'ATOM die 烧写 flash' $psi 'atomflash'
    $script:pump.Post('[GUI] target_burn_frontend: 算法 target_burn.bin 先进目标, 镜像写 flash @ ' + $addrHex + ' (前端按 0x 十六进制解析)。')
}

# ATOM die CH347 JTAG 调试动作 (OpenOCD 第三条路线: gdb+JLinkGDBServer / ICEman 之外
# 走 CH347F, WCH 驱动不切换; 2026-12-03/04 全链路实测)
#   连接测试 = OpenOCD 单发 init/halt/reg pc/shutdown, 前台子进程输出进日志窗
#   gdb 调试 = 独立控制台跑 v542\gdb_wrapper_ch347.bat (交互 gdb, 不占 GUI 子进程槽;
#              wrapper 自己拉起/复用 OpenOCD(3333), 退出自动清理; ANDES_ROOT 必须显式
#              注入 — wrapper 默认 D:\Andestech..., 本机只有 C 盘 v532)
function Invoke-Ch347Probe {
    $oocd = Join-Path $script:Ch347OocdHome 'openocd\bin\openocd.exe'
    if (-not (Test-Path -LiteralPath $oocd)) { Show-Msg ('OpenOCD 未安装: ' + $oocd + "`n(先跑 CH347_Tool\install_openocd.bat)"); return }
    $repo = $script:tbRepo.Text.Trim()
    if (-not (Test-Path -LiteralPath $repo)) { Show-Msg ('工程目录不存在: ' + $repo); return }
    $cfg = Join-Path $repo 'ATOM_DIE\validation\c\compile_without_ide\v542\atom_ch347.cfg'
    if (-not (Test-Path -LiteralPath $cfg)) { Show-Msg ('找不到板级配置: ' + $cfg); return }
    $scripts = Join-Path $script:Ch347OocdHome 'openocd\share\openocd\scripts'
    $argline = '-s "' + $scripts + '" -f "' + $cfg + '" -c init -c halt -c "reg pc" -c shutdown'
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $oocd
    $psi.Arguments = $argline
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
    $psi.StandardErrorEncoding = [System.Text.Encoding]::UTF8
    $psi.CreateNoWindow = $true
    $psi.WorkingDirectory = $script:Ch347OocdHome
    Start-ChildAction 'CH347 JTAG 连接测试' $psi 'generic'
    $script:pump.Post('[GUI] 判据: "JTAG tap: nds.cpu tap/device found: 0x1000563d" + "Examination succeed" + "pc (/32): 0x…" = 全链路通; 启动到出结果约 15 秒属正常。')
}

function Invoke-Ch347Gdb {
    $repo = $script:tbRepo.Text.Trim()
    if (-not (Test-Path -LiteralPath $repo)) { Show-Msg ('工程目录不存在: ' + $repo); return }
    $bat = Join-Path $repo 'ATOM_DIE\validation\c\compile_without_ide\v542\gdb_wrapper_ch347.bat'
    if (-not (Test-Path -LiteralPath $bat)) { Show-Msg ('找不到 gdb_wrapper_ch347.bat: ' + $bat + '  (该 bat 属 ATOM_DIE compile_without_ide\v542)'); return }
    if (-not (Test-Path -LiteralPath $script:Ch347AndesRoot)) { Show-Msg ('ANDES_ROOT 不存在: ' + $script:Ch347AndesRoot); return }
    $elf = $script:tbCh347Elf.Text.Trim()
    if (-not $elf) {
        $elf = Join-Path $repo 'ATOM_DIE\validation\c\compile_without_ide\out\atom_emulation.elf'
    }
    if (-not (Test-Path -LiteralPath $elf)) {
        $script:pump.Post('[GUI] WARN: elf 不存在 (' + $elf + '), 按裸连调试启动 (无符号)。')
        $elf = ''
    }
    $inner = 'set "ANDES_ROOT=' + $script:Ch347AndesRoot + '" && call "' + $bat + '"'
    if ($elf) { $inner += ' "' + $elf + '"' }
    # 独立控制台窗口 (交互 gdb 不能占 GUI 的子进程槽; wrapper 退出时自己清理 OpenOCD)。
    # 坑 (2026-12-04 实锤): 数组式参数 (Start-Process -ArgumentList / QProcess
    # startDetached) 对引号做 MSVC 转义 (" 变 \"), cmd 不认 -> wrapper 起不来、
    # 窗口一闪而过。必须用 ProcessStartInfo.Arguments【字符串】原样传 + env 注入
    # ANDES_ROOT (不走 cmd set); GUI 无控制台, 子 cmd 自动获得新控制台窗口。
    $argline = '/c call "' + $bat + '"'
    if ($elf) { $argline += ' "' + $elf + '"' }
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = 'cmd.exe'
    $psi.Arguments = $argline
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $false
    $psi.WorkingDirectory = Split-Path $bat -Parent
    $psi.EnvironmentVariables['ANDES_ROOT'] = $script:Ch347AndesRoot
    $null = [System.Diagnostics.Process]::Start($psi)
    $script:pump.Post('[GUI] 已在独立控制台窗口启动 gdb 调试 (wrapper 自动拉起 OpenOCD, 启动到监听约 12 秒属正常; gdb 退出后自动清理)。')
    if (-not $elf) {
        $script:pump.Post('[GUI] 提示: 未加载符号 — 要带符号调试先编译并指定 out\atom_emulation.elf。')
    }
}

# 三路线之① J-Link (ATOM die): 连接测试走 die-bringup jlink_probe.ps1 (起/复用
# JLinkGDBServer :2331 + Andes gdb 批量读 pc, 结束回收临时服务端); gdb 调试走
# atom_jlink_debug.bat (自带服务端拉起, 仅连接不装载 — ATOM JLink load 须先恢复 CSR)。
# 2026-12-08 与 Qt 版同步接入 (两 die 都支持三路线)。
function Invoke-AtomJlinkProbe {
    $ps1 = Join-Path $script:DieBringupWin 'jlink_probe.ps1'
    if (-not (Test-Path -LiteralPath $ps1)) { Show-Msg ('找不到 jlink_probe.ps1: ' + $ps1 + '  (属 die-bringup 技能 windows\)'); return }
    if (-not (Test-Path -LiteralPath $script:JLinkDir)) { Show-Msg ('JLink 目录不存在: ' + $script:JLinkDir); return }
    $argline = '-NoLogo -ExecutionPolicy Bypass -File "' + $ps1 + '"' +
        ' -Die atom -JLinkDir "' + $script:JLinkDir + '" -AndesRoot "' + $script:Ch347AndesRoot + '"'
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = 'powershell.exe'
    $psi.Arguments = $argline
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
    $psi.StandardErrorEncoding = [System.Text.Encoding]::UTF8
    $psi.CreateNoWindow = $true
    Start-ChildAction 'ATOM die J-Link 连接测试 (RV32 @ :2331)' $psi 'generic'
    $script:pump.Post('[GUI] 判据: gdb 批量回读 pc (/32) 有值 = JLink 全链路通; 仅连接不装载 — ATOM JLink load 须先恢复 CSR。')
}

function Invoke-AtomJlinkGdb {
    $bat = Join-Path $script:DieBringupWin 'atom_jlink_debug.bat'
    if (-not (Test-Path -LiteralPath $bat)) { Show-Msg ('找不到 atom_jlink_debug.bat: ' + $bat + '  (属 die-bringup 技能 windows\)'); return }
    # 独立控制台 (交互 gdb 不占 GUI 子进程槽); 字符串 Arguments 原样传 (MSVC 转义坑, 同 Invoke-Ch347Gdb)。
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = 'cmd.exe'
    $psi.Arguments = '/c call "' + $bat + '"'
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $false
    $psi.WorkingDirectory = Split-Path $bat -Parent
    $psi.EnvironmentVariables['ANDES_ROOT'] = $script:Ch347AndesRoot
    $null = [System.Diagnostics.Process]::Start($psi)
    $script:pump.Post('[GUI] 已在独立控制台窗口启动 J-Link gdb 调试 (RV32; bat 自动拉起 JLinkGDBServer :2331, 仅连接不装载)。')
}

# 三路线之③ ICEman (Andes ICE): 独立控制台启动 ICEman 会话 (telnet :9901 gdb 端)。
# 本机曾报 Can not open usb (USB 绑定未解) — 按钮保留, 起不来以控制台报错为准。
function Invoke-IcemanStart {
    $iceman = Join-Path $script:Ch347AndesRoot 'ice\ICEman.exe'
    if (-not (Test-Path -LiteralPath $iceman)) { Show-Msg ('找不到 ICEman.exe: ' + $iceman + "`n(属 AndeSight 安装 ice\ 目录)"); return }
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = 'cmd.exe'
    $psi.Arguments = '/c start "ICEman" "' + $iceman + '" -Z v5 -p 9901 -X -c 14'
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $null = [System.Diagnostics.Process]::Start($psi)
    $script:pump.Post('[GUI] 已启动 ICEman 会话 (-Z v5, gdb 代理 :9901)。本机 USB 曾不可用 — 若窗口闪退, 属已知 USB 绑定问题。')
    $script:pump.Post('[GUI] 提示: ICEman 常驻会占 4444/6666 端口, 会挤掉 OpenOCD; 不用时记得关 ICEman 窗口。')
}

# 三路线之② CH347+OpenOCD (ICON die, 未实测): 板级 cfg 用 die-bringup icon_ch347.cfg
# (无 expected-id — 连接测试打印的 tap/device found 即实际 IDCODE, 确认后回填)。
function Invoke-IconCh347Probe {
    $oocd = Join-Path $script:Ch347OocdHome 'openocd\bin\openocd.exe'
    if (-not (Test-Path -LiteralPath $oocd)) { Show-Msg ('OpenOCD 未安装: ' + $oocd + "`n(先跑 CH347_Tool\install_openocd.bat)"); return }
    $cfg = Join-Path $script:DieBringupWin 'icon_ch347.cfg'
    if (-not (Test-Path -LiteralPath $cfg)) { Show-Msg ('找不到板级配置: ' + $cfg + '  (属 die-bringup 技能 windows\)'); return }
    $scripts = Join-Path $script:Ch347OocdHome 'openocd\share\openocd\scripts'
    $argline = '-s "' + $scripts + '" -f "' + $cfg + '" -c init -c halt -c "reg pc" -c shutdown'
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $oocd
    $psi.Arguments = $argline
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
    $psi.StandardErrorEncoding = [System.Text.Encoding]::UTF8
    $psi.CreateNoWindow = $true
    $psi.WorkingDirectory = $script:Ch347OocdHome
    Start-ChildAction 'ICON die CH347 JTAG 连接测试 (未实测)' $psi 'generic'
    $script:pump.Post('[GUI] 未实测路线: 判据 = "tap/device found: 0x…" (icon_ch347.cfg 未写 expected-id, 打印值即实际 IDCODE — 请把结果反馈回来回填)。')
}

function Invoke-IconCh347Gdb {
    $bat = Join-Path $script:DieBringupWin 'icon_gdb_ch347.bat'
    if (-not (Test-Path -LiteralPath $bat)) { Show-Msg ('找不到 icon_gdb_ch347.bat: ' + $bat + '  (属 die-bringup 技能 windows\)'); return }
    $elf = $script:tbIconCh347Elf.Text.Trim()
    if ($elf -and -not (Test-Path -LiteralPath $elf)) {
        $script:pump.Post('[GUI] WARN: elf 不存在 (' + $elf + '), 按裸连调试启动 (无符号)。')
        $elf = ''
    }
    # 同 Invoke-Ch347Gdb 的坑: 字符串 Arguments + env 注入 ANDES_ROOT (wrapper 默认 D:\, 本机 v532)。
    $argline = '/c call "' + $bat + '"'
    if ($elf) { $argline += ' "' + $elf + '"' }
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = 'cmd.exe'
    $psi.Arguments = $argline
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $false
    $psi.WorkingDirectory = Split-Path $bat -Parent
    $psi.EnvironmentVariables['ANDES_ROOT'] = $script:Ch347AndesRoot
    $null = [System.Diagnostics.Process]::Start($psi)
    $script:pump.Post('[GUI] 已在独立控制台窗口启动 ICON die gdb 调试 (未实测路线; wrapper 自动拉起/清理 OpenOCD, cfg = icon_ch347.cfg)。')
    if (-not $elf) {
        $script:pump.Post('[GUI] 提示: 未加载符号 — 要带符号调试先指定 elf (编译产物 out\atom_io_emulation.elf)。')
    }
}

# ICON die 直写烧录/探测 动作 (纯拼参数, 逻辑在 icon_die_burn.py:
# 按住 core 复位 -> 写 LOAD bin 双岛 -> 全量回读校验 -> 释放复位起跑)
function Invoke-IconAction {
    param([bool]$ProbeOnly = $false)
    $scriptPath = Find-IconBurnScript
    if (-not (Test-Path -LiteralPath $scriptPath)) { Show-Msg ('找不到 icon_die_burn.py: ' + $scriptPath); return }
    $bin = $script:tbIconBin.Text.Trim()
    if (-not $ProbeOnly) {
        if (-not $bin) {
            # 留空 = 按工程目录推导默认 LOAD bin (与提示行一致)
            $bin = Join-Path $script:tbRepo.Text.Trim() 'ICON_DIE\validation\c\compile_without_ide\out\atom_io_emulation.bin'
        }
        if (-not (Test-Path -LiteralPath $bin)) { Show-Msg ('ICON die 镜像不存在: ' + $bin); return }
    }
    $addr = $script:tbIconAddr.Text.Trim()
    if (-not $addr) { $addr = '0x0' }
    try { $null = [Convert]::ToInt64($addr, 0) }
    catch { Show-Msg ('烧录地址不是合法数值 (支持 0x… / 十进制): ' + $addr); return }
    $argparts = @()
    if (-not $ProbeOnly) { $argparts += ('--bin "' + $bin + '"') }
    $argparts += ('--addr ' + $addr)
    $adapter = [string]$script:cbIconAdapter.SelectedItem
    if ($adapter -and $adapter.ToLower() -ne 'ch347') { $argparts += ('--adapter ' + $adapter.ToLower()) }
    if (-not $script:ckIconVerify.Checked) { $argparts += '--no-verify' }
    if (-not $script:ckIconRelease.Checked) { $argparts += '--no-release' }
    if ($ProbeOnly) { $argparts += '--probe-only' }
    $psi = New-PyPsi $scriptPath ($argparts -join ' ') (Split-Path $scriptPath)
    if ($ProbeOnly) {
        Start-ChildAction 'ICON die 探测 (只读)' $psi 'icon'
    } else {
        Start-ChildAction 'ICON die 烧录 bin' $psi 'icon'
        $script:pump.Post('[GUI] ICON die 流程: 按住 CPU 复位 (srstcon0 bit10=0) -> 写 SRAM 双岛(' + $addr + ' 起, 跳零洞) -> ' +
            $(if ($script:ckIconVerify.Checked) { '回读校验 -> ' } else { '跳过校验 -> ' }) +
            '释放复位起跑 (bit10=1)。')
        if (-not $script:ckIconRelease.Checked) {
            $script:pump.Post('[GUI] 提示: 未勾「烧完复位启动」= 只写 SRAM 不重启, CPU 维持烧前状态。')
        }
    }
}

function Save-Config {
    try {
        $lines = @(
            'repo=' + $script:tbRepo.Text.Trim(),
            'image=' + $script:tbImage.Text.Trim(),
            'flash=' + $script:tbFlash.Text.Trim(),
            'mode=' + [string]$script:cbMode.SelectedItem,
            'debug=' + $(if ($script:ckDebug.Checked) { '1' } else { '0' }),
            'skipprobe=' + $(if ($script:ckSkipProbe.Checked) { '1' } else { '0' }),
            'noconsolecheck=' + $(if ($script:ckNoCC.Checked) { '1' } else { '0' }),
            'noretry=' + $(if ($script:ckNoRetry.Checked) { '1' } else { '0' }),
            'autobridge=' + $(if ($script:ckAutoBridge.Checked) { '1' } else { '0' }),
            'noboot=' + $(if ($script:ckNoBoot.Checked) { '1' } else { '0' }),
            'clean=' + $(if ($script:ckClean.Checked) { '1' } else { '0' }),
            'flashoffset=' + $script:tbFlashOffset.Text.Trim(),
            'iconbin=' + $script:tbIconBin.Text.Trim(),
            'iconaddr=' + $script:tbIconAddr.Text.Trim(),
            'iconadapter=' + [string]$script:cbIconAdapter.SelectedItem,
            'iconverify=' + $(if ($script:ckIconVerify.Checked) { '1' } else { '0' }),
            'iconrelease=' + $(if ($script:ckIconRelease.Checked) { '1' } else { '0' }),
            'atombin=' + $script:tbAtomBin.Text.Trim(),
            'atomaddr=' + $script:tbAtomAddr.Text.Trim(),
            'atomvect=' + $script:tbAtomVect.Text.Trim(),
            'atomdie=' + [string]([int]$script:numAtomDie.Value),
            'atomadapter=' + [string]$script:cbAtomAdapter.SelectedItem,
            'atomverify=' + $(if ($script:ckAtomVerify.Checked) { '1' } else { '0' }),
            'atomrelease=' + $(if ($script:ckAtomRelease.Checked) { '1' } else { '0' }),
            'atomhold=' + $(if ($script:ckAtomHold.Checked) { '1' } else { '0' }),
            'atommode=' + [string]$script:cbAtomMode.SelectedItem,
            'atomdebug=' + $(if ($script:ckAtomDebug.Checked) { '1' } else { '0' }),
            'atomclean=' + $(if ($script:ckAtomClean.Checked) { '1' } else { '0' }),
            'atomflash=' + $script:tbAtomFlash.Text.Trim(),
            'atomflashaddr=' + $script:tbAtomFlashAddr.Text.Trim(),
            'atomflashverify=' + $(if ($script:ckAtomFlashVerify.Checked) { '1' } else { '0' }),
            'ch347elf=' + $script:tbCh347Elf.Text.Trim(),
            'iconch347elf=' + $script:tbIconCh347Elf.Text.Trim()
        )
        Set-Content -LiteralPath $script:ConfigFile -Value $lines -Encoding UTF8
    } catch { }
}

function Load-Config {
    $cfg = @{}
    if (Test-Path -LiteralPath $script:ConfigFile) {
        foreach ($line in (Get-Content -LiteralPath $script:ConfigFile -Encoding UTF8)) {
            if ($line -match '^([a-z]+)=(.*)$') { $cfg[$Matches[1]] = $Matches[2] }
        }
    }
    return $cfg
}

# ---------------- 窗口与控件 ----------------
$script:form = New-Object System.Windows.Forms.Form
$script:form.Text = 'ATOM02 ICON/ATOM die Bring-up 控制台'
$script:form.ClientSize = New-Object System.Drawing.Size(948, 760)
$script:form.MinimumSize = New-Object System.Drawing.Size(900, 700)
$script:form.StartPosition = 'CenterScreen'

function New-Group([string]$Text, [int]$X, [int]$Y, [int]$W, [int]$H, [string]$Anchor) {
    $g = New-Object System.Windows.Forms.GroupBox
    $g.Text = $Text
    $g.Location = New-Object System.Drawing.Point($X, $Y)
    $g.Size = New-Object System.Drawing.Size($W, $H)
    $g.Anchor = $Anchor
    return $g
}
function New-Btn([string]$Text, [int]$X, [int]$Y, [int]$W, [int]$H, [bool]$Bold = $false) {
    $b = New-Object System.Windows.Forms.Button
    $b.Text = $Text
    $b.Location = New-Object System.Drawing.Point($X, $Y)
    $b.Size = New-Object System.Drawing.Size($W, $H)
    $b.UseVisualStyleBackColor = $true
    if ($Bold) { $b.Font = New-Object System.Drawing.Font('Segoe UI', 9, [System.Drawing.FontStyle]::Bold) }
    return $b
}
function New-Lbl([string]$Text, [int]$X, [int]$Y, [int]$W, [int]$H) {
    $l = New-Object System.Windows.Forms.Label
    $l.Text = $Text
    $l.Location = New-Object System.Drawing.Point($X, $Y)
    $l.Size = New-Object System.Drawing.Size($W, $H)
    $l.AutoSize = $false
    return $l
}
function New-Ck([string]$Text, [int]$X, [int]$Y, [bool]$Checked) {
    $c = New-Object System.Windows.Forms.CheckBox
    $c.Text = $Text
    $c.Location = New-Object System.Drawing.Point($X, $Y)
    $c.AutoSize = $true
    $c.Checked = $Checked
    return $c
}

# ---- 共用区: 工程目录 (recover/flash/编译按 repo 找文件; ATOM bin 默认提示也按 repo 算) ----
$grpPath = New-Group '路径' 12 12 924 54 'Top,Left,Right'
$lblRepo = New-Lbl '工程目录:' 14 26 62 20;  $grpPath.Controls.Add($lblRepo)
$script:tbRepo = New-Object System.Windows.Forms.TextBox
$script:tbRepo.Location = New-Object System.Drawing.Point(80, 23)
$script:tbRepo.Size = New-Object System.Drawing.Size(612, 23)
$script:tbRepo.Anchor = 'Top,Left,Right';  $grpPath.Controls.Add($script:tbRepo)
$btnRepoBrowse = New-Btn '浏览…' 700 22 100 26;  $btnRepoBrowse.Anchor = 'Top,Right';  $grpPath.Controls.Add($btnRepoBrowse)

# ---- die 分区 TabControl: 一次只见一个 die 的功能区 ----
$script:tabControl = New-Object System.Windows.Forms.TabControl
$script:tabControl.Location = New-Object System.Drawing.Point(12, 70)
$script:tabControl.Size = New-Object System.Drawing.Size(924, 464)
$script:tabControl.Anchor = 'Top,Left,Right'

$tabIcon = New-Object System.Windows.Forms.TabPage('ICON die')
$tabAtom = New-Object System.Windows.Forms.TabPage('ATOM die')
$tabBridge = New-Object System.Windows.Forms.TabPage('串口桥')
[void]$script:tabControl.TabPages.Add($tabIcon)
[void]$script:tabControl.TabPages.Add($tabAtom)
[void]$script:tabControl.TabPages.Add($tabBridge)

# == ICON die 页: SRAM 镜像行 + 重载组 + flash 组 (左列) + 编译组 (右列) ==
$lblImg = New-Lbl 'SRAM 镜像:' 14 12 72 20;  $tabIcon.Controls.Add($lblImg)
$script:tbImage = New-Object System.Windows.Forms.TextBox
$script:tbImage.Location = New-Object System.Drawing.Point(88, 9)
$script:tbImage.Size = New-Object System.Drawing.Size(604, 23)
$script:tbImage.Anchor = 'Top,Left,Right';  $tabIcon.Controls.Add($script:tbImage)
$btnImgDefault = New-Btn '默认' 700 8 100 26;  $btnImgDefault.Anchor = 'Top,Right';  $tabIcon.Controls.Add($btnImgDefault)
$btnImgBrowse = New-Btn '浏览…' 810 8 100 26;  $btnImgBrowse.Anchor = 'Top,Right';  $tabIcon.Controls.Add($btnImgBrowse)

$grpSram = New-Group 'SRAM 烧录 (JLink, 三路线之①)' 6 60 560 174 'Top,Left,Right'
$lblSramRoutes = New-Lbl "JTAG 三路线 (两个 die 都支持, 2026-12-08):`n① J-Link: JLinkGDBServer :2331 — 本组按钮即此路线, 本机实测最全`n② CH347 + OpenOCD: WCH 官方构建 — 见 ATOM die 页, ICON 板级 cfg 待补`n③ ICEman: Andes ICE — vendor ASIC 实测过; 本机曾报 Can not open usb" 14 18 532 48
$grpSram.Controls.Add($lblSramRoutes)
$script:btnRecover = New-Btn '▶ 烧录 SRAM' 14 70 170 40 $true;  $grpSram.Controls.Add($script:btnRecover)
$script:btnProbe = New-Btn '状态探针 (只读)' 192 70 160 40;  $grpSram.Controls.Add($script:btnProbe)
$script:btnGdb = New-Btn '交互调试窗' 360 70 184 40;  $grpSram.Controls.Add($script:btnGdb)
$script:ckSkipProbe = New-Ck '跳过前置探针' 14 116 $false;  $grpSram.Controls.Add($script:ckSkipProbe)
$script:ckNoCC = New-Ck '跳过串口检查' 150 116 $false;  $grpSram.Controls.Add($script:ckNoCC)
$script:ckNoRetry = New-Ck '失败不自动重试' 286 116 $false;  $grpSram.Controls.Add($script:ckNoRetry)
$script:ckAutoBridge = New-Ck '烧录前自动起桥 (离线时)' 14 140 $true;  $grpSram.Controls.Add($script:ckAutoBridge)
$tabIcon.Controls.Add($grpSram)

$grpFlash = New-Group 'flash 烧录' 6 254 560 104 'Top,Left,Right'
$lblFlash = New-Lbl 'flash 镜像:' 14 26 70 20;  $grpFlash.Controls.Add($lblFlash)
$script:tbFlash = New-Object System.Windows.Forms.TextBox
$script:tbFlash.Location = New-Object System.Drawing.Point(88, 23)
$script:tbFlash.Size = New-Object System.Drawing.Size(350, 23)
$script:tbFlash.Anchor = 'Top,Left,Right';  $grpFlash.Controls.Add($script:tbFlash)
$btnFlashBrowse = New-Btn '浏览…' 446 22 100 26;  $btnFlashBrowse.Anchor = 'Top,Right';  $grpFlash.Controls.Add($btnFlashBrowse)
$script:btnBurn = New-Btn '▶ 烧录 flash' 14 56 160 34 $true;  $grpFlash.Controls.Add($script:btnBurn)
$script:btnJedec = New-Btn '读 JEDEC (只读)' 182 56 170 34;  $grpFlash.Controls.Add($script:btnJedec)
$script:ckNoBoot = New-Ck '烧完不启动' 362 62 $false;  $grpFlash.Controls.Add($script:ckNoBoot)
$lblFlashOff = New-Lbl '地址:' 448 62 40 20;  $lblFlashOff.Anchor = 'Top,Right';  $grpFlash.Controls.Add($lblFlashOff)
$script:tbFlashOffset = New-Object System.Windows.Forms.TextBox
$script:tbFlashOffset.Location = New-Object System.Drawing.Point(488, 59)
$script:tbFlashOffset.Size = New-Object System.Drawing.Size(60, 23)
$script:tbFlashOffset.Anchor = 'Top,Right';  $grpFlash.Controls.Add($script:tbFlashOffset)
$tipFlashOff = New-Object System.Windows.Forms.ToolTip
$tipFlashOff.SetToolTip($script:tbFlashOffset, 'flash 内烧写偏移 (burn_flash.ps1 -FlashOffset, 默认 0)')
$tabIcon.Controls.Add($grpFlash)

# == ICON die JTAG 三路线之②③ (2026-12-08 新增, 均未实测; ① = 本页「SRAM 烧录 (JLink)」组) ==
# ② 板级 cfg = die-bringup icon_ch347.cfg (无 expected-id, 连接测试打印实际 IDCODE);
# ③ ICEman 入口保留 (本机 USB 曾不可用)。
$grpIconJtag = New-Group 'JTAG 调试 (三路线之②③ — ICON 未实测)' 6 366 560 96 'Top,Left,Right'
$lblIconJtagHint = New-Lbl "① J-Link = 本页「SRAM 烧录 (JLink)」组; ②③ 未实测:`n② CH347+OpenOCD cfg 待验证 (打印的 IDCODE 请反馈) ③ ICEman USB 曾不可用" 14 16 532 30
$grpIconJtag.Controls.Add($lblIconJtagHint)
$lblIconJtagElf = New-Lbl '固件 elf:' 14 52 58 20;  $grpIconJtag.Controls.Add($lblIconJtagElf)
$script:tbIconCh347Elf = New-Object System.Windows.Forms.TextBox
$script:tbIconCh347Elf.Location = New-Object System.Drawing.Point(76, 49)
$script:tbIconCh347Elf.Size = New-Object System.Drawing.Size(262, 23);  $grpIconJtag.Controls.Add($script:tbIconCh347Elf)
$btnIconJtagElfBrowse = New-Btn '浏览…' 342 48 50 26;  $grpIconJtag.Controls.Add($btnIconJtagElfBrowse)
$script:btnIconCh347Probe = New-Btn '② 连接测试' 400 48 74 26;  $grpIconJtag.Controls.Add($script:btnIconCh347Probe)
$script:btnIconCh347Gdb = New-Btn '② ▶ gdb 窗口' 14 76 130 24 $true;  $grpIconJtag.Controls.Add($script:btnIconCh347Gdb)
$script:btnIconIceman = New-Btn '③ 启动 ICEman' 150 76 130 24;  $grpIconJtag.Controls.Add($script:btnIconIceman)
$tabIcon.Controls.Add($grpIconJtag)

# == ICON die 页右列: bin 直写烧录区 (自包含 icon_die_burn.py, 写 SRAM + 复位启动) ==
$grpIconBurn = New-Group 'SRAM 烧录 (SPI 直写)' 572 254 346 128 'Top,Right'
$lblIconBin = New-Lbl '固件 bin:' 14 26 58 20;  $grpIconBurn.Controls.Add($lblIconBin)
$script:tbIconBin = New-Object System.Windows.Forms.TextBox
$script:tbIconBin.Location = New-Object System.Drawing.Point(76, 23)
$script:tbIconBin.Size = New-Object System.Drawing.Size(160, 23)
$script:tbIconBin.Anchor = 'Top,Left,Right';  $grpIconBurn.Controls.Add($script:tbIconBin)
$btnIconDefault = New-Btn '默认' 240 22 46 26;  $btnIconDefault.Anchor = 'Top,Right';  $grpIconBurn.Controls.Add($btnIconDefault)
$btnIconBrowse = New-Btn '浏览…' 290 22 50 26;  $btnIconBrowse.Anchor = 'Top,Right';  $grpIconBurn.Controls.Add($btnIconBrowse)
$lblIconAddr = New-Lbl '地址:' 14 74 34 20;  $grpIconBurn.Controls.Add($lblIconAddr)
$script:tbIconAddr = New-Object System.Windows.Forms.TextBox
$script:tbIconAddr.Location = New-Object System.Drawing.Point(50, 71)
$script:tbIconAddr.Size = New-Object System.Drawing.Size(56, 23);  $grpIconBurn.Controls.Add($script:tbIconAddr)
$lblIconAdapter = New-Lbl '适配器:' 112 74 44 20;  $grpIconBurn.Controls.Add($lblIconAdapter)
$script:cbIconAdapter = New-Object System.Windows.Forms.ComboBox
$script:cbIconAdapter.DropDownStyle = 'DropDownList'
$script:cbIconAdapter.Location = New-Object System.Drawing.Point(160, 71)
$script:cbIconAdapter.Size = New-Object System.Drawing.Size(76, 23)
[void]$script:cbIconAdapter.Items.Add('ch347')
[void]$script:cbIconAdapter.Items.Add('ft232')
$grpIconBurn.Controls.Add($script:cbIconAdapter)
$script:ckIconVerify = New-Ck '回读校验' 244 75 $true;  $grpIconBurn.Controls.Add($script:ckIconVerify)
$script:ckIconRelease = New-Ck '烧完释放复位启动' 14 99 $true;  $grpIconBurn.Controls.Add($script:ckIconRelease)
$script:btnIconBurn = New-Btn '▶ 烧录 SRAM' 140 95 118 30 $true;  $grpIconBurn.Controls.Add($script:btnIconBurn)
$script:btnIconProbe = New-Btn '探测 (只读)' 262 95 78 30;  $grpIconBurn.Controls.Add($script:btnIconProbe)
$tabIcon.Controls.Add($grpIconBurn)

$grpBuild = New-Group '固件编译' 572 60 346 134 'Top,Right'
$lblMode = New-Lbl '模式:' 14 26 44 20;  $grpBuild.Controls.Add($lblMode)
$script:cbMode = New-Object System.Windows.Forms.ComboBox
$script:cbMode.DropDownStyle = 'DropDownList'
$script:cbMode.Location = New-Object System.Drawing.Point(62, 23)
$script:cbMode.Size = New-Object System.Drawing.Size(90, 23)
[void]$script:cbMode.Items.Add('LOAD')
[void]$script:cbMode.Items.Add('BURN')
$grpBuild.Controls.Add($script:cbMode)
$script:ckDebug = New-Ck 'Debug 构建' 162 24 $true;  $grpBuild.Controls.Add($script:ckDebug)
$script:ckClean = New-Ck '先 make clean' 14 62 $false;  $grpBuild.Controls.Add($script:ckClean)
$script:btnBuild = New-Btn '▶ 编译' 200 56 120 34 $true;  $grpBuild.Controls.Add($script:btnBuild)
$tabIcon.Controls.Add($grpBuild)

# == ATOM die 页: 自包含烧录器 (写 SRAM + 设 reset vector + 释放 CPU 复位, 不依赖工程仓库) ==
$grpAtom = New-Group 'SRAM 烧录 (SPI 直写)' 6 8 906 140 'Top,Left,Right'
$lblAtomBin = New-Lbl '固件 bin:' 14 26 60 20;  $grpAtom.Controls.Add($lblAtomBin)
$script:tbAtomBin = New-Object System.Windows.Forms.TextBox
$script:tbAtomBin.Location = New-Object System.Drawing.Point(88, 23)
$script:tbAtomBin.Size = New-Object System.Drawing.Size(604, 23)
$script:tbAtomBin.Anchor = 'Top,Left,Right';  $grpAtom.Controls.Add($script:tbAtomBin)
$btnAtomDefault = New-Btn '默认' 700 22 100 26;  $btnAtomDefault.Anchor = 'Top,Right';  $grpAtom.Controls.Add($btnAtomDefault)
$btnAtomBrowse = New-Btn '浏览…' 810 22 100 26;  $btnAtomBrowse.Anchor = 'Top,Right';  $grpAtom.Controls.Add($btnAtomBrowse)
$lblAtomAddr = New-Lbl '烧录地址:' 14 76 60 20;  $grpAtom.Controls.Add($lblAtomAddr)
$script:tbAtomAddr = New-Object System.Windows.Forms.TextBox
$script:tbAtomAddr.Location = New-Object System.Drawing.Point(78, 73)
$script:tbAtomAddr.Size = New-Object System.Drawing.Size(90, 23);  $grpAtom.Controls.Add($script:tbAtomAddr)
$lblAtomVect = New-Lbl '启动向量:' 180 76 80 20;  $grpAtom.Controls.Add($lblAtomVect)
$script:tbAtomVect = New-Object System.Windows.Forms.TextBox
$script:tbAtomVect.Location = New-Object System.Drawing.Point(264, 73)
$script:tbAtomVect.Size = New-Object System.Drawing.Size(90, 23);  $grpAtom.Controls.Add($script:tbAtomVect)
$lblAtomDie = New-Lbl 'die:' 366 76 30 20;  $grpAtom.Controls.Add($lblAtomDie)
$script:numAtomDie = New-Object System.Windows.Forms.NumericUpDown
$script:numAtomDie.Minimum = 0;  $script:numAtomDie.Maximum = 63
$script:numAtomDie.Location = New-Object System.Drawing.Point(400, 73)
$script:numAtomDie.Size = New-Object System.Drawing.Size(52, 23);  $grpAtom.Controls.Add($script:numAtomDie)
$lblAtomAdapter = New-Lbl '适配器:' 466 76 48 20;  $grpAtom.Controls.Add($lblAtomAdapter)
$script:cbAtomAdapter = New-Object System.Windows.Forms.ComboBox
$script:cbAtomAdapter.DropDownStyle = 'DropDownList'
$script:cbAtomAdapter.Location = New-Object System.Drawing.Point(518, 73)
$script:cbAtomAdapter.Size = New-Object System.Drawing.Size(90, 23)
[void]$script:cbAtomAdapter.Items.Add('ch347')
[void]$script:cbAtomAdapter.Items.Add('ft232')
$grpAtom.Controls.Add($script:cbAtomAdapter)
$script:ckAtomVerify = New-Ck '回读校验' 14 104 $true;  $grpAtom.Controls.Add($script:ckAtomVerify)
$script:ckAtomRelease = New-Ck '烧完设向量 + 释放复位' 110 104 $true;  $grpAtom.Controls.Add($script:ckAtomRelease)
$script:ckAtomHold = New-Ck '烧前按住 CPU 复位' 300 104 $false;  $grpAtom.Controls.Add($script:ckAtomHold)
$script:btnAtomBurn = New-Btn '▶ 烧录 SRAM' 470 100 150 30 $true;  $grpAtom.Controls.Add($script:btnAtomBurn)
$script:btnAtomRelease = New-Btn '仅设向量 + 释放复位' 628 100 140 30;  $grpAtom.Controls.Add($script:btnAtomRelease)
$script:btnAtomProbe = New-Btn '探测 (只读)' 774 100 106 30;  $grpAtom.Controls.Add($script:btnAtomProbe)
$tabAtom.Controls.Add($grpAtom)

# == ATOM die 固件编译 (32 位软浮点工具链, 对照 ICON die 页的编译组) ==
$grpAtomBuild = New-Group '固件编译' 6 154 906 56 'Top,Left,Right'
$lblAtomMode = New-Lbl '模式:' 14 26 40 20;  $grpAtomBuild.Controls.Add($lblAtomMode)
$script:cbAtomMode = New-Object System.Windows.Forms.ComboBox
$script:cbAtomMode.DropDownStyle = 'DropDownList'
$script:cbAtomMode.Location = New-Object System.Drawing.Point(58, 23)
$script:cbAtomMode.Size = New-Object System.Drawing.Size(90, 23)
[void]$script:cbAtomMode.Items.Add('LOAD')
[void]$script:cbAtomMode.Items.Add('BURN')
[void]$script:cbAtomMode.Items.Add('XIP')
$grpAtomBuild.Controls.Add($script:cbAtomMode)
$script:ckAtomDebug = New-Ck 'Debug 构建' 162 26 $false;  $grpAtomBuild.Controls.Add($script:ckAtomDebug)   # 仓库默认 DEBUG=0 (-O1)
$script:ckAtomClean = New-Ck '先 make clean' 262 26 $false;  $grpAtomBuild.Controls.Add($script:ckAtomClean)
$script:btnAtomBuild = New-Btn '▶ 编译' 380 20 120 30 $true;  $grpAtomBuild.Controls.Add($script:btnAtomBuild)
$tabAtom.Controls.Add($grpAtomBuild)

# == ATOM die flash 烧写 (尽力而为: 后端 = ICEman/OpenOCD telnet :4444) ==
$grpAtomFlash = New-Group 'flash 烧录' 6 212 906 106 'Top,Left,Right'
$lblAtomFlash = New-Lbl 'flash 镜像:' 14 26 70 20;  $grpAtomFlash.Controls.Add($lblAtomFlash)
$script:tbAtomFlash = New-Object System.Windows.Forms.TextBox
$script:tbAtomFlash.Location = New-Object System.Drawing.Point(88, 23)
$script:tbAtomFlash.Size = New-Object System.Drawing.Size(704, 23)
$script:tbAtomFlash.Anchor = 'Top,Left,Right';  $grpAtomFlash.Controls.Add($script:tbAtomFlash)
$btnAtomFlashBrowse = New-Btn '浏览…' 810 22 100 26;  $btnAtomFlashBrowse.Anchor = 'Top,Right';  $grpAtomFlash.Controls.Add($btnAtomFlashBrowse)
$lblAtomFlashAddr = New-Lbl '烧录地址:' 14 52 60 20;  $grpAtomFlash.Controls.Add($lblAtomFlashAddr)
$script:tbAtomFlashAddr = New-Object System.Windows.Forms.TextBox
$script:tbAtomFlashAddr.Location = New-Object System.Drawing.Point(78, 49)
$script:tbAtomFlashAddr.Size = New-Object System.Drawing.Size(90, 23);  $grpAtomFlash.Controls.Add($script:tbAtomFlashAddr)
$tipAtomFlashAddr = New-Object System.Windows.Forms.ToolTip
$tipAtomFlashAddr.SetToolTip($script:tbAtomFlashAddr, 'flash 目标烧写地址 (--addr, 前端按 0x 十六进制解析, 默认 0x0)')
$script:ckAtomFlashVerify = New-Ck '回读校验' 190 51 $true;  $grpAtomFlash.Controls.Add($script:ckAtomFlashVerify)
$script:btnAtomFlashBurn = New-Btn '▶ 烧录 flash' 14 72 140 28 $true;  $grpAtomFlash.Controls.Add($script:btnAtomFlashBurn)
$tabAtom.Controls.Add($grpAtomFlash)

# == ATOM die JTAG 三路线 (2026-12-08: 两 die 都支持三路线, 三种入口本页齐备) ==
# ② CH347+OpenOCD (2026-12-04 全链路实测); ① J-Link (jlink_probe.ps1/atom_jlink_debug.bat);
# ③ ICEman (本机 USB 曾不可用, 入口保留)。AndeSight/OpenOCD/JLink 路径走脚本常量区。
$grpCh347 = New-Group 'JTAG 调试 (三路线 — 两个 die 都支持)' 6 324 906 140 'Top,Left,Right'
$lblCh347Routes = New-Lbl "三路线: ① J-Link :2331 (本机实测最全) ② CH347+OpenOCD (WCH 构建, 实测) ③ ICEman (本机 USB 曾不可用)`nelf 行通用: ①② 的 gdb 都加载它; 按钮: 左二=② CH347, 中二=① J-Link (RV32 @ :2331, 仅连接不装载), 右一=③ ICEman" 14 18 878 32
$grpCh347.Controls.Add($lblCh347Routes)
$lblCh347Elf = New-Lbl '固件 elf:' 14 54 60 20;  $grpCh347.Controls.Add($lblCh347Elf)
$script:tbCh347Elf = New-Object System.Windows.Forms.TextBox
$script:tbCh347Elf.Location = New-Object System.Drawing.Point(78, 51)
$script:tbCh347Elf.Size = New-Object System.Drawing.Size(698, 23)
$script:tbCh347Elf.Anchor = 'Top,Left,Right';  $grpCh347.Controls.Add($script:tbCh347Elf)
$tipCh347Elf = New-Object System.Windows.Forms.ToolTip
$tipCh347Elf.SetToolTip($script:tbCh347Elf, '留空 = <repo>\ATOM_DIE\...\out\atom_emulation.elf (不存在则裸连调试)')
$btnCh347ElfBrowse = New-Btn '浏览…' 784 50 100 26;  $btnCh347ElfBrowse.Anchor = 'Top,Right';  $grpCh347.Controls.Add($btnCh347ElfBrowse)
$script:btnCh347Probe = New-Btn '② 连接测试' 14 82 130 24;  $grpCh347.Controls.Add($script:btnCh347Probe)
$script:btnCh347Gdb = New-Btn '② ▶ gdb 窗口' 150 82 130 24 $true;  $grpCh347.Controls.Add($script:btnCh347Gdb)
$lblCh347Hint = New-Lbl '② gdb = 独立窗口 v542\gdb_wrapper_ch347.bat (自动拉起/清理 OpenOCD)' 288 86 600 16;  $grpCh347.Controls.Add($lblCh347Hint)
$script:btnAtomJlinkProbe = New-Btn '① JLink 连接测试' 14 110 140 24;  $grpCh347.Controls.Add($script:btnAtomJlinkProbe)
$script:btnAtomJlinkGdb = New-Btn '① ▶ JLink gdb 窗口' 160 110 150 24 $true;  $grpCh347.Controls.Add($script:btnAtomJlinkGdb)
$script:btnAtomIceman = New-Btn '③ 启动 ICEman' 316 110 130 24;  $grpCh347.Controls.Add($script:btnAtomIceman)
$lblAtomJtagHint = New-Lbl '① bat 自动拉起 JLinkGDBServer; ③ 独立窗口 ICEman :9901 (占用 4444/6666, 挤 OpenOCD)' 454 114 440 16;  $grpCh347.Controls.Add($lblAtomJtagHint)
$tabAtom.Controls.Add($grpCh347)

# == 串口桥页 (两个 die 共用的工具) ==
$grpBridge = New-Group '串口桥 COM6 → TCP 8888' 6 8 352 134 'Top,Left'
$script:lbBridge = New-Lbl '状态: 检测中…' 14 26 324 20;  $grpBridge.Controls.Add($script:lbBridge)
$script:btnBRefresh = New-Btn '刷新' 14 54 75 26;  $grpBridge.Controls.Add($script:btnBRefresh)
$script:btnBStart = New-Btn '启动' 95 54 75 26;  $grpBridge.Controls.Add($script:btnBStart)
$script:btnBStop = New-Btn '停止' 176 54 75 26;  $grpBridge.Controls.Add($script:btnBStop)
$script:btnBTerm = New-Btn '打开终端' 257 54 80 26;  $grpBridge.Controls.Add($script:btnBTerm)
$tabBridge.Controls.Add($grpBridge)

# ---- 共用区: 日志窗 + 底栏 ----
$script:tbLog = New-Object System.Windows.Forms.TextBox
$script:tbLog.Multiline = $true
$script:tbLog.ReadOnly = $true
$script:tbLog.ScrollBars = 'Both'
$script:tbLog.WordWrap = $false
$script:tbLog.Font = New-Object System.Drawing.Font('Consolas', 9)
$script:tbLog.BackColor = [System.Drawing.Color]::White
$script:tbLog.Location = New-Object System.Drawing.Point(12, 534)
$script:tbLog.Size = New-Object System.Drawing.Size(924, 178)
$script:tbLog.Anchor = 'Top,Bottom,Left,Right'

$script:btnStop = New-Btn '■ 停止运行' 12 718 110 30
$script:btnStop.Enabled = $false
$btnClear = New-Btn '清空日志' 128 718 90 30
$script:lbStatus = New-Lbl '空闲' 226 724 710 20
$script:lbStatus.TextAlign = 'MiddleRight'
$script:lbStatus.Anchor = 'Top,Left,Right'

$script:form.Controls.AddRange(@($grpPath, $script:tabControl, $script:tbLog, $script:btnStop, $btnClear, $script:lbStatus))

$script:pump = New-Object LinePump -ArgumentList $script:tbLog

# 运行中要禁用的动作按钮 (刷新/打开终端随时可用)
$script:actionButtons = @($script:btnRecover, $script:btnProbe, $script:btnGdb,
    $script:btnIconBurn, $script:btnIconProbe,
    $script:btnAtomBurn, $script:btnAtomRelease, $script:btnAtomProbe,
    $script:btnAtomBuild, $script:btnAtomFlashBurn,
    $script:btnCh347Probe, $script:btnCh347Gdb,
    $script:btnAtomJlinkProbe, $script:btnAtomJlinkGdb, $script:btnAtomIceman,
    $script:btnIconCh347Probe, $script:btnIconCh347Gdb, $script:btnIconIceman,
    $script:btnBurn, $script:btnJedec, $script:btnBuild, $script:btnBStart, $script:btnBStop)

$script:busy = $false
$script:proc = $null
$script:pendingPsi = $null
$script:manualStop = $false
$script:actionName = ''
$script:actionKind = ''

# ---------------- 初始值 (记忆上次的选择) ----------------
$cfg = Load-Config
$script:tbRepo.Text = if ($cfg.ContainsKey('repo') -and $cfg['repo']) { $cfg['repo'] } else { $script:DefaultRepo }
$script:tbImage.Text = if ($cfg.ContainsKey('image')) { $cfg['image'] } else { '' }
$script:cbMode.SelectedItem = if ($cfg['mode'] -eq 'BURN') { 'BURN' } else { 'LOAD' }
$script:ckDebug.Checked  = ($cfg['debug']  -ne '0')
$script:ckSkipProbe.Checked = ($cfg['skipprobe'] -eq '1')
$script:ckNoCC.Checked   = ($cfg['noconsolecheck'] -eq '1')
$script:ckNoRetry.Checked = ($cfg['noretry'] -eq '1')
$script:ckAutoBridge.Checked = ($cfg['autobridge'] -ne '0')
$script:ckNoBoot.Checked = ($cfg['noboot'] -eq '1')
$script:ckClean.Checked  = ($cfg['clean']  -eq '1')
$flashPrefill = if ($cfg.ContainsKey('flash') -and $cfg['flash']) { $cfg['flash'] } else { '' }
if (-not $flashPrefill) {
    $hdrBin = Join-Path $script:tbRepo.Text.Trim() 'ICON_DIE\validation\c\bin_header\atom_io_flash_hdr_20261022.bin'
    if (Test-Path -LiteralPath $hdrBin) { $flashPrefill = $hdrBin }
}
$script:tbFlash.Text = $flashPrefill
$script:tbFlashOffset.Text = if ($cfg.ContainsKey('flashoffset') -and $cfg['flashoffset']) { $cfg['flashoffset'] } else { '0x0' }
$script:tbIconBin.Text = if ($cfg.ContainsKey('iconbin')) { $cfg['iconbin'] } else { '' }
$script:tbIconAddr.Text = if ($cfg.ContainsKey('iconaddr') -and $cfg['iconaddr']) { $cfg['iconaddr'] } else { '0x0' }
$script:cbIconAdapter.SelectedItem = if ($cfg['iconadapter'] -eq 'ft232') { 'ft232' } else { 'ch347' }
$script:ckIconVerify.Checked  = ($cfg['iconverify']  -ne '0')
$script:ckIconRelease.Checked = ($cfg['iconrelease'] -ne '0')
$script:tbAtomBin.Text = if ($cfg.ContainsKey('atombin')) { $cfg['atombin'] } else { '' }
$script:tbAtomAddr.Text = if ($cfg.ContainsKey('atomaddr') -and $cfg['atomaddr']) { $cfg['atomaddr'] } else { '0xEC0000' }
$script:tbAtomVect.Text = if ($cfg.ContainsKey('atomvect')) { $cfg['atomvect'] } else { '' }
$script:numAtomDie.Value = if ($cfg.ContainsKey('atomdie')) { [int]($cfg['atomdie'] -as [int]) } else { 0 }
$script:cbAtomAdapter.SelectedItem = if ($cfg['atomadapter'] -eq 'ft232') { 'ft232' } else { 'ch347' }
$script:ckAtomVerify.Checked  = ($cfg['atomverify']  -ne '0')
$script:ckAtomRelease.Checked = ($cfg['atomrelease'] -ne '0')
$script:ckAtomHold.Checked    = ($cfg['atomhold']    -eq '1')
$script:cbAtomMode.SelectedItem = if ($cfg['atommode'] -in @('BURN','XIP')) { $cfg['atommode'] } else { 'LOAD' }
$script:ckAtomDebug.Checked   = ($cfg['atomdebug']   -eq '1')
$script:ckAtomClean.Checked   = ($cfg['atomclean']   -eq '1')
$script:tbAtomFlash.Text = if ($cfg.ContainsKey('atomflash')) { $cfg['atomflash'] } else { '' }
$script:tbAtomFlashAddr.Text = if ($cfg.ContainsKey('atomflashaddr') -and $cfg['atomflashaddr']) { $cfg['atomflashaddr'] } else { '0x0' }
$script:ckAtomFlashVerify.Checked = ($cfg['atomflashverify'] -ne '0')
$script:tbCh347Elf.Text = if ($cfg.ContainsKey('ch347elf')) { $cfg['ch347elf'] } else { '' }
$script:tbIconCh347Elf.Text = if ($cfg.ContainsKey('iconch347elf')) { $cfg['iconch347elf'] } else { '' }

# ---------------- 事件处理 ----------------
$btnRepoBrowse.Add_Click({
    $dlg = New-Object System.Windows.Forms.FolderBrowserDialog
    $dlg.Description = '选择工程根目录 (如 C:\QUAN\Code\ATOM02_ate)'
    if ($dlg.ShowDialog($script:form) -eq [System.Windows.Forms.DialogResult]::OK) {
        $script:tbRepo.Text = $dlg.SelectedPath
    }
})
$btnImgBrowse.Add_Click({
    $dlg = New-Object System.Windows.Forms.OpenFileDialog
    $dlg.Title = '选择 SRAM 镜像 (.elf 或 LOAD 布局 .bin)'
    $dlg.Filter = '固件镜像 (*.elf;*.bin)|*.elf;*.bin|所有文件 (*.*)|*.*'
    if ($dlg.ShowDialog($script:form) -eq [System.Windows.Forms.DialogResult]::OK) {
        $script:tbImage.Text = $dlg.FileName
    }
})
$btnImgDefault.Add_Click({ $script:tbImage.Text = '' })
$btnFlashBrowse.Add_Click({
    $dlg = New-Object System.Windows.Forms.OpenFileDialog
    $dlg.Title = '选择 BURN flash 镜像 (.bin, 带头打包件)'
    $dlg.Filter = 'BURN 镜像 (*.bin)|*.bin|所有文件 (*.*)|*.*'
    if ($dlg.ShowDialog($script:form) -eq [System.Windows.Forms.DialogResult]::OK) {
        $script:tbFlash.Text = $dlg.FileName
    }
})
$btnAtomBrowse.Add_Click({
    $dlg = New-Object System.Windows.Forms.OpenFileDialog
    $dlg.Title = '选择 ATOM die 固件 bin'
    $dlg.Filter = '固件镜像 (*.bin)|*.bin|所有文件 (*.*)|*.*'
    if ($dlg.ShowDialog($script:form) -eq [System.Windows.Forms.DialogResult]::OK) {
        $script:tbAtomBin.Text = $dlg.FileName
    }
})
$btnAtomDefault.Add_Click({ $script:tbAtomBin.Text = '' })
$script:btnAtomBurn.Add_Click({ Invoke-AtomAction $false $false })
$script:btnAtomRelease.Add_Click({ Invoke-AtomAction $true $false })
$script:btnAtomProbe.Add_Click({ Invoke-AtomAction $false $true })
$script:btnAtomBuild.Add_Click({
    $repo = $script:tbRepo.Text.Trim()
    if (-not (Test-Path -LiteralPath $repo)) { Show-Msg ('工程目录不存在: ' + $repo); return }
    $src = Join-Path $repo 'ATOM_DIE\validation\c\compile_without_ide'
    if (-not (Test-Path -LiteralPath $src)) { Show-Msg ('找不到编译目录: ' + $src); return }
    if (-not (Test-Path -LiteralPath $script:Cygbash)) { Show-Msg ('cygwin bash 不存在: ' + $script:Cygbash); return }
    $mode = [string]$script:cbAtomMode.SelectedItem
    if (-not $mode) { $mode = 'LOAD' }
    $debug = 1;  if (-not $script:ckAtomDebug.Checked) { $debug = 0 }
    $psi = New-AtomBuildPsi $repo $mode $debug $script:ckAtomClean.Checked
    Start-ChildAction ('ATOM die 编译 MODE=' + $mode + ' DEBUG=' + $debug) $psi 'build'
    if ($mode -ne 'LOAD') {
        $script:pump.Post('[GUI] 提示: ' + $mode + ' 产物面向 flash (.bootloader@0x300000 + 代码@0xEC0000); SRAM 直写烧录用 LOAD 产物。')
    }
})
$btnAtomFlashBrowse.Add_Click({
    $dlg = New-Object System.Windows.Forms.OpenFileDialog
    $dlg.Title = '选择 ATOM die flash 镜像 (BURN/XIP 产物)'
    $dlg.Filter = '固件镜像 (*.bin)|*.bin|所有文件 (*.*)|*.*'
    if ($dlg.ShowDialog($script:form) -eq [System.Windows.Forms.DialogResult]::OK) {
        $script:tbAtomFlash.Text = $dlg.FileName
    }
})
$script:btnAtomFlashBurn.Add_Click({ Invoke-AtomFlashBurn })

$btnCh347ElfBrowse.Add_Click({
    $dlg = New-Object System.Windows.Forms.OpenFileDialog
    $dlg.Title = '选择 ATOM die 固件 elf (gdb 调试加载)'
    $dlg.Filter = '固件镜像 (*.elf)|*.elf|所有文件 (*.*)|*.*'
    if ($dlg.ShowDialog($script:form) -eq [System.Windows.Forms.DialogResult]::OK) {
        $script:tbCh347Elf.Text = $dlg.FileName
    }
})
$script:btnCh347Probe.Add_Click({ Invoke-Ch347Probe })
$script:btnCh347Gdb.Add_Click({ Invoke-Ch347Gdb })

$script:btnAtomJlinkProbe.Add_Click({ Invoke-AtomJlinkProbe })
$script:btnAtomJlinkGdb.Add_Click({ Invoke-AtomJlinkGdb })
$script:btnAtomIceman.Add_Click({ Invoke-IcemanStart })

$btnIconJtagElfBrowse.Add_Click({
    $dlg = New-Object System.Windows.Forms.OpenFileDialog
    $dlg.Title = '选择 ICON die 固件 elf (gdb 调试加载)'
    $dlg.Filter = '固件镜像 (*.elf)|*.elf|所有文件 (*.*)|*.*'
    if ($dlg.ShowDialog($script:form) -eq [System.Windows.Forms.DialogResult]::OK) {
        $script:tbIconCh347Elf.Text = $dlg.FileName
    }
})
$script:btnIconCh347Probe.Add_Click({ Invoke-IconCh347Probe })
$script:btnIconCh347Gdb.Add_Click({ Invoke-IconCh347Gdb })
$script:btnIconIceman.Add_Click({ Invoke-IcemanStart })

$btnIconBrowse.Add_Click({
    $dlg = New-Object System.Windows.Forms.OpenFileDialog
    $dlg.Title = '选择 ICON die 固件 bin (LOAD 平铺镜像)'
    $dlg.Filter = '固件镜像 (*.bin)|*.bin|所有文件 (*.*)|*.*'
    if ($dlg.ShowDialog($script:form) -eq [System.Windows.Forms.DialogResult]::OK) {
        $script:tbIconBin.Text = $dlg.FileName
    }
})
$btnIconDefault.Add_Click({ $script:tbIconBin.Text = '' })
$script:btnIconBurn.Add_Click({ Invoke-IconAction $false })
$script:btnIconProbe.Add_Click({ Invoke-IconAction $true })

$script:btnRecover.Add_Click({
    $repo = $script:tbRepo.Text.Trim()
    if (-not (Test-Path -LiteralPath $repo)) { Show-Msg ('工程目录不存在: ' + $repo); return }
    $rec = Find-RecoverPs1
    if (-not (Test-Path -LiteralPath $rec)) { Show-Msg ('找不到 recover_icon_sram.ps1: ' + $rec); return }
    $argline = "-RepoPath '$repo'"
    $img = $script:tbImage.Text.Trim()
    if ($img) {
        if (-not (Test-Path -LiteralPath $img)) { Show-Msg ('镜像不存在: ' + $img); return }
        $argline += " -Image '$img'"
    }
    if ($script:ckSkipProbe.Checked) { $argline += ' -SkipProbe' }
    if ($script:ckNoCC.Checked) { $argline += ' -NoConsoleCheck' }
    if ($script:ckNoRetry.Checked) { $argline += ' -NoRetry' }
    $psi = New-PsChild $rec $argline $repo
    if ($script:ckAutoBridge.Checked -and -not (Test-TcpPort $script:BridgeHost $script:BridgeTcp)) {
        # recover 不自带起桥 (console check 只连既有桥): 离线时先起桥再重载, 成败都继续
        if (-not (Test-Path $script:SerialConsolePs1)) { Show-Msg ('找不到 serial_console.ps1: ' + $script:SerialConsolePs1); return }
        $script:pump.Post('[GUI] 串口桥离线 — 先自动启动桥, 成功与否都会继续重载。')
        $bPsi = New-PsChild $script:SerialConsolePs1 '-Action Start' (Split-Path $script:SerialConsolePs1)
        $script:pendingPsi = $psi
        Start-ChildAction '自动启动串口桥' $bPsi 'bridge'
    } else {
        Start-ChildAction '烧录 SRAM (JLink)' $psi 'recover'
    }
})

$script:btnProbe.Add_Click({
    $repo = $script:tbRepo.Text.Trim()
    if (-not (Test-Path -LiteralPath $repo)) { Show-Msg ('工程目录不存在: ' + $repo); return }
    $rec = Find-RecoverPs1
    if (-not (Test-Path -LiteralPath $rec)) { Show-Msg ('找不到 recover_icon_sram.ps1: ' + $rec); return }
    $psi = New-PsChild $rec ("-ProbeOnly -RepoPath '$repo'") $repo
    Start-ChildAction '取证探针 (只读)' $psi 'recover'
})

$script:btnGdb.Add_Click({
    $repo = $script:tbRepo.Text.Trim()
    if (-not (Test-Path -LiteralPath $repo)) { Show-Msg ('工程目录不存在: ' + $repo); return }
    $bat = Join-Path $repo 'tools\gdb_debug_window.bat'
    if (-not (Test-Path -LiteralPath $bat)) { Show-Msg ('找不到: ' + $bat + '  (该 bat 属 ATOM02_ate 工程)'); return }
    Start-Process -FilePath 'cmd.exe' -WindowStyle Hidden -ArgumentList ('/c start "" "' + $bat + '"')
    $script:pump.Post('[GUI] 已在独立控制台窗口启动 gdb 交互调试 (加载+回读+halt@0x54)。结束用 detach + quit, app 继续跑。')
})

$script:btnBurn.Add_Click({
    $repo = $script:tbRepo.Text.Trim()
    if (-not (Test-Path -LiteralPath $repo)) { Show-Msg ('工程目录不存在: ' + $repo); return }
    $burn = Join-Path $repo 'ICON_DIE\validation\c\burn_flash\burn_flash.ps1'
    if (-not (Test-Path -LiteralPath $burn)) { Show-Msg ('找不到 burn_flash.ps1: ' + $burn); return }
    $img = $script:tbFlash.Text.Trim()
    if (-not $img) { Show-Msg '请先选择 flash 镜像 (.bin)。'; return }
    if (-not (Test-Path -LiteralPath $img)) { Show-Msg ('镜像不存在: ' + $img); return }
    $offset = $script:tbFlashOffset.Text.Trim()
    if (-not $offset) { $offset = '0x0' }
    $offVal = 0
    try { $offVal = [Convert]::ToUInt64($offset, 0) }
    catch { Show-Msg ('flash 偏移不是合法数值 (支持 0x… / 十进制): ' + $offset); return }
    $sizeKB = [math]::Round((Get-Item -LiteralPath $img).Length / 1KB)
    $r = [System.Windows.Forms.MessageBox]::Show($script:form,
        "即将擦写 SPI flash:`n$img`n(${sizeKB} KB @ 偏移 0x$($offVal.ToString('X')))`n`n擦除按扇区整块进行, 确认继续?",
        '确认烧写', [System.Windows.Forms.MessageBoxButtons]::YesNo, [System.Windows.Forms.MessageBoxIcon]::Warning)
    if ($r -ne [System.Windows.Forms.DialogResult]::Yes) { return }
    $argline = "-Image '$img' -FlashOffset $offVal"
    if ($script:ckNoBoot.Checked) { $argline += ' -NoBoot' }
    $psi = New-PsChild $burn $argline (Split-Path $burn)
    Start-ChildAction '烧录 flash' $psi 'burn'
})

$script:btnJedec.Add_Click({
    $repo = $script:tbRepo.Text.Trim()
    if (-not (Test-Path -LiteralPath $repo)) { Show-Msg ('工程目录不存在: ' + $repo); return }
    $burn = Join-Path $repo 'ICON_DIE\validation\c\burn_flash\burn_flash.ps1'
    if (-not (Test-Path -LiteralPath $burn)) { Show-Msg ('找不到 burn_flash.ps1: ' + $burn); return }
    $psi = New-PsChild $burn '-ProbeOnly' (Split-Path $burn)
    Start-ChildAction 'JEDEC 探测 (只读)' $psi 'burn'
})

$script:btnBuild.Add_Click({
    $repo = $script:tbRepo.Text.Trim()
    if (-not (Test-Path -LiteralPath $repo)) { Show-Msg ('工程目录不存在: ' + $repo); return }
    $src = Join-Path $repo 'ICON_DIE\validation\c\compile_without_ide'
    if (-not (Test-Path -LiteralPath $src)) { Show-Msg ('找不到编译目录: ' + $src); return }
    if (-not (Test-Path $script:Cygbash)) { Show-Msg ('cygwin bash 不存在: ' + $script:Cygbash); return }
    $mode = [string]$script:cbMode.SelectedItem
    $dbg = if ($script:ckDebug.Checked) { 1 } else { 0 }
    $psi = New-BuildPsi $repo $mode $dbg $script:ckClean.Checked
    Start-ChildAction ('编译 MODE=' + $mode + ' DEBUG=' + $dbg) $psi 'build'
    if ($mode -eq 'BURN') {
        $script:pump.Post('[GUI] 提示: BURN 会覆盖 out/ 里的 LOAD 产物 — 之后要走 SRAM 重载需切回 LOAD 重新编译。')
    }
})

$script:btnBRefresh.Add_Click({ Update-BridgeStatus })
$script:btnBStart.Add_Click({
    if (-not (Test-Path $script:SerialConsolePs1)) { Show-Msg ('找不到 serial_console.ps1: ' + $script:SerialConsolePs1); return }
    $psi = New-PsChild $script:SerialConsolePs1 '-Action Start' (Split-Path $script:SerialConsolePs1)
    Start-ChildAction '启动串口桥' $psi 'bridge'
})
$script:btnBStop.Add_Click({
    if (-not (Test-Path $script:SerialConsolePs1)) { Show-Msg ('找不到 serial_console.ps1: ' + $script:SerialConsolePs1); return }
    $psi = New-PsChild $script:SerialConsolePs1 '-Action Stop' (Split-Path $script:SerialConsolePs1)
    Start-ChildAction '停止串口桥' $psi 'bridge'
})
$script:btnBTerm.Add_Click({
    if (-not (Test-Path $script:SerialConsolePs1)) { Show-Msg ('找不到 serial_console.ps1: ' + $script:SerialConsolePs1); return }
    if (-not (Test-TcpPort $script:BridgeHost $script:BridgeTcp)) { Show-Msg '桥不在线, 先点「启动」。'; return }
    Start-Process -FilePath (Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe') `
        -ArgumentList ('-NoLogo -NoProfile -ExecutionPolicy Bypass -NoExit -File "' + $script:SerialConsolePs1 + '" -Action Connect')
    $script:pump.Post('[GUI] 已打开交互串口终端 (新窗口, miniterm Ctrl+C 退出, 桥保持运行)。')
})

$script:btnStop.Add_Click({
    if (-not ($script:proc -and -not $script:proc.HasExited)) { return }
    $r = [System.Windows.Forms.MessageBox]::Show($script:form,
        '确定终止当前动作? 会杀掉整棵子进程树 (含 gdb / JLink 服务端 / 桥)。 recover 下次运行会自动换全新会话, 影响有限。',
        '确认停止', [System.Windows.Forms.MessageBoxButtons]::YesNo, [System.Windows.Forms.MessageBoxIcon]::Warning)
    if ($r -ne [System.Windows.Forms.DialogResult]::Yes) { return }
    $script:manualStop = $true
    Start-Process -FilePath 'taskkill.exe' -WindowStyle Hidden -ArgumentList ('/PID ' + $script:proc.Id + ' /T /F')
})
$btnClear.Add_Click({ $script:tbLog.Clear() })

# 子进程退出巡检 (Forms.Timer 在 UI 线程跑, 无跨线程问题)
$script:pollTimer = New-Object System.Windows.Forms.Timer
$script:pollTimer.Interval = 300
$script:pollTimer.Add_Tick({
    if (-not ($script:busy -and $script:proc)) { return }
    if (-not $script:proc.HasExited) { return }
    try { $script:proc.WaitForExit() } catch { }
    $code = $script:proc.ExitCode
    $script:busy = $false
    $script:proc = $null
    Set-BusyUi $false
    if ($script:manualStop) {
        $script:pump.Post('===== 已手动停止 (子进程退出码 ' + $code + ') =====')
        Set-Status '■ 已手动停止' 'DimGray'
    } else {
        $script:pump.Post('===== 完成: 退出码 ' + $code + ' =====')
        $r = Interpret-Exit $script:actionKind $code
        Set-Status ($script:actionName + ' — ' + $r[0]) $r[1]
    }
    Update-BridgeStatus
    if ($script:pendingPsi) { Invoke-PendingRecover }
})
$script:pollTimer.Start()

# ---------------- SmokeTest 装配 ----------------
if ($SmokeTest) {
    $inner = "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; Write-Host 'GUI-SMOKE-HELLO'; Write-Host 'GUI-SMOKE-中文行'; [Console]::Error.WriteLine('GUI-SMOKE-ERRLINE'); exit 3"
    $script:smokePsi = New-Object System.Diagnostics.ProcessStartInfo
    $script:smokePsi.FileName = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $script:smokePsi.Arguments = '-NoLogo -NoProfile -Command "' + $inner + '"'
    $script:smokePsi.UseShellExecute = $false
    $script:smokePsi.RedirectStandardOutput = $true
    $script:smokePsi.RedirectStandardError = $true
    $script:smokePsi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
    $script:smokePsi.StandardErrorEncoding = [System.Text.Encoding]::UTF8
    $script:smokePsi.CreateNoWindow = $true
    $script:smokeTimer = New-Object System.Windows.Forms.Timer
    $script:smokeTimer.Interval = 6000
    $script:smokeTimer.Add_Tick({ $script:smokeTimer.Stop(); $script:form.Close() })
}

$script:form.Add_Shown({
    Update-BridgeStatus
    $script:pump.Post('[GUI] 就绪。 日常流程: 编译 → 一键重载 → (需要时) 打开终端。')
    if ($SmokeTest) {
        Start-ChildAction 'GUI 冒烟测试 (假动作)' $script:smokePsi 'smoke'
        $script:smokeTimer.Start()
    }
})

$script:form.Add_FormClosing({
    param($s, $e)
    if ($script:busy -and $script:proc -and -not $script:proc.HasExited -and -not $SmokeTest) {
        $r = [System.Windows.Forms.MessageBox]::Show($script:form,
            '还有动作在跑, 关闭窗口并终止子进程?',
            '确认关闭', [System.Windows.Forms.MessageBoxButtons]::YesNo, [System.Windows.Forms.MessageBoxIcon]::Warning)
        if ($r -eq [System.Windows.Forms.DialogResult]::Yes) {
            Start-Process -FilePath 'taskkill.exe' -WindowStyle Hidden -ArgumentList ('/PID ' + $script:proc.Id + ' /T /F')
        } else { $e.Cancel = $true }
    }
})
$script:form.Add_FormClosed({
    if ($SmokeTest) {
        $script:tbLog.Text | Set-Content -LiteralPath (Join-Path $env:TEMP 'bringup_gui_smoke.txt') -Encoding UTF8
    } else {
        Save-Config
    }
})

try {
    [System.Windows.Forms.Application]::Run($script:form) | Out-Null
} catch {
    [System.Windows.Forms.MessageBox]::Show('GUI 运行出错:' + "`n" + $_.Exception.ToString()) | Out-Null
    throw
}
