# Proposed relational schema
All business-owned tables include business_id, id, created_at, updated_at; enforce tenant-consistent foreign keys and indexes. Monetary values integer minor units; dates business-local, timestamps UTC. Single currency per business.
| Table | Key fields / relationships |
|---|---|
|users|unique email, password_hash|
|businesses|name, currency, opening_balance, opening_date, reserve, timezone|
|business_members|user_id, business_id, role; unique pair|
|customers / suppliers|name, terms; supplier criticality|
|invoices|type, customer_id or supplier_id (exclusive), external_ref, issue/due date, amount, penalty/discount terms; unique business/type/ref|
|payments|invoice_id, amount, date, unique transaction_id|
|transactions|date, signed direction, amount, category, external_ref, status; unique import key|
|recurring_expenses|amount, cadence, start/end, category|
|model_versions|task, version, artifact path, schema, metrics, dataset hash|
|payment_predictions|invoice_id, model_version_id, as_of, probability, delay, explanation|
|cashflow_forecasts / forecast_points|run metadata; date, inflow/outflow, balance, interval|
|optimization_runs / optimization_schedule_items|forecast_id, strategy, status, weights, metrics; invoice_id, payment date or deferred|
|scenarios / scenario_results|assumptions, baseline run, result run IDs|
|anomaly_alerts|transaction_id, score, reviewed_at|
|notifications / audit_logs|event, actor, entity, timestamp|
## Invariants
Outstanding = invoice amount minus valid payments (discount adjustments explicitly recorded). Settlement creates exactly one linked cash transaction atomically. Cash balance = opening balance plus posted ledger movements after opening date. Prevent overpayment, cross-tenant references, invalid dates and duplicate imports. Derive invoice status as of requested date. Restrict deletion of settled records; use audited reversal. Index business/date, business/status/due date and invoice/payment relationships.
```mermaid
erDiagram
 USERS ||--o{ BUSINESS_MEMBERS : joins
 BUSINESSES ||--o{ BUSINESS_MEMBERS : has
 BUSINESSES ||--o{ CUSTOMERS : owns
 BUSINESSES ||--o{ SUPPLIERS : owns
 CUSTOMERS o|--o{ INVOICES : receivable
 SUPPLIERS o|--o{ INVOICES : payable
 INVOICES ||--o{ PAYMENTS : settles
 PAYMENTS o|--|| TRANSACTIONS : links
 INVOICES ||--o{ PAYMENT_PREDICTIONS : predicts
 CASHFLOW_FORECASTS ||--o{ FORECAST_POINTS : contains
 OPTIMIZATION_RUNS ||--o{ OPTIMIZATION_SCHEDULE_ITEMS : contains
 SCENARIOS ||--o{ SCENARIO_RESULTS : produces
```

## Phase 1 implementation
Migration 0001 creates users, login_sessions (hashed opaque session token, user FK, expiry), businesses, business_members. Business profile also includes industry, size, currency, opening date, minor-unit balance/reserve, horizon. Remaining tables are proposed only. No SQLite fallback. Timezone and timestamp/audit fields remain to be added before financial ledger implementation.

## Phase 2 implemented physical schema (migration 0002)
The earlier schema is a target, not a claim of current implementation. `parties` combines customers and suppliers with business_id, kind, name, terms and priority. `invoices` references a party and business; reference unique within business, amount positive and due_date >= issue_date. `transactions` has business_id, reference, direction, amount, day, category and nullable invoice_id. Linked transactions are the authoritative payment records (no separate payment table yet), preventing duplicate cash counting. Outstanding is derived from linked entries. Foreign keys restrict deletion of linked records. Business-row locking serializes financial writes in PostgreSQL; application access checks enforce tenant scope. Cross-tenant composite database constraints and concurrent PostgreSQL verification are future hardening. Migration adds tables only; existing users/businesses untouched.

## Phase 3
No schema change. Analytics derives historical cash flow, aging, customer settlement behaviour and data quality from existing Phase 2 tables. Alembic 0002 remains head.

## Phase 4 additive migration 0003 (implemented)
`model_versions`: integer primary key `id`, indexed `business_id` FK to businesses, timezone-aware `created_at`, `schema_version` VARCHAR(40), `metrics` JSON (version metadata, dataset fingerprint, evaluation, provenance), `artifact` BYTEA (server-generated Joblib bundle). One-to-many business/model versions; newest id used for inference. Existing ledger/party/invoice tables unchanged. No predictions table yet: predictions computed from current ledger using saved models and returned with generation time/model version. No uploaded artifacts. Retention and explicit rollback/version selection deferred.

## Phase 5
No schema change; Alembic head remains 0003. Forecasting is read-only, calculated from business opening balance, transactions, parties, invoices and existing model_versions. No forecast snapshots persisted in MVP; JSON export provided. Existing account, business, and model artifacts retained.

Phase 6 additive migration `0004`: invoices.late_bps INTEGER NOT NULL DEFAULT 0; invoices.discount_bps INTEGER NOT NULL DEFAULT 0; invoices.discount_deadline DATE NULL. Validation in API; no new tables. Plans are computed on demand and exported, not persisted. 

## Migration 0005
`twin_scenarios`: integer id PK, business_id FK to businesses (cascade delete, indexed), name varchar(100), created timezone-aware datetime, result JSON. Separate simulation snapshots; no updates to authoritative financial tables. Rename only changes name.

## Migration 0006: model selection
`active_models(business_id PK FK businesses.id ON DELETE CASCADE, model_id NULL FK model_versions.id)`. One pointer per business; null means explicitly deactivated, absent row means legacy latest compatible local model. External candidates are stored in existing model_versions metrics/artifact; business currency and external dataset/gate metadata are attached to the model. Application checks enforce same business and currency; no changes to historical financial records, or saved scenario snapshots. Migration is additive. Database backup includes trained model bytes and pointers.
