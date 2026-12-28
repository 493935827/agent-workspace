<#
.SYNOPSIS
    Windows UI Automation driver for the real serial-debug Qt workbench.

.DESCRIPTION
    Targets ONLY top-level windows owned by process IDs recorded in
    <RunDir>/run.json (written by verify_workbench.py launch). It never
    targets or closes a window that is not recorded in run.json.

    Actions:
      help          Print this usage text.
      list          List named UI Automation controls under the target window.
      click         Find a control by -Name (+ -Type) and invoke it
                    (InvokePattern for buttons, SelectionItemPattern for
                    TabItem/ListItem, TogglePattern for CheckBox, mouse
                    fallback).
      set           ValuePattern.SetValue on an Edit control, then read back.
      read          Print the control's ValuePattern value (raw text unless
                    -Json is passed). ComboBox values also report selection.
      select        Expand a ComboBox and select the ListItem named -Item on
                    the desktop root, then re-find and verify the selection.
                    ValuePattern.SetValue on a ComboBox is a silent no-op.
      screenshot    Capture the target window itself with PrintWindow
                    (PW_RENDERFULLCONTENT), not the occluded screen.
      close         Invoke the window's close caption button, else WM_CLOSE.
      wait          Poll until the target window (or -Name control) appears
                    (and is enabled for a control).
      list-windows  List visible top-level windows. With -RunDir: only windows
                    of recorded PIDs, plus foreign windows whose title looks
                    like the workbench. Without -RunDir: all visible windows.

    Parameters:
      -Action    <help|list|click|set|read|select|screenshot|close|wait|list-windows>
      -RunDir    Directory containing run.json (required for window actions).
      -Window    'main' (default) or a title substring for a dialog, e.g. a
                 dialog title fragment. Must belong to a recorded PID.
      -Name      Accessible name of the control. Exact match first, then a
                 prefix/contains fallback (e.g. 'send' -> 'send (Enter)').
      -Type      Button|Edit|ComboBox|TabItem|CheckBox|ListItem|Text|...
      -Index     Position selector for controls that expose an EMPTY
                 accessible name (e.g. the QInputDialog line edit for the
                 interactive-terminal share port, or the unnamed log-directory
                 edit in the timestamp/log-file dialog). Used when -Name is
                 omitted/empty: selects the Nth control of -Type under the
                 target window, 0-based, visible controls first in tree order.
                 The same numbering is shown as "index" by -Action list.
      -Value     Text for -Action set (or empty-check reading).
      -Item      Combo item text for -Action select.
      -Out       PNG path for -Action screenshot (default <RunDir>/screenshot-*.png).
      -TimeoutSec Seconds to wait for windows/controls (default 15).
      -Json      Emit JSON for every action (read prints JSON instead of raw).

    Output:
      All actions print JSON on stdout except 'help' (usage) and 'read'
      without -Json (raw value). Exit 0 on success, 1 on failure.
#>
param(
    [string]$Action = 'help',
    [string]$RunDir,
    [string]$Window = 'main',
    [string]$Name,
    [string]$Type,
    [string]$Value,
    [string]$Item,
    [string]$Out,
    [int]$Index = -1,
    [double]$TimeoutSec = 15,
    [switch]$Json
)

$ErrorActionPreference = 'Stop'

try {
    $utf8 = New-Object System.Text.UTF8Encoding($false)
    [Console]::OutputEncoding = $utf8
    $OutputEncoding = $utf8
} catch { }

Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Windows.Forms

Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class VerifyWorkbenchNative
{
    [StructLayout(LayoutKind.Sequential)]
    public struct RECT { public int Left; public int Top; public int Right; public int Bottom; }

    [StructLayout(LayoutKind.Sequential)]
    public struct POINT { public int X; public int Y; }

    [DllImport("user32.dll")] public static extern bool ScreenToClient(IntPtr hwnd, ref POINT pt);

    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr hwnd, IntPtr hdc, uint flags);
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hwnd, out RECT rect);
    [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr hwnd, uint msg, IntPtr wParam, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hwnd);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hwnd, int cmd);
    [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hwnd);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] public static extern void mouse_event(uint flags, uint dx, uint dy, uint data, UIntPtr extraInfo);
}
'@

try { [void][VerifyWorkbenchNative]::SetProcessDPIAware() } catch { }

$script:Run = $null
$script:RecordedPids = @()
$script:TargetWindowHwnd = [IntPtr]::Zero

# ---------------------------------------------------------------- usage ----

$Usage = @'
control-workbench.ps1 - Windows UI Automation driver for the Qt serial workbench.

USAGE
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File control-workbench.ps1 -Action <action> [options]

ACTIONS
  help          Show this help.
  list          List named controls under the target window (optional -Name filter substring, -Type filter).
  click         Click a control: find by -Name + -Type, then Invoke / SelectionItem.Select / Toggle / mouse fallback.
  set           ValuePattern.SetValue on an Edit control (-Name, -Value), with readback verification.
  read          Print the control value (-Name, optional -Type; default type Edit). Raw text, or JSON with -Json.
  select        Expand a ComboBox (-Name) and select ListItem -Item, then re-find and verify.
  screenshot    Capture the target window via PrintWindow to -Out (default <RunDir>/screenshot-<time>.png).
  close         Invoke the window close caption button (or WM_CLOSE) and wait until the window is gone.
  wait          Wait until the target window or a -Name control appears (and is enabled).
  list-windows  List visible top-level windows for recorded PIDs (all visible windows without -RunDir).

OPTIONS
  -RunDir <dir>     Directory with run.json from verify_workbench.py launch. Required for window actions.
  -Window <spec>    'main' (default, title contains 'Serial Workbench') or a dialog title substring.
                    Only windows owned by PIDs recorded in run.json are considered.
  -Name <text>      Accessible name of the control (exact first, then prefix/contains fallback).
  -Type <type>      Button | Edit | ComboBox | TabItem | CheckBox | ListItem | Text | MenuItem | ...
  -Index <n>        Used when -Name is omitted/empty: 0-based position among controls of -Type
                    under the target window (visible controls first, tree order). Matches the
                    "index" field printed by -Action list for each type. Needed for unnamed
                    controls (e.g. the line edit inside a QInputDialog prompt such as the
                    interactive-terminal share port, or the log-directory edit in a form row).
  -Value <text>     Text for -Action set.
  -Item <text>      ListItem text for -Action select.
  -Out <file>       Output PNG for -Action screenshot.
  -TimeoutSec <n>   Seconds to wait for window/control (default 15).
  -Json             Emit JSON for every action (read prints JSON instead of raw text).

