# Implementation plan
## Workspace assessment
Sandbox contains only the supplied specification, no existing repository in /mnt/data. Python 3.13.5, Node 22.16.0, npm 10.9.2, Git 2.47.3; about 30 GB available. FastAPI, SQLAlchemy, Alembic, pandas, numpy, sklearn, XGBoost, statsmodels, SHAP, joblib and pytest are discoverable, not runtime-validated. OR-Tools, docker and psql not found. User's Windows workspace is not accessible. Recommend Python 3.11 for compatibility, subject to dependency resolution. No installations performed.
## Milestones (proposed 16 weeks)
| Weeks | Phase | Exit gate |
|---|---|---|
|1|0 Planning|Approval|
|2–3|1 Foundation|Auth, business isolation, migrations, UI shell|
|4–5|2 Records|CRUD, CSV import, reconciled seeded data|
|6|3 Analytics|EDA, reconciled dashboard|
|7–8|4 AI|Temporal evaluation, serialized models, inference|
|9|5 Forecast|Backtests, cash projection and uncertainty|
|10–11|6 Optimization|Three strategies, shared evaluator, constraint tests|
|12|7 Digital twin|Immutable scenarios, rerun forecast and solver|
|13|8 Advanced|Segmentation, anomaly review, exports if time permits|
|14–15|9 QA|Integration, E2E, research experiments, security|
|16|10 Delivery|Reproducible deployment, report and demo|
## Team split
A: frontend and UX; B: backend and database; C: ML and forecasting; D: optimization, simulation and QA. For three members combine A with integration QA and share D's duties. All review financial invariants.
## Risks
Synthetic-only validation limits generalization; report separately. Leakage: point-in-time features and label availability. Double counting: linked settlement ledger. Solver complexity: cap horizon, time limit, report gap/status. Scope creep: defer advanced modules. Security: tenant tests and secret management. Dependency mismatch: lock versions after smoke tests. Forecast uncertainty: stress tests and explicit warnings.
## Approval decisions
Python 3.11 vs existing environment; SQLite local/PostgreSQL deployment; synthetic-first data; CBC MILP via OR-Tools; single currency per business; 16-week schedule and MVP-first scope. No code before approval.

## Approved configuration
Python 3.11, PostgreSQL exclusively, INR default, OR-Tools CBC MILP, MVP first, four members, 16 weeks. Real dataset verification before data-dependent implementation. Phase 1 uses a minimal React/TypeScript/Vite foundation with plain CSS; Tailwind/shadcn and other UI dependencies deferred until installation is possible. No solver or ML implementation in this phase.

## Phase 2 implementation decisions
Phase 1 user acceptance confirmed. Phase 2 prioritizes a reconciled ledger, shared party table, linked settlements, basic actual KPIs and isolated synthetic fixture. Detailed charts are Phase 3. Remaining metadata (discount/penalty terms, payment method, description), advanced import matching, payment reversals, pagination and audit trail are deferred; no model training or optimization yet. Keep approved 16-week plan and PostgreSQL runtime.

Phase 2 local acceptance confirmed 27 November 2026. Phase 3 analytics source delivered; run local verification before Phase 4. See PROGRESS.md and ANALYTICS_METHODOLOGY.md.

## Phase 4 delivery update
Phase 3 local acceptance confirmed by user on 28 November 2026. Phase 4 implemented explicit business-level training/inference, model metadata and Joblib persistence with 0003 migration, temporal label cutoffs, six model comparisons, calibration, residual windows, SHAP and collection ranking. Local acceptance pending; 28 sandbox tests pass. Use synthetic demo for controlled training, not unverified public payment records. Model does not beat due-date baseline MAE in initial experiment; compare with baseline in forecasting/optimization experiments. No Phase 5 implementation before acceptance.

Phase 4 accepted by user (28 November 2026). Phase 5 delivered for local acceptance: rolling operating-stream forecasts, conservative invoice collection, due-date obligations, four scenarios, reserve breach checks, frontend and export. Phase 6 remains pending until local verification; compare MILP, FIFO, greedy on identical inputs, enforce funds constraints, distinguish expected versus realized cash and preserve deferred obligations.

Phase 5 accepted locally per user (29 November 2026). Phase 6 delivered for local acceptance; CBC dependency and execution must be verified. Independent small-instance MILP/enum check passed; no claim of CBC execution. Phase 7 remains pending.

Phase 6 locally accepted by user. Phase 7 source delivered for local acceptance: Digital Twin, scenario snapshot migration 0005, lexicographic CBC delay tie-break and infeasible visualization. Phase 8 remains pending.
