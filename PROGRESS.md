# CashPilot AI progress
## Phase 0 — approved
Python 3.11, PostgreSQL from beginning, INR, OR-Tools CBC MILP, four members, MVP first, 16 weeks; verified public dataset candidate before implementation.
## Phase 1 — completed (user-reported local acceptance)
- [x] PostgreSQL 16 and Python 3.11 Docker startup; React frontend running.
- [x] Nine automated foundation tests passed in user's Python 3.11.18 container (27 November 2026).
- [x] User confirmed manual registration, login, business creation, persistence after refresh, logout and re-login.
- [x] Foundation migration and initial account/business workspace in use.
- [ ] Deferred hardening: explicit PostgreSQL tenant isolation/concurrent request tests, rate limiting, HTTPS, complete design system and settings editing. Phase 1 acceptance is not a production security audit.
## Phase 2 — completed (user-reported local acceptance)
- [x] Customer/supplier CRUD via unified parties table; invoice CRUD before settlement; transaction CRUD for standalone entries.
- [x] Full/partial invoice settlement recorded once as linked cash ledger entry; unique references, overpayment rejection, business-scoped access and PostgreSQL business-row write lock.
- [x] Dashboard actual cash, receivables/payables, overdue receivables, inflows/outflows.
- [x] CSV standalone ledger import/export; atomic import, duplicate reference detection, spreadsheet formula neutralization on export.
- [x] New separate synthetic demo business: 365 days, 50 customers, 20 suppliers, 2,000 invoices, linked settlements and operating expenses, fixed seed. Standalone CSV generator also included.
- [x] Additive Alembic migration 0002; password URL construction repaired; validation errors displayed.
- [x] Sandbox: 15 tests passed (9 original, 6 new); offline PostgreSQL migration SQL generated; TSX syntax transpilation succeeds.
- [x] User confirmed Phase 2 local installation, migration 0002, frontend build, all 15 automated backend tests and all 12 manual financial functionality tests (27 November 2026).
- [ ] PostgreSQL concurrency verification remains deferred.
- [ ] Deferred: invoice penalties/discounts, advanced invoice and transaction metadata, payment correction/reversal, pagination/sorting, bank import matching and semantic duplicate detection, audit logs; Phase 3 charts and EDA.
- [ ] Public invoice settlement dataset provenance/licence still unverified; UCI retail EDA candidate previously documented. Synthetic data is not real evidence; no ML training.


## Phase 3 — completed (user-reported local acceptance)
- [x] Read-only historical analytics API with inclusive date range, daily/monthly cash movements, carry-forward opening and closing cash, reserve breaches, invoice aging, customer settlement behaviour, category totals, descriptive statistics and data checks.
- [x] Analytics frontend tab with historical cash chart, range and granularity controls, comparisons, customer search, and JSON export.
- [x] Reproducible EDA script exports CSV tables, summary JSON, Pearson correlations and optional PNG charts; executed successfully on a fixed-seed synthetic snapshot.
- [x] Sandbox: 22 backend tests passed (15 existing + 7 analytics); PostgreSQL offline migration SQL generation succeeds; TSX syntax transpilation succeeds.
- [x] User confirmed all Phase 3 manual functionality tests and all 22 automated backend tests passed locally (28 November 2026). Sandbox used Python 3.13 and SQLite test doubles.
- [x] No schema change in Phase 3; migration remains 0002. Existing business data is preserved on normal upgrade.
- [ ] Real invoice settlement training dataset not verified; raw-data/feature-level EDA, model-specific feature importance, deeper seasonality validation and real-data replication deferred until suitable data/model phase. At Phase 3 acceptance, no ML training, forecasting or optimization yet.

