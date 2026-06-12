@echo off
REM ===========================================================================
REM Inkling Backend - one-shot setup + run
REM
REM What this does, in order:
REM   1. Creates a virtualenv at ..\venv if it doesn't already exist
REM   2. Installs or refreshes Python dependencies from requirements.txt
REM   3. Probes Ollama (just a warning if unreachable)
REM   4. Starts uvicorn on http://localhost:8000 with --reload
REM
REM Re-running this script when everything is already set up is fast:
REM the pip step is a near no-op if no deps are missing.
REM ===========================================================================

cd /d "%~dp0"

set "VENV=venv"
set "PYTHON=%VENV%\Scripts\python.exe"
set "PIP=%VENV%\Scripts\pip.exe"

echo:
echo === Inkling Backend ===
echo:

REM ---------- 1) Ensure venv ----------
if exist "%PYTHON%" goto have_venv

echo [setup] No venv found at %CD%\%VENV%, creating one now...
where python >nul 2>&1
if errorlevel 1 goto err_no_python

python -m venv "%VENV%"
if errorlevel 1 goto err_venv_failed
echo [setup] venv created.
goto install_deps

:err_no_python
echo [error] 'python' was not found on PATH.
echo [error] Install Python 3.9 or newer from https://python.org and re-run this script.
pause
exit /b 1

:err_venv_failed
echo [error] Failed to create the virtualenv.
pause
exit /b 1

:have_venv
echo [setup] venv found at %VENV%

:install_deps
echo [setup] Ensuring Python dependencies are installed...
"%PIP%" install -q -r requirements.txt
if errorlevel 1 goto err_pip

REM ---------- 2) Probe Ollama ----------
echo [check] Probing Ollama at localhost:11434 ...
curl -s --max-time 2 http://localhost:11434/api/tags >nul 2>&1
if errorlevel 1 goto ollama_offline
echo [check] Ollama is reachable.
goto check_env

:ollama_offline
echo:
echo [warning] Ollama doesn't appear to be running on localhost:11434.
echo [warning] Chat and Evaluation modes will not work until Ollama is started.
echo [warning] Install Ollama from https://ollama.com and run 'ollama serve'
echo [warning] (or start the desktop app). Continuing anyway, the API will still come up.
echo:

:check_env
REM ---------- 3) Note about .env ----------
if exist ".env" goto run_server
if not exist ".env.example" goto run_server
echo:
echo [hint] No .env file detected. If you want to use BIRD-dev for Evaluation mode,
echo [hint] copy .env.example to .env and edit the paths.
echo:

:run_server
REM ---------- 4) Run ----------
echo:
echo === Starting backend on http://localhost:8000 ===
echo === API docs: http://localhost:8000/docs ===
echo === Press Ctrl+C to stop ===
echo:
"%PYTHON%" -m uvicorn api.main:app --reload --port 8000
goto :eof

:err_pip
echo [error] Dependency install failed. See pip output above.
pause
exit /b 1
