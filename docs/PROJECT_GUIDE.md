# CashPilot AI — Complete Project Guide (25 Chapters)

Welcome to **CashPilot AI**! This guide is written so an undergraduate Computer Science student can understand every layer of the system—from financial business logic and React screens to Python APIs, PostgreSQL migrations, leak-free Machine Learning, SHAP explainability, and OR-Tools optimization.

---

## Chapter 1: Problem Statement & Core Objective

Small and medium businesses often know their total profit on paper yet still run short of cash because **customers pay invoices late** while **supplier bills and rent come due earlier**.

CashPilot AI solves this problem by revolving around one clear objective:

> **CashPilot AI is an AI-powered web application that predicts customer payment delays, forecasts future business cash flow, recommends supplier payment schedules, and simulates unexpected financial problems.**

Everything in the app answers **five plain questions**:
1. **How much money does my business currently have?** -> Dashboard ([`Finance.tsx`](../frontend/src/Finance.tsx))
2. **When will my customers pay me?** -> Payment Predictions ([`Predictions.tsx`](../frontend/src/Predictions.tsx), [`predictions.py`](../backend/app/predictions.py))
3. **Will my business run out of money?** -> Cash Flow Forecast ([`Forecast.tsx`](../frontend/src/Forecast.tsx), [`forecast_core.py`](../backend/app/forecast_core.py))
4. **Which supplier bills should I pay first?** -> Payment Planner ([`Optimization.tsx`](../frontend/src/Optimization.tsx), [`optimization_core.py`](../backend/app/optimization_core.py))
5. **What happens if something unexpected occurs?** -> What-If Simulator ([`Twin.tsx`](../frontend/src/Twin.tsx), [`twin.py`](../backend/app/twin.py))

---

## Chapter 2: High-Level System Architecture

CashPilot AI uses a clean, maintainable 4-layer architecture without unnecessary enterprise complexity:

```text
React + TypeScript + Vite Frontend (http://localhost:5173)
                 │   HTTP + Cookie Session Auth (/api/v1/...)
                 ▼
         FastAPI Backend (http://127.0.0.1:8000)
                 │
   ┌─────────────┴──────────────────────────────┐
   ▼                                            ▼
Financial & ML Engine                     PostgreSQL 16 (`db`)
- ml_core.py / features_v2.py             - User, Business, Party, Invoice
- forecast_core.py                        - LedgerEntry, ModelVersion, ActiveModel
- optimization_core.py (CBC MILP)         - DatasetRecord, ExperimentRun, TwinScenario
- data_science_core.py / review.py
```

- **Frontend (`frontend/src/`)**: Renders Simple Mode (daily business decisions) and Research Mode (data science & evaluation tools). Does not contain database credentials.
- **Backend (`backend/app/`)**: Enforces authentication, user-business authorization (`shared.py`), validation, ML training/inference, forecasting, optimization, and DB persistence.
- **Database (`PostgreSQL 16`)**: Stores all operational accounts, invoices, cash movements, model versions, experiment runs, and dataset audit metadata via SQLAlchemy + Alembic (`0001`–`0007`).

---

## Chapter 3: Technology Stack Explained

- **Frontend**: `React 19`, `TypeScript 5.8`, `Vite 6.3`, custom CSS (`style.css` with Warm Amber `#FF9F1C` and Mint `#2EC4B6` palettes plus Light/Dark themes). No bloated UI framework hides how layouts work.
- **Backend**: `Python`, `FastAPI`, `SQLAlchemy`, `Alembic`.
- **Database**: `PostgreSQL 16` persisted in Docker volume `pgdata`.
- **Machine Learning**: `Pandas`, `NumPy`, `Scikit-learn`, `XGBoost`, `LightGBM`, `SHAP`.
- **Optimization**: `OR-Tools` (`CBC MILP` mixed-integer linear programming solver).
- **Containerization**: `Docker Compose` (`docker-compose.yml` running `db` and `api`).

