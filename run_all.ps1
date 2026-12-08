Write-Host "========================================================" -ForegroundColor Cyan
Write-Host " Starting AUTONOMA Platform (Backend + Frontend)" -ForegroundColor Cyan
Write-Host "========================================================" -ForegroundColor Cyan

$root = $PSScriptRoot
Set-Location $root

$python = if (Test-Path "$root\.venv\Scripts\python.exe") {
    "$root\.venv\Scripts\python.exe"
} else {
    "$root\venv\Scripts\python.exe"
}

Write-Host "[1/2] Starting Backend Server on http://127.0.0.1:8000 ..." -ForegroundColor Yellow
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root'; & '$python' backend\run_backend.py"

Start-Sleep -Seconds 2

Write-Host "[2/2] Starting Frontend Dashboard on http://127.0.0.1:5173 ..." -ForegroundColor Yellow
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\frontend'; npm run dev -- --host 127.0.0.1 --port 5173"

Start-Sleep -Seconds 2

Write-Host "Opening http://localhost:5173 in default browser..." -ForegroundColor Green
Start-Process "http://localhost:5173"
