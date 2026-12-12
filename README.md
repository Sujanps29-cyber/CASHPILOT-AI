# CashPilot AI

**CashPilot AI** is a full-stack financial decision-support and research workbench for small and medium enterprises (SMEs). It helps business owners answer five core liquidity questions—*current cash position, expected customer payment timing, forward cash flow risk, optimal supplier payment scheduling, and what-if crisis impact*—while providing a leak-free, reproducible Data Science and Machine Learning research suite.

> **Disclaimer:** CashPilot AI is a decision-support and academic/research prototype. It performs no real money movement, initiates no bank or payment instructions, and is not certified for production financial advisory or automated credit underwriting.

---

## Table of Contents

1. [Project Overview & Problem Statement](#1-project-overview--problem-statement)
2. [Key Features](#2-key-features)
3. [Technology Stack](#3-technology-stack)
4. [System Architecture](#4-system-architecture)
5. [AI & Machine Learning Implementation](#5-ai--machine-learning-implementation)
6. [Data Science Implementation](#6-data-science-implementation)
7. [Optimization Algorithms](#7-optimization-algorithms)
8. [Financial Digital Twin](#8-financial-digital-twin)
9. [Project Directory Structure](#9-project-directory-structure)
10. [Installation Prerequisites](#10-installation-prerequisites)
11. [Docker Setup Instructions](#11-docker-setup-instructions)
12. [Environment Configuration](#12-environment-configuration)
13. [Dataset Setup & Model Training Instructions](#13-dataset-setup--model-training-instructions)
14. [Automated Testing Instructions](#14-automated-testing-instructions)
15. [Verified Experimental Results](#15-verified-experimental-results)
16. [Project Limitations](#16-project-limitations)

---

## 1. Project Overview & Problem Statement

Small and medium enterprises frequently appear profitable on paper yet suffer severe liquidity crunches because **customer receivables arrive late** while **supplier obligations, rent, and payroll fall due on fixed schedules**.

CashPilot AI addresses this cash-timing gap by uniting:
- **Authoritative double-safe integer-minor-unit ledger accounting** (preventing floating-point rounding bugs and duplicate settlement counting),
- **Leak-free point-in-time invoice payment delay prediction** with per-invoice SHAP explanations,
- **Rolling-origin operating cash flow forecasting** combined with matured-cohort receipt timing,
- **Two-stage Mixed-Integer Linear Programming (MILP)** supplier bill scheduling, and
- **A non-destructive Financial Digital Twin** for multi-factor stress testing.

The interface supports two user modes (`AppMode = 'simple' | 'research'`):
- **Simple Mode (Default):** Plain-English workflows (`Dashboard`, `Payment Predictions`, `Cash Flow Forecast`, `Payment Planner`, `What-If Simulator`, `Customers`, `Suppliers`, `Invoices`, `Transactions`, `Business Settings`) with contextual `<HelpBox>` guides and inline `<TermTooltip>` definitions.
- **Research Mode:** Unlocks `Data Science Studio`, `Multi-Dataset Compare`, `Experiments Workbench`, `Historical Analytics`, `Advanced Intelligence`, `Predictive Maintenance`, `Model Registry`, and `Review 2` rubric verification.

---

## 2. Key Features

- **Multi-Tenant Business Ledger & Auth:** Argon2id password hashing, SHA-256 hashed opaque session tokens in `HttpOnly` / `SameSite=Strict` cookies, strict `Origin` CSRF guard, CORS allowlist, per-business membership isolation, integer minor-unit arithmetic (`BigInteger`), and atomic CSV transaction import/export.
- **Strict Multi-Currency Safety:** Supports `INR` (default), `USD`, `EUR`, `GBP`, and `CAD` per business; blocks cross-currency ML model transfer and disables monetary magnitude features on unknown-currency research datasets.
- **Deterministic Synthetic Demo Generator:** Creates an isolated 365-day synthetic SME business (`50` customers, `20` suppliers, `2,000` invoices, recurring expenses, and reconciled settlements) without altering existing ledgers.
- **AI Payment Predictions & Explainability:** Issue-time classifiers and regressors with sigmoid calibration, validation gates, `ModelVersion` / `ActiveModel` registry with explicit activation and rollback, plus per-invoice and global SHAP explanations.
- **Cash Flow Forecasting:** Separates standalone operating flows from linked invoice settlements; evaluates four time-series candidates via rolling-origin validation (`7`, `14`, `30`, `60`, `90`-day horizons) across `baseline`, `expected`, `optimistic`, and `stress` scenarios.
- **Prescriptive Supplier Payment Optimization:** OR-Tools `CBC` MILP two-stage solver compared against `FIFO` and `Greedy` heuristics, with independent integer ledger verification and mandatory-only funding-gap diagnostics.
- **Financial Digital Twin:** Side-by-side baseline vs. shock simulation (`receipt_percent`, `collection_delay`, `revenue_change`, `expense_change`, `emergency_cost`, `major_delay`, `supplier_deadline_shift`) with persistent `twin_scenarios` snapshots.
- **Data Science Studio & Multi-Dataset Workbench:** Read-only EDA, cleaning audits, train-fit transforms, statistical feature selection, PCA, SHA-256 dataset deduplication, harmonized cross-dataset experiments (`E1`–`E10`), and right-censored survival analysis.
- **Advanced Analytics & Symbolic Maintenance:** K-Means customer segmentation, Isolation Forest anomaly screening, Population Stability Index (`PSI`) drift checks, a `0–100` heuristic liquidity resilience score, and `8` deterministic symbolic rules (`R1`–`R8`) over a 12-entity domain knowledge graph.

---

## 3. Technology Stack

| Layer | Technologies & Pinned Versions |
|---|---|
| **Frontend** | React `19.0.0`, React DOM `19.0.0`, TypeScript `5.8.3`, Vite `^6.4.6`, custom CSS (`frontend/src/style.css`) and inline SVG charts |
| **Backend API** | Python `3.11` (Docker), FastAPI `0.115.12`, Uvicorn `0.34.2`, Pydantic `2.11.4`, Argon2-cffi `23.1.0` |
| **Database & Migrations** | PostgreSQL `16` (`postgres:16`), SQLAlchemy `2.0.40`, psycopg `3.2.9`, Alembic `1.15.2` (migrations `0001`–`0007`) |
| **ML, Statistics & Explainability** | NumPy `2.3.5`, Pandas `2.2.3`, Scikit-learn `1.8.0`, XGBoost `3.1.3`, LightGBM `4.6.0`, SHAP `0.50.0`, Statsmodels `0.14.6`, Joblib `1.5.3` |
| **Optimization** | Google OR-Tools `9.14.6206` (`CBC` MILP solver) |
| **Testing & Containers** | Pytest `8.3.5`, HTTPX `0.28.1`, Docker Compose (`db` + `api`) |

---

## 4. System Architecture

```mermaid
flowchart TD
    UI["React 19 + TypeScript UI<br/>(Simple Mode & Research Mode)"] -->|"HTTP + HttpOnly Cookie + Origin Guard<br/>/api/v1/*"| API["FastAPI Modular Monolith<br/>(main.py & Domain Routers)"]

    API --> AUTH["Auth & Tenant Scope<br/>(shared.py: Argon2id, Sessions, Member)"]
    API --> FIN["Ledger & Analytics<br/>(finance.py, analytics_core.py, demo.py)"]
    API --> ML["Leak-Free ML & Explainability<br/>(ml_core.py, features_v2.py, validation.py, predictions.py)"]
    API --> FC["Cash Flow Forecasting<br/>(forecast_core.py, collection.py)"]
    API --> OPT["Payment Optimization<br/>(optimization_core.py: FIFO, Greedy, CBC MILP)"]
    API --> TWIN["Financial Digital Twin<br/>(twin.py: Baseline vs. Shock Scenarios)"]
    API --> MAINT["Maintenance & Symbolic Rules<br/>(maintenance.py, knowledge_core.py, advanced_core.py)"]
    API --> DS["Read-Only Data Science & Experiments<br/>(data_science_core.py, dataset_registry.py, experiments_core.py, survival_core.py)"]

    AUTH --> DB[("PostgreSQL 16<br/>Alembic 0001–0007")]
    FIN --> DB
    ML -->|"Joblib BYTEA + Metadata<br/>model_versions & active_models"| DB
    TWIN -->|"twin_scenarios"| DB
    DS -->|"dataset_registry & ml_experiments"| DB
    DS -.->|"Read-Only Mount (/datasets, /experiments)"| CSV[("Private Local CSVs &<br/>Saved Experiment JSONs")]

    ML --> FC
    FC --> OPT
    FC --> TWIN
    OPT --> TWIN
    FC --> MAINT
    OPT --> MAINT
```

---

## 5. AI & Machine Learning Implementation

1. **Leak-Free Point-in-Time Feature Engineering (`ml_core.py`, `features_v2.py`):**
   - **Schema `issue-time-v1` (10 features):** `log_amount_major`, `payment_terms_days`, `prior_invoice_count`, `prior_settled_count`, `prior_mean_delay_days`, `prior_late_fraction`, `log_prior_outstanding_major`, `relationship_days`, `issue_month_sin`, `issue_month_cos`.
   - **Schema `issue-time-v2-monetary` (35 features):** Adds rolling `30d/60d/90d/180d` delay & late-fraction windows, recent trend/streak metrics (`consecutive_late_count`, `recent_payment_trend_3`), cyclical weekday/quarter features, and customer-relative monetary ratios (`amount_vs_prior_mean_ratio`, `amount_percentile_customer_prior`, `prior_mean_amount_major`).
   - **Schema `issue-time-v2-currency-agnostic` (34 features):** Drops raw currency-scale columns and replaces scale exposure with dimensionless ratios (`outstanding_vs_prior_billed_ratio`, `settled_to_issued_ratio`) for unknown-currency or cross-dataset experiments.
   - **Temporal Guard:** Prior history strictly requires `prior_invoice.issue_date < current.issue_date` and `settlement_date < current.issue_date`. Future/unsettled rows are never assigned zero delay.

2. **Model Families & Calibration (`validation.py`, `experiments_core.py`):**
   - **In-app / External Staging (`ml_core.py`, `validation.py`):** Logistic Regression, Random Forest, XGBoost (classification + regression), and Ridge regression. Chronological partitions (`60%/20%/20%` in `ml_core`, `50%/15%/15%/20%` in `validation.py`) select classifiers by validation ROC-AUC / F1 + Brier score and regressors by validation MAE, with sigmoid probability calibration and empirical `10th/90th` percentile residual windows.
   - **Multi-Dataset Workbench (`experiments_core.py`):** Evaluates up to **7 classifiers** (Logistic Regression, Random Forest, Extra Trees, HistGradientBoosting, XGBoost, LightGBM, Soft Voting Ensemble) and **8 regressors** (Ridge, Huber Regressor, Random Forest, Extra Trees, HistGradientBoosting MSE, HistGradientBoosting MAE, XGBoost, LightGBM), persisted in `ml_experiments` without mutating operational active models.

3. **Model Governance (`predictions.py`):**
   - Server-generated Joblib bundles are stored in `model_versions` (`BYTEA`) with dependency versions, data SHA-256 fingerprint, feature schema, and validation metrics. User-supplied pickle/joblib uploads are disallowed.
   - `active_models` manages explicit per-business activation, rollback, and deactivation; staged external challengers never auto-activate and require passing the development gate and matching business currency.

4. **Explainability, Survival Analysis, Forecasting & Unsupervised Screening:**
   - **SHAP (`ml_core.py`):** `LinearExplainer` (Logistic Regression) and `TreeExplainer` (Random Forest / XGBoost) with verified raw-output additivity.
   - **Survival Analysis (`survival_core.py`):** Kaplan-Meier (`SurvfuncRight`), Cox PH (`PHReg`), and Discrete-Time Hazard evaluated via Harrell's C-index on right-censored data; automatically marked `BLOCKED` on datasets with `0` unsettled rows.
   - **Operating Cash Flow Forecasting (`forecast_core.py`):** Compares `Seasonal naive`, `Moving average`, `ARIMA(1,0,1)`, and recursive `XGBoost` over three non-overlapping 7-day rolling validation blocks (falling back to an explicitly warned mean if `< 70` days of history), paired with matured 90-day landmark invoice cohorts (`collection.py`).
   - **Customer Segmentation & Anomaly Screening (`advanced_core.py`):** Scaled K-Means (`k=1..8`, silhouette-selected) and Isolation Forest (`150` trees, `1%–20%` contamination).
   - **Knowledge Representation & Maintenance (`knowledge_core.py`, `maintenance.py`):** 12-entity / 12-relation domain graph + `8` deterministic symbolic rules (`R1`–`R8`), `PSI` feature drift (`>= 0.25` alert threshold), and a `0–100` heuristic liquidity resilience score.

---

## 6. Data Science Implementation

The read-only Data Science Studio (`backend/app/data_science_core.py`, `backend/app/dataset_registry.py`, `frontend/src/DataScience.tsx`, `frontend/src/MultiDatasetStudio.tsx`) operates in memory over local analytical CSVs with strict separation from operational PostgreSQL ledgers:

- **Cleaning & Deduplication:** Removes exact duplicate rows, excludes invalid records (`due_date < issue_date`, `amount <= 0`, `clear_date < issue_date`), drops 100%-missing columns (e.g., `area_business`), preserves missing `clear_date` as censored open invoices (never zero-imputed), and masks customer identifiers (`customer_token` / `CUST-xxxx`) in analytical previews.
- **Dataset Registry & SHA-256 Deduplication:** Computes file SHA-256 digests and normalized row signatures across registered datasets so byte-identical files (e.g., duplicate archive copies) are automatically rejected.
- **Exploratory Data Analysis (EDA):** Currency-isolated (`USD` vs. `CAD`) descriptive statistics (`mean`, `median`, `std`, `Q1`, `Q3`, `IQR`, `skewness`), monthly trends, Pearson correlation matrices, and IQR + Isolation Forest outlier screening.
- **Transformations & Feature Selection:** Train-split-only `StandardScaler`, `MinMaxScaler`, `OneHotEncoder`, `log1p` monetary transforms, cyclical `(sin, cos)` calendar encoding, ANOVA F-test, Mutual Information, Pearson `r`, Spearman `ρ`, and `PCA` cumulative variance diagnostics.

---

## 7. Optimization Algorithms

Implemented in `backend/app/optimization_core.py` and `backend/app/optimization.py`:

- **Decision Problem:** Schedule whole open supplier invoices due within horizon $H \in \{7, 14, 30, 60, 90\}$ days (`x[i, t] = 1` to pay invoice $i$ on day $t \in \{1..H\}$, or `x[i, 0] = 1` to defer).
- **Hard Constraints:** Daily closing cash must remain nonnegative ($B[t] \ge 0$, starting from $B[0] \ge 0$), accounting for standalone mandatory operating flows and configurable assumed receivable realization (`receipt_percent`, default `50%`).
- **Two-Stage CBC MILP (Google OR-Tools):**
  - **Stage 1 (Primary):** Minimizes $\sum (F(i,t) - G(i,t)) x_{i,t} + \sum \text{defer\_cost}_i x_{i,0} + \sum S[t]$, where $F$ is incremental daily late penalty (`late_bps`), $G$ is early-payment discount (`discount_bps` if paid by `discount_deadline` and `due_date`), and $S[t] = \max(0, \text{reserve} - B[t])$ penalizes reserve shortfalls.
  - **Stage 2 (Secondary Tie-Break):** When Stage 1 proves optimal, fixes the primary objective via equality constraint and minimizes priority-weighted additional late days within the shared `10`-second solver limit.
- **Heuristics & Verification:** Compares `CBC MILP` against `FIFO` (due date order) and `Greedy` (priority + overdue days + penalty/discount rates) on identical cash assumptions, independently recomputes every integer minor-unit ledger balance after solving, and reports `INFEASIBLE` with an exact `funding_gap` if even deferring all supplier bills yields negative cash.

---

## 8. Financial Digital Twin

Implemented in `backend/app/twin.py` and `frontend/src/Twin.tsx`:

- Builds a single read-only Phase 5 forecast snapshot as of the server date and evaluates **Baseline** vs. **Shock Scenario** side by side across due-date trajectories and all three schedulers (`FIFO`, `Greedy`, `CBC MILP`).
- **Supported Shock Levers:**
  - `receipt_percent` (assumed collection realization),
  - `collection_multiplier` and `collection_delay_days`,
  - `revenue_change_percent` and `expense_change_percent` (standalone operating flows),
  - `emergency_amount` on `emergency_day`,
  - `major_customer_delay_days` (targets the largest customer by outstanding principal),
  - `supplier_deadline_shift_days` (hypothetical supplier term shifts).
- **Persistence:** Named scenario snapshots can be saved (`twin_scenarios`, migration `0005`), reloaded without recomputation, renamed, compared, exported as JSON, and deleted without modifying any live customer, supplier, invoice, or ledger row.

---

## 9. Project Directory Structure

```text
cashpilot-ai/
├── .env.example                    # Template for required POSTGRES_PASSWORD & optional overrides
├── .gitignore                      # Excludes .env, datasets, backups, venvs, caches, and ML binaries
├── docker-compose.yml              # PostgreSQL 16 (db) + FastAPI (api) services
├── start-cashpilot.ps1             # Safe Windows startup script (preserves pgdata volume)
├── stop-cashpilot.ps1              # Safe Windows shutdown script (docker compose stop)
├── backend/
│   ├── Dockerfile                  # Python 3.11-slim + libgomp1 + Alembic upgrade + Uvicorn
│   ├── requirements.txt            # Pinned Python dependencies
│   ├── alembic.ini                 # Alembic configuration
│   ├── app/
│   │   ├── main.py                 # FastAPI app, CORS, origin guard, auth & business routes
│   │   ├── shared.py               # SQLAlchemy Base, auth/session models, database_url()
│   │   ├── finance.py              # Parties, invoices, ledger entries, CSV import/export
│   │   ├── demo.py                 # Deterministic synthetic 365-day SME demo generator
│   │   ├── collection.py           # Matured 90-day landmark & fallback collection weights
│   │   ├── ml_core.py              # Issue-time v1 features, training, inference, SHAP
│   │   ├── features_v2.py          # Point-in-time v2 monetary & currency-agnostic features
│   │   ├── predictions.py          # ModelVersion / ActiveModel registry & /ml endpoints
│   │   ├── validation.py           # Chronological benchmarking, calibration & dev gates
│   │   ├── dataset_registry.py     # Dataset catalog, SHA-256 deduplication, harmonization
│   │   ├── data_science_core.py    # Read-only EDA, cleaning, transforms, selection, PCA
│   │   ├── data_science.py         # Data Science Studio & registry API routes
│   │   ├── experiments_core.py     # E1–E10 multi-dataset experiment engine
│   │   ├── experiments.py          # Background experiment runner & /experiments endpoints
│   │   ├── survival_core.py        # Kaplan-Meier, Cox PH, Discrete-Time Hazard
│   │   ├── forecast_core.py        # Rolling time-series selection & 4-scenario projections
│   │   ├── forecasting.py          # /forecast endpoint
│   │   ├── optimization_core.py    # Two-stage OR-Tools CBC MILP, FIFO & Greedy solvers
│   │   ├── optimization.py         # /optimization endpoints
│   │   ├── twin.py                 # Financial Digital Twin simulation & twin_scenarios API
│   │   ├── analytics_core.py / analytics.py   # Historical cash flow, aging & stats
│   │   ├── advanced_core.py / advanced.py     # K-Means clustering & Isolation Forest
│   │   ├── knowledge_core.py       # 12-entity knowledge graph & R1–R8 symbolic rules
│   │   ├── maintenance.py          # Health resilience score, PSI drift & benchmark API
│   │   └── review.py               # Review 2 academic rubric & knowledge summary API
│   ├── migrations/versions/        # Sequential Alembic revisions (0001 through 0007)
│   ├── scripts/                    # CLI demos, benchmarks, import check, external runner
│   └── tests/                      # Isolated pytest suite (SQLite in-memory fixtures)
├── frontend/
│   ├── package.json                # React 19, TypeScript 5.8, Vite 6
│   ├── package-lock.json
│   ├── tsconfig.json
│   └── src/                        # UI screens, Simple/Research shell, custom CSS & SVG charts
├── datasets/
│   └── README.md                   # Local-only raw dataset instructions (CSVs ignored by Git)
├── sample-data/                    # Safe synthetic sample CSVs and validation template
├── experiments/                    # Reproducible JSON/CSV/PNG outputs from controlled runs
└── docs/                           # Codebase map, runbook, project guide & presentation guide
```

---

## 10. Installation Prerequisites

- **Docker Desktop** (with Linux containers / Engine running) for PostgreSQL 16 and the Python 3.11 FastAPI container.
- **Node.js & npm** (verified with Node `v24.13.0` / npm `11.6.2`; any modern LTS Node 20+ compatible with Vite 6 works) for building and running the React/Vite frontend.
- **PowerShell** (Windows) or a standard shell for running Docker Compose and Vite.
- *(Optional, for running backend scripts outside Docker)* **Python 3.11+** with `backend/requirements.txt` installed in a virtual environment.

---

## 11. Docker Setup Instructions

### Quick Start (Windows PowerShell)

1. Create `.env` from `.env.example` and set a strong `POSTGRES_PASSWORD`.
2. Start the backend (`db` + `api`) and frontend (`Vite` on port `5173`):
   ```powershell
   .\start-cashpilot.ps1
   ```
   Pass `-Rebuild` if you modified `backend/Dockerfile` or `backend/requirements.txt`:
   ```powershell
   .\start-cashpilot.ps1 -Rebuild
   ```
3. Access the application:
   - **Web UI:** `http://localhost:5173`
   - **Swagger API Docs:** `http://127.0.0.1:8000/docs`
   - **Health Check:** `http://127.0.0.1:8000/health`
4. Stop safely without deleting the `pgdata` PostgreSQL volume:
   ```powershell
   .\stop-cashpilot.ps1
   ```

### Manual Docker Compose Setup (Cross-Platform)

```bash
cp .env.example .env
# Edit .env and set POSTGRES_PASSWORD=<long-random-password>

docker compose up --build -d
docker compose exec api alembic current   # Expected: 0007 (head)

cd frontend
npm install
npm run dev
```

> **Important:** Never run `docker compose down -v` in routine usage; `-v` deletes the `pgdata` volume containing all businesses, ledger entries, and stored ML model versions.

---

## 12. Environment Configuration

Copy `.env.example` to `.env` in the repository root. `.env` is ignored by Git and must never be committed.

| Variable | Required | Default (`docker-compose.yml`) | Purpose |
|---|---|---|---|
| `POSTGRES_PASSWORD` | **Yes** | *(none — Compose fails if unset)* | Password for PostgreSQL user `cashpilot` (`db` and `api` containers). Retain the same password across restarts of an initialized `pgdata` volume. |
| `FRONTEND_ORIGIN` | No | `http://localhost:5173` | Allowed CORS origin and CSRF `Origin` header check. |
| `COOKIE_SECURE` | No | `false` | Set to `true` only when serving behind HTTPS. |
| `DATABASE_URL` | Only outside Docker | *(built from `POSTGRES_PASSWORD`)* | PostgreSQL connection URL (`postgresql+psycopg://...`) when running backend CLI scripts or Alembic directly on the host without `POSTGRES_PASSWORD` set. |

---

## 13. Dataset Setup & Model Training Instructions

### Private / External Analytical Datasets (Excluded from Git)

Raw external datasets are **not** distributed in this repository due to unverified redistribution and commercial licensing rights. Without those files, all operational features, synthetic demo workflows, and unit tests still work; only the Data Science Studio and cross-dataset external benchmarks require placing CSVs locally under `datasets/` (which is mounted read-only into `/datasets` by `docker-compose.yml`):

| Dataset Key | Expected Local Path (Ignored by Git) | Notes |
|---|---|---|
| `dataset_project` | `datasets/dataset_project.csv` | Commercial B2B invoice export (`50,000` raw rows, `USD`/`CAD`, origin/license unverified) |
| `ibm_accounts_receivable` | `datasets/external/ibm_accounts_receivable.csv` | IBM Watson AR sample (`2,466` rows, `UNKNOWN` currency, synthetic/educational sample) |
| `b2b_invoice_payment` | `datasets/external/b2b_invoice_payment.csv` | External B2B clearing extract (`45,839` rows, `UNKNOWN` currency, license unverified) |

### Training Models

1. **In-App Synthetic or Business History Training:**
   - Sign in, click **Create demo business** (or create a business with sufficient matured invoices), open **AI Predictions** (or **Maintenance** / **Model Registry**), and trigger training. Models are persisted in PostgreSQL (`model_versions`).
2. **External Single-Currency Candidate Staging (CLI):**
   - Create a matching-currency (`USD` or `CAD`) test business in the UI, note its `business_id` from **Model Registry**, and run:
     ```bash
     docker compose exec api python -u -m scripts.evaluate_supplied /datasets/dataset_project.csv --currency USD --business-id <ID> --output /tmp/usd-candidate-results.json
     ```
   - Staged external models do **not** auto-activate; inspect the development gate and activate explicitly in **Model Registry**. See [EXTERNAL_MODEL_GUIDE.md](EXTERNAL_MODEL_GUIDE.md).
3. **Reproducing Multi-Dataset & Synthetic Benchmarks (Isolated SQLite / In-Memory):**
   ```bash
   docker compose exec api python -m scripts.train_demo --output /tmp/phase4-metrics.json --end 2026-11-27
   docker compose exec api python -m scripts.forecast_demo --output /tmp/phase5-forecast.json
   docker compose exec api python -m scripts.optimization_demo
   docker compose exec api python -m scripts.evaluate_advanced
   docker compose exec api python -m scripts.evaluate_validation --output /tmp/phase9-results.json
   docker compose exec api python -m scripts.run_multi_dataset_experiments --output /tmp/multi-dataset-results.json
   ```

---

## 14. Automated Testing Instructions

Backend tests use **isolated in-memory SQLite fixtures** (`app.dependency_overrides[db]`) and synthetic temporary CSVs—they never modify your operational PostgreSQL database.

```bash
# 1. Backend automated tests (inside Docker API container, includes OR-Tools CBC)
docker compose exec api python -m pytest -v

# 2. Backend Python module import checks
docker compose exec api python -m scripts.check_imports

# 3. Alembic migration consistency check
docker compose exec api alembic current
docker compose exec api alembic heads

# 4. Frontend TypeScript type-check & production Vite build (from frontend/)
cd frontend
npm ci
npm run build
```

*(Note: `npm run build` runs `tsc --noEmit && vite build`.)*

---

## 15. Verified Experimental Results

All metrics below are directly read from the saved JSON artifacts in [`experiments/`](experiments/) (generated with fixed `seed = 42`). Synthetic benchmarks and unverified external datasets do **not** represent production accuracy guarantees.

### A. Multi-Dataset ML & Survival Benchmarks ([`experiments/multi-dataset/results.json`](experiments/multi-dataset/results.json))

| Code | Experiment Scope | Schema (Features) | Selected Classifier | ROC-AUC | F1 | Brier | Selected Regressor | MAE (days) |
|---|---|---|---|---|---|---|---|---|
| `E1-USD` | Dataset A (`USD`) baseline | `issue-time-v1` (`10`) | Soft Voting Ensemble | `0.7672` | `0.6142` | `0.1832` | HistGradientBoosting (MAE) | `3.4615` |
| `E1-CAD` | Dataset A (`CAD`) baseline | `issue-time-v1` (`10`) | Soft Voting Ensemble | `0.9434` | `0.9023` | `0.0999` | Random Forest | `4.3644` |
| `E2` | IBM AR only (`2,466` rows) | `issue-time-v2-currency-agnostic` (`34`) | Extra Trees | `0.8503` | `0.6520` | `0.1385` | XGBoost | `6.2403` |
| `E3` | B2B Payment only (`45,839` rows) | `issue-time-v2-currency-agnostic` (`34`) | Logistic Regression (Balanced) | `0.5675` | `0.3094` | `0.2449` | HistGradientBoosting (MAE) | `3.1006` |
| `E4` | Dataset A + IBM harmonized | `issue-time-v2-currency-agnostic` (`34`) | Random Forest | `0.8460` | `0.6864` | `0.1482` | HistGradientBoosting (MAE) | `4.1757` |
| `E5` | Dataset A + B2B harmonized | `issue-time-v2-currency-agnostic` (`34`) | Soft Voting Ensemble | `0.6215` | `0.5443` | `0.2442` | Huber Regressor | `3.2261` |
| `E6` | Pooled A + B + C | `issue-time-v2-currency-agnostic` (`34`) | Soft Voting Ensemble | `0.6332` | `0.5388` | `0.2418` | Huber Regressor | `3.0241` |
| `E7-IBM` | Leave-One-Dataset-Out (Train A+C -> Test IBM) | `issue-time-v2-currency-agnostic` (`34`) | Soft Voting Ensemble | `0.8446` | `0.6972` | `0.1566` | Huber Regressor | `7.2521` |
| `E7-B2B` | Leave-One-Dataset-Out (Train A+B -> Test B2B) | `issue-time-v2-currency-agnostic` (`34`) | Random Forest | `0.6500` | `0.6990` | `0.2405` | HistGradientBoosting (MAE) | `4.1640` |
| `E7-A` | Leave-One-Dataset-Out (Train B+C -> Test Dataset A) | `issue-time-v2-currency-agnostic` (`34`) | Logistic Regression | `0.6250` | `0.5645` | `0.2393` | Huber Regressor | `6.0774` |
| `E8-USD` | Dataset A (`USD`) v2 monetary | `issue-time-v2-monetary` (`35`) | Random Forest | `0.8314` | `0.6855` | `0.1533` | HistGradientBoosting (MAE) | `3.4718` |
| `E8-CAD` | Dataset A (`CAD`) v2 monetary | `issue-time-v2-monetary` (`35`) | Soft Voting Ensemble | `0.9010` | `0.8950` | `0.1143` | HistGradientBoosting (MAE) | `4.4090` |
| `E9-Abl` | `E8-USD` without `relationship_days` | `issue-time-v2-monetary` (`34`) | Random Forest | `0.8288` | `0.6632` | `0.1543` | HistGradientBoosting (MAE) | `3.4555` |
| `E9-Win` | `E8-USD` keeping only `30d` & `90d` windows | `issue-time-v2-monetary` (`31`) | Random Forest | `0.8281` | `0.6667` | `0.1547` | HistGradientBoosting (MAE) | `3.4331` |

- **Survival Analysis (`E10`):**
  - **Dataset A (`USD`, `44,884` rows, `22.73%` right-censored):** Discrete-time survival test C-index `0.5201`; mean predicted settled within 30 days `0.9210`.
  - **Dataset A (`CAD`, `3,818` rows, `22.42%` right-censored):** Discrete-time survival test C-index `0.6373`; mean predicted settled within 30 days `0.9275`.
  - **IBM AR & B2B Payment:** Explicitly reported as `BLOCKED` (`0%` right-censored; `0` open invoices to verify censoring semantics).

### B. Synthetic & Supplied Candidate Benchmarks

- **Phase 9 Synthetic Benchmark ([`experiments/phase9-synthetic/results.json`](experiments/phase9-synthetic/results.json), `88` held-out test rows):** Random Forest (`min_samples_leaf=5`) achieved ROC-AUC `0.7624`, F1 `0.7160`, Brier `0.1984` (vs. constant/majority baseline F1 `0.6462`); XGBoost (`max_depth=4`) regressor achieved MAE `11.9650` days (vs. due-date `12.4091`d and historical-delay `12.2273`d).
- **Supplied CAD Candidate Recheck ([`experiments/phase9-supplied/cad-candidate-recheck.json`](experiments/phase9-supplied/cad-candidate-recheck.json), `149` held-out test rows):** XGBoost (`max_depth=2`, `ablation=True`) achieved ROC-AUC `0.9257`, F1 `0.8416`, Brier `0.1144` (always-late baseline F1 `0.8669` was higher); Random Forest regressor MAE `4.2663` days (vs. due-date `7.1477`d, but worse than historical-delay baseline `3.6838`d).
- **Controlled Phase 8 Clustering & Anomaly Demo ([`experiments/phase8-controlled/results.json`](experiments/phase8-controlled/results.json)):** On `60` deliberately separated synthetic customers (`k=3`, silhouette `0.9953`, ARI `1.0`) and `200` synthetic transactions with `10` extreme injected anomalies (`precision=1.0`, `recall=1.0`, `f1=1.0`). Explicitly an easy in-sample sanity check, not real-world fraud detection accuracy.

---

## 16. Project Limitations

1. **Dataset Provenance & Licensing:** The external CSVs (`dataset_project.csv`, `ibm_accounts_receivable.csv`, `b2b_invoice_payment.csv`) lack verified commercial redistribution rights and field-level accounting verification (`posting_date`/`clear_date` semantics). They are excluded from Git and cannot support production claims.
2. **Baseline & Transfer Gaps:** ML models do not uniformly beat simple heuristics across all cohorts (e.g., Phase 4 synthetic regression trailed the due-date baseline; CAD held-out regression MAE `4.2663`d trailed historical customer mean delay `3.6838`d; CAD always-late F1 `0.8669` exceeded model F1 `0.8416`; B2B `E3` AUC `0.5675` reflects clearing-window distribution shift). Currency-matched models do not guarantee cross-business transferability.
3. **Censoring & Issue-Time Scope:** Operational classifiers/regressors train on matured settled invoices (excluding recent unsettled cases); expired-date forecasts fall back to pooled landmark cohorts (`collection.py`) or conservative policy assumptions (`10%/25%/50%` and `80%` window spreads) rather than an active survival model.
4. **Optimization & Twin Simplifications:** Daily (not intraday) cash resolution; whole-invoice binary payment decisions (no partial-payment scheduling, credit lines/borrowing, or unissued future invoices); `receipt_percent` and shock scenarios are deterministic sensitivity assumptions, not calibrated stochastic cash intervals.
5. **Runtime & Security Scope (Development Prototype):** Expensive training/optimization/simulation endpoints run synchronously under business row locks without a distributed task queue or API rate limiter. Default local Docker config uses `COOKIE_SECURE=false` over `http://localhost:5173`; production deployment requires HTTPS, `COOKIE_SECURE=true`, rate limiting, and independent security/penetration testing.
6. **In-Memory Read Scale:** Analytical, forecasting, and optimization paths load business records into memory rather than using paginated SQL aggregations.
