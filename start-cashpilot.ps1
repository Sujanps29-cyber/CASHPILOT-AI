<#
.SYNOPSIS
    Starts CashPilot AI (PostgreSQL + FastAPI backend in Docker Compose, and React/Vite frontend).
.DESCRIPTION
    Beginner-friendly startup script that:
      1. Checks that Docker and Node.js/npm are available and `.env` exists.
      2. Starts Docker Compose services (`db` and `api`) WITHOUT wiping volumes (`pgdata` preserved).
      3. Checks whether port 8000 responds cleanly at /health before continuing.
      4. Starts the Vite frontend dev server on http://localhost:5173 if port 5173 is not already listening.
    Use -Rebuild if you changed Dockerfile or Python dependencies.
#>
param(
    [switch]$Rebuild
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

Write-Host "=== CashPilot AI Startup ===" -ForegroundColor Cyan

# 1. Check required files and tools
if (-not (Test-Path ".env")) {
    Write-Host "[ERROR] .env file is missing in $ProjectRoot." -ForegroundColor Red
    Write-Host "Create .env with POSTGRES_PASSWORD=<your-password> before starting." -ForegroundColor Yellow
    exit 1
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Host "[ERROR] Docker CLI was not found on PATH. Install Docker Desktop first." -ForegroundColor Red
    exit 1
}

if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Write-Host "[ERROR] npm was not found on PATH. Install Node.js first." -ForegroundColor Red
    exit 1
}

# Verify Docker Engine daemon is reachable
docker info 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Docker Desktop engine is not running." -ForegroundColor Red
    Write-Host "Open Docker Desktop, wait until it shows 'Engine running', then run .\start-cashpilot.ps1 again." -ForegroundColor Yellow
    exit 1
}

# 2. Start PostgreSQL + FastAPI backend safely (never runs docker compose down -v)
if ($Rebuild) {
    Write-Host "[1/3] Rebuilding and starting Docker services (db + api)..." -ForegroundColor Yellow
    docker compose up -d --build
} else {
    Write-Host "[1/3] Starting Docker services (db + api)..." -ForegroundColor Yellow
    docker compose up -d
}
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] docker compose up failed." -ForegroundColor Red
    exit 1
}

# 3. Wait briefly for backend health check
Write-Host "[2/3] Waiting for FastAPI backend on http://127.0.0.1:8000 ..." -ForegroundColor Yellow
$healthy = $false
for ($i = 0; $i -lt 30; $i++) {
    try {
        $resp = Invoke-WebRequest -Uri "http://127.0.0.1:8000/health" -UseBasicParsing -TimeoutSec 3
        if ($resp.StatusCode -eq 200) {
            $healthy = $true
            break
        }
    } catch {
        Start-Sleep -Seconds 2
    }
}
if (-not $healthy) {
    Write-Host "[WARN] Backend health endpoint did not respond within 60s. Check 'docker compose logs api'." -ForegroundColor Yellow
} else {
    Write-Host "[OK] Backend is healthy at http://127.0.0.1:8000" -ForegroundColor Green
}

# 4. Start frontend dev server if port 5173 is not already in use
Write-Host "[3/3] Checking frontend dev server on http://localhost:5173 ..." -ForegroundColor Yellow
$port5173 = Get-NetTCPConnection -LocalPort 5173 -State Listen -ErrorAction SilentlyContinue
if ($port5173) {
    Write-Host "[OK] Port 5173 is already listening. Frontend appears to be running." -ForegroundColor Green
} else {
    Set-Location (Join-Path $ProjectRoot "frontend")
    if (-not (Test-Path "node_modules")) {
        Write-Host "Installing frontend packages (npm install)..." -ForegroundColor Yellow
        npm install
        if ($LASTEXITCODE -ne 0) {
            Write-Host "[ERROR] npm install failed." -ForegroundColor Red
            exit 1
        }
    }
    Write-Host "Starting Vite dev server in a new PowerShell window..." -ForegroundColor Yellow
    Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$ProjectRoot\frontend'; npm run dev"
    Start-Sleep -Seconds 2
}

Write-Host ""
Write-Host "CashPilot AI is ready:" -ForegroundColor Green
Write-Host "  Frontend UI : http://localhost:5173" -ForegroundColor White
Write-Host "  Backend API : http://127.0.0.1:8000/docs" -ForegroundColor White
Write-Host "  Stop script : .\stop-cashpilot.ps1" -ForegroundColor Gray
