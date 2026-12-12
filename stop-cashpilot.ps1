<#
.SYNOPSIS
    Safely stops CashPilot AI services while preserving all PostgreSQL data and trained models.
.DESCRIPTION
    Stops the Docker Compose containers (`docker compose stop`) instead of deleting volumes.
    NEVER runs `docker compose down -v`.
#>
$ErrorActionPreference = "Continue"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

Write-Host "=== Stopping CashPilot AI (Safe Mode — Data Preserved) ===" -ForegroundColor Cyan

# Stop Docker containers without touching pgdata volume
if (Get-Command docker -ErrorAction SilentlyContinue) {
    docker compose stop
    if ($LASTEXITCODE -eq 0) {
        Write-Host "[OK] Stopped Docker Compose services (db and api). PostgreSQL volume 'pgdata' is intact." -ForegroundColor Green
    } else {
        Write-Host "[INFO] Could not reach Docker daemon or services were not running." -ForegroundColor Yellow
    }
}

# Report whether frontend dev server on port 5173 is still running
$port5173 = Get-NetTCPConnection -LocalPort 5173 -State Listen -ErrorAction SilentlyContinue
if ($port5173) {
    $pids = $port5173 | Select-Object -ExpandProperty OwningProcess -Unique
    foreach ($p in $pids) {
        try {
            Stop-Process -Id $p -Force -ErrorAction SilentlyContinue
            Write-Host "[OK] Stopped frontend dev server process (PID $p on port 5173)." -ForegroundColor Green
        } catch {
            Write-Host "[INFO] Close the Vite frontend terminal window manually if still open (PID $p)." -ForegroundColor Yellow
        }
    }
} else {
    Write-Host "[OK] Port 5173 is free." -ForegroundColor Green
}

Write-Host "Shutdown complete. Your database and trained models remain saved." -ForegroundColor Green
