# Launch an already configured local installation without running migrations.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root "backend"
$frontend = Join-Path $root "frontend"

function Test-InternshipApi {
    try {
        return (Invoke-RestMethod "http://127.0.0.1:8017/health" -TimeoutSec 2).status -eq "ok"
    } catch {
        return $false
    }
}

if (-not (Test-InternshipApi)) {
    $python = Join-Path $backend "venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $python)) {
        $python = Join-Path $backend ".venv\Scripts\python.exe"
    }
    $process = Start-Process -FilePath $python -WorkingDirectory $backend -WindowStyle Hidden -PassThru -ArgumentList "-m uvicorn app.main:app --host 127.0.0.1 --port 8017"
    $deadline = (Get-Date).AddSeconds(45)
    while (-not (Test-InternshipApi)) {
        if ($process.HasExited -or (Get-Date) -gt $deadline) {
            throw "The API did not start. Check the backend environment and port 8017."
        }
        Start-Sleep -Milliseconds 500
    }
    Write-Host "API started with process ID $($process.Id)"
}

if (Get-NetTCPConnection -State Listen -LocalAddress ([System.Net.Dns]::GetHostAddresses("localhost")[0].IPAddressToString) -LocalPort 5173 -ErrorAction SilentlyContinue) {
    Write-Host "The API is ready and port 5173 is already in use. Check http://localhost:5173/"
} else {
    Push-Location $frontend
    try {
        npm.cmd run dev -- --host localhost --port 5173 --strictPort
    } finally {
        Pop-Location
    }
}
