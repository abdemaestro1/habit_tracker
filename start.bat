@echo off
setlocal
cd /d "%~dp0"

echo.
echo  ActionLog - starting the full stack
echo  ===================================
echo.

REM --- 1) PostgreSQL (Docker) ---------------------------------------------
docker ps >nul 2>&1
if errorlevel 1 (
  echo  [1/3] Docker is not running. Start Docker Desktop, then run this again.
  pause
  exit /b 1
)
docker ps --format "{{.Names}}" | findstr /C:"actionlog-postgres" >nul
if errorlevel 1 (
  echo  [1/3] Starting PostgreSQL container...
  docker compose up -d >nul
) else (
  echo  [1/3] PostgreSQL already running.
)

REM --- 2) Backend API (port 8000) -----------------------------------------
curl -s -o nul http://127.0.0.1:8000/api/health
if errorlevel 1 (
  echo  [2/3] Starting API on http://127.0.0.1:8000 ...
  start "ActionLog API" cmd /k "cd /d "%~dp0backend" && "%~dp0.venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
) else (
  echo  [2/3] API already running.
)

REM --- 3) Web app (port 3000) ---------------------------------------------
curl -s -o nul http://localhost:3000/
if errorlevel 1 (
  echo  [3/3] Starting web app on http://localhost:3000 ...
  start "ActionLog web" cmd /k "cd /d "%~dp0frontend" && npm run dev"
) else (
  echo  [3/3] Web app already running.
)

REM --- Warn if the OLD Flask app (port 5000) is also running ----------------
netstat -ano | findstr "LISTENING" | findstr ":5000 " >nul
if not errorlevel 1 (
  echo.
  echo  NOTE: the OLD Flask app is also running on port 5000.
  echo        Close that window - the new app is on port 3000.
)

REM --- Wait for the web app, then open the browser -------------------------
echo.
echo  Waiting for the web app to compile...
set /a tries=0
:wait
curl -s -o nul http://localhost:3000/
if not errorlevel 1 goto ready
set /a tries+=1
if %tries% geq 90 (
  echo  The web app did not come up within 90s - check the "ActionLog web" window.
  pause
  exit /b 1
)
timeout /t 1 /nobreak >nul 2>&1 || ping -n 2 127.0.0.1 >nul
goto wait

:ready
echo  Opening http://localhost:3000 in your browser...
start http://localhost:3000
echo.
echo  Done. Keep the "ActionLog API" and "ActionLog web" windows open.
ping -n 5 127.0.0.1 >nul
