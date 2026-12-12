# How to Run CashPilot AI (Windows PowerShell Guide)

This guide explains how to start, stop, verify, and troubleshoot CashPilot AI safely on Windows.

---

## 1. Prerequisites

Before running the project, make sure you have:

1. **Docker Desktop** installed and **running** (`Engine running` in the system tray).
2. **Node.js & npm** installed (used for the React/Vite frontend).
3. **`.env` file** in the repository root (`.env`) containing `POSTGRES_PASSWORD=<your-password>` (copy from `.env.example`).
   - **Never commit `.env` or print its contents in logs or slides.**

---

## 2. Quick Start (Recommended)

Open PowerShell in the repository root (`cashpilot-ai`) and run:

```powershell
.\start-cashpilot.ps1
```

If you changed `backend\Dockerfile` or Python dependencies:

```powershell
.\start-cashpilot.ps1 -Rebuild
```

Open your browser at:

- **Application UI:** `http://localhost:5173`
- **Interactive API Docs (Swagger):** `http://127.0.0.1:8000/docs`

---

## 3. Manual Startup (Step by Step)

If you prefer running each service yourself:

### Start Database & FastAPI Backend (Terminal 1)

```powershell
# From the repository root (cashpilot-ai)
docker compose up -d
docker compose logs -f api
```

### Start React Frontend (Terminal 2)

```powershell
Set-Location .\frontend
npm run dev
```

---

## 4. Safe Stop (Data Preserved)

To stop both Docker services and the frontend server without losing database records or trained models:

```powershell
.\stop-cashpilot.ps1
```

Or manually:

```powershell
docker compose stop
```

---

## 5. Safe vs Dangerous Commands

| Action | Safe Command | NEVER Run Routinely | Why |
|---|---|---|---|
| Stop containers | `docker compose stop` | `docker compose down -v` | `-v` deletes the `pgdata` volume (users, businesses, models, transactions!) |
| Apply DB schema updates | `docker compose exec api alembic upgrade head` | Dropping tables manually | Preserves existing rows and model versions |
| Rebuild code changes | `docker compose up -d --build` | Removing PostgreSQL volumes | Rebuilds only the API image while keeping `pgdata` |

---

## 6. Running Automated Tests & Checks

### Backend Test Suite (via Python virtualenv)

```powershell
Set-Location .\backend
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe scripts\check_imports.py
```

### Frontend TypeScript & Production Build Check

```powershell
Set-Location .\frontend
npm run build
```

---

## 7. Common Troubleshooting

### Problem: `error during connect ... //./pipe/dockerDesktopLinuxEngine`
- **Cause:** Docker Desktop is closed or still starting up.
- **Fix:** Launch Docker Desktop from the Windows Start Menu, wait until the bottom-left bar turns green (`Engine running`), then re-run `.\start-cashpilot.ps1`.

### Problem: Frontend loads cleanly, but API calls fail with Network Error
- **Cause:** Backend `api` container is still booting or crashed because `.env` is missing `POSTGRES_PASSWORD`.
- **Fix:** Run `docker compose ps` and `docker compose logs api --tail 50`.

### Problem: Port `5173` or `8000` already in use
- **Cause:** An older terminal window still has Vite or uvicorn running.
- **Fix:** Run `.\stop-cashpilot.ps1`, or check `Get-NetTCPConnection -LocalPort 5173` and close the old PowerShell window.

### Problem: Login works, Dashboard says "No business selected" or empty data
- **Fix:** Use **Create demo business** in the sidebar/setup form if testing with sample operational data, or add your own customers, suppliers, invoices, and transactions in **Business Management**.