EXAMPLES
  -Action list -RunDir .agents/skills/verify/artifacts/my-run
  -Action select -RunDir <run> -Name <combo accessible name> -Item <item text>
  -Action set -RunDir <run> -Name <edit accessible name> -Value "echo hi"
  -Action click -RunDir <run> -Name <button accessible name> -Type Button
  -Action read -RunDir <run> -Name <edit accessible name> -Json
  -Action screenshot -RunDir <run> -Out <run>\screenshot.png
  -Action wait -RunDir <run> -Name <control name> -Type Button -TimeoutSec 10
  -Action list-windows -RunDir <run>
  -Action close -RunDir <run>

NOTES
  * ValuePattern.SetValue on a ComboBox reports success but does NOT change the
    selection in this Qt app. Use -Action select (expand + pick the ListItem).
  * In direct-send mode the command Edit is disabled; switch the input-mode
    ComboBox to command mode first.
  * Screenshot uses PrintWindow on the window handle so it is not affected by
    other windows covering it.
  * -Action list includes unnamed controls of actionable types (Edit, ComboBox,
    Button, ListItem, TabItem, CheckBox, RadioButton) with their type, index
    and current value, so unnamed controls can be identified before driving
    them with -Type plus -Index. Named-only filtering is unchanged: pass -Name
    to filter by accessible name substring.
  * -Name matching behaviour is unchanged; -Index is only consulted when -Name
    is omitted or empty.
'@

# -------------------------------------------------------------- helpers ----

function Write-JsonOutput {
    param($Object)
    $json = $Object | ConvertTo-Json -Depth 10 -Compress
    [Console]::Out.WriteLine($json)
}

function Get-RunInfo {
    if (-not $RunDir) { return $null }
    $p = $RunDir
    if (-not (Test-Path -LiteralPath $p -PathType Container)) {
        $p = Join-Path (Get-Location).Path $RunDir
    }
    $runPath = Join-Path $p 'run.json'
    if (-not (Test-Path -LiteralPath $runPath -PathType Leaf)) {
        throw "run.json not found under RunDir '$RunDir'"
    }
    $raw = [System.IO.File]::ReadAllText($runPath, [System.Text.Encoding]::UTF8)
    return ($raw | ConvertFrom-Json)
}

function Get-RecordedPids {
    param($Run)
    $list = @()
    if ($Run -and $Run.pids) {
        foreach ($x in @($Run.pids)) {
            try { $list += [int]$x } catch { }
        }
    }
    return @($list | Sort-Object -Unique)
}

function Get-TopLevelWindows {
    $root = [System.Windows.Automation.AutomationElement]::RootElement
    $all = $root.FindAll(
        [System.Windows.Automation.TreeScope]::Children,
        [System.Windows.Automation.Condition]::TrueCondition)
    $out = New-Object System.Collections.ArrayList
    foreach ($w in $all) {
        try {
            if ($w.Current.ControlType -ne [System.Windows.Automation.ControlType]::Window) { continue }
            [void]$out.Add($w)
        } catch { }
    }
    return $out
}

function Get-WindowInfo {
    param($W)
    $c = $W.Current
    $r = $c.BoundingRectangle
    $bounds = $null
    if (-not $r.IsEmpty) { $bounds = @([int]$r.Left, [int]$r.Top, [int]$r.Width, [int]$r.Height) }
    return [pscustomobject]@{
        title        = [string]$c.Name
        pid          = [int]$c.ProcessId
        hwnd         = [int64]$c.NativeWindowHandle
        class        = [string]$c.ClassName
        control_type = (([string]$c.ControlType.ProgrammaticName) -replace '^ControlType\.', '')
        bounds       = $bounds
        offscreen    = [bool]$c.IsOffscreen
    }
}

function Find-TopWindowsByTitle {
    param([string]$Needle, [int[]]$Pids, [switch]$AnyPid, [switch]$IncludeOffscreen)
    $result = New-Object System.Collections.ArrayList
    foreach ($w in Get-TopLevelWindows) {
        try {
            $c = $w.Current
            $title = [string]$c.Name
            if ($Needle -and ($title.IndexOf($Needle, [System.StringComparison]::OrdinalIgnoreCase) -lt 0)) { continue }
            if (-not $AnyPid) {
                if (@($Pids) -notcontains [int]$c.ProcessId) { continue }
            }
            if (-not $IncludeOffscreen -and $c.IsOffscreen) { continue }
            [void]$result.Add($w)
        } catch { }
    }
    return $result
}

function Resolve-TargetWindow {
    param([double]$Timeout)
    if ($null -eq $script:Run) {
        throw "Window actions require -RunDir with run.json (only recorded workbench windows are targeted)."
    }
    $needle = $Window
    if (-not $needle -or $needle -eq 'main') { $needle = 'Serial Workbench' }
    $deadline = (Get-Date).AddSeconds([Math]::Max(0.0, $Timeout))
    do {
        $cands = Find-TopWindowsByTitle -Needle $needle -Pids $script:RecordedPids
        if ($cands.Count -gt 0) { return $cands[0] }
        # Some Qt dialogs (e.g. QInputDialog prompts) are exposed as child Window
        # elements inside the main window's UIA subtree rather than as desktop
        # root top-level windows. Search recorded top-level windows' descendants
        # for a Window element whose title contains the requested fragment.
        foreach ($top in Get-TopLevelWindows) {
            try {
                if (@($script:RecordedPids) -notcontains [int]$top.Current.ProcessId) { continue }
                $desc = $top.FindAll(
                    [System.Windows.Automation.TreeScope]::Descendants,
                    [System.Windows.Automation.Condition]::TrueCondition)
                foreach ($e in $desc) {
                    try {
                        $c = $e.Current
                        if ($c.ControlType -ne [System.Windows.Automation.ControlType]::Window) { continue }
                        if (([string]$c.Name).IndexOf($needle, [System.StringComparison]::OrdinalIgnoreCase) -ge 0) { return $e }
                    } catch { }
                }
            } catch { }
        }
        if ((Get-Date) -ge $deadline) { break }
        Start-Sleep -Milliseconds 250
    } while ($true)
    return $null
}

$script:ControlTypeMap = @{
    'button'      = [System.Windows.Automation.ControlType]::Button
    'edit'        = [System.Windows.Automation.ControlType]::Edit
    'combobox'    = [System.Windows.Automation.ControlType]::ComboBox
    'tabitem'     = [System.Windows.Automation.ControlType]::TabItem
    'checkbox'    = [System.Windows.Automation.ControlType]::CheckBox
    'listitem'    = [System.Windows.Automation.ControlType]::ListItem
    'text'        = [System.Windows.Automation.ControlType]::Text
    'window'      = [System.Windows.Automation.ControlType]::Window
    'menuitem'    = [System.Windows.Automation.ControlType]::MenuItem
    'pane'        = [System.Windows.Automation.ControlType]::Pane
    'document'    = [System.Windows.Automation.ControlType]::Document
    'custom'      = [System.Windows.Automation.ControlType]::Custom
    'group'       = [System.Windows.Automation.ControlType]::Group
    'treeitem'    = [System.Windows.Automation.ControlType]::TreeItem
    'radiobutton' = [System.Windows.Automation.ControlType]::RadioButton
}