## Phase 4 — completed (user-reported local acceptance)
- [x] Real-data candidate rechecked: UCI Online Retail II lacks settlement and due dates; public B2B dataset provenance/reuse rights unresolved. Controlled synthetic training; own-business recorded history supported.
- [x] Issue-time features, strict earlier-day history, partial settlement reconciliation, censored exclusion, chronological 60/20/20 distinct issue-date splits with settlement availability cutoffs.
- [x] Three classifiers and three regressors trained; validation selection, sigmoid probability calibration, held-out evaluation, baselines and empirical residual windows. Minimum cohort/class checks.
- [x] Business-scoped model_versions table and additive migration 0003; trusted server-generated Joblib bytes and metadata persist in PostgreSQL. Explicit train operation separate from inference; version/dependency checks, snapshot hash and changed-data flag.
- [x] AI Prediction Center, model comparison, calibration, global and local SHAP, outstanding invoice ranking and search/pagination. Observed overdue separate from predicted issue-time probability; expected dates operationally clamped to today.
- [x] Executed synthetic experiment (seed 42, as-of 2026-11-27): 541/94/88 eligible train/validation/test; selected XGBoost classifier and regressor; calibrated test accuracy 0.5909, F1 0.6087, AUC 0.6537, Brier 0.2365; regression MAE 12.4233 days, RMSE 15.2689 days. Majority-class F1 0.6462; due-date baseline MAE 12.4091 days. No claim of superiority. Full metrics in experiments/phase4-synthetic/metrics.json.
- [x] Sandbox: 28 tests passed (22 previous + 6 ML); SHAP additivity verified for all three classifier families, saved model reuse/changed-data, held-out cutoffs, insufficient history and cross-business access. Offline PostgreSQL SQL generation and TSX syntax transpilation succeeded.
- [x] User confirmed all Phase 4 manual functionality checks and all 28 automated tests passed locally (28 November 2026). Screenshots show model version 5, 294 outstanding invoices, held-out F1 0.609, AUC 0.654, MAE 12.42 days, and global SHAP scores. Local acceptance is user-reported; not independently rerun on the user device.
- [ ] Method limitations: issue-time model is not a conditional survival model for invoices still unpaid; unresolved/maturity exclusions can bias results; editable historical records are not immutable as-of snapshots; same-day events excluded; validation reused for selection and calibration; residual windows not guaranteed; synthetic generalization unverified. Synchronous bounded training with business lock, no production job queue/rate limits. No cash forecasts or payment optimization until subsequent phases.


## Phase 5 — complete (user-reported local acceptance)
- [x] Read-only forecasting API and UI for 7/14/30/60/90 days. Historical closing cash, future projected ledger, model comparison, scenario curves, reserve metrics, invoice allocations, JSON export.
- [x] Standalone cash flow series separated from linked settlement entries; actual opening cash uses the complete ledger through today; outstanding invoices are net of partial payments. Supplier obligations due in horizon scheduled on due date or tomorrow if overdue. No financial records changed.
- [x] Seasonal naive, 28-day moving average, ARIMA(1,0,1), XGBoost lag model; 3 rolling seven-day validation blocks and final seven-day holdout. Selection by validation MAE; refit on available history for deployment. Short history fallback clearly unvalidated. Errors and residual quantiles reported for standalone streams only.
- [x] Expired issue-time date clamping replaced by matured landmark cohorts: exact invoice age, 90-day observation window, at-risk invoices including unresolved, minimum 20 peers; otherwise age-tier policy. Empirical conditional settlement-date quantiles and 90-day recovery share exposed in predictions; no same-day receipt assumed for expired estimates. Nonexpired receipts use uniformly spread 80% policy weights; unallocated remains outstanding. See FORECAST_METHODOLOGY.md.
- [x] Baseline, expected, optimistic, stress scenarios; reserve breach date/count and funding gap. Negative projected balances are diagnostic, not executable schedules. No MILP until Phase 6.
- [x] Relationship-duration dominance documented: 1.883 vs 0.399 mean absolute raw-log-odds SHAP on 88 synthetic test invoices (~4.7x). Potential confounding/time proxy, not proven leakage or causality. Proposed ablation, temporal stability, grouped feature importance and independent real-data validation. Models not retrained merely to improve reported metrics.
- [x] Synthetic experiment executed with seed 42, 2026-11-28, 30-day horizon: 294 open receivables, 133 landmark allocations, 48 policy fallbacks, 113 issue-time windows. Starting cash 572526784 minor units; expected closing 520768916; stress closing 426391360. Operating outflow selected moving average by validation MAE; seasonal naive has lower final test error. Standalone inflow history is all zero, so zero errors are trivial. No actual future cash observed; scenario balances are projections, not verified future results.
- [x] Sandbox: 35 tests passed (28 previous + 7 new); all five TSX syntax checks passed; PostgreSQL offline migration SQL generated. See TESTING_REPORT.md. No new schema migration; head remains 0003. Statsmodels dependency added; existing saved model compatibility checks unchanged.
- [x] User confirmed all Phase 5 manual functionality tests and all 35 automated backend tests passed locally (29 November 2026). Local acceptance is user-reported; screenshots demonstrate scenario comparison, forecast ledger, model comparison and collection allocation.
- [ ] Forecast limitations: mature cohorts pooled across customers/terms and condition on age rather than payment history; partial payments modeled at eventual full settlement; policy weights uncalibrated; small cohort uncertainty, no dependence modelling, no coverage claim for scenario ranges; no new invoice generation or unknown obligations; seven-day holdout does not validate 90-day horizons. Real-world settlement dataset remains unverified. Forecasts computed synchronously and not persisted; exports support reproducibility, not immutable historical reconstruction. Full uncertainty calibration and recurring expense calendar deferred; optimization requires realized-cash feasibility and stress tests.


