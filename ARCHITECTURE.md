# Architecture
React/TypeScript/Vite/Tailwind/shadcn, TanStack Query, Zod, React Hook Form, Recharts, Lucide. FastAPI/Pydantic/SQLAlchemy/Alembic, PostgreSQL with SQLite fallback. Modular monolith; service boundaries for records, analytics, ML, forecasts, optimization, scenarios and reports. Training offline; inference loads trusted versioned artifacts. Persist run inputs, as-of date, model versions and outputs. Tenant scope on every query. Use secure password hashing and HTTP-only session cookies with CSRF protection; CORS allowlist. No paid APIs.
```mermaid
flowchart TD
 A[React UI] --> B[FastAPI routes and auth]
 B --> C[Business services]
 C --> D[(Relational database)]
 C --> E[Point-in-time features and ML]
 E --> F[Forecast]
 F --> G[Payment optimizer]
 G --> H[Scenario comparison]
 H --> C
```
## UI plan
Navy/slate, emerald accent, amber/red risk, light/dark modes, Inter, responsive sidebar. Landing and onboarding; dashboard with cash, AR/AP, aging and forecast; searchable transaction/invoice/customer/supplier tables; prediction center with explanations and metrics; forecast workspace with uncertainty; optimization comparison and payment calendar; twin sliders and baseline comparison; anomaly review, reports and settings. Each screen has loading/error/empty states, keyboard access and real API actions. No fabricated metrics. Historical vs projected data clearly labeled.
## Knowledge representation
Relational entities and explicit Python rules for overdue status, discount eligibility, cash conservation and reserve warnings. ML estimates inform rules and optimization; not causal proof. Scenarios use copies of assumptions, not ledger mutations.

## Phase 4 implementation extension
React Finance workspace -> AI Predictions -> FastAPI business-scoped `/ml` routes -> ledger/parties/invoices read -> `ml_core.prepare` -> `train` (explicit) -> `model_versions` (PostgreSQL JSON metadata + trusted Joblib BYTEA); `infer` reads latest stored artifact and current snapshot, returns open receivable estimates without retraining or changing ledger. SHAP explanations on demand. Synchronous local training holds existing business write lock; background worker and rate limiting deferred. Phase 5 forecasting should combine predicted receipts with a due-date baseline and separate operating flows, not count linked settlements twice.

## Phase 5 data flow
Business ledger → historical standalone flow series → rolling-origin model comparison → operating projections; open receivables + saved issue-time ML → future collection weights / matured landmark or policy fallback; open payables → due-date obligations; combine into daily scenario cash conservation → reserve risk metrics → Forecasting UI and JSON export. No financial record mutation; no optimizer yet.

Phase 6 adds optimization.py (business-scoped API and common forecast input construction), optimization_core.py (shared objective, heuristics, sparse CBC MILP, exact ledger verification), Optimization.tsx (controls, comparison and schedule). All algorithms use same snapshot and never execute payments.

## Phase 7
Financial Digital Twin orchestration: one forecast snapshot → baseline and shock transformations → common scheduler comparison per case → due-date versus optimized cash paths → optional saved JSON snapshot. The solver has primary financial cost and secondary lateness stages; diagnostics are separate from feasible recommendations.

## External-model lifecycle
Private CSV → currency-specific chronological validation → server-generated compatible bundle + dataset/gate metadata → model_versions (staged) → explicit authenticated selection pointer in active_models → common inference resolver → Predictions, Maintenance, Forecasting → Optimization and Digital Twin. Candidate training is a trusted local CLI operation; application endpoints do not accept arbitrary serialized models. External training features do not replace the ledger. Historical Digital Twin snapshots retain their model ID.
