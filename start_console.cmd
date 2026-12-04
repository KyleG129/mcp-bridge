@echo off
setlocal
cd /d "%~dp0"

set "PORT=8765"
if not "%~1"=="" set "PORT=%~1"
set "URL=http://127.0.0.1:%PORT%"

set "PY_EXE="
if defined PYTHON_EXE if exist "%PYTHON_EXE%" set "PY_EXE=%PYTHON_EXE%"
if not defined PY_EXE (
    for /f "delims=" %%I in ('where python 2^>nul') do (
        echo %%I | find /i "WindowsApps" >nul
        if errorlevel 1 if not defined PY_EXE set "PY_EXE=%%I"
    )
)
if not defined PY_EXE (
    where py >nul 2>&1
    if not errorlevel 1 set "PY_EXE=py"
)
if not defined PY_EXE set "PY_EXE=python"

echo ==================================================
echo   MCP Bridge Console (Bidirectional AI Web UI)
echo   URL: %URL%
echo   Python: %PY_EXE%
echo ==================================================
echo.

powershell -NoProfile -NonInteractive -Command "try { $c = New-Object Net.Sockets.TcpClient; $c.Connect('127.0.0.1', %PORT%); $c.Close(); exit 0 } catch { exit 1 }" >nul 2>&1
if %ERRORLEVEL%==0 (
    echo [INFO] Console is already running. Opening browser: %URL%
    if /i not "%~2"=="--no-browser" start "" "%URL%"
    exit /b 0
)

if /i not "%~2"=="--no-browser" (
    start "" /b powershell -NoProfile -NonInteractive -Command "Start-Sleep -Seconds 2; Start-Process '%URL%'"
)

echo [START] Starting local server on 127.0.0.1:%PORT% (Press Ctrl+C to stop)...
echo.
"%PY_EXE%" run_server.py --web-ui --ui-port %PORT%
if errorlevel 1 (
    echo.
    echo [ERROR] Server exited unexpectedly. See error output above.
    pause
)
endlocal