## Phase 6 — complete (user-reported local acceptance)
- [x] OR-Tools CBC MPSolver formulation, FIFO and greedy, identical scenario inputs, hard nonnegative daily cash, soft reserve, explicit deferrals, future mandatory-cost protection, objective reconciliation and solver status. Read-only optimization run; assumptions for receipts and opening cash; emergency stress cost.
- [x] Additive migration 0004: supplier invoice late-rate and early-discount terms (default zero); editable with validation and business access control. Existing ledger preserved.
- [x] Optimization tab with assumptions, benchmark, balance chart, paginated schedules, terms editor and JSON export. Responsive KPI grid and wrapping fixes; browser validation pending.
- [x] Sandbox: 41 passed, 1 skipped (CBC-specific test; OR-Tools unavailable and install blocked). Previous 35 tests pass. Independent SciPy MILP matches exhaustive enumeration. Controlled scenarios executed for FIFO/greedy and exact enumeration, not CBC. PostgreSQL migration SQL generation and 6 TSX syntax checks passed; full frontend build blocked by uncached dependencies.
- [x] User confirmed all Phase 6 manual tests and all 42 backend tests passed locally, including CBC. Screenshots show optimal CBC in a normal-cash scenario and mandatory-only infeasibility with 0% receipts, ₹1 lakh opening cash and ₹25,000 emergency expense. No claim that CBC executed in sandbox.
- [ ] Limitations: expected receipts not actual cash, whole invoice settlements only, daily rather than intraday constraints, simplified contractual rates, priority deferral score fixed, outside-horizon obligations not paid, no persisted optimization runs, no realized cash ML vs baseline experiment. UI overflow fix requires browser verification. Real-world settlement dataset still unverified.


## Phase 7 — source implemented; local acceptance pending
- [x] Financial Digital Twin: one common forecast, baseline and modified scenarios, six presets, custom horizon, collection delay/recovery, operating receipts/expenses, emergency day/cost, opening cash/reserve, largest-customer postponement, supplier deadline shift and discounts toggle. All three schedulers rerun on each case.
- [x] CBC two-stage lexicographic tie-break: preserve proven primary optimum then minimize priority-weighted incremental lateness within shared time budget. Distinct secondary status, independent result validation, retained primary fallback. Fixes arbitrary late dates when primary cost ties if second stage succeeds.
- [x] Infeasible diagnostic chart and explicit warning; no negative balance presented as a feasible payment schedule.
- [x] Additive migration 0005, business-scoped saved result snapshots, load/rename/delete/compare, JSON export. No ledger changes.
- [x] Sandbox 47 passed, 2 skipped (both CBC-specific; OR-Tools absent), 7 TSX syntax checks and PostgreSQL offline migration SQL. New tests cover neutral scenario, financial reconciliation, shock timing, major customer group, collection recovery, snapshot isolation/lifecycle, infeasible diagnostics, secondary score and CBC tie-break (skipped). User target: 49 passed, no skips.
- [ ] Local Python 3.11 Docker verification, live migration 0005, CBC tie-break test, full frontend build, scenario UI acceptance. No new dependencies.
- [ ] Limitations: synchronous explicit-run simulations, uncertain receipts, unissued invoices not forecast, due-date principal-only reference, saved results are point-in-time snapshots, no snapshot quota, real settlement dataset and relationship-duration ablation still outstanding. See DIGITAL_TWIN_METHODOLOGY.md.

### Phase 7 import-order hotfix
Moved shared database models and authentication dependencies into app/shared.py; routers no longer import the application entry point. Direct targeted CBC test collection succeeds; sandbox regression: 47 passed, 2 skipped (CBC unavailable). Local CBC verification remains pending. No schema or dependency changes.