function Get-ControlTypeObject {
    param([string]$TypeName)
    $k = $TypeName.Trim().ToLowerInvariant()
    if ($script:ControlTypeMap.ContainsKey($k)) { return $script:ControlTypeMap[$k] }
    throw "Unknown -Type '$TypeName'. Supported: Button, Edit, ComboBox, TabItem, CheckBox, ListItem, Text, MenuItem, Pane, Document, Group, TreeItem, RadioButton, Window, Custom."
}

function Find-ControlIn {
    param($Root, [string]$ControlName, [string]$TypeName, [double]$Timeout)
    if (-not $ControlName) { throw '-Name is required for this action.' }
    $ctObj = $null
    if ($TypeName) { $ctObj = Get-ControlTypeObject $TypeName }
    $deadline = (Get-Date).AddSeconds([Math]::Max(0.0, $Timeout))
    $lastFuzzy = [DateTime]::MinValue
    do {
        try {
            $conds = New-Object System.Collections.ArrayList
            [void]$conds.Add((New-Object System.Windows.Automation.PropertyCondition(
                [System.Windows.Automation.AutomationElement]::NameProperty, $ControlName)))
            if ($ctObj) {
                [void]$conds.Add((New-Object System.Windows.Automation.PropertyCondition(
                    [System.Windows.Automation.AutomationElement]::ControlTypeProperty, $ctObj)))
            }
            if ($conds.Count -eq 1) {
                $cond = $conds[0]
            } else {
                $cond = New-Object System.Windows.Automation.AndCondition([System.Windows.Automation.Condition[]]$conds.ToArray())
            }
            $exactMatches = $Root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)
            if ($exactMatches -and $exactMatches.Count -gt 0) {
                # Prefer the visible + enabled instance: stacked session pages all
                # share the log view accessible name, only the active page is shown.
                $pick = $null; $pickScore = 99
                foreach ($cand in $exactMatches) {
                    try {
                        $score = 0
                        if ($cand.Current.IsOffscreen) { $score += 10 }
                        if (-not $cand.Current.IsEnabled) { $score += 1 }
                        if ($score -lt $pickScore) { $pick = $cand; $pickScore = $score }
                    } catch { }
                }
                if ($pick) { return [pscustomobject]@{ Element = $pick; Match = 'exact' } }
            }
        } catch { }

        $now = Get-Date
        if ($now -ge $lastFuzzy.AddSeconds(1)) {
            $lastFuzzy = $now
            try {
                $all = $Root.FindAll(
                    [System.Windows.Automation.TreeScope]::Descendants,
                    [System.Windows.Automation.Condition]::TrueCondition)
                $best = $null; $bestScore = 99; $bestName = ''
                foreach ($e in $all) {
                    try {
                        $c = $e.Current
                        if ($ctObj -and ($c.ControlType -ne $ctObj)) { continue }
                        $en = [string]$c.Name
                        if (-not $en) { continue }
                        $score = -1
                        if ($en -eq $ControlName) { $score = 0 }
                        elseif ($en.StartsWith($ControlName + ' (', [System.StringComparison]::OrdinalIgnoreCase)) { $score = 1 }
                        elseif ($en.StartsWith($ControlName + [char]0x2026, [System.StringComparison]::OrdinalIgnoreCase)) { $score = 2 }
                        elseif ($en.StartsWith($ControlName, [System.StringComparison]::OrdinalIgnoreCase)) { $score = 3 }
                        elseif ($en.IndexOf($ControlName, [System.StringComparison]::OrdinalIgnoreCase) -ge 0) { $score = 4 }
                        if ($score -lt 0) { continue }
                        if ($c.IsOffscreen) { $score += 10 }
                        if (-not $c.IsEnabled) { $score += 1 }
                        if ($score -lt $bestScore) {
                            $best = $e; $bestScore = $score; $bestName = $en
                        }
                    } catch { }
                }
                if ($best) {
                    $m = 'contains'
                    if ($bestName -eq $ControlName) { $m = 'exact' }
                    elseif ($bestName.StartsWith($ControlName, [System.StringComparison]::OrdinalIgnoreCase)) { $m = 'prefix' }
                    return [pscustomobject]@{ Element = $best; Match = $m }
                }
            } catch { }
        }
        if ((Get-Date) -ge $deadline) { break }
        Start-Sleep -Milliseconds 150
    } while ($true)
    return $null
}

function Get-ControlsOrderedByType {
    param($Root, $ControlType)
    $all = $Root.FindAll(
        [System.Windows.Automation.TreeScope]::Descendants,
        [System.Windows.Automation.Condition]::TrueCondition)
    $visible = New-Object System.Collections.ArrayList
    $hidden = New-Object System.Collections.ArrayList
    foreach ($e in $all) {
        try {
            if ($ControlType -and ($e.Current.ControlType -ne $ControlType)) { continue }
            if ($e.Current.IsOffscreen) { [void]$hidden.Add($e) } else { [void]$visible.Add($e) }
        } catch { }
    }
    return @($visible.ToArray()) + @($hidden.ToArray())
}

function Find-ControlByIndex {
    param($Root, [string]$TypeName, [int]$Position, [double]$Timeout)
    if (-not $TypeName) { throw '-Type is required when -Name is empty and -Index is used.' }
    if ($Position -lt 0) { throw 'Either -Name or -Index (>= 0 with -Type) is required.' }
    $ctObj = Get-ControlTypeObject $TypeName
    $deadline = (Get-Date).AddSeconds([Math]::Max(0.0, $Timeout))
    do {
        $ordered = @(Get-ControlsOrderedByType $Root $ctObj)
        if ($Position -lt $ordered.Count) {
            return [pscustomobject]@{
                Element = $ordered[$Position]
                Match   = 'index'
                Index   = $Position
                Count   = $ordered.Count
            }
        }
        if ((Get-Date) -ge $deadline) { break }
        Start-Sleep -Milliseconds 150
    } while ($true)
    return $null
}

function Find-Control {
    param($Root, [string]$ControlName, [string]$TypeName, [int]$Position, [double]$Timeout)
    if ($ControlName) {
        # -Name behaviour is unchanged (exact, then prefix/contains fallback).
        return (Find-ControlIn $Root $ControlName $TypeName $Timeout)
    }
    return (Find-ControlByIndex $Root $TypeName $Position $Timeout)
}

function Ensure-WindowRestored {
    param([IntPtr]$Hwnd)
    if ($Hwnd -eq [IntPtr]::Zero) { return }
    try {
        if ([VerifyWorkbenchNative]::IsIconic($Hwnd)) {
            [void][VerifyWorkbenchNative]::ShowWindow($Hwnd, 9)
            Start-Sleep -Milliseconds 350
        }
    } catch { }
}

