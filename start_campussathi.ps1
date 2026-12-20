# CampusSathi AI local development launcher (Windows PowerShell)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

# 1. Start MongoDB if port 27017 is not already listening
$mongoUp = Test-NetConnection -ComputerName 127.0.0.1 -Port 27017 -InformationLevel Quiet 2>$null
if (-not $mongoUp) {
    $mongoExe = "C:\Program Files\MongoDB\Server\8.2\bin\mongod.exe"
    if (Test-Path $mongoExe) {
        $dbDir = Join-Path $Root "mongodb_data"
        New-Item -ItemType Directory -Force -Path $dbDir | Out-Null
        Write-Host "Starting local MongoDB on 127.0.0.1:27017..." -ForegroundColor Cyan
        Start-Process -FilePath $mongoExe -ArgumentList "--dbpath", $dbDir, "--port", "27017", "--bind_ip", "127.0.0.1" -WindowStyle Minimized
        Start-Sleep -Seconds 2
    } else {
        Write-Warning "MongoDB is not listening on 27017 and $mongoExe was not found. Please start MongoDB manually."
    }
}

# 2. Launch FastAPI Backend
$BackendDir = Join-Path $Root "backend"
Write-Host "Starting CampusSathi AI FastAPI backend on http://127.0.0.1:8000 ..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$BackendDir'; .\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000"

# 3. Launch React + Vite Frontend
$FrontendDir = Join-Path $Root "frontend"
Write-Host "Starting CampusSathi AI frontend on http://localhost:5173 ..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$FrontendDir'; npm run dev"