---

## Chapter 4: Money Representation & Multi-Currency Safety

A classic software bug in finance apps is floating-point rounding error (e.g., `0.1 + 0.2 = 0.30000000000000004`).

- **Rule in CashPilot AI**: All database and API money values are stored as **integers in minor units** (cents/paise, e.g., `$1,250.00` = `125000`).
- **Formatting**: [`format.ts`](../frontend/src/utils/format.ts) formats integer minor units for display (`formatMoney(amount, currency)`).
- **ML Rule**: Models **never mix incompatible currencies** silently:
  - Businesses store an explicit currency (`USD`, `CAD`, `INR`).
  - A `USD` model (`USD v6`) is blocked from predicting on a `CAD` or `INR` business (`compatible()` in [`predictions.py`](../backend/app/predictions.py)).
  - External datasets with `UNKNOWN` currency (`IBM AR`, `B2B Payment`) are restricted to **currency-agnostic features** (`issue-time-v2-currency-agnostic`) in experiments.

---

## Chapter 5: Authentication & Multi-Business Isolation

Implemented in [`shared.py`](../backend/app/shared.py) and [`AuthView.tsx`](../frontend/src/components/AuthView.tsx):

- **Cookie Sessions (`LoginSession`)**: Users register or sign in with hashed passwords and receive an HTTP session cookie (`HttpOnly`, CSRF/Origin checked on state changes).
- **Ownership (`Member`)**: Every business has an owner/member link. Every `/api/v1/business/{business_id}/...` route calls `current()` and verifies membership; another user receives `404` or `401`.
- **Demo Business (`demo.py`)**: A student can click **Create demo business** to generate deterministic realistic customers, suppliers, historical transactions, and open invoices so every AI tab has meaningful data immediately.

---

## Chapter 6: Database Schema & Alembic Migrations

Schema history lives sequentially in `backend/migrations/versions/`:

| Migration | Purpose |
|---|---|
| `0001_foundation.py` | `users`, `login_sessions`, `businesses`, `members` |
| `0002_finance.py` | `parties` (customers/suppliers), `invoices`, `ledger_entries` |
| `0003_ml.py` | `model_versions` (artifacts, schema version, validation metrics) |
| `0004_optimization.py` | Contractual `late_bps`, `discount_bps`, `discount_deadline` on invoices |
| `0005_twin.py` | `twin_scenarios` for saving What-If stress snapshots |
| `0006_active_models.py` | `active_models` registry mapping business/currency to champion model version |
| `0007_multi_dataset_ml.py` | `dataset_registry` and `experiment_runs` tables + `experiment_metadata` on models |

Always upgrade schemas cleanly with `alembic upgrade head` rather than dropping tables.

---

## Chapter 7: Financial Data Model (`Party`, `Invoice`, `LedgerEntry`)

Defined in [`finance.py`](../backend/app/finance.py):

- **Party**: Represents either a `'customer'` (pays you money) or a `'supplier'` (you pay them).
- **Invoice**: Has `kind` (`customer` or `supplier`), `reference`, `issue_date`, `due_date`, integer `amount`, plus optional `late_bps`, `discount_bps`, `discount_deadline`.
- **LedgerEntry**: Every actual cash movement (`direction` = `'inflow'` or `'outflow'`, `day`, `amount`, optional `invoice_id`).
- **Why this matters**: An invoice's `outstanding` balance is calculated dynamically as `invoice.amount - sum(linked LedgerEntry payments)`—never guessed.
- **Current cash (`cash`)**: Equal to `opening_balance + total_inflows - total_outflows`.

---

## Chapter 8: Two User Modes — Simple Mode vs Research Mode

CashPilot AI separates everyday business simplicity from academic research tools using `AppMode = 'simple' | 'research'` ([`utils/mode.ts`](../frontend/src/utils/mode.ts) & [`AppShell.tsx`](../frontend/src/components/AppShell.tsx)):