function Get-ComboPopupWindow {
    param($WindowEl)
    $procId = [int]$WindowEl.Current.ProcessId
    $found = [IntPtr]::Zero
    foreach ($w in Get-TopLevelWindows) {
        try {
            if ([int]$w.Current.ProcessId -eq $procId -and [string]$w.Current.ClassName -eq 'QComboBoxPrivateContainer') {
                $h = [IntPtr][int64]$w.Current.NativeWindowHandle
                if ($h -ne [IntPtr]::Zero) { $found = $h }
            }
        } catch { }
    }
    return $found
}

function Send-PopupClick {
    param([IntPtr]$Hwnd, [int]$ScreenX, [int]$ScreenY)
    if ($Hwnd -eq [IntPtr]::Zero) { return $false }
    $pt = New-Object VerifyWorkbenchNative+POINT
    $pt.X = $ScreenX
    $pt.Y = $ScreenY
    if (-not [VerifyWorkbenchNative]::ScreenToClient($Hwnd, [ref]$pt)) { return $false }
    $lp = [IntPtr](($pt.Y -shl 16) -bor ($pt.X -band 0xFFFF))
    [void][VerifyWorkbenchNative]::PostMessage($Hwnd, 0x0201, [IntPtr]1, $lp)
    Start-Sleep -Milliseconds 80
    [void][VerifyWorkbenchNative]::PostMessage($Hwnd, 0x0202, [IntPtr]0, $lp)
    return $true
}

function Get-LegacyPattern {
    param($Element)
    # LegacyIAccessiblePattern is optional in some .NET Framework builds; resolve
    # it defensively so its absence can never break the pattern-based paths.
    try {
        $pat = [System.Windows.Automation.LegacyIAccessiblePattern]::Pattern
        $p = $null
        if ($Element.TryGetCurrentPattern($pat, [ref]$p)) { return $p }
    } catch { }
    return $null
}

function Get-Pattern {
    param($Element, $PatternId)
    $p = $null
    try {
        if ($Element.TryGetCurrentPattern($PatternId, [ref]$p)) { return $p }
    } catch { }
    return $null
}

function Invoke-MouseClick {
    param($Element)
    if ($script:TargetWindowHwnd -ne [IntPtr]::Zero) { Ensure-WindowRestored $script:TargetWindowHwnd }
    $r = $Element.Current.BoundingRectangle
    if ($r.IsEmpty -or $r.Width -le 0 -or $r.Height -le 0) {
        throw 'Element has no clickable bounding rectangle.'
    }
    if ($script:TargetWindowHwnd -ne [IntPtr]::Zero) {
        try { [void][VerifyWorkbenchNative]::SetForegroundWindow($script:TargetWindowHwnd) } catch { }
        Start-Sleep -Milliseconds 120
    }
    $x = [int]($r.Left + $r.Width / 2)
    $y = [int]($r.Top + $r.Height / 2)
    [void][VerifyWorkbenchNative]::SetCursorPos($x, $y)
    Start-Sleep -Milliseconds 80
    [VerifyWorkbenchNative]::mouse_event(0x0002, 0, 0, 0, [UIntPtr]::Zero)
    [VerifyWorkbenchNative]::mouse_event(0x0004, 0, 0, 0, [UIntPtr]::Zero)
}

function Get-ControlValueString {
    param($Element)
    $vp = Get-Pattern $Element ([System.Windows.Automation.ValuePattern]::Pattern)
    if ($vp) {
        try { return [string]$vp.Current.Value } catch { }
    }
    $sp = Get-Pattern $Element ([System.Windows.Automation.SelectionPattern]::Pattern)
    if ($sp) {
        try {
            $sel = $sp.Current.GetSelection()
            if ($sel -and $sel.Length -gt 0) { return [string]$sel[0].Current.Name }
        } catch { }
    }
    $tp = Get-Pattern $Element ([System.Windows.Automation.TextPattern]::Pattern)
    if ($tp) {
        try { return [string]$tp.DocumentRange.GetText(-1) } catch { }
    }
    $legacy = Get-LegacyPattern $Element
    if ($legacy) {
        try { return [string]$legacy.Current.Value } catch { }
    }
    return $null
}

function Get-ControlSelectionNames {
    param($Element)
    $names = @()
    $sp = Get-Pattern $Element ([System.Windows.Automation.SelectionPattern]::Pattern)
    if ($sp) {
        try {
            foreach ($s in $sp.Current.GetSelection()) {
                try { $names += [string]$s.Current.Name } catch { }
            }
        } catch { }
    }
    return @($names)
}

function Get-ValuePatternState {
    param($Element)
    $vp = Get-Pattern $Element ([System.Windows.Automation.ValuePattern]::Pattern)
    if ($vp) {
        try { return [string]$vp.Current.Value } catch { }
    }
    return $null
}

function Invoke-ControlClick {
    param($Element, [string]$RequestedType)
    $ctName = ([string]$Element.Current.ControlType.ProgrammaticName) -replace '^ControlType\.', ''
    $kind = $ctName
    if ($RequestedType) { $kind = (Get-ControlTypeObject $RequestedType).ProgrammaticName -replace '^ControlType\.', '' }
    switch ($kind) {
        'Button' {
            $p = Get-Pattern $Element ([System.Windows.Automation.InvokePattern]::Pattern)
            if ($p) { $p.Invoke(); return 'invoke' }
            $p = Get-Pattern $Element ([System.Windows.Automation.TogglePattern]::Pattern)
            if ($p) { $p.Toggle(); return 'toggle' }
            $p = Get-Pattern $Element ([System.Windows.Automation.SelectionItemPattern]::Pattern)
            if ($p) { $p.Select(); return 'selectionitem' }
            $legacy = Get-LegacyPattern $Element
            if ($legacy) { $legacy.DoDefaultAction(); return 'legacy' }
            Invoke-MouseClick $Element
            return 'mouse'
        }
        'TabItem' {
            $p = Get-Pattern $Element ([System.Windows.Automation.SelectionItemPattern]::Pattern)
            if ($p) { $p.Select(); return 'selectionitem' }
            $p = Get-Pattern $Element ([System.Windows.Automation.InvokePattern]::Pattern)
            if ($p) { $p.Invoke(); return 'invoke' }
            $legacy = Get-LegacyPattern $Element
            if ($legacy) { $legacy.DoDefaultAction(); return 'legacy' }
            Invoke-MouseClick $Element
            return 'mouse'
        }
        'ListItem' {
            $p = Get-Pattern $Element ([System.Windows.Automation.SelectionItemPattern]::Pattern)
            if ($p) { $p.Select(); return 'selectionitem' }
            $p = Get-Pattern $Element ([System.Windows.Automation.InvokePattern]::Pattern)
            if ($p) { $p.Invoke(); return 'invoke' }
            $legacy = Get-LegacyPattern $Element
            if ($legacy) { $legacy.DoDefaultAction(); return 'legacy' }
            Invoke-MouseClick $Element
            return 'mouse'
        }
        'CheckBox' {
            $p = Get-Pattern $Element ([System.Windows.Automation.TogglePattern]::Pattern)
            if ($p) { $p.Toggle(); return 'toggle' }
            $p = Get-Pattern $Element ([System.Windows.Automation.InvokePattern]::Pattern)
            if ($p) { $p.Invoke(); return 'invoke' }
            $p = Get-Pattern $Element ([System.Windows.Automation.SelectionItemPattern]::Pattern)
            if ($p) { $p.Select(); return 'selectionitem' }
            Invoke-MouseClick $Element
            return 'mouse'
        }
        'ComboBox' {
            $p = Get-Pattern $Element ([System.Windows.Automation.ExpandCollapsePattern]::Pattern)
            if ($p) { $p.Expand(); return 'expandcollapse' }
            Invoke-MouseClick $Element
            return 'mouse'
        }
        'Edit' {
            try { $Element.SetFocus() } catch { }
            $p = Get-Pattern $Element ([System.Windows.Automation.InvokePattern]::Pattern)
            if ($p) { try { $p.Invoke(); return 'invoke' } catch { } }
            return 'focus'
        }
        default {
            $p = Get-Pattern $Element ([System.Windows.Automation.InvokePattern]::Pattern)
            if ($p) { $p.Invoke(); return 'invoke' }
            $p = Get-Pattern $Element ([System.Windows.Automation.TogglePattern]::Pattern)
            if ($p) { $p.Toggle(); return 'toggle' }
            $p = Get-Pattern $Element ([System.Windows.Automation.SelectionItemPattern]::Pattern)
            if ($p) { $p.Select(); return 'selectionitem' }
            $p = Get-Pattern $Element ([System.Windows.Automation.ExpandCollapsePattern]::Pattern)
            if ($p) { $p.Expand(); return 'expandcollapse' }
            try { $Element.SetFocus(); return 'focus' } catch { }
            Invoke-MouseClick $Element
            return 'mouse'
        }
    }
}

