"""Multi-dataset ML experiment API routes, preset benchmark templates, and challenger staging."""
from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from .dataset_registry import resolve_datasets_dir, sync_default_datasets
from .experiments_core import (
    MLExperiment,
    available_algorithms,
    cancel_experiment_job,
    execute_experiment_spec,
    partition_chronological_source,
    run_benchmark_on_splits,
    serialize_experiment,
    start_experiment_job,
)
from .features_v2 import (
    SCHEMA_FEATURES,
    SCHEMA_V1,
    SCHEMA_V2_AGNOSTIC,
    SCHEMA_V2_MONETARY,
    compute_point_in_time_features,
)
from .finance import Entry, Invoice, Party, access, rows
from .predictions import persist_model, view
from .shared import Business, D, U

router = APIRouter(prefix='/api/v1')

EXPERIMENT_PRESETS: dict[str, dict[str, Any]] = {
    'E1': {
        'code': 'E1',
        'name': 'E1: Original Dataset Baseline (USD)',
        'datasets': ['dataset_project'],
        'currency': 'USD',
        'feature_schema': SCHEMA_V1,
    },
    'E2': {
        'code': 'E2',
        'name': 'E2: IBM Accounts Receivable Only (Currency-Agnostic)',
        'datasets': ['ibm_accounts_receivable'],
        'currency': 'UNKNOWN',
        'feature_schema': SCHEMA_V2_AGNOSTIC,
    },
    'E3': {
        'code': 'E3',
        'name': 'E3: B2B Invoice Payment Only (Leakage-Free, Corrected Labels)',
        'datasets': ['b2b_invoice_payment'],
        'currency': 'UNKNOWN',
        'feature_schema': SCHEMA_V2_AGNOSTIC,
    },
    'E4': {
        'code': 'E4',
        'name': 'E4: Original + IBM Harmonized (Currency-Agnostic)',
        'datasets': ['dataset_project', 'ibm_accounts_receivable'],
        'currency': 'ALL',
        'feature_schema': SCHEMA_V2_AGNOSTIC,
    },
    'E5': {
        'code': 'E5',
        'name': 'E5: Original + B2B Harmonized (Currency-Agnostic)',
        'datasets': ['dataset_project', 'b2b_invoice_payment'],
        'currency': 'ALL',
        'feature_schema': SCHEMA_V2_AGNOSTIC,
    },
    'E6': {
        'code': 'E6',
        'name': 'E6: All Compatible Datasets (Dataset A + B + C)',
        'datasets': ['dataset_project', 'ibm_accounts_receivable', 'b2b_invoice_payment'],
        'currency': 'ALL',
        'feature_schema': SCHEMA_V2_AGNOSTIC,
    },
    'E7': {
        'code': 'E7',
        'name': 'E7: Leave-One-Dataset-Out Transfer (Train A+B -> Test C)',
        'datasets': ['dataset_project', 'ibm_accounts_receivable', 'b2b_invoice_payment'],
        'held_out_dataset': 'b2b_invoice_payment',
        'mode': 'lodo',
        'currency': 'ALL',
        'feature_schema': SCHEMA_V2_AGNOSTIC,
    },
    'E8': {
        'code': 'E8',
        'name': 'E8: Advanced Model Comparison (USD v2 Monetary)',
        'datasets': ['dataset_project'],
        'currency': 'USD',
        'feature_schema': SCHEMA_V2_MONETARY,
    },
    'E9': {
        'code': 'E9',
        'name': 'E9: Feature Ablation & Window Comparison (USD v2 No-Relationship)',
        'datasets': ['dataset_project'],
        'currency': 'USD',
        'feature_schema': SCHEMA_V2_MONETARY,
        'drop_features': ['relationship_days'],
    },
    'E10': {
        'code': 'E10',
        'name': 'E10: Experimental Survival Analysis (KM / Cox PH / Discrete)',
        'datasets': ['dataset_project'],
        'currency': 'USD',
        'mode': 'survival',
        'feature_schema': SCHEMA_V2_MONETARY,
    },
}


