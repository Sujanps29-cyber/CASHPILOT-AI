# CashPilot AI — Codebase Map

A beginner-friendly roadmap of every major file in `cashpilot-ai`, organized by layer and how a user click travels from the browser to PostgreSQL and back.

---

## 1. Repository Layout

```text
cashpilot-ai/
├── docker-compose.yml            # PostgreSQL 16 (`db`) + FastAPI (`api`) containers
├── start-cashpilot.ps1           # Safe one-command startup script
├── stop-cashpilot.ps1            # Safe shutdown script (keeps `pgdata` volume)
├── datasets/
│   ├── dataset_project.csv       # Dataset A: Original 50,000-row AR dataset (USD/CAD)
│   └── external/
│       ├── ibm_accounts_receivable.csv   # Dataset B: IBM AR (2,466 rows)
│       └── b2b_invoice_payment.csv       # Dataset C: B2B Payment (45,839 rows)
├── experiments/
│   └── multi-dataset/results.json        # Saved results for E1-E10 experiments
├── docs/                         # Student manuals & presentation guide
├── backend/
│   ├── app/                      # FastAPI routes, ML, forecasting, optimization
│   ├── migrations/versions/      # Alembic database schema revisions (0001..0007)
│   ├── scripts/                  # CLI benchmark, dataset & demo utilities
│   └── tests/                    # Automated pytest suite
└── frontend/
    └── src/                      # React + TypeScript UI screens & components
```

---

## 2. Where Should a Student Start Reading?

If you are reading this codebase for the first time, read in this order:

1. [`docker-compose.yml`](../docker-compose.yml) — see how PostgreSQL and FastAPI start together.
2. [`backend/app/main.py`](../backend/app/main.py) — see every API router registered under `/api/v1`.
3. [`frontend/src/main.tsx`](../frontend/src/main.tsx) & [`frontend/src/components/AppShell.tsx`](../frontend/src/components/AppShell.tsx) — see how login, business selection, light/dark themes, and Simple vs Research navigation work.
4. [`frontend/src/Finance.tsx`](../frontend/src/Finance.tsx) — the central workspace hub rendering Dashboard, business ledgers, and AI tabs.
5. [`backend/app/predictions.py`](../backend/app/predictions.py) & [`backend/app/ml_core.py`](../backend/app/ml_core.py) — how AI predicts invoice payment delays.

---

## 3. Complete Backend Module Map (`backend/app/`)

| File | Purpose | Key Functions / Classes |
|---|---|---|
| `main.py` | FastAPI app startup, CORS, security headers, router registration | `app`, `/api/v1/health` |
| `shared.py` | Database session, cookie session auth, `User`, `Business`, `Member` models | `db()`, `current()`, `User`, `Business` |
| `finance.py` | Customers/suppliers (`Party`), `Invoice`, `LedgerEntry`, business CRUD, `/finance` summary | `Party`, `Invoice`, `LedgerEntry` |
| `demo.py` | Deterministic synthetic demo business generator (`POST /business/demo`) | `create_demo()` |
| `collection.py` | Contractual payment collection weights & customer delay profiles | `remaining_profile()`, `profile_dates()` |
| `ml_core.py` | Core v1 10-feature builder, chronological split, Logistic/RF/XGBoost training & SHAP | `prepare()`, `partition()`, `train()`, `infer()`, `explain()`, `global_shap()` |
| `features_v2.py` | Point-in-time v2 feature engineering (26 currency-agnostic + 9 monetary = 35 features) | `compute_point_in_time_features()` |
| `predictions.py` | ML API routes, `ModelVersion` / `ActiveModel`, v2 staging, predictions & explanations | `ModelVersion`, `ActiveModel`, `persist_model()`, `activate_version()` |
| `validation.py` | Chronological candidate benchmarking and calibration gates | `cohorts()`, `candidates()`, `regressors()`, `benchmark()` |
| `dataset_registry.py` | Dataset registration, SHA-256 deduplication, quality checks, harmonization (A, B, C) | `DatasetRecord`, `DatasetAudit`, `load_harmonized_dataset()` |
| `survival_core.py` | Right-censored survival analysis (Kaplan-Meier, Cox PH, Discrete-Time Hazard) | `run_survival_experiment()` |
| `experiments_core.py` | Multi-dataset experiment runner (`E1`–`E10`), 7 classifiers, 8 regressors | `EXPERIMENT_CATALOG`, `run_benchmark_on_splits()` |
| `experiments.py` | Experiment persistence (`ExperimentRun`) & background runner API `/api/v1/experiments` | `ExperimentRun`, `start_experiment()` |
| `forecast_core.py` | Rolling daily operating-flow modeling (`Holt-Winters`, `Seasonal`, `Ridge`) & 4 scenarios | `forecast()` |
| `forecasting.py` | Forecast API endpoint `GET /api/v1/business/{id}/forecast` | `get_forecast()` |
| `optimization_core.py` | OR-Tools CBC MILP, Greedy, and FIFO supplier payment scheduling solvers | `optimize()` |
| `optimization.py` | Optimization API `POST /optimization/run` and terms update `PATCH /optimization/terms/{id}` | `run_optimization()` |
| `twin.py` | Digital Twin stress simulator, saved snapshots, baseline vs scenario comparisons | `TwinScenario`, `simulate()` |
| `maintenance.py` | Financial health score (`0–100`), early reserve warnings, PSI feature drift check | `health()`, `drift()` |
| `knowledge_core.py` | Symbolic rule engine (`R1`–`R8`) turning cash metrics into actionable human rules | `reason()` |
| `analytics_core.py` & `analytics.py` | Historical cash inflows/outflows, aging buckets, customer payment habits, quality stats | `analyze()` |
| `advanced_core.py` & `advanced.py` | K-Means customer clustering + Isolation Forest transaction anomaly detection | `segment()`, `anomalies()` |
| `data_science_core.py` & `data_science.py` | Data Science Studio EDA, cleaning, transformation, feature selection, PCA, dataset comparison | `overview()`, `cleaning()`, `eda()`, `pca()` |
| `review.py` | Review 2 academic rubric coverage matrix, 11-stage pipeline summary & algorithm inventory | `review_summary()` |

