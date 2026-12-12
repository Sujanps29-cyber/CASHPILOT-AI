# CashPilot AI — Team Presentation & Viva Defense Guide

A practical script, live demo flow, and Q&A crib sheet for **Suhas**, **Sudarshan**, **Sujan Khadka**, and **Sujan**.

---

## 1. Elevator Pitch (30 Seconds)

> "Small businesses rarely fail because they lack sales—they fail because cash arrives late while bills fall due early. **CashPilot AI** is an AI-powered financial assistant that answers five practical questions: *How much cash do we have now? When will customers actually pay? Will our cash dip below safety limits? Which supplier bills should we pay first? And what happens if a crisis hits?* It combines leak-free payment delay ML (`Scikit-learn` + `XGBoost` + `LightGBM` + `SHAP`), rolling cash forecasting, mathematical payment scheduling (`OR-Tools CBC MILP`), and a safe What-If Digital Twin."

---

## 2. Team Roles & Speaking Assignments

| Team Member | Assigned Area | Exact System Scope |
|---|---|---|
| **Suhas** | System Architecture, Backend APIs, Database & Prescriptive Optimization | FastAPI architecture (`main.py`, `finance.py`), PostgreSQL 16 + Alembic migrations (`0001`–`0007`), `OR-Tools CBC MILP` supplier bill scheduling (`optimization_core.py`) vs FIFO/Greedy |
| **Sudarshan** | Data Engineering, Datasets, Cleaning, EDA & Cross-Dataset Integration | Multi-dataset pipeline (`dataset_registry.py`, `data_science_core.py`), SHA-256 deduplication, Dataset A/B/C harmonization, Data Science Studio |
| **Sujan Khadka** | Machine Learning Models, Features, Experiments, SHAP & Survival Analysis | Issue-time `v1` (10) & `v2` (35) feature engineering (`ml_core.py`, `features_v2.py`), experiments `E1`–`E10` (`experiments_core.py`), `SHAP` explainability, right-censored survival analysis (`survival_core.py`) |
| **Sujan** | Frontend UX, Simple/Research Modes, Cash Flow Forecast, What-If Twin & Governance | React/TypeScript Simple & Research UI (`AppShell.tsx`, `Finance.tsx`, `Forecast.tsx`, `Twin.tsx`), Model Registry (`USD v6` / `CAD v7`), Predictive Maintenance (`R1`–`R8`, PSI drift), Review 2 summary |

---

## 3. Recommended Live Demo Script (6–8 Minutes)

Start the app in advance (`.\start-cashpilot.ps1`) and open `http://localhost:5173` in Simple Mode (default).

### Step 1: Login & Simple Mode Dashboard (**Sujan**, ~1 min)
1. Sign in and select the demo business (or create one with **Create demo business**).
2. Point out the clean **Simple Mode** sidebar answering the 5 business questions immediately:
   - Dashboard shows **Available cash**, **Money to receive**, **Money to pay**, **Expected cash balance (30d)**, and **Financial Health** status.
   - Hover a `(?)` badge (`Receivables`, `Cash reserve`) and expand **What does this do?** to show beginner-friendly design.

### Step 2: Payment Predictions (**Sujan Khadka**, ~1.5 min)
1. Click **Payment Predictions**.
2. Point out a late-flagged invoice: due date vs predicted payment date, estimated delay in days, Risk badge (`Low` / `Medium` / `High`), and plain-English reason (top 3 SHAP drivers).
3. Emphasize **no data leakage**: every feature uses strictly earlier calendar days before the invoice was issued (`issue-time-v1` / `issue-time-v2`).

### Step 3: Cash Flow Forecast (**Sujan**, ~1 min)
1. Open **Cash Flow Forecast** and click **Generate forecast** (`30 days`).
2. Highlight the reserve alert (if cash dips below safety reserve) and switch between `expected` and `stress` scenarios.

### Step 4: Payment Planner (**Suhas**, ~1.5 min)
1. Open **Payment Planner** and click **Generate Payment Plan**.
2. Show how `OR-Tools CBC MILP` schedules bills across days to minimize late penalties and capture early discounts without letting cash go negative.
3. Toggle **Compare FIFO / Greedy / CBC MILP** to prove mathematically why MILP outperforms naive rules.

### Step 5: What-If Simulator (**Sujan**, ~1 min)
1. Open **What-If Simulator**, click a shock preset like **Delayed collections** or **Emergency expense**, and click **Run simulation**.
2. Show side-by-side **Normal closing cash** vs **Simulated closing cash** and plain-English precautions—without modifying any real PostgreSQL ledger records.

### Step 6: Switch to Research Mode (**Sudarshan** & **Sujan Khadka**, ~1.5 min)
1. Click the top-right **Research** toggle in the header.
2. Open **Data Science Studio -> Dataset Registry & Multi-Dataset Compare** (**Sudarshan**) to show Dataset A (`50,000` raw / `48,702` usable), IBM AR (`2,466` rows), and B2B Payment (`45,839` rows) plus exact duplicate rejection.
3. Open **Experiments Workbench** (**Sujan Khadka**) to show `E1`–`E10` measured results (e.g., USD AUC `0.7672 -> 0.8314`, CAD Soft Voting `0.9434`, `E10` survival blocking on unsettled-absent extracts).
4. Open **Model Registry** & **Review 2** to show `USD v6` / `CAD v7` preserved as active champions and 8/8 rubric coverage.

