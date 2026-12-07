@echo off
setlocal
set "TOOL_DIR=%~dp0"
set "PYTHON=python"
rem 优先使用仓库内 .venv（uv 管理的 Python 无法安装 PySide6 时按 README 创建）。
if exist "%TOOL_DIR%..\.venv\Scripts\python.exe" set "PYTHON=%TOOL_DIR%..\.venv\Scripts\python.exe"
set "ENTRY=%TOOL_DIR%..\scripts\serial_gui_qt.py"
if not exist "%ENTRY%" (
  echo [serial_gui] entry script not found: %ENTRY%
  pause
  exit /b 1
)
rem Validate before start: a failed start flashes a console and closes ("nothing happens").
rem NOTE: cmd parses batch bytes with the OEM codepage, so echoed text must stay ASCII.
"%PYTHON%" -c "import PySide6" >nul 2>&1
if errorlevel 1 (
  echo [serial_gui] Python or PySide6 not available: %PYTHON%
  echo [serial_gui] Create a repo-local .venv per windows\README.md:
  echo [serial_gui]   uv venv .venv
  echo [serial_gui]   uv pip install --python .venv\Scripts\python.exe -r windows\requirements.txt
  echo [serial_gui] or use the packaged SerialWorkbench.exe.
  pause
  exit /b 1
)
start "Serial Workbench" "%PYTHON%" "%ENTRY%"