function Test-WindowStillOpen {
    param([string]$Title, [int]$ProcId)
    try {
        $wins = Find-TopWindowsByTitle -Needle $Title -Pids @($ProcId) -IncludeOffscreen
        foreach ($w in $wins) {
            try {
                if ([int]$w.Current.ProcessId -eq $ProcId -and [string]$w.Current.Name -eq $Title) { return $true }
            } catch { }
        }
    } catch { }
    return $false
}

# -------------------------------------------------------------- actions ----

function Invoke-ActionListControls {
    $win = Resolve-TargetWindow $TimeoutSec
    if (-not $win) { throw "Target window not found: $Window" }
    $ctObj = $null
    if ($Type) { $ctObj = Get-ControlTypeObject $Type }
    $all = $win.FindAll(
        [System.Windows.Automation.TreeScope]::Descendants,
        [System.Windows.Automation.Condition]::TrueCondition)
    # Group by control type in the same visible-first tree order used by -Index,
    # so each item's "index" is exactly what -Type <type> -Index <n> selects.
    $groups = @{}
    foreach ($e in $all) {
        try {
            $c = $e.Current
            $key = ([string]$c.ControlType.ProgrammaticName) -replace '^ControlType\.', ''
            if ($ctObj -and ($c.ControlType -ne $ctObj)) { continue }
            if (-not $groups.ContainsKey($key)) {
                $groups[$key] = @{
                    visible = (New-Object System.Collections.ArrayList)
                    hidden  = (New-Object System.Collections.ArrayList)
                }
            }
            if ($c.IsOffscreen) { [void]$groups[$key].hidden.Add($e) } else { [void]$groups[$key].visible.Add($e) }
        } catch { }
    }
    # Unnamed controls of actionable types are listed too (name = "", index = n,
    # value = current ValuePattern text) so they can be identified and driven
    # with -Type <type> -Index <n>.
    $unnamedTypes = @('Edit', 'ComboBox', 'Button', 'ListItem', 'TabItem', 'CheckBox', 'RadioButton', 'Spinner')
    $items = New-Object System.Collections.ArrayList
    foreach ($key in ($groups.Keys | Sort-Object)) {
        $els = @($groups[$key].visible.ToArray()) + @($groups[$key].hidden.ToArray())
        for ($i = 0; $i -lt $els.Count; $i++) {
            $e = $els[$i]
            try {
                $c = $e.Current
                $en = [string]$c.Name
                if (-not $en -and ($unnamedTypes -notcontains $key)) { continue }
                if ($Name -and ($en.IndexOf($Name, [System.StringComparison]::OrdinalIgnoreCase) -lt 0)) { continue }
                $patterns = @()
                foreach ($pair in @(
                    @('Invoke', [System.Windows.Automation.InvokePattern]::Pattern),
                    @('Value', [System.Windows.Automation.ValuePattern]::Pattern),
                    @('SelectionItem', [System.Windows.Automation.SelectionItemPattern]::Pattern),
                    @('ExpandCollapse', [System.Windows.Automation.ExpandCollapsePattern]::Pattern),
                    @('Toggle', [System.Windows.Automation.TogglePattern]::Pattern),
                    @('Selection', [System.Windows.Automation.SelectionPattern]::Pattern))) {
                    $p = $null
                    try { if ($e.TryGetCurrentPattern($pair[1], [ref]$p)) { $patterns += $pair[0] } } catch { }
                }
                $val = $null
                $vp = Get-Pattern $e ([System.Windows.Automation.ValuePattern]::Pattern)
                if ($vp) { try { $val = [string]$vp.Current.Value } catch { } }
                if ($null -ne $val -and $val.Length -gt 160) { $val = $val.Substring(0, 160) + '...' }
                [void]$items.Add([pscustomobject]@{
                    name      = $en
                    type      = $key
                    index     = $i
                    enabled   = [bool]$c.IsEnabled
                    offscreen = [bool]$c.IsOffscreen
                    value     = $val
                    patterns  = @($patterns)
                })
            } catch { }
        }
    }
    return [pscustomobject]@{
        ok       = $true
        action   = 'list'
        window   = (Get-WindowInfo $win)
        count    = $items.Count
        controls = @($items.ToArray())
    }
}

function Invoke-ActionClick {
    $win = Resolve-TargetWindow $TimeoutSec
    if (-not $win) { throw "Target window not found: $Window" }
    $script:TargetWindowHwnd = [IntPtr][int64]$win.Current.NativeWindowHandle
    Ensure-WindowRestored $script:TargetWindowHwnd
    $found = Find-Control $win $Name $Type $Index $TimeoutSec
    if (-not $found) { throw "Control not found: $($(if ($Name) { "Name='$Name'" } else { "Type='$Type' Index=$Index" }))" }
    $el = $found.Element
    if (-not $el.Current.IsEnabled) { throw "Control $($(if ($Name) { "'$Name'" } else { "Type='$Type' Index=$Index" })) is disabled." }
    $winPid = [int]$win.Current.ProcessId
    $winTitle = [string]$win.Current.Name
    $how = Invoke-ControlClick $el $Type
    Start-Sleep -Milliseconds 250
    return [pscustomobject]@{
        ok     = $true
        action = 'click'
        name   = $Name
        index  = $found.Index
        type   = $(if ($Type) { $Type } else { ([string]$el.Current.ControlType.ProgrammaticName) -replace '^ControlType\.', '' })
        match  = $found.Match
        method = $how
        pid    = $winPid
        window = $winTitle
    }
}