---

## 4. Complete Frontend Component Map (`frontend/src/`)

| File | Mode Availability | What It Renders |
|---|---|---|
| `main.tsx` | Always | Auth check, sidebar/header shell, business switcher, Simple/Research mode state |
| `types.ts` | Shared types | `User`, `Business`, `AppMode` (`'simple' \| 'research'`), `TabId` |
| `api.ts` | Shared helper | Fetch wrapper (`api`) handling credentials, CSRF headers, and JSON errors |
| `components/AppShell.tsx` | Always | Top header (theme & mode switcher), collapsible workspace navigation sidebar |
| `components/AuthView.tsx` | Logged out | Sign-in / Register screen |
| `components/BusinessSetupForm.tsx` | Setup / Settings | Create business & configure currency (`USD`/`CAD`/`INR`) and safety reserve |
| `components/ui.tsx` | Shared UI | `Card`, `MetricCard`, `PageHeader`, `Badge`, `Banner`, `HelpBox`, `TermTooltip`, `Pagination` |
| `Finance.tsx` | Always | **Simple Mode**: Dashboard (4 questions), Customers, Suppliers, Invoices, Transactions, Business Settings; routes to AI views |
| `Predictions.tsx` | Simple + Research | Plain-English **Payment Predictions** table + SHAP reasons + Research benchmark/feature tabs |
| `Forecast.tsx` | Simple + Research | **Cash Flow Forecast** chart, reserve breach warnings, scenario selector + Research operating model table |
| `Optimization.tsx` | Simple + Research | **Payment Planner** summary + CBC MILP recommended bill dates + Research FIFO/Greedy/MILP benchmark |
| `Twin.tsx` | Simple + Research | **What-If Simulator** presets, sliders, Normal vs Simulated comparison + saved snapshots |
| `DataScience.tsx` | Research Mode | Data Science Studio (Overview, EDA, Cleaning, Transforms, Selection, PCA, Findings, Multi-Dataset Studio) |
| `MultiDatasetStudio.tsx` | Research Mode | Persistent dataset registry, SHA-256 audit, A vs B vs C comparison |
| `ExperimentsWorkbench.tsx` | Research Mode | Launch/inspect `E1`–`E10` cross-dataset ML & survival experiments |
| `Analytics.tsx` | Research Mode | Historical cash flow breakdowns, customer payment scores, aging |
| `Advanced.tsx` | Research Mode | K-Means customer risk clusters + Isolation Forest transaction anomaly alerts |
| `Maintenance.tsx` | Research Mode | Financial health score, rule reasoning, PSI drift, candidate benchmarking |
| `ModelRegistry.tsx` | Research Mode | View stored model versions (`USD v6`, `CAD v7`, v2 challengers), train, manually activate/rollback |
| `Review2.tsx` | Research Mode | Academic Review 2 rubric coverage & 11-stage ML pipeline overview |
| `utils/mode.ts` | Shared hook | `useAppMode()` reading/saving `'simple'` (default) or `'research'` in `localStorage` |
| `utils/theme.ts` | Shared hook | Light/Dark theme persistence |
| `style.css` | Styling | Warm-amber / mint palette, cards, responsive layout (1366×768 compatible) |

---

## 5. How a User Action Flows End to End

Example: **"When I click `Generate forecast` in Cash Flow Forecast, what happens?"**

1. **Browser (`Forecast.tsx`)**: User selects a 30-day horizon and clicks `Generate forecast`.
2. **HTTP Request (`api.ts`)**: Sends `GET /api/v1/business/{id}/forecast?horizon=30` with session cookie to FastAPI on port `8000`.
3. **API Router (`forecasting.py`)**: Verifies the user is logged in and belongs to `business_id` (`current()` in `shared.py`), loads open invoices, ledger transactions, and the active `ModelVersion` (`ActiveModel` in `predictions.py`) from PostgreSQL via SQLAlchemy.
4. **Business + ML Logic (`forecast_core.py` & `ml_core.py`)**:
   - Fits rolling daily operating inflow/outflow models (`Seasonal`, `Holt-Winters`, `Ridge`) on standalone ledger transactions.
   - Uses active ML invoice delay probabilities (`_infer_v2` / `ml_core.infer`) or contractual due dates when no compatible model is active.
   - Simulates 4 scenarios (`baseline`, `expected`, `optimistic`, `stress`) across every day in the horizon.
5. **Database Read Only**: Nothing is written to ledger tables.
6. **JSON Response -> React State -> SVG & Metric Cards**: React renders projected closing cash, minimum balance, safety reserve alerts, and the scenario chart.
