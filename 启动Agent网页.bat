@echo off
chcp 65001 >nul
title Gemma Agent Web UI
echo ============================================
echo   Gemma Agent Web UI
echo   聊天界面: http://127.0.0.1:8081
echo   模型API:  http://127.0.0.1:8080
echo ============================================
echo.

set VENV=E:\longxia-os\01_当前版本\agentic-os-v1.0.0\agentic-os\.venv\Scripts\python.exe
set LLAMA_DIR=E:\program\llama-b9843-bin-win-cuda-12.4-x64
set MODEL=E:\AI_Model\LLM\gemma-4-12B-it-uncensored-Q4_K_M.gguf
set AGENT_DIR=E:\program\local-agent
set LOG=%AGENT_DIR%\llama-server.log

REM ── 1. llama-server (推理引擎) ──
tasklist /FI "IMAGENAME eq llama-server.exe" 2>NUL | find /I "llama-server.exe" >NUL
if "%ERRORLEVEL%"=="0" (
    echo [1/2] llama-server already running.
) else (
    echo [1/2] Starting llama-server...
    start "" /MIN "%LLAMA_DIR%\llama-server.exe" -m "%MODEL%" --host 127.0.0.1 --port 8080 -ngl 99 -c 24576 -fa on --ui > "%LOG%" 2>&1
    echo       Waiting for model load...
    for /L %%i in (1,1,12) do (
        timeout /t 5 >nul
        powershell -NoProfile -NonInteractive -Command "try { $r=Invoke-RestMethod -Uri 'http://127.0.0.1:8080/health' -TimeoutSec 3; if($r.status -eq 'ok'){exit 0}else{exit 1} } catch { exit 1 }" >nul 2>&1
        if not errorlevel 1 goto :llama_ok
    )
    echo       [WARN] Model may still be loading...
    :llama_ok
)

REM ── 2. Web Agent (聊天+工具界面) ──
REM 检查 8081 是否已在监听
powershell -NoProfile -NonInteractive -Command "if (Get-NetTCPConnection -LocalPort 8081 -State Listen -ErrorAction SilentlyContinue) { exit 0 } else { exit 1 }" >nul 2>&1
if "%ERRORLEVEL%"=="0" (
    echo [2/2] Web Agent already running on 8081.
) else (
    echo [2/2] Starting Web Agent...
    start "" /MIN "%VENV%" "%AGENT_DIR%\web_agent.py"
    timeout /t 5 >nul
)

echo.
echo [3/3] Opening browser...
start "" "http://127.0.0.1:8081/"
echo.
echo ============================================
echo   Done! Browser opened http://127.0.0.1:8081
echo   This is the AGENT UI (with 47 tools).
echo   Plain chat UI: http://127.0.0.1:8080
echo ============================================
timeout /t 5 >nul
