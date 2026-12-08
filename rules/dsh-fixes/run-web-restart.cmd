@echo off
rem Detached launcher for dsh-web-restart.ps1 (must run OUTSIDE the DSH process tree).
"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "C:\Users\E0465\.dsh\dsh-web-restart.ps1" > "C:\Users\E0465\.dsh\dsh-web-restart.log" 2>&1