function Invoke-ActionSet {
    $win = Resolve-TargetWindow $TimeoutSec
    if (-not $win) { throw "Target window not found: $Window" }
    Ensure-WindowRestored ([IntPtr][int64]$win.Current.NativeWindowHandle)
    $tn = if ($Type) { $Type } else { 'Edit' }
    $what = if ($Name) { "Name='$Name' Type='$tn'" } else { "Type='$tn' Index=$Index" }
    $found = Find-Control $win $Name $tn $Index $TimeoutSec
    if (-not $found) { throw "Control not found: $what" }
    $el = $found.Element
    if (-not $el.Current.IsEnabled) {
        throw "Control $what is disabled (the command input Edit is disabled while the input-mode ComboBox is in direct-send mode; select command mode first with -Action select)."
    }
    $vp = Get-Pattern $el ([System.Windows.Automation.ValuePattern]::Pattern)
    if (-not $vp) { throw "Control $what has no ValuePattern." }
    $vp.SetValue($Value)
    Start-Sleep -Milliseconds 250
    $again = Find-Control $win $Name $tn $Index 2
    $readBack = $null
    if ($again) { $readBack = Get-ValuePatternState $again.Element }
    $ok = ($readBack -eq $Value)
    return [pscustomobject]@{
        ok        = $ok
        action    = 'set'
        name      = $Name
        index     = $found.Index
        type      = $tn
        match     = $found.Match
        requested = $Value
        value     = $readBack
        error     = $(if ($ok) { $null } else { 'Value readback mismatch after ValuePattern.SetValue.' })
    }
}

function Invoke-ActionRead {
    $win = Resolve-TargetWindow $TimeoutSec
    if (-not $win) { throw "Target window not found: $Window" }
    $tn = if ($Type) { $Type } else { 'Edit' }
    $what = if ($Name) { "Name='$Name' Type='$tn'" } else { "Type='$tn' Index=$Index" }
    $found = Find-Control $win $Name $tn $Index $TimeoutSec
    if (-not $found) { throw "Control not found: $what" }
    $el = $found.Element
    $value = Get-ControlValueString $el
    $selection = Get-ControlSelectionNames $el
    $pattern = 'ValuePattern'
    if ($null -eq $value) { $pattern = 'none' }
    $result = [pscustomobject]@{
        ok        = ($null -ne $value -or @($selection).Count -gt 0)
        action    = 'read'
        name      = $Name
        index     = $found.Index
        type      = $tn
        match     = $found.Match
        pattern   = $pattern
        value     = $value
        selection = @($selection)
        enabled   = [bool]$el.Current.IsEnabled
    }
    if ($Json) { return $result }
    if ($null -ne $value) { return $value }
    if (@($selection).Count -gt 0) { return ($selection -join "`n") }
    throw "Control $what exposes no readable value."
}

