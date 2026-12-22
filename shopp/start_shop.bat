@echo off
REM Start Kayd Store on this PC, then open it in the browser.
cd /d "%~dp0"

set "PY=%~dp0venv\Scripts\python.exe"
set "URL=http://127.0.0.1:8000/"

powershell -NoProfile -Command "try { $c = New-Object System.Net.Sockets.TcpClient; $c.Connect('127.0.0.1', 8000); $c.Close(); exit 0 } catch { exit 1 }"
if errorlevel 1 (
  start "Kayd Store" /MIN "%PY%" manage.py runserver 127.0.0.1:8000
)

powershell -NoProfile -Command "$ok = $false; foreach ($i in 1..40) { try { Invoke-WebRequest -Uri 'http://127.0.0.1:8000/login/' -UseBasicParsing -TimeoutSec 2 | Out-Null; $ok = $true; break } catch { Start-Sleep -Milliseconds 500 } }; if (-not $ok) { exit 1 }"
if errorlevel 1 (
  echo Kayd Store did not start. Check that PostgreSQL is running.
  pause
  exit /b 1
)

start "" "%URL%"
exit /b 0
