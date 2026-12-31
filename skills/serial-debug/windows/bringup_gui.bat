@echo off
rem ============================================================
rem  bringup_gui.bat - ATOM02 ICON die bring-up one-stop GUI
rem  Wraps bringup_gui.ps1 in the same dir (fallback: skill dir).
rem
rem  Usage:
rem    bringup_gui.bat              normal start (double-click ok)
rem    bringup_gui.bat -SelfTest    function self-test, no window
rem    bringup_gui.bat -SmokeTest   opens the window, runs a dummy
rem                                 action, auto-closes in 6s
rem  The launcher console hides shortly after start (brief flash
rem  is normal). All real actions run as hidden child processes,
rem  output streams into the GUI log pane.
rem ============================================================
setlocal
set "PS1=%~dp0bringup_gui.ps1"
if not exist "%PS1%" set "PS1=C:\Users\E0465\.agents\skills\serial-debug\windows\bringup_gui.ps1"
if not exist "%PS1%" (
    echo [bringup-gui][FAIL] bringup_gui.ps1 not found next to this .bat nor in the serial-debug skill dir.
    pause
    exit /b 3
)
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -ExecutionPolicy Bypass -STA -WindowStyle Hidden -File "%PS1%" %*
exit /b %ERRORLEVEL%