### Phase 7 local acceptance — 2026-11-30
- [x] User confirmed all 49 backend tests and all manual functionality tests passed after restoring the complete corrected backend. User verified scenario management and ledger integrity. Phase 7 accepted; earlier pending local acceptance entries superseded by this confirmation. CBC secondary optimality was observed in normal scenarios; primary fallback observed in constrained case.

## Phase 8 — Advanced Features (completed; user-reported local acceptance)
- [x] K-Means customer segmentation with standardized features, inertia elbow curve, silhouette-based selection, stable cluster ordering, customer drill-down and insufficient-data handling.
- [x] Isolation Forest transaction anomaly screening, configurable contamination, reproducible seed, sorted review list and explicit non-fraud disclaimer.
- [x] Read-only financial report, rule-based and model-derived in-app alerts, printable report and JSON export; no new schema migration.
- [x] Controlled synthetic evaluation script and recorded results (not real-world accuracy).
- [x] Standalone router imports verified in separate processes. Full regression: 51 passed, 2 skipped (CBC unavailable in sandbox). Expected Docker total: 53 tests; local execution pending.
- [ ] Full frontend production build blocked by npm registry DNS EAI_AGAIN in sandbox; TypeScript syntax transpilation only. Local production build and UI acceptance required.
- [ ] Limitations: alerts generated on demand, anomaly detection is in-sample unsupervised review, no persistent review workflow or outbound notifications, no external validation dataset. See ADVANCED_METHODOLOGY.md.

### Phase 8 local acceptance — 2026-11-30
- [x] User confirmed all 53 automated tests and all manual functionality tests passed. Phase 8 accepted; earlier pending local acceptance superseded by user confirmation.

## Phase 9 — ML improvement, financial maintenance and refinement (source implemented; local acceptance pending)
- [x] Chronological four-cohort benchmark, feature ablation, bounded hyperparameter grid, sigmoid calibration, F1 threshold tuning, walk-forward diagnostics, baseline comparisons and JSON export. Optional explicitly confirmed tuned model activation with compatible SHAP/inference and existing model version table.
- [x] Expected/stress early warnings at 7/15/30 days, heuristic health score, reserve/funding gaps, first breach, preventive prompts, PSI feature drift screening, accessible Maintenance workspace.
- [x] Offline authorized external CSV validation adapter, provenance metadata, raw SHA256, strict date and duplicate validation; real dataset acquisition/validation still blocked (no verified settlement corpus, DNS failure).
- [x] Synthetic benchmark executed (seed 42, as-of 2026-11-27): 429/42/44/88 matured train/tune/calibrate/test rows, 701 excluded; selected RF leaf=5, threshold .475, F1 .7160, accuracy .7386, AUC .7624, Brier .1984; XGB regression MAE 11.965 days vs due-date 12.409. Calibration/threshold shared cohort due to limited matured examples; prior test reused for research, no generalization claim. See experiments/phase9-synthetic/results.json.
- [x] Performance timings and targeted security regression tests; 56 passed, 2 skipped (CBC unavailable); 12 isolated imports; 9 TSX syntax checks. No database migration; head 0005.
- [ ] Full frontend production build blocked by npm registry DNS; local build, CBC, PostgreSQL, browser UI and acceptance pending. No broad penetration/load/accessibility audit. No verified external settlement dataset or unseen-customer holdout; no automatic monitoring, no rollback selector. See PHASE9_METHODOLOGY.md.

### Phase 9 supplied dataset extension
User provided 50,000 invoice records. Added `scripts.evaluate_supplied` to run the existing chronological tuning/calibration/ablation benchmark separately by currency. CAD benchmark completed (149 held-out settled invoices); USD benchmark timed out and remains pending locally. Existing deployed model and financial ledger unchanged. Dataset provenance/license and field semantics remain unverified. This extension does not establish production generalization.

### Phase 9 local acceptance and supplied-data evaluation — 2026-12-02
- [x] User confirmed all Phase 9 local checks, both USD/CAD evaluations, saved result files and all 58 regression tests. Supersedes earlier pending local evaluation entries. Dataset provenance/license and field interpretation remain unverified.
- [x] USD reported evaluation summary archived separately (1,621 held-out; AUC .7693, MAE 3.5145 vs 4.9402 due-date and 4.0993 history). CAD recheck executed on supplied CSV (149 held-out; AUC .9257, MAE 4.2663). No claims that these populations generalize to INR.

