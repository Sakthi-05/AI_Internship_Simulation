$ErrorActionPreference = "Stop"
if (Get-NetTCPConnection -State Listen -LocalPort 8017 -ErrorAction SilentlyContinue) {
    try {
        $health = Invoke-RestMethod "http://127.0.0.1:8017/health" -TimeoutSec 3
    } catch {
        throw "Port 8017 is occupied and the API health check failed. Check the running server before starting another."
    }
    if ($health.status -ne "ok" -or -not $health.environment) {
        throw "Port 8017 is in use by an unexpected service."
    }
    Write-Host "The API is already running at http://127.0.0.1:8017. Skipping duplicate startup."
    return
}
Set-Location "$PSScriptRoot\..\backend"
if (-not (Test-Path ".venv")) { python -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path ".env")) { Copy-Item .env.example .env }
& .\.venv\Scripts\alembic.exe upgrade head
& .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8017
