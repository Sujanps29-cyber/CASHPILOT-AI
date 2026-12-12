# External invoice models — Phase 9 integration

## What is included
The supplied export has 50,000 rows. Deduplicated and validated cohorts contain 44,884 USD invoices and 3,818 CAD invoices. The source, licensing and interpretation of `posting_date`, `clear_date`, and `total_open_amount` remain unverified. Keep the CSV private. Models are trained separately by currency; the INR demonstration and the ledger are not converted or replaced. USD/CAD models are issue-time estimates with settled-only training and possible selection bias, not survival models or production-validated credit models.

The existing `model_versions` table stores the server-generated joblib bundle and metadata. Migration `0006` adds `active_models`, a per-business selection pointer. Existing businesses without a pointer retain their newest compatible local model. A staged external candidate never becomes active merely because it is newer. Explicitly activating a model updates the pointer; selecting a prior compatible model rolls back, and deactivation writes a null pointer to use contractual/conservative forecasts. Saved Digital Twin snapshots retain their original model version. Local model training remains explicitly activated as before. Existing models with incompatible dependency versions are not served.

## Installation (Windows PowerShell)
1. Stop the frontend with Ctrl+C. From the repository root, stop only the API and start the database. Verify it is healthy. Back up PostgreSQL before upgrading:

```powershell
# From the repository root (cashpilot-ai)
docker compose stop api
docker compose up -d db
docker compose ps
New-Item -ItemType Directory -Force '.\backups'
docker compose exec -T db pg_dump -U cashpilot -d cashpilot -Fc -f /tmp/cashpilot-pre-registry.dump
docker compose cp db:/tmp/cashpilot-pre-registry.dump .\backups\cashpilot-pre-registry.dump
Get-Item '.\backups\cashpilot-pre-registry.dump'
```

2. Extract the complete project ZIP elsewhere and merge its `cashpilot-ai` contents into the existing root. Preserve `.env`, `datasets/dataset_project.csv`, previously saved results, `frontend/node_modules`, and the PostgreSQL volume. Do not delete the old project or run `docker compose down -v`.

```powershell
docker compose up --build -d
docker compose ps -a
docker compose exec api alembic current
docker compose exec api python -m scripts.check_imports
docker compose exec api python -m pytest -v
```

Expected migration: `0006 (head)`. Expected local suite: 62 passed, including the two CBC tests skipped in the sandbox. Stop if any command fails; inspect `docker compose logs --tail=50 api`.

3. Start frontend in a separate terminal:

```powershell
cd .\frontend
npm install --include=dev
npm run build
npm run dev
```

## Stage models from the uploaded CSV
The earlier evaluation JSON files are metrics, not trained estimator artifacts. A new local training run is required to persist actual weights. The CLI prints progress during preprocessing, each candidate fit, calibration, walk-forward validation and serialization. It does not require a running browser, but the API container and migrated database must be running. Training is synchronous and may be computationally expensive. No browser upload of pickle/joblib artifacts is supported. The CLI is a trusted local Docker administrator operation; browser access to a staged model remains business-scoped and authenticated.

Create two separate **test** businesses in the app using Add business, one USD and one CAD. Do not change the existing INR demo or enter real financial data for testing. Use suitable opening cash, reserve and date for each hypothetical business. In each Maintenance tab, refresh the Model registry and note the shown business ID. The CLI refuses mismatched currencies before starting training. IDs below are collected interactively so no existing business ID is guessed.

```powershell
# From the repository root (cashpilot-ai)
Test-Path .\datasets\dataset_project.csv
docker compose cp .\datasets\dataset_project.csv api:/tmp/dataset_project.csv
$usdId = Read-Host 'Enter the USD business ID from Maintenance'
docker compose exec api python -u -m scripts.evaluate_supplied /tmp/dataset_project.csv --currency USD --business-id $usdId --output /tmp/usd-candidate-results.json
docker compose cp api:/tmp/usd-candidate-results.json .\datasets\usd-candidate-results.json
$cadId = Read-Host 'Enter the CAD business ID from Maintenance'
docker compose exec api python -u -m scripts.evaluate_supplied /tmp/dataset_project.csv --currency CAD --business-id $cadId --output /tmp/cad-candidate-results.json
docker compose cp api:/tmp/cad-candidate-results.json .\datasets\cad-candidate-results.json
```