function Invoke-ActionSelect {
    $win = Resolve-TargetWindow $TimeoutSec
    if (-not $win) { throw "Target window not found: $Window" }
    $script:TargetWindowHwnd = [IntPtr][int64]$win.Current.NativeWindowHandle
    Ensure-WindowRestored $script:TargetWindowHwnd
    $tn = if ($Type) { $Type } else { 'ComboBox' }
    $what = if ($Name) { "Name='$Name' Type='$tn'" } else { "Type='$tn' Index=$Index" }
    $found = Find-Control $win $Name $tn $Index $TimeoutSec
    if (-not $found) { throw "Control not found: $what" }
    if (-not $Item) { throw '-Item is required for -Action select.' }
    $el = $found.Element
    $expandedBy = 'none'
    $ec = Get-Pattern $el ([System.Windows.Automation.ExpandCollapsePattern]::Pattern)
    if ($ec) {
        try { $ec.Expand(); $expandedBy = 'expandcollapse' } catch { $ec = $null }
    }
    if (-not $ec) {
        $script:TargetWindowHwnd = [IntPtr][int64]$win.Current.NativeWindowHandle
        Invoke-MouseClick $el
        $expandedBy = 'mouse'
    }
    # Wait for the ListItem on the desktop root (Qt combo popups are top-level).
    $root = [System.Windows.Automation.AutomationElement]::RootElement
    $conds = @(
        (New-Object System.Windows.Automation.PropertyCondition(
            [System.Windows.Automation.AutomationElement]::NameProperty, $Item)),
        (New-Object System.Windows.Automation.PropertyCondition(
            [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
            [System.Windows.Automation.ControlType]::ListItem))
    )
    $cond = New-Object System.Windows.Automation.AndCondition([System.Windows.Automation.Condition[]]$conds)
    $deadline = (Get-Date).AddSeconds([Math]::Max(2.0, [Math]::Min($TimeoutSec, 10.0)))
    $itemEl = $null
    do {
        Start-Sleep -Milliseconds 200
        try {
            $foundItems = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)
            $fallback = $null
            foreach ($m in $foundItems) {
                try {
                    if (@($script:RecordedPids) -notcontains [int]$m.Current.ProcessId) { continue }
                    if (-not $m.Current.IsOffscreen) { $itemEl = $m; break }
                    if (-not $fallback) { $fallback = $m }
                } catch { }
            }
            if (-not $itemEl -and $fallback) { $itemEl = $fallback }
        } catch { }
        if ($itemEl) { break }
    } while ((Get-Date) -lt $deadline)
    if (-not $itemEl) {
        if ($ec) { try { $ec.Collapse() } catch { } }
        throw "ListItem '$Item' not found after expanding '$Name'."
    }
    # Activate the item. Verified behavior of this Qt workbench:
    #  * SelectionItemPattern.Select() only highlights the row; the combo value
    #    does not change.
    #  * InvokePattern.Invoke() on the row closes the popup without committing.
    #  * Posting WM_LBUTTONDOWN/UP to the QComboBoxPrivateContainer popup window
    #    at the item's client position commits the selection without moving the
    #    real cursor and without needing the window to be unoccluded.
    #  * A real mouse click also commits, but only when the popup is on screen.
    $value = $null
    $selection = @()
    $ok = $false
    $how = ''
    $first = $true
    $deadline2 = (Get-Date).AddSeconds([Math]::Max(5.0, $TimeoutSec))
    foreach ($attempt in @('popup_postmessage', 'selectionitem', 'invoke', 'legacy', 'mouse')) {
        if (-not $first) {
            # (Re)open the popup for every attempt after the first.
            Ensure-WindowRestored ([IntPtr][int64]$win.Current.NativeWindowHandle)
            $ec2 = Get-Pattern $el ([System.Windows.Automation.ExpandCollapsePattern]::Pattern)
            if ($ec2) {
                try { $ec2.Expand() } catch { }
                Start-Sleep -Milliseconds 400
            }
            $fresh = Find-Control $win $Name $tn $Index 1
            if (-not $fresh) { continue }
            $el = $fresh.Element
            $itemEl = $null
            $waitItem = (Get-Date).AddSeconds(3)
            do {
                try {
                    $foundItems = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)
                    foreach ($m in $foundItems) {
                        try {
                            if (@($script:RecordedPids) -notcontains [int]$m.Current.ProcessId) { continue }
                            if (-not $m.Current.IsOffscreen) { $itemEl = $m; break }
                            if (-not $itemEl) { $itemEl = $m }
                        } catch { }
                    }
                } catch { }
                if ($itemEl) { break }
                Start-Sleep -Milliseconds 150
            } while ((Get-Date) -lt $waitItem)
            if (-not $itemEl) { continue }
        }
        $first = $false
        $how = $attempt
        try {
            switch ($attempt) {
                'popup_postmessage' {
                    $popup = Get-ComboPopupWindow $win
                    if ($popup -eq [IntPtr]::Zero) { continue }
                    $ir = $itemEl.Current.BoundingRectangle
                    if ($ir.IsEmpty -or $ir.Width -le 0 -or $ir.Height -le 0) { continue }
                    $cx = [int]($ir.Left + $ir.Width / 2)
                    $cy = [int]($ir.Top + $ir.Height / 2)
                    if (-not (Send-PopupClick $popup $cx $cy)) { continue }
                }
                'selectionitem' {
                    $sel = Get-Pattern $itemEl ([System.Windows.Automation.SelectionItemPattern]::Pattern)
                    if (-not $sel) { continue }
                    $sel.Select()
                    # A highlighted row still needs activation: post the click too.
                    $popup2 = Get-ComboPopupWindow $win
                    if ($popup2 -ne [IntPtr]::Zero) {
                        $ir2 = $itemEl.Current.BoundingRectangle
                        if (-not $ir2.IsEmpty) {
                            [void](Send-PopupClick $popup2 ([int]($ir2.Left + $ir2.Width / 2)) ([int]($ir2.Top + $ir2.Height / 2)))
                        }
                    }
                }
                'invoke' {
                    $inv = Get-Pattern $itemEl ([System.Windows.Automation.InvokePattern]::Pattern)
                    if (-not $inv) { continue }
                    $inv.Invoke()
                }
                'legacy' {
                    $legacy = Get-LegacyPattern $itemEl
                    if (-not $legacy) { continue }
                    $legacy.DoDefaultAction()
                }
                'mouse' {
                    Invoke-MouseClick $itemEl
                }
            }
        } catch {
            continue
        }
        $deadline3 = (Get-Date).AddSeconds(2.5)
        do {
            Start-Sleep -Milliseconds 300
            $again = Find-Control $win $Name $tn $Index 0
            if ($again) {
                $value = Get-ControlValueString $again.Element
                $selection = @(Get-ControlSelectionNames $again.Element)
                $ok = (($value -eq $Item) -or (@($selection) -contains $Item))
            }
            if ($ok -or (Get-Date) -ge $deadline3) { break }
        } while ($true)
        if ($ok) { break }
        if ((Get-Date) -ge $deadline2) { break }
    }
    if (-not $ok) {
        $ecCollapse = Get-Pattern $el ([System.Windows.Automation.ExpandCollapsePattern]::Pattern)
        if ($ecCollapse) { try { $ecCollapse.Collapse() } catch { } }
    }
    return [pscustomobject]@{
        ok          = $ok
        action      = 'select'
        name        = $Name
        index       = $found.Index
        type        = $tn
        match       = $found.Match
        item        = $Item
        expanded_by = $expandedBy
        selected_by = $how
        value       = $value
        selection   = @($selection)
        error       = $(if ($ok) { $null } else { 'Selection did not take effect (ComboBox SetValue is a no-op; expand and select the ListItem).' })
    }
}

