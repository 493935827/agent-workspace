@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0serial_console.ps1"
if errorlevel 1 (
  echo.
  echo [serial_console] the console tool exited with an error; see the messages above.
  pause
)
