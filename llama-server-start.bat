@echo off
chcp 65001 >nul
title llama-server gemma-4-12B

set LLAMA_DIR=E:\program\llama-b9843-bin-win-cuda-12.4-x64
set MODEL=E:\AI_Model\LLM\gemma-4-12B-it-uncensored-Q4_K_M.gguf
set MMPROJ=E:\AI_Model\LLM\mmproj-model-f16.gguf
set KEYFILE=E:\program\llama-api-key.txt
set LOG=E:\program\llama-server.log

for /f "usebackq delims=" %%K in ("%KEYFILE%") do set APIKEY=%%K

tasklist /FI "IMAGENAME eq llama-server.exe" 2>NUL | find /I "llama-server.exe" >NUL
if "%ERRORLEVEL%"=="0" (
    echo [SKIP] llama-server already running.
    timeout /t 3 >nul
    exit /b 0
)

echo [START] launching llama-server on 127.0.0.1:8080 ...
start "" /MIN "%LLAMA_DIR%\llama-server.exe" -m "%MODEL%" --mmproj "%MMPROJ%" --host 127.0.0.1 --port 8080 -ngl 99 -c 16384 -fa on --api-key %APIKEY% --no-webui > "%LOG%" 2>&1

echo [WAIT] waiting for model load (up to 60s)...
for /L %%i in (1,1,12) do (
    timeout /t 5 >nul
    powershell -NoProfile -NonInteractive -Command "$k=(Get-Content '%KEYFILE%' -Raw).Trim(); try { $r=Invoke-RestMethod -Uri 'http://127.0.0.1:8080/health' -Headers @{Authorization=('Bearer '+$k)} -TimeoutSec 3; if($r.status -eq 'ok'){exit 0}else{exit 1} } catch { exit 1 }" >nul 2>&1
    if not errorlevel 1 (
        echo [OK] llama-server ready: http://127.0.0.1:8080
        exit /b 0
    )
)
echo [WARN] health check failed 12 times, see %LOG%
pause
