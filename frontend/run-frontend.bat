@echo off
REM ===========================================================================
REM Inkling Frontend - one-shot setup + run
REM
REM What this does, in order:
REM   1. Checks for node_modules; runs npm install if missing
REM   2. Starts the Vite dev server on http://localhost:5173
REM
REM Make sure the backend is also running (see backend/run-backend.bat).
REM ===========================================================================

cd /d "%~dp0"

echo:
echo === Inkling Frontend ===
echo:

REM ---------- 1) Ensure node is installed ----------
where node >nul 2>&1
if errorlevel 1 goto err_no_node

REM ---------- 2) Install dependencies if needed ----------
if exist "node_modules\.package-lock.json" goto run_dev
if exist "node_modules" goto run_dev

echo [setup] node_modules not found, running npm install...
where npm >nul 2>&1
if errorlevel 1 goto err_no_npm
call npm install
if errorlevel 1 goto err_install
echo [setup] dependencies installed.

:run_dev
REM ---------- 3) Probe the backend ----------
echo [check] Probing backend at http://localhost:8000 ...
curl -s --max-time 2 http://localhost:8000/health >nul 2>&1
if errorlevel 1 (
    echo:
    echo [warning] Backend does not appear to be running on localhost:8000.
    echo [warning] Start it from another terminal: cd ..\backend ^&^& run-backend.bat
    echo [warning] Continuing anyway, the UI will load but API calls will fail.
    echo:
) else (
    echo [check] Backend is reachable.
)

REM ---------- 4) Run ----------
echo:
echo === Starting frontend on http://localhost:5173 ===
echo === Press Ctrl+C to stop ===
echo:
call npm run dev
goto :eof

:err_no_node
echo [error] 'node' was not found on PATH.
echo [error] Install Node.js 18 or newer from https://nodejs.org and re-run this script.
pause
exit /b 1

:err_no_npm
echo [error] 'npm' was not found on PATH (Node was found but npm is missing).
echo [error] Reinstall Node.js from https://nodejs.org.
pause
exit /b 1

:err_install
echo [error] npm install failed. See the output above.
pause
exit /b 1