---

## 4. Expected Verified Results to Quote (Never Invent Numbers!)

- **Dataset A (`dataset_project.csv`)**: 50,000 raw rows -> **48,702 usable** (**44,884 USD**, **3,818 CAD**), **39,048 settled / 9,654 unsettled**, 1,161 exact row duplicates removed, 137 due-before-issue excluded; SHA-256 `3409441a...b6cf88`.
- **Dataset B (`ibm_accounts_receivable.csv`)**: **2,466 rows**, 100 customers, `UNKNOWN` currency, restored 1,505 negative early-payment delays that `DaysLate` truncated to `0`. Single-dataset `E2` Extra Trees ROC-AUC **`0.8503`**, XGBoost MAE **`6.2403` days**.
- **Dataset C (`b2b_invoice_payment.csv`)**: **45,839 rows**, `UNKNOWN` currency, corrected **5,797 on-time rows** mislabelled `DelayFlag=1`. Single-dataset `E3` ROC-AUC **`0.5675`** (clearing-window non-stationarity), HistGradientBoosting MAE **`3.1006` days**.
- **Feature Upgrade (`E8` USD v2, 35 features)**: Random Forest ROC-AUC improved from **`0.7672`** (`E1` baseline) to **`0.8314`**, Precision from **`52.04%`** to **`62.82%`**, Recall **`75.43%`**, F1 **`0.6855`**, Brier **`0.1533`**.
- **CAD Performance (`E1` / `E8`)**: Soft Voting ROC-AUC **`0.9434`** (`E1` v1) / **`0.9010`** (`E8` v2), F1 **`0.9023` -> `0.8950`**.
- **Cross-Dataset Generalization (`E4`–`E7`)**: Original + IBM (`E4`) AUC **`0.8460`**; Leave-One-Dataset-Out cold-testing IBM (`E7`) achieved **`0.8446`**; pooled A+B+C (`E6`) achieved **`0.6332`** overall (limited mainly by Dataset C non-stationarity).
- **Survival Analysis (`E10`)**: Dataset A USD Kaplan-Meier median **`16.0` days** (`P<=30d = 0.9046`), CAD KM median **`18.0` days** (`P<=30d = 0.9266`, Discrete Survival C-index **`0.6373`**). IBM & B2B correctly marked **`BLOCKED`** because they contain 0 open unsettled rows.
- **Optimization (`CBC MILP`)**: Minimizes late fees minus early discounts plus deferral & reserve penalties while enforcing `cash >= 0` every day.

---

## 5. Likely Viva Questions & Crisp Answers

1. **Why didn't you just use `clear_date` or `DaysLate` as input features? Wouldn't accuracy reach 99%?**
   - *Answer:* That would be **target leakage**—at the time an invoice is issued, `clear_date` does not exist yet! Our `prepare()` (`ml_core.py`) and `compute_point_in_time_features()` (`features_v2.py`) strictly aggregate only invoices settled on calendar days strictly before the new invoice's `issue_date`.
2. **Why keep USD and CAD models separate, and why block monetary features on IBM/B2B?**
   - *Answer:* Mixing unscaled currencies distorts magnitude features (like `log_amount_major`), and IBM/B2B report `UNKNOWN` currency. So `experiments_core.py` enforces `currency-agnostic` features whenever currency is unknown or mixed.
3. **Why did B2B (`dataset_c`) get lower AUC (`0.5675`) than Dataset A (`0.8314`) and IBM (`0.8503`)?**
   - *Answer:* Dataset C only retained cleared invoices within a fixed window and exhibited severe temporal distribution shift (`5,797` label inconsistencies fixed, and older invoices settled later bias early vs late cohorts). We report it honestly instead of tuning on test labels.
4. **Why keep Simple Mode separate from Research Mode?**
   - *Answer:* A shop/SME owner needs five plain-English answers (`Dashboard`, `Payment Predictions`, `Cash Flow Forecast`, `Payment Planner`, `What-If Simulator`), whereas faculty evaluators and data scientists need `Data Science Studio`, `Experiments Workbench`, `Model Registry`, and `Review 2` without cluttering day-to-day operations.
5. **What if no ML model is active for a business (e.g., a brand-new INR business)?**
   - *Answer:* CashPilot falls back transparently to contractual due dates and clearly tags predictions as `Contractual due-date fallback (no active ML model)`—never silently pretending an unsupported USD model works for INR.
6. **How does `CBC MILP` work in simple terms?**
   - *Answer:* It creates binary decision variables ("pay bill `i` on day `d`" or "defer"), ensures total cash never drops below zero on any day, and searches for the exact schedule minimizing `penalties - discounts + deferral_cost + reserve_shortfall`.