class ExperimentRunRequest(BaseModel):
    experiment_code: str = Field(default='custom', max_length=32)
    name: str = Field(min_length=1, max_length=200)
    business_id: int | None = None
    datasets: list[str] = Field(min_length=1)
    currency: str | None = None
    feature_schema: Literal[
        'issue-time-v1',
        'issue-time-v2-monetary',
        'issue-time-v2-currency-agnostic',
    ] = 'issue-time-v2-currency-agnostic'
    algorithms: list[str] | None = None
    held_out_dataset: str | None = None
    mode: Literal['standard', 'lodo', 'survival'] = 'standard'
    exclude_extreme_gt_days: int | None = Field(default=None, ge=30, le=3650)
    drop_features: list[str] | None = None
    keep_windows: list[int] | None = None
    seed: int = Field(default=42, ge=1, le=99999)


def _load_saved_suite() -> dict[str, Any] | None:
    candidates = [
        Path(__file__).resolve().parents[2] / 'experiments' / 'multi-dataset' / 'results.json',
        Path('/experiments/multi-dataset/results.json'),
    ]
    for p in candidates:
        if p.exists():
            try:
                import json
                return json.loads(p.read_text(encoding='utf-8'))
            except Exception:
                return None
    return None


@router.get('/experiments/catalog')
def experiments_catalog(user: U, session: D):
    registry = sync_default_datasets(session)
    return {
        'algorithms': available_algorithms(),
        'feature_schemas': {k: {'count': len(v), 'features': v} for k, v in SCHEMA_FEATURES.items()},
        'presets': list(EXPERIMENT_PRESETS.values()),
        'datasets': registry['datasets'],
        'saved_benchmark_suite': _load_saved_suite(),
    }


@router.get('/experiments')
def list_experiments(
    user: U,
    session: D,
    business_id: int | None = Query(None),
):
    if business_id is not None:
        access(session, user, business_id)
        stmt = select(MLExperiment).where(
            (MLExperiment.business_id == business_id) | (MLExperiment.business_id.is_(None))
        ).order_by(MLExperiment.id.desc())
    else:
        stmt = select(MLExperiment).where(MLExperiment.business_id.is_(None)).order_by(MLExperiment.id.desc())
    rows_exp = session.scalars(stmt).all()
    return {
        'experiments': [serialize_experiment(r) for r in rows_exp],
        'saved_benchmark_suite': _load_saved_suite(),
    }


@router.get('/experiments/{experiment_id}')
def get_experiment(experiment_id: int, user: U, session: D):
    row = session.get(MLExperiment, experiment_id)
    if row is None:
        raise HTTPException(404, 'Experiment not found')
    if row.business_id is not None:
        access(session, user, row.business_id)
    return serialize_experiment(row)


@router.post('/experiments/run', status_code=202)
def launch_experiment(req: ExperimentRunRequest, user: U, session: D):
    if req.business_id is not None:
        access(session, user, req.business_id, True)
    config = req.model_dump()
    if req.feature_schema in (SCHEMA_V1, SCHEMA_V2_MONETARY):
        if len(req.datasets) > 1 or any(d in ('ibm_accounts_receivable', 'b2b_invoice_payment') for d in req.datasets):
            raise HTTPException(
                422,
                'Monetary schemas require a single known currency (USD or CAD). Use issue-time-v2-currency-agnostic for unknown-currency or cross-dataset runs.',
            )
    try:
        sf = sessionmaker(bind=session.get_bind(), expire_on_commit=False)
        exp = start_experiment_job(
            session=session,
            session_factory=sf,
            experiment_code=req.experiment_code,
            name=req.name,
            config=config,
            business_id=req.business_id,
        )
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))
    return serialize_experiment(exp)


@router.post('/experiments/{experiment_id}/cancel')
def cancel_experiment(experiment_id: int, user: U, session: D):
    row = session.get(MLExperiment, experiment_id)
    if row is None:
        raise HTTPException(404, 'Experiment not found')
    if row.business_id is not None:
        access(session, user, row.business_id, True)
    updated = cancel_experiment_job(session, experiment_id)
    return serialize_experiment(updated)


