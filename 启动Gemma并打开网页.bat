@echo off
chcp 65001 >nul
title Gemma Local Model + Web UI
echo ============================================
echo   Gemma 4-12B Local Model
echo   Web UI: http://127.0.0.1:8080
echo ============================================
echo.

set LLAMA_DIR=E:\program\llama-b9843-bin-win-cuda-12.4-x64
set MODEL=E:\AI_Model\LLM\gemma-4-12B-it-uncensored-Q4_K_M.gguf
set LOG=E:\program\local-agent\llama-server.log

REM Check if already running
tasklist /FI "IMAGENAME eq llama-server.exe" 2>NUL | find /I "llama-server.exe" >NUL
if "%ERRORLEVEL%"=="0" (
    echo [INFO] llama-server already running.
    echo [INFO] Opening browser...
    start "" "http://127.0.0.1:8080/"
    timeout /t 3 >nul
    exit /b 0
)

echo [1/3] Starting llama-server (24K context, GPU offload)...
start "" /MIN "%LLAMA_DIR%\llama-server.exe" -m "%MODEL%" --host 127.0.0.1 --port 8080 -ngl 99 -c 24576 -fa on --ui > "%LOG%" 2>&1

echo [2/3] Waiting for model load (up to 60s)...
for /L %%i in (1,1,12) do (
    timeout /t 5 >nul
    powershell -NoProfile -NonInteractive -Command "try { $r=Invoke-RestMethod -Uri 'http://127.0.0.1:8080/health' -TimeoutSec 3; if($r.status -eq 'ok'){exit 0}else{exit 1} } catch { exit 1 }" >nul 2>&1
    if not errorlevel 1 (
        echo [OK] Model loaded!
        goto :open_browser
    )
    echo   ... still loading (%%i/12)
)
echo [WARN] Health check timeout, but server may still be loading.
echo [WARN] Check %LOG% for details.

:open_browser
echo [3/3] Opening Web UI in browser...
start "" "http://127.0.0.1:8080/"
echo.
echo ============================================
echo   Done! Browser should open automatically.
echo   If not, go to: http://127.0.0.1:8080
echo ============================================
timeout /t 5 >nul