The previous benchmark-only command (without `--business-id`) remains supported and does not write the database. Candidate output names above preserve the earlier evaluation JSONs. A completed candidate run stores a model version in PostgreSQL and reports its ID and validation gate; it does not automatically activate that version. The ZIP does not contain the raw data or serialized external models. If interrupted before persistence, training must be restarted. No intermediate checkpoints or ETA are implemented.

## Development baseline screen and activation
A candidate is selected on chronological development data, never by maximizing the held-out test scores. The classifier is chosen by tuning ROC-AUC (then Brier); calibration and threshold selection use a later development cohort. The screen requires: (1) development ROC-AUC > 0.5; (2) Brier below the constant training-prevalence predictor; and (3) tuning regression MAE below both the zero-delay and prior-mean-delay baselines. The regression candidate itself is selected by tuning MAE. This is a development screen, not an independent approval of generalization. The threshold cohort may also be used for fitting the calibrator when matured examples are scarce. Test metrics are displayed separately and not used to change model selection. A failed gate blocks external activation; the candidate and report remain available. Threshold-related false alerts and missed risks must be reviewed independently.

In Maintenance → Model registry, refresh, inspect candidate metrics and gate, and only then select **Activate / roll back to this version** and confirm. Select an older compatible version to roll back, or **Deactivate model / contractual fallback** if no model should be used. No transactions are created, altered or deleted. User-confirmed local training remains supported by AI Predictions and Maintenance.

## End-to-end manual checks
- Check the INR demo still has its previous model and unchanged ledger. Attempt staging with its ID and USD: expect refusal.
- In the matching USD/CAD test business, stage a candidate and verify the active version is unchanged until explicit activation. If the gate fails, activation must be blocked; do not override the policy.
- Create a hypothetical customer and one outstanding invoice with issue date not in the future and future due date in that test business (not in the actual INR business). Generate AI Predictions; inspect model ID, predicted delay, calibrated probability and SHAP explanation. Empty ledgers correctly yield no predictions.
- Run Forecasting using the expected scenario, Optimization using expected receipts, and Digital Twin using a normal scenario. They reference the active version; baseline contractual forecast still uses due dates. External warnings identify transfer limitations. Expired estimates still use the existing local landmark or conservative fallback. Saved scenarios preserve the original model reference.
- Activate another compatible version, or train a local model if the business has sufficient history; then select the prior version. For a business with only one candidate, test deactivation and reactivation instead. Reload the page, rerun the forecast, check the selected version and confirm unchanged financial records.
- Export evaluation JSON from the registry. Results are metadata only; model bytes remain in trusted database storage.

## Measured evidence and limitations
`experiments/phase9-supplied/usd-results-reported.json` is the user-reported local benchmark summary, not a fresh run: 1,621 test invoices, ROC-AUC .769346, recall .773356, F1 .611491, MAE 3.51447 vs due-date 4.94016 and historical-delay 4.09929 days. Full USD model serialization and new development gate must be computed locally. No USD gate status is inferred from the old JSON.

`experiments/phase9-supplied/cad-candidate-recheck.json` is the fresh sandbox evaluation using the original supplied CSV, including development gate and actual serialized artifact roundtrip. It reproduced CAD held-out AUC .925689, F1 .841584, and MAE 4.26629 days on 149 held-out invoices. The development gate passed (Brier .18306 vs .28154, validation MAE 2.83003 vs due-date 4.63053 and prior-mean 3.01065); however, held-out MAE is worse than the historical-delay baseline (3.6838 days), and the always-late baseline has better held-out F1. Review before activation. Artifact bytes were serialized and loaded in memory; there was no local PostgreSQL write and the model artifact itself is not distributed.

Regression tests use isolated SQLite and a controlled 400-row synthetic CSV fixture. Gate pass metadata is injected only in the integration test to exercise model switching independently of benchmark quality; production staging computes it directly from development metrics. Model transfer to other businesses, unseen-customer generalization, source rights, actual settlement-field semantics, censoring-aware evaluation, concurrent-user load, frontend browser verification and real PostgreSQL migration remain outstanding. This package is not a claim of production readiness.