@router.post('/business/{business_id}/ml/train-challenger', status_code=201)
def train_business_challenger(
    business_id: int,
    user: U,
    session: D,
    source: Literal['business_history', 'external_research'] = Query('business_history'),
    dataset_key: str = Query('dataset_project'),
):
    """Train an experimental v2 challenger model WITHOUT replacing or auto-activating the champion model."""
    b = access(session, user, business_id, True)
    today = date.today()
    if source == 'external_research':
        if dataset_key != 'dataset_project' or b.currency not in ('USD', 'CAD'):
            raise HTTPException(
                422,
                'External challenger staging requires a matching known-currency cohort (USD or CAD from dataset_project). Unknown-currency datasets cannot be activated for operational businesses.',
            )
        res = execute_experiment_spec(
            'challenger-external',
            {
                'datasets': [dataset_key],
                'currency': b.currency,
                'feature_schema': SCHEMA_V2_MONETARY,
                'seed': 42,
            },
        )
        bundle = res['challenger_bundle']
        bundle['schema'] = SCHEMA_V2_MONETARY
        bundle['external_currency'] = b.currency
        clf_test = res['metrics']['selected_classification_test']
        reg_test = res['metrics']['selected_regression_test']
        due_mae = res['metrics']['baselines']['regression']['contractual_due_date']['mae']
        hist_mae = res['metrics']['baselines']['regression']['historical_customer_mean']['mae']
        gate_checks = {
            'classifier_discrimination': (clf_test.get('roc_auc') or 0.0) > 0.5,
            'classifier_brier': clf_test['brier'] < res['metrics']['baselines']['classification']['constant_prior_rate']['brier'],
            'regression_mae': reg_test['mae'] < min(due_mae, hist_mae),
        }
        meta = {
            'schema': SCHEMA_V2_MONETARY,
            'features': bundle['feature_names'],
            'currency': b.currency,
            'training_protocol': 'v2-experimental-challenger',
            'role': 'challenger',
            'dataset_label': f'Experimental v2 {b.currency} challenger ({dataset_key})',
            'dataset_lineage': res['dataset_fingerprints'],
            'selected_classifier': res['metrics']['selected_classifier'],
            'selected_regressor': res['metrics']['selected_regressor'],
            'decision_threshold': res['metrics']['decision_threshold'],
            'selected_calibrated_test': clf_test,
            'selected_regression_test': reg_test,
            'baselines': {
                'always_majority_class': res['metrics']['baselines']['classification']['always_majority_class'],
                'due_date_regression': res['metrics']['baselines']['regression']['contractual_due_date'],
                'historical_mean_regression': res['metrics']['baselines']['regression']['historical_customer_mean'],
            },
            'classification_leaderboard': res['metrics']['classification_leaderboard'],
            'regression_leaderboard': res['metrics']['regression_leaderboard'],
            'global_shap': res['metrics']['shap_summary'],
            'calibration_bins': clf_test.get('calibration_curve', []),
            'split': {
                'validation_start': res['partition_summary']['per_source'][dataset_key]['cutoffs'][0],
                'test_start': res['partition_summary']['per_source'][dataset_key]['cutoffs'][-1],
                'as_of': res['partition_summary']['per_source'][dataset_key]['as_of'],
                'cohort_counts': res['partition_summary']['per_source'][dataset_key]['raw_cohort_counts'],
                'settled_counts': res['partition_summary']['per_source'][dataset_key]['matured_counts'],
                'excluded_counts': res['partition_summary']['per_source'][dataset_key]['excluded_censored_counts'],
            },
            'interval_coverage': reg_test.get('split_conformal_coverage', 0.0),
            'external_dataset': {
                'currency': b.currency,
                'sha256': res['dataset_fingerprints'][dataset_key],
                'source': f'{dataset_key} (research challenger; provenance unverified)',
                'usable_rows': sum(res['partition_summary']['per_source'][dataset_key]['raw_cohort_counts']),
                'settled': sum(res['partition_summary']['per_source'][dataset_key]['matured_counts']),
                'unsettled': sum(res['partition_summary']['per_source'][dataset_key]['excluded_censored_counts']),
                'customers': 0,
                'assumptions': 'v2 point-in-time monetary schema; never auto-activated.',
            },
            'validation_gate': {
                'passed': all(gate_checks.values()),
                'checks': gate_checks,
                'classification': clf_test,
                'constant_classifier': res['metrics']['baselines']['classification']['constant_prior_rate'],
                'regression': reg_test,
                'due_date': res['metrics']['baselines']['regression']['contractual_due_date'],
                'historical_delay': res['metrics']['baselines']['regression']['historical_customer_mean'],
                'warning': 'Challenger staged inactive; explicit user review and activation required.',
            },
            'trained_at': datetime.now(timezone.utc).isoformat(),
            'versions': res['reproducibility']['versions'],
        }
        m = persist_model(session, b, bundle, meta, activate=False)
        return view(m)

    # Business history v2 challenger
    parties = rows(session, Party, business_id)
    invs = rows(session, Invoice, business_id)
    ents = rows(session, Entry, business_id)
    cust_ids = {p.id for p in parties if p.kind == 'customer'}
    paid_map: dict[int, tuple[date, float]] = {}
    sums: dict[int, int] = {}
    max_day: dict[int, date] = {}
    for e in ents:
        if e.invoice_id is not None and e.direction == 'inflow' and e.day <= today:
            sums[e.invoice_id] = sums.get(e.invoice_id, 0) + e.amount
            if e.invoice_id not in max_day or e.day > max_day[e.invoice_id]:
                max_day[e.invoice_id] = e.day
    harmonized = []
    for i in invs:
        if i.party_id not in cust_ids or i.issue_date > today:
            continue
        tot_paid = sums.get(i.id, 0)
        s_date = max_day[i.id] if tot_paid == i.amount and i.id in max_day else None
        delay = (s_date - i.due_date).days if s_date is not None else None
        harmonized.append({
            'dataset_source': f'business_{business_id}',
            'source_invoice_id': str(i.id),
            'source_customer_id': str(i.party_id),
            'namespaced_customer_id': f'business_{business_id}:{i.party_id}',
            'namespaced_invoice_id': f'business_{business_id}:{i.id}',
            'invoice_amount': float(i.amount) / 100.0,
            'currency': b.currency,
            'currency_known': True,
            'issue_date': i.issue_date,
            'due_date': i.due_date,
            'settlement_date': s_date,
            'payment_terms_days': (i.due_date - i.issue_date).days,
            'signed_payment_delay': delay,
            'late_payment_label': (1 if delay > 0 else 0) if delay is not None else None,
            'settlement_observed': s_date is not None,
            'observation_cutoff': today,
            'source_record_hash': str(i.id),
            'validation_status': 'valid',
            'provenance_metadata': {},
            'extra_attrs': {},
        })
    if len(harmonized) < 100:
        raise HTTPException(422, 'Insufficient customer invoice history to train a v2 experimental challenger.')

    feats = compute_point_in_time_features(harmonized, schema=SCHEMA_V2_MONETARY, as_of=today)
    cohorts, pmeta = partition_chronological_source(feats, as_of=today)
    if any(len(c) < 15 or len({r['delay'] > 0 for r in c}) < 2 for c in cohorts):
        raise HTTPException(422, 'Insufficient matured invoices across chronological splits for v2 challenger.')

    bench = run_benchmark_on_splits(cohorts[0], cohorts[1], cohorts[2], cohorts[3], SCHEMA_FEATURES[SCHEMA_V2_MONETARY])
    bundle = bench.pop('challenger_bundle')
    bundle['schema'] = SCHEMA_V2_MONETARY
    meta = {
        'schema': SCHEMA_V2_MONETARY,
        'features': bundle['feature_names'],
        'currency': b.currency,
        'training_protocol': 'v2-experimental-challenger',
        'role': 'challenger',
        'dataset_label': 'Synthetic demo (v2 challenger)' if b.industry == 'Wholesale (synthetic)' else 'Business history (v2 challenger)',
        'selected_classifier': bench['selected_classifier'],
        'selected_regressor': bench['selected_regressor'],
        'decision_threshold': bench['decision_threshold'],
        'selected_calibrated_test': bench['selected_classification_test'],
        'selected_regression_test': bench['selected_regression_test'],
        'baselines': {
            'always_majority_class': bench['baselines']['classification']['always_majority_class'],
            'due_date_regression': bench['baselines']['regression']['contractual_due_date'],
        },
        'global_shap': bench['shap_summary'],
        'calibration_bins': bench['selected_classification_test'].get('calibration_curve', []),
        'split': {
            'validation_start': pmeta['cutoffs'][0],
            'test_start': pmeta['cutoffs'][-1],
            'as_of': pmeta['as_of'],
            'cohort_counts': pmeta['raw_cohort_counts'],
            'settled_counts': pmeta['matured_counts'],
            'excluded_counts': pmeta['excluded_censored_counts'],
        },
        'interval_coverage': bench['selected_regression_test'].get('split_conformal_coverage', 0.0),
        'trained_at': datetime.now(timezone.utc).isoformat(),
        'versions': {'sklearn': __import__('sklearn').__version__, 'xgboost': __import__('xgboost').__version__, 'numpy': __import__('numpy').__version__, 'shap': __import__('shap').__version__, 'joblib': __import__('joblib').__version__},
    }
    m = persist_model(session, b, bundle, meta, activate=False)
    return view(m)