- **Simple Mode (Default)**:
  - Sidebar shows only: **Dashboard**, **Payment Predictions**, **Cash Flow Forecast**, **Payment Planner**, **What-If Simulator**, **Customers**, **Suppliers**, **Invoices**, **Transactions**, and **Business Settings**.
  - Every AI screen includes a collapsible **What does this do?** `<HelpBox>` and inline `?` `<TermTooltip>` popovers explaining concepts like *Receivables*, *ROC-AUC*, *MAE*, *SHAP*, and *CBC MILP*.
- **Research Mode**:
  - Unlocks **Data Science Studio**, **Multi-Dataset Compare**, **Experiments Workbench**, **Historical Analytics**, **Advanced Intelligence**, **Predictive Maintenance**, **Model Registry**, and **Review 2** coverage—without deleting or weakening any research feature.

---

## Chapter 9: Datasets Integrated into CashPilot AI

Three distinct datasets exist in `datasets/` (audit verified by SHA-256 in [`dataset_registry.py`](../backend/app/dataset_registry.py)):

1. **Dataset A — Existing Project Invoice Dataset** (`datasets/dataset_project.csv`)
   - SHA-256: `3409441a8ecc48438a0fd42421ce3230d95305f7afcefb732bf232a948b6cf88`
   - **50,000 raw rows** / 19 columns -> **48,702 usable rows** (**44,884 USD**, **3,818 CAD**), **1,424 customers**, **39,048 settled** & **9,654 open unsettled** invoices (`2018-12-30` to `2020-05-22`).
   - Removed **1,161 exact row duplicates** and **137 due-before-issue** anomalies.
2. **Dataset B — IBM Accounts Receivable** (`datasets/external/ibm_accounts_receivable.csv`)
   - SHA-256: `651bc4225708bf33148a0e177c9221afdf697d3a4de10333725a4af3dd022fcf`
   - **2,466 rows**, 12 columns, 100 customers, `UNKNOWN` currency, all settled (`2012`–`2013` extract).
   - **Critical Fix**: Raw `DaysLate` clipped early payments to `0`. Harmonizer computes exact `SettledDate - DueDate`, restoring **1,505 negative early-payment delays**.
3. **Dataset C — B2B Invoice Payment** (`datasets/external/b2b_invoice_payment.csv`)
   - SHA-256: `2a7f1dfc4e52231d4a4cb60ee019d6cef3730708afffb1c12786b4d3061bb32d`
   - **45,839 rows**, `UNKNOWN` currency, 69 unique `Cust_Num` (98 `Customer_Name` values), all cleared (`2019`–`2020`).
   - **Critical Fix**: Excluded pre-computed target leaks (`Days_Delayed`, `DelayFlag`, `Payment_Status`) and fixed **5,797 on-time rows** (`Clearing_Date == Due_Date`, `delay == 0`) that had been mislabelled `DelayFlag=1`.
4. **Duplicate Exclusion**: `dataset.csv` from an external archive matched Dataset A's SHA-256 (`3409441a...b6cf88`) byte-for-byte and was automatically rejected as a duplicate.

---

## Chapter 10: Data Cleaning & Harmonization Rules

Why didn't we merge raw CSV columns directly?
- Different column names (`total_open_amount` vs `InvoiceAmount` vs `Invoice_Amt`).
- Different date encodings (`YYYYMMDD` float/int vs `MM/DD/YYYY` strings).
- Different leakage traps (`clear_date`, `isOpen`, `DaysToSettle`, `Days_Delayed`).

[`dataset_registry.py`](../backend/app/dataset_registry.py) defines one canonical internal invoice schema (`issue_date`, `due_date`, `settlement_date`, `settlement_observed`, `delay_days`, `amount_major`, `currency`, `source_customer_id`, `source_invoice_id`) and enforces deterministic cleaning before any feature computation.

---

