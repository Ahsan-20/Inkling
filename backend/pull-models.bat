@echo off
REM ===========================================================================
REM Inkling Backend - one-shot model puller
REM
REM Downloads the four canonical Inkling models plus the few-shot embedder
REM through Ollama. Re-running is safe: ollama pull is idempotent and only
REM transfers what is missing.
REM
REM Total disk footprint (rough):
REM   qwen3:8b                                ~  5 GB  (required)
REM   nomic-embed-text                        ~ 300 MB (required for few-shot)
REM   a-kore/Arctic-Text2SQL-R1-7B            ~  7 GB  (Q8, top accuracy)
REM   hf.co/mradermacher/OmniSQL-7B-GGUF      ~  4 GB
REM   hf.co/lINoRIl/qwen3-4B-text2sql-gguf    ~  3 GB
REM   ----------------------------------------------
REM   total                                   ~ 19 GB
REM
REM You can stop with Ctrl+C between models; the next run will resume cleanly.
REM ===========================================================================

cd /d "%~dp0"

echo:
echo === Inkling Model Puller ===
echo:

REM ---------- 1) Ensure ollama is on PATH ----------
where ollama >nul 2>&1
if errorlevel 1 goto err_no_ollama

REM ---------- 2) Confirm Ollama daemon is up ----------
echo [check] Probing Ollama at localhost:11434 ...
curl -s --max-time 2 http://localhost:11434/api/tags >nul 2>&1
if errorlevel 1 goto err_ollama_down
echo [check] Ollama is reachable.
echo:

REM ---------- 3) Pull required models ----------
echo === [1/5] qwen3:8b (required: classifier + general chat) ===
ollama pull qwen3:8b
if errorlevel 1 goto err_pull

echo:
echo === [2/5] nomic-embed-text (required for few-shot retrieval) ===
ollama pull nomic-embed-text
if errorlevel 1 goto err_pull

echo:
echo === [3/5] a-kore/Arctic-Text2SQL-R1-7B (top-accuracy SQL specialist) ===
ollama pull a-kore/Arctic-Text2SQL-R1-7B
if errorlevel 1 goto err_pull

echo:
echo === [4/5] hf.co/mradermacher/OmniSQL-7B-GGUF:Q4_K_M (balanced SQL specialist) ===
ollama pull hf.co/mradermacher/OmniSQL-7B-GGUF:Q4_K_M
if errorlevel 1 goto err_pull

echo:
echo === [5/5] hf.co/lINoRIl/qwen3-4B-text2sql-gguf-q4km (author's fine-tune, fast) ===
ollama pull hf.co/lINoRIl/qwen3-4B-text2sql-gguf-q4km
if errorlevel 1 goto err_pull

echo:
echo === All models pulled successfully. ===
echo:
echo [info] Confirm the install with:  ollama list
echo [info] Start the backend with:    run-backend.bat
echo:
goto :eof

:err_no_ollama
echo [error] 'ollama' was not found on PATH.
echo [error] Install Ollama from https://ollama.com/download and re-run this script.
pause
exit /b 1

:err_ollama_down
echo [error] Ollama daemon is not running on localhost:11434.
echo [error] Start the Ollama desktop app (tray icon on Windows/Mac), or run:
echo [error]   ollama serve
echo [error] in another terminal, then re-run this script.
pause
exit /b 1

:err_pull
echo:
echo [error] An ollama pull command failed. See the output above.
echo [error] You can safely re-run this script to resume; ollama pull is idempotent.
pause
exit /b 1