function Invoke-ActionScreenshot {
    $win = Resolve-TargetWindow $TimeoutSec
    if (-not $win) { throw "Target window not found: $Window" }
    $hwnd = [IntPtr][int64]$win.Current.NativeWindowHandle
    if ($hwnd -eq [IntPtr]::Zero) { throw 'Target window has no native handle.' }
    if ([VerifyWorkbenchNative]::IsIconic($hwnd)) {
        [void][VerifyWorkbenchNative]::ShowWindow($hwnd, 9)
        Start-Sleep -Milliseconds 400
    }
    $rect = New-Object VerifyWorkbenchNative+RECT
    if (-not [VerifyWorkbenchNative]::GetWindowRect($hwnd, [ref]$rect)) { throw 'GetWindowRect failed.' }
    $w = $rect.Right - $rect.Left
    $h = $rect.Bottom - $rect.Top
    if ($w -le 0 -or $h -le 0) { throw "Window has empty bounds: ${w}x${h}" }
    $bmp = New-Object System.Drawing.Bitmap($w, $h)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $ok = $false
    try {
        $hdc = $g.GetHdc()
        try {
            $ok = [VerifyWorkbenchNative]::PrintWindow($hwnd, $hdc, 2)
            if (-not $ok) { $ok = [VerifyWorkbenchNative]::PrintWindow($hwnd, $hdc, 0) }
        } finally {
            $g.ReleaseHdc($hdc)
        }
    } finally {
        $g.Dispose()
    }
    if (-not $ok) { $bmp.Dispose(); throw 'PrintWindow failed.' }
    $outPath = $Out
    if (-not $outPath) {
        $base = if ($RunDir) { $RunDir } else { (Get-Location).Path }
        $outPath = Join-Path $base ("screenshot-{0}.png" -f (Get-Date -Format 'yyyyMMdd-HHmmss'))
    }
    $outFull = [System.IO.Path]::GetFullPath($outPath)
    $parent = Split-Path -Parent $outFull
    if ($parent -and -not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    try {
        $bmp.Save($outFull, [System.Drawing.Imaging.ImageFormat]::Png)
    } finally {
        $bmp.Dispose()
    }
    return [pscustomobject]@{
        ok     = $true
        action = 'screenshot'
        out    = $outFull
        width  = $w
        height = $h
        hwnd   = [int64]$hwnd
        title  = [string]$win.Current.Name
        pid    = [int]$win.Current.ProcessId
        bytes  = (Get-Item -LiteralPath $outFull).Length
    }
}

function Invoke-ActionClose {
    if ($null -eq $script:Run) { throw '-Action close requires -RunDir with run.json.' }
    $win = Resolve-TargetWindow ([Math]::Min($TimeoutSec, 3))
    if (-not $win) {
        return [pscustomobject]@{
            ok = $true; action = 'close'; closed = $true; already_closed = $true
            message = 'Target window not found among recorded processes.'
        }
    }
    $title = [string]$win.Current.Name
    $procId = [int]$win.Current.ProcessId
    $hwnd = [IntPtr][int64]$win.Current.NativeWindowHandle
    $script:TargetWindowHwnd = $hwnd
    $closeLabel = ([string][char]0x5173) + ([string][char]0x95ED)
    $method = $null
    $btn = Find-ControlIn $win $closeLabel 'Button' 0.5
    if ($btn) {
        try {
            $inv = Get-Pattern $btn.Element ([System.Windows.Automation.InvokePattern]::Pattern)
            if ($inv) { $inv.Invoke(); $method = 'button' }
            else {
                $legacy = Get-LegacyPattern $btn.Element
                if ($legacy) { $legacy.DoDefaultAction(); $method = 'button-legacy' }
            }
        } catch { }
    }
    if (-not $method) {
        [void][VerifyWorkbenchNative]::PostMessage($hwnd, 0x0010, [IntPtr]::Zero, [IntPtr]::Zero)
        $method = 'wm_close'
    }
    $deadline = (Get-Date).AddSeconds([Math]::Max(1.0, $TimeoutSec))
    $closed = $false
    while ((Get-Date) -lt $deadline) {
        Start-Sleep -Milliseconds 250
        if (-not (Test-WindowStillOpen -Title $title -ProcId $procId)) { $closed = $true; break }
    }
    if (-not $closed -and $method -eq 'button') {
        [void][VerifyWorkbenchNative]::PostMessage($hwnd, 0x0010, [IntPtr]::Zero, [IntPtr]::Zero)
        $method = 'button+wm_close'
        $deadline2 = (Get-Date).AddSeconds([Math]::Max(1.0, $TimeoutSec))
        while ((Get-Date) -lt $deadline2) {
            Start-Sleep -Milliseconds 250
            if (-not (Test-WindowStillOpen -Title $title -ProcId $procId)) { $closed = $true; break }
        }
    }
    return [pscustomobject]@{
        ok     = $closed
        action = 'close'
        closed = $closed
        method = $method
        title  = $title
        pid    = $procId
        error  = $(if ($closed) { $null } else { 'Window did not close before timeout.' })
    }
}

function Invoke-ActionWait {
    $win = Resolve-TargetWindow $TimeoutSec
    if (-not $win) {
        return [pscustomobject]@{
            ok = $false; action = 'wait'; found = $false; kind = 'window'
            error = "Target window not found: $Window"
        }
    }
    if (-not $Name -and $Index -lt 0) {
        return [pscustomobject]@{
            ok = $true; action = 'wait'; found = $true; kind = 'window'
            window = (Get-WindowInfo $win)
        }
    }
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    $foundEl = $null
    $match = ''
    $foundIndex = $null
    do {
        $r = Find-Control $win $Name $Type $Index 0
        if ($r) {
            $foundEl = $r.Element
            $match = $r.Match
            $foundIndex = $r.Index
            if ($foundEl.Current.IsEnabled) { break }
        }
        if ((Get-Date) -ge $deadline) { break }
        Start-Sleep -Milliseconds 200
    } while ($true)
    if (-not $foundEl) {
        return [pscustomobject]@{
            ok = $false; action = 'wait'; found = $false; kind = 'control'
            name = $Name; index = $Index; type = $Type; error = 'Control not found before timeout.'
        }
    }
    $enabled = [bool]$foundEl.Current.IsEnabled
    return [pscustomobject]@{
        ok = $enabled; action = 'wait'; found = $true; enabled = $enabled; kind = 'control'
        name = $Name; index = $foundIndex; type = $(if ($Type) { $Type } else { ([string]$foundEl.Current.ControlType.ProgrammaticName) -replace '^ControlType\.', '' })
        match = $match
        error = $(if ($enabled) { $null } else { 'Control found but still disabled before timeout.' })
    }
}

function Invoke-ActionListWindows {
    $all = Get-TopLevelWindows
    $wins = New-Object System.Collections.ArrayList
    $foreign = New-Object System.Collections.ArrayList
    $recordedMode = ($null -ne $script:Run)
    $needle = 'Serial Workbench'
    foreach ($w in $all) {
        try {
            $c = $w.Current
            $title = [string]$c.Name
            $procId = [int]$c.ProcessId
            if ($recordedMode) {
                if (@($script:RecordedPids) -notcontains $procId) {
                    if ($title.IndexOf($needle, [System.StringComparison]::OrdinalIgnoreCase) -ge 0) {
                        [void]$foreign.Add((Get-WindowInfo $w))
                    }
                    continue
                }
            }
            if ($c.IsOffscreen) { continue }
            [void]$wins.Add((Get-WindowInfo $w))
        } catch { }
    }
    return [pscustomobject]@{
        ok                = $true
        action            = 'list-windows'
        recorded_only     = [bool]$recordedMode
        recorded_pids     = @($script:RecordedPids)
        windows           = @($wins.ToArray())
        foreign_matching  = @($foreign.ToArray())
    }
}

# ----------------------------------------------------------------- main ----

$validActions = @('help', 'list', 'click', 'set', 'read', 'select', 'screenshot', 'close', 'wait', 'list-windows')
$action = if ($Action) { $Action.Trim().ToLowerInvariant() } else { 'help' }

try {
    if ($action -eq 'help') {
        [Console]::Out.WriteLine($Usage)
        exit 0
    }
    if ($validActions -notcontains $action) {
        throw "Unknown -Action '$Action'. Use -Action help for usage."
    }
    $script:Run = Get-RunInfo
    $script:RecordedPids = Get-RecordedPids $script:Run

    switch ($action) {
        'list'         { $result = Invoke-ActionListControls }
        'list-windows' { $result = Invoke-ActionListWindows }
        'click'        { $result = Invoke-ActionClick }
        'set'          { $result = Invoke-ActionSet }
        'read'         { $result = Invoke-ActionRead }
        'select'       { $result = Invoke-ActionSelect }
        'screenshot'   { $result = Invoke-ActionScreenshot }
        'close'        { $result = Invoke-ActionClose }
        'wait'         { $result = Invoke-ActionWait }
    }
    if ($action -eq 'read' -and -not $Json) {
        [Console]::Out.WriteLine([string]$result)
        exit 0
    }
    Write-JsonOutput $result
    if ($result.PSObject.Properties.Name -contains 'ok' -and -not $result.ok) { exit 1 }
    exit 0
} catch {
    $msg = $_.Exception.Message
    $err = [pscustomobject]@{ ok = $false; action = $action; error = $msg }
    Write-JsonOutput $err
    try { [Console]::Error.WriteLine($msg) } catch { }
    exit 1
}