## Chapter 11: Exploratory Data Analysis (EDA) & Data Science Studio

Implemented in [`data_science_core.py`](../backend/app/data_science_core.py) and [`DataScience.tsx`](../frontend/src/DataScience.tsx):

- **Strict Read-Only Isolation**: Studio runs over CSVs in memory (`@cache` guarded by `_CACHE_LOCK`), never altering operational `invoices` or `ledger_entries`.
- **Capabilities**: Missing value audit, outlier quartiles, USD vs CAD cohort separation, min-max / standard scaling comparisons, ANOVA F-score & Mutual Information feature ranking, and PCA explained-variance exploration.

---

## Chapter 12: Preventing Target Leakage (Point-in-Time Features)

If you use tomorrow's payment date (`clear_date`) or historical averages including future invoices to predict today's invoice, your model will score ~99% in testing and fail completely in real life.

CashPilot prevents this strictly in both `ml_core.py` (`prepare()`) and `features_v2.py` (`compute_point_in_time_features()`):
- Every historical customer statistic (`prior_mean_delay_days`, `prior_late_fraction`, `log_prior_outstanding_major`) uses **strictly earlier calendar days**:
  - `prior_invoice.issue_date < current.issue_date`
  - `settlement_date < current.issue_date` (meaning we don't even pretend an invoice settled at 5 PM on `issue_date` was known at 9 AM!).
- Chronological splits (`partition()` / `partition_chronological_source()`) separate **Training (60%) -> Validation (20%) -> Test (20%)** by issue date boundaries.

---

## Chapter 13: Feature Engineering (`issue-time-v1` vs `issue-time-v2`)

1. **`issue-time-v1` (10 baseline features in `ml_core.py`)**:
   - `log_amount_major`, `payment_terms_days`, `prior_invoice_count`, `prior_settled_count`, `prior_mean_delay_days`, `prior_late_fraction`, `log_prior_outstanding_major`, `relationship_days`, `issue_month_sin`, `issue_month_cos`.
2. **`issue-time-v2` (35 features in `features_v2.py`)**:
   - **26 Currency-Agnostic Features** (safe across USD, CAD, IBM, B2B):
     - Calendar features: `issue_day_of_week`, `issue_day_of_month`, `due_day_of_week`, `is_month_end_issue`, `is_quarter_end_issue`, `issue_month_sin`, `issue_month_cos`, `payment_terms_days`, `log_terms_days`.
     - Multi-window customer behavior (at cutoffs strictly `< issue_date`): `prior_invoice_count`, `prior_settled_count`, `relationship_days`, `prior_mean_delay_days`, `prior_median_delay_days`, `prior_std_delay_days`, `prior_max_delay_days`, `prior_late_fraction`, `recent_late_fraction_3`, `recent_late_fraction_5`, `recent_mean_delay_3`, `recent_mean_delay_5`, `settled_count_30d`, `settled_count_90d`, `late_fraction_30d`, `late_fraction_90d`, `open_invoice_count_prior`, `days_since_last_invoice`.
   - **9 Monetary Features (`issue-time-v2-monetary`)** (enabled only on verified single-currency data like USD or CAD):
     - `log_amount_major`, `log_prior_outstanding_major`, `prior_mean_amount_major`, `amount_ratio_to_customer_mean`, `amount_zscore_customer_prior`, `amount_percentile_customer_prior`, `prior_exposure_growth_30d`, `prior_overdue_exposure_ratio`, plus paperless/dispute indicators where applicable.

---

## Chapter 14: Machine Learning Models & What the Metrics Mean

Every late-payment problem runs **two paired predictions**:
1. **Binary Classification** (*Will this invoice be paid late? `delay > 0`?*):
   - Algorithms evaluated (`experiments_core.py`): Logistic Regression, Random Forest, Extra Trees, HistGradientBoosting, XGBoost, LightGBM, and Soft Voting Ensemble.
   - **Accuracy**: Overall % of predictions that are correct.
   - **Precision**: Out of invoices flagged "Late", how many actually paid late (low false alarms).
   - **Recall**: Out of all truly late invoices, how many did we catch (low missed risks).
   - **F1 Score**: Harmonic balance between Precision and Recall.
   - **ROC-AUC**: How well probabilities rank truly late invoices higher than on-time invoices (`0.5` = random, `1.0` = perfect).
   - **Brier Score**: Probability calibration accuracy (lower is better).
2. **Regression** (*How many days late will it be paid?*):
   - Algorithms evaluated: Ridge, Huber Regressor, Random Forest, Extra Trees, HistGradientBoosting (`MSE` & `MAE` loss), XGBoost, LightGBM.
   - **MAE (Mean Absolute Error)**: Average error in days between predicted delay and real delay (e.g. `3.4` days means typically within ±3.4 days).

---

## Chapter 15: Multi-Dataset Experiments (`E1`–`E10`) & Measured Results

All experiments executed with fixed seed `42` and saved in [`experiments/multi-dataset/results.json`](../experiments/multi-dataset/results.json):

| Code | Experiment | Selected Classifier | ROC-AUC | F1 | Brier | Selected Regressor | MAE (d) |
|---|---|---|---|---|---|---|---|
| `E1-USD` | Dataset A USD v1 (10 feats) | Soft Voting Ensemble | `0.7672` | `0.6142` | `0.1832` | HistGradientBoosting (MAE) | `3.4615` |
| `E1-CAD` | Dataset A CAD v1 (10 feats) | Soft Voting Ensemble | `0.9434` | `0.9023` | `0.0999` | Random Forest | `4.3644` |
| `E2-IBM` | IBM AR Only (agnostic v2) | Extra Trees | `0.8503` | `0.6520` | `0.1385` | XGBoost | `6.2403` |
| `E3-B2B` | B2B Only (agnostic v2) | Logistic Regression | `0.5675` | `0.3094` | `0.2449` | HistGradientBoosting (MAE) | `3.1006` |
| `E4` | Orig + IBM (agnostic v2) | Random Forest | `0.8460` | `0.6864` | `0.1482` | HistGradientBoosting (MAE) | `4.1757` |
| `E5` | Orig + B2B (agnostic v2) | Soft Voting Ensemble | `0.6215` | `0.5443` | `0.2442` | Huber Regressor | `3.2261` |
| `E6` | All A + B + C (agnostic v2) | Soft Voting Ensemble | `0.6332` | `0.5388` | `0.2418` | Huber Regressor | `3.0241` |
| `E7-IBM` | LODO: Train A+C -> Test IBM | Soft Voting Ensemble | `0.8446` | `0.6972` | `0.1566` | Huber Regressor | `7.2521` |
| `E7-B2B` | LODO: Train A+B -> Test B2B | Random Forest | `0.6500` | `0.6990` | `0.2405` | HistGradientBoosting (MAE) | `4.1640` |
| `E7-Orig` | LODO: Train B+C -> Test Orig | Logistic Regression | `0.6250` | `0.5645` | `0.2393` | Huber Regressor | `6.0774` |
| `E8-USD` | Dataset A USD v2 (35 feats) | Random Forest | **`0.8314`** | **`0.6855`** | **`0.1533`** | HistGradientBoosting (MAE) | `3.4718` |
| `E8-CAD` | Dataset A CAD v2 (35 feats) | Soft Voting Ensemble | `0.9010` | `0.8950` | `0.1143` | HistGradientBoosting (MAE) | `4.4090` |
| `E9-Abl` | USD v2 w/o `relationship_days` | Random Forest | `0.8288` | `0.6632` | `0.1543` | HistGradientBoosting (MAE) | `3.4555` |
| `E9-Win` | USD v2 30d/90d windows only | Random Forest | `0.8281` | `0.6667` | `0.1547` | HistGradientBoosting (MAE) | `3.4331` |

**Key Research Findings**:
1. Upgrading USD features from `v1` (`10`) to `v2` (`35`) boosted USD ROC-AUC from **`0.7672` to `0.8314`** (+0.0642) and Precision from **`52.04%` to `62.82%`**.
2. Transfer between **Dataset A** and **IBM AR** generalizes strongly (`E4` AUC `0.8460`; cold-testing IBM in `E7` achieved **`0.8446`**).
3. **Dataset C (`b2b_invoice_payment`)** reflects clearing-window shift and only cleared extracts (`E3` AUC `0.5675`), which lowers pooled cross-dataset AUC when mixed naively (`E6` `0.6332`). Reporting that limitation honestly is good science!

---

## Chapter 16: Explainability with SHAP (`ml_core.py` & `Predictions.tsx`)

Black-box predictions aren't trusted by business owners. CashPilot uses **SHAP (SHapley Additive exPlanations)** (`explain()` and `global_shap()`):
- Shows the **top factors pushing risk up or down** for each individual invoice (e.g., *"Customer paid 60% of past bills late"* or *"Large invoice amount vs past average"*).
- In **Simple Mode**, `Predictions.tsx` translates top SHAP features into plain English explanations and hides technical coefficients behind a **Show technical details** toggle.

---

## Chapter 17: Right-Censored Survival Analysis (`survival_core.py`)

When an invoice is still **open/unsettled** at the dataset extract date, its true delay isn't known yet—it is **right-censored**.

`E10` (`survival_core.py`) tests:
- **Kaplan-Meier**: Estimated median settlement time on Dataset A USD = **`16.0` days** (`P<=30d = 0.9046`), CAD = **`18.0` days** (`P<=30d = 0.9266`).
- **Cox Proportional Hazards** & **Discrete-Time Hazard**: Test C-index on CAD = **`0.6041`** (Cox) / **`0.6373`** (Discrete).
- **Censoring Safety Rule**: Because IBM (`2,466/2,466` settled) and B2B (`45,839/45,839` settled) contain `0` unsettled rows, CashPilot marks survival analysis **`BLOCKED`** on those extracts rather than fabricating a censoring date.

---

## Chapter 18: Cash Flow Forecasting (`forecast_core.py`)

Forecasting answers **"Will my business run out of money?"** over 7–90 days:
1. Separates **standalone operating flows** (payroll, rent, recurring sales) from **invoice settlements** so receipts aren't double-counted.
2. Evaluates three lightweight rolling time-series models (`Seasonal`, `Holt-Winters`, `Ridge`) across validation blocks and picks the lowest-MAE model for inflows and outflows.
3. Combines predicted customer invoice receipts + supplier due dates into four scenarios:
   - **`baseline`**: Uses contractual due dates.
   - **`expected`**: Uses active ML payment-timing probabilities (falls back safely to due dates if no compatible ML model is active).
   - **`optimistic`**: Receipts arrive 7 days earlier.
   - **`stress`**: Receipts arrive 14 days later with reduced collection weights.
4. Flags the exact **`first_reserve_breach`** date and **`funding_gap`** if cash falls below your configured reserve.

---

## Chapter 19: Supplier Payment Optimization (`optimization_core.py`)

Optimization answers **"Which supplier bills should I pay first?"**:
- Uses **Google OR-Tools (`CBC MILP`)** to build binary payment-day decisions (`x[invoice, day]`) enforcing `cash[day] >= 0` every single day.
- Objective function minimizes: `late_penalties - early_discounts + deferred_policy_cost + reserve_shortfalls`.
- Compares **CBC MILP** against two classical heuristics (**FIFO** — earliest due date first, **Greedy** — highest penalty rate first) so students can see exact mathematical improvement in Research Mode.
- If total cash + receipts can never cover mandatory due bills without going negative, returns `INFEASIBLE` honestly with a diagnostic shortage number rather than lying.

---

## Chapter 20: Financial Digital Twin (`twin.py`)

The Digital Twin answers **"What happens if something unexpected occurs?"**:
- Runs a hypothetical simulation combining shocks: `receipt_percent`, `collection_delay`, `revenue_change`, `expense_change`, `emergency_cost`, `major_delay`, `supplier_deadline_shift`.
- Re-runs both Forecasting and `CBC MILP` Payment Planning side-by-side (`Baseline` vs `Scenario`) and allows saving named snapshots (`TwinScenario`) **without touching any live customer, invoice, or ledger row**.

---

## Chapter 21: Customer Segmentation, Anomaly Detection & Predictive Maintenance

1. **Advanced Analytics ([`advanced_core.py`](../backend/app/advanced_core.py))**:
   - **K-Means Clustering**: Groups customers into behavioral payment tiers using silhouette diagnostics.
   - **Isolation Forest**: Flags unusual ledger transactions (outliers in amount/direction) at a configurable contamination rate.
2. **Predictive Maintenance ([`maintenance.py`](../backend/app/maintenance.py) & [`knowledge_core.py`](../backend/app/knowledge_core.py))**:
   - Computes an overall **Financial Health Score (0–100)**.
   - Runs **8 Symbolic Rules (`R1`–`R8`)** in `knowledge_core.py` generating specific human recommendations.
   - Computes **PSI (Population Stability Index)** feature drift between training data and live business invoices.

---

## Chapter 22: Model Registry, Champion Preservation & Safe Rollback

Managed in [`predictions.py`](../backend/app/predictions.py) and [`ModelRegistry.tsx`](../frontend/src/ModelRegistry.tsx):
- **External USD Model Version 6** and **External CAD Model Version 7** are preserved in `ModelVersion` / `ActiveModel`.
- Staging a new `v2` business or research challenger **never** automatically replaces the active champion.
- A model becomes active **only** when the user explicitly clicks **Activate** (and passes currency + compatibility checks), and rolling back to an earlier version takes one click.

---

## Chapter 23: Academic Review 2 Alignment (`review.py` & `Review2.tsx`)

Review 2 readiness is directly inspectable inside Research Mode -> **Review 2** (`GET /api/v1/business/{id}/review/summary`), surfacing:
- **8-criterion academic coverage matrix** (problem formulation, cleaning, EDA, feature engineering, model evaluation, explainability, optimization/twin integration, safety/governance).
- **11-stage end-to-end pipeline breakdown**.
- **Verified algorithm inventory** across supervised ML, unsupervised ML, forecasting, optimization, survival analysis, and symbolic reasoning.

---

## Chapter 24: Testing & Quality Verification

Run from `backend/`:
```powershell
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe scripts\check_imports.py
```
Run from `frontend/`:
```powershell
npm run build   # executes tsc --noEmit && vite build
```
Automated coverage in `backend/tests/` checks: foundation & auth isolation, financial integer math, zero-leakage ML splits, SHAP additivity, forecast no-leakage operating flows, OR-Tools feasibility/infeasibility, Digital Twin isolation, Review 2 endpoints, multi-dataset SHA-256 deduplication, and safe empty-business defaults.

---

## Chapter 25: Safe Operations, Deployment & Next Steps

- **Always start safely**: `.\start-cashpilot.ps1` (starts `db` + `api` containers + checks port `8000` + starts Vite `5173`).
- **Always stop safely**: `.\stop-cashpilot.ps1` (`docker compose stop`, keeping `pgdata` volume intact).
- **Never run `docker compose down -v`** during routine work because `-v` deletes all PostgreSQL data and stored trained models.
- Refer to [`CODEBASE_MAP.md`](CODEBASE_MAP.md), [`HOW_TO_RUN.md`](HOW_TO_RUN.md), and [`PRESENTATION_GUIDE.md`](PRESENTATION_GUIDE.md) whenever onboarding a teammate or preparing for final review!