### Phase 9 final external model integration — source delivered; local acceptance pending
- [x] Server-side optional artifact staging with progress messages, per-business currency matching, computed chronological development baseline screen, persisted evaluation metadata, explicit activation/rollback/deactivation. Migration 0006 adds active model pointer; legacy models preserved. CAD business onboarding supported.
- [x] Registry dashboard, export, prediction warnings, Forecast/Optimization/Twin active model references. Saved Twin snapshots retain original model reference. Financial ledger unchanged by training/activation.
- [x] CAD actual model serialized/reloaded in memory; development gate passed, held-out historical baseline and always-late F1 caveats retained. USD artifact creation and new gate pending local execution; earlier evaluation JSON contains no model weights.
- [x] Final sandbox regression 60 passed, 2 CBC-specific skipped; 12 standalone imports, 10 TSX syntax checks, PostgreSQL offline migration 0005→0006 SQL generated. Full frontend build blocked by npm EAI_AGAIN; no live PostgreSQL or browser verification. Expected local 62 tests.
- [ ] Install integrated edition, run migration 0006 and all 62 tests, build frontend, stage USD/CAD candidates and inspect gates, test activation/rollback/deactivation and forecasts. Verify provenance/licensing and transfer accuracy before actual business use. Phase 10 remains pending. See EXTERNAL_MODEL_GUIDE.md.

## Review 2 Readiness — Data Science Studio, Knowledge Reasoning & Frontend Refinement
- [x] Implemented `backend/app/data_science_core.py` and `backend/app/data_science.py` (`/api/v1/data-science/*`) with checksum-keyed caching, O(N log N) strict-pre-issue feature extraction, currency isolation (USD/CAD), privacy-safe paginated preview (`CUST-xxxx`), before/after cleansing report (`50,000` raw → `1,161` duplicates → `137` invalid → `48,702` usable; `9,654` unsettled preserved as censored), EDA (descriptive stats, univariate/bivariate charts, 9×9 Pearson correlation matrix, IQR + Isolation Forest outliers), leakage-safe train-fit transformations (`log1p`, `StandardScaler`, `MinMaxScaler`, `OneHotEncoder`, cyclical `sin`/`cos`), statistical feature selection (ANOVA F, MI, Pearson, Spearman, ablation, interactive subset probe), and train-fit `StandardScaler` + `PCA`.
- [x] Implemented `backend/app/knowledge_core.py` and `backend/app/review.py` (`/api/v1/business/{id}/review/knowledge` and `/review/summary`) providing a 12-entity / 12-relation financial knowledge graph, 8 deterministic symbolic risk rules (`R1`–`R8`) separated from ML probabilities, 11-stage system integration architecture, algorithm inventory, dynamically loaded USD/CAD/synthetic evaluations, and live assessment coverage matrix.
- [x] Built `DataScience.tsx` (Data Science Studio) and `Review2.tsx` (Review 2 & Knowledge Reasoning workspace), added Knowledge & Reasoning summary integration in `Maintenance.tsx`, and updated `docker-compose.yml` with read-only `./datasets:/datasets:ro` and `./experiments:/experiments:ro` mounts.
- [x] Refined the entire frontend shell (`AppShell.tsx`, `style.css`, `Finance.tsx`, `types.ts`, `Icons.tsx`) for 100% zoom usability across 1366×768, 1920×1080, tablet, and mobile viewports: collapsible 228px/68px sidebar organized into WORKSPACE / INTELLIGENCE / OPERATIONS, unambiguous business ID + currency header/selector, Cream (`#FAF7F0`), Turquoise (`#2EC4B6`), and Orange (`#FF9F1C`) palette with light mode default and preserved dark theme.
- [x] Verified `npm run build` (`tsc --noEmit && vite build`, 47 modules, exit 0), real CSV Data Science execution (`2.51s`), and full Docker test suite (`docker compose exec api python -m pytest -v`: **68 passed, 0 skipped** in 51.44s across all 62 existing tests + `test_data_science_core.py` + `test_review2.py`) with `db` healthy and `api` running at `http://localhost:8000`. Live browser visual walkthrough at `http://localhost:5173` remains for final manual inspection. See `REVIEW2_READINESS.md`.
