# Gemma Agent Web UI - Startup Script
# Double-click shortcut runs: powershell -WindowStyle Hidden -File start_agent.ps1

$ErrorActionPreference = "SilentlyContinue"

$VENV = "E:\longxia-os\01_当前版本\agentic-os-v1.0.0\agentic-os\.venv\Scripts\python.exe"
$LLAMA_DIR = "E:\program\llama-b9843-bin-win-cuda-12.4-x64"
$MODEL = "E:\AI_Model\LLM\gemma-4-12B-it-uncensored-Q4_K_M.gguf"
$MMPROJ = "E:\AI_Model\LLM\mmproj-model-f16.gguf"
$AGENT_DIR = "E:\program\local-agent"
$LOG = Join-Path $AGENT_DIR "llama-server.log"

Write-Host "============================================"
Write-Host "  Gemma Agent Web UI"
Write-Host "  Chat UI:   http://127.0.0.1:8081"
Write-Host "  Model API: http://127.0.0.1:8080"
Write-Host "============================================"
Write-Host ""

# ── 1. llama-server ──
$llama = Get-Process llama-server -ErrorAction SilentlyContinue
if ($llama) {
    Write-Host "[1/2] llama-server already running (PID $($llama.Id))."
} else {
    Write-Host "[1/2] Starting llama-server..."
    $llamaExe = Join-Path $LLAMA_DIR "llama-server.exe"
    Start-Process -FilePath $llamaExe -ArgumentList @(
        "-m", $MODEL,
        "--mmproj", $MMPROJ,
        "--host", "127.0.0.1",
        "--port", "8080",
        "-ngl", "99",
        "-c", "24576",
        "-fa", "on",
        "--ui"
    ) -RedirectStandardOutput $LOG -RedirectStandardError "$LOG.err" -WindowStyle Hidden

    Write-Host "      Waiting for model load..."
    $ready = $false
    for ($i = 1; $i -le 12; $i++) {
        Start-Sleep -Seconds 5
        try {
            $r = Invoke-RestMethod -Uri "http://127.0.0.1:8080/health" -TimeoutSec 3
            if ($r.status -eq "ok") { $ready = $true; break }
        } catch {}
        Write-Host "      ... still loading ($i/12)"
    }
    if ($ready) { Write-Host "      [OK] Model loaded!" }
    else { Write-Host "      [WARN] Model may still be loading. Check $LOG" }
}

# ── 2. Web Agent ──
$port8081 = Get-NetTCPConnection -LocalPort 8081 -State Listen -ErrorAction SilentlyContinue
if ($port8081) {
    Write-Host "[2/2] Web Agent already running on 8081."
} else {
    Write-Host "[2/2] Starting Web Agent..."
    $webPy = Join-Path $AGENT_DIR "web_agent.py"
    Start-Process -FilePath $VENV -ArgumentList $webPy -WindowStyle Hidden
    Write-Host "      Waiting for Web Agent ready..."
    for ($i = 1; $i -le 12; $i++) {
        Start-Sleep -Seconds 5
        try {
            $r = Invoke-RestMethod -Uri "http://127.0.0.1:8081/api/health" -TimeoutSec 3
            if ($r.status -eq "ok") { Write-Host "      [OK] Web Agent ready!"; break }
        } catch {}
        Write-Host "      ... still starting ($i/12)"
    }
}

# ── 3. Open browser ──
Write-Host "[3/3] Opening browser..."
Start-Process "http://127.0.0.1:8081/"
Write-Host ""
Write-Host "============================================"
Write-Host "  Done! Browser opened http://127.0.0.1:8081"
Write-Host "  Plain chat UI: http://127.0.0.1:8080"
Write-Host "============================================"
Start-Sleep -Seconds 3
