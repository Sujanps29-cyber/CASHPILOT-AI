"""Controlled multi-dataset ML experiment engine and Champion-Challenger evaluation.

Executes reproducible chronological experiments (E1-E10 and custom configurations),
fits all preprocessing strictly on training splits, prevents future/target leakage,
evaluates extended classifiers/regressors/ensembles/survival models, and persists
results to PostgreSQL/SQLite without altering operational ledgers or active models.
"""
from __future__ import annotations

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
import hashlib
import json
import math
import time
from threading import Lock
from typing import Any

import numpy as np
from sklearn.base import clone
from sklearn.ensemble import (
    ExtraTreesClassifier,
    ExtraTreesRegressor,
    HistGradientBoostingClassifier,
    HistGradientBoostingRegressor,
    RandomForestClassifier,
    RandomForestRegressor,
)
from sklearn.linear_model import HuberRegressor, LogisticRegression, Ridge
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    log_loss,
    mean_absolute_error,
    mean_squared_error,
    median_absolute_error,
    precision_recall_curve,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, select
from sqlalchemy.orm import Mapped, mapped_column, Session
from xgboost import XGBClassifier, XGBRegressor
import joblib, shap, sklearn, xgboost

from .dataset_registry import load_harmonized_dataset, resolve_dataset_path
from .features_v2 import (
    FEATURES_V1,
    FEATURES_V2_AGNOSTIC,
    FEATURES_V2_MONETARY,
    SCHEMA_FEATURES,
    SCHEMA_V1,
    SCHEMA_V2_AGNOSTIC,
    SCHEMA_V2_MONETARY,
    apply_preprocessor,
    build_train_only_preprocessor,
    compute_point_in_time_features,
)
from .shared import Base
from .survival_core import run_survival_experiment

try:
    from lightgbm import LGBMClassifier, LGBMRegressor  # type: ignore
    HAS_LIGHTGBM = True
except Exception:
    LGBMClassifier = None
    LGBMRegressor = None
    HAS_LIGHTGBM = False

try:
    from catboost import CatBoostClassifier, CatBoostRegressor  # type: ignore
    HAS_CATBOOST = True
except Exception:
    CatBoostClassifier = None
    CatBoostRegressor = None
    HAS_CATBOOST = False

# Single-worker executor prevents concurrent memory-intensive training jobs
_JOB_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix='ml-exp')
_ACTIVE_JOB_LOCK = Lock()
_CANCEL_REQUESTED: set[int] = set()
_RUNNING_EXPERIMENT_ID: int | None = None


class SoftVotingEnsemble:
    """Picklable soft-voting binary classifier over top validated base models."""

    def __init__(self, members: list[tuple[str, Any]]):
        self.members = members
        self.classes_ = np.array([0, 1])

    def predict_proba(self, x: np.ndarray) -> np.ndarray:
        probs = [m.predict_proba(x)[:, 1] for _, m in self.members]
        p1 = np.mean(probs, axis=0)
        return np.column_stack([1.0 - p1, p1])


class MLExperiment(Base):
    __tablename__ = 'ml_experiments'

    id: Mapped[int] = mapped_column(primary_key=True)
    experiment_code: Mapped[str] = mapped_column(String(32), index=True)
    name: Mapped[str] = mapped_column(String(200))
    business_id: Mapped[int | None] = mapped_column(
        ForeignKey('businesses.id', ondelete='CASCADE'), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(32))
    progress_message: Mapped[str] = mapped_column(String(255))
    config: Mapped[dict] = mapped_column(JSON)
    dataset_fingerprints: Mapped[dict] = mapped_column(JSON)
    dataset_versions: Mapped[dict] = mapped_column(JSON)
    feature_schema: Mapped[str] = mapped_column(String(64))
    feature_count: Mapped[int] = mapped_column(Integer)
    partition_summary: Mapped[dict] = mapped_column(JSON)
    metrics: Mapped[dict] = mapped_column(JSON)
    warnings: Mapped[list] = mapped_column(JSON)
    reproducibility: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


def available_algorithms() -> dict[str, Any]:
    clf = [
        'Logistic Regression',
        'Random Forest',
        'XGBoost',
        'Extra Trees',
        'HistGradientBoosting',
        'Soft Voting Ensemble',
    ]
    reg = [
        'Ridge',
        'Huber Regressor',
        'Random Forest',
        'Extra Trees',
        'HistGradientBoosting (MSE)',
        'HistGradientBoosting (MAE)',
        'XGBoost',
    ]
    if HAS_LIGHTGBM:
        clf.append('LightGBM')
        reg.append('LightGBM')
    if HAS_CATBOOST:
        clf.append('CatBoost')
        reg.append('CatBoost')
    return {
        'classifiers': clf,
        'regressors': reg,
        'optional_packages': {'lightgbm': HAS_LIGHTGBM, 'catboost': HAS_CATBOOST},
    }


def _bootstrap_ci(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    metric_fn,
    n_boot: int = 100,
    seed: int = 42,
) -> dict[str, float] | None:
    if len(y_true) < 30:
        return None
    rng = np.random.default_rng(seed)
    vals = []
    n = len(y_true)
    for _ in range(n_boot):
        idx = rng.integers(0, n, size=n)
        yt = y_true[idx]
        yp = y_pred[idx]
        try:
            if len(np.unique(yt)) < 2 and metric_fn.__name__ in ('roc_auc_score', 'average_precision_score'):
                continue
            vals.append(float(metric_fn(yt, yp)))
        except Exception:
            continue
    if len(vals) < 20:
        return None
    return {
        'ci95_low': round(float(np.quantile(vals, 0.025)), 4),
        'ci95_high': round(float(np.quantile(vals, 0.975)), 4),
    }


def compute_classification_metrics(
    y_true: np.ndarray,
    probs: np.ndarray,
    threshold: float = 0.5,
    include_curves: bool = False,
    with_bootstrap: bool = False,
) -> dict[str, Any]:
    y_bin = np.asarray(y_true, dtype=int)
    p = np.clip(np.asarray(probs, dtype=float), 1e-6, 1.0 - 1e-6)
    pred = (p >= threshold).astype(int)
    has_both = len(np.unique(y_bin)) >= 2

    out: dict[str, Any] = {
        'count': int(len(y_bin)),
        'positive_rate': round(float(np.mean(y_bin)), 4) if len(y_bin) else 0.0,
        'accuracy': round(float(accuracy_score(y_bin, pred)), 4),
        'balanced_accuracy': round(float(balanced_accuracy_score(y_bin, pred)), 4) if has_both else round(float(accuracy_score(y_bin, pred)), 4),
        'precision': round(float(precision_score(y_bin, pred, zero_division=0)), 4),
        'recall': round(float(recall_score(y_bin, pred, zero_division=0)), 4),
        'f1': round(float(f1_score(y_bin, pred, zero_division=0)), 4),
        'roc_auc': round(float(roc_auc_score(y_bin, p)), 4) if has_both else None,
        'pr_auc': round(float(average_precision_score(y_bin, p)), 4) if has_both else None,
        'brier': round(float(brier_score_loss(y_bin, p)), 4),
        'log_loss': round(float(log_loss(y_bin, p, labels=[0, 1])), 4),
        'confusion_matrix': confusion_matrix(y_bin, pred, labels=[0, 1]).tolist(),
    }

    if with_bootstrap and has_both:
        out['roc_auc_ci95'] = _bootstrap_ci(y_bin, p, roc_auc_score)
        out['pr_auc_ci95'] = _bootstrap_ci(y_bin, p, average_precision_score)
        out['f1_ci95'] = _bootstrap_ci(y_bin, pred, lambda yt, yp: f1_score(yt, yp, zero_division=0))

    if include_curves and has_both:
        fpr, tpr, _ = roc_curve(y_bin, p)
        roc_idx = np.linspace(0, len(fpr) - 1, min(25, len(fpr)), dtype=int)
        out['roc_curve'] = [
            {'fpr': round(float(fpr[i]), 4), 'tpr': round(float(tpr[i]), 4)}
            for i in roc_idx
        ]
        prec_c, rec_c, _ = precision_recall_curve(y_bin, p)
        pr_idx = np.linspace(0, len(prec_c) - 1, min(25, len(prec_c)), dtype=int)
        out['pr_curve'] = [
            {'recall': round(float(rec_c[i]), 4), 'precision': round(float(prec_c[i]), 4)}
            for i in pr_idx
        ]
        bins = []
        for j in range(5):
            lo, hi = j / 5.0, (j + 1) / 5.0 if j < 4 else 1.000001
            mask = (p >= lo) & (p < hi)
            if np.any(mask):
                bins.append({
                    'bin': f'{int(lo*100)}–{int(min(1.0, hi)*100)}%',
                    'count': int(np.sum(mask)),
                    'mean_probability': round(float(np.mean(p[mask])), 4),
                    'observed_fraction': round(float(np.mean(y_bin[mask])), 4),
                })
        out['calibration_curve'] = bins

    return out


def compute_regression_metrics(
    y_true: np.ndarray,
    preds: np.ndarray,
    due_baseline_mae: float | None = None,
    hist_mean_mae: float | None = None,
    hist_median_mae: float | None = None,
    with_bootstrap: bool = False,
) -> dict[str, Any]:
    y = np.asarray(y_true, dtype=float)
    p = np.asarray(preds, dtype=float)
    abs_err = np.abs(y - p)
    mae = float(mean_absolute_error(y, p))
    rmse = float(np.sqrt(mean_squared_error(y, p)))
    med_ae = float(median_absolute_error(y, p))
    r2 = float(r2_score(y, p)) if len(y) >= 2 and np.std(y) > 0 else None

    out: dict[str, Any] = {
        'count': int(len(y)),
        'mae': round(mae, 4),
        'rmse': round(rmse, 4),
        'median_ae': round(med_ae, 4),
        'r2': round(r2, 4) if r2 is not None else None,
        'p50_ae': round(float(np.quantile(abs_err, 0.50)), 4),
        'p90_ae': round(float(np.quantile(abs_err, 0.90)), 4),
        'p95_ae': round(float(np.quantile(abs_err, 0.95)), 4),
    }
    if due_baseline_mae and due_baseline_mae > 0:
        out['improvement_vs_due_date_pct'] = round(100.0 * (due_baseline_mae - mae) / due_baseline_mae, 2)
    if hist_mean_mae and hist_mean_mae > 0:
        out['improvement_vs_hist_mean_pct'] = round(100.0 * (hist_mean_mae - mae) / hist_mean_mae, 2)
    if hist_median_mae and hist_median_mae > 0:
        out['improvement_vs_hist_median_pct'] = round(100.0 * (hist_median_mae - mae) / hist_median_mae, 2)
    if with_bootstrap and len(y) >= 30:
        out['mae_ci95'] = _bootstrap_ci(y, p, mean_absolute_error)
    return out


def partition_chronological_source(
    records: list[dict[str, Any]],
    as_of: date | None = None,
) -> tuple[list[list[dict[str, Any]]], dict[str, Any]]:
    """Chronological 50/15/15/20 split within one source with strict settlement maturation."""
    if not records:
        raise ValueError('No records to partition.')
    max_obs = as_of or max(
        max(r['issue'] for r in records),
        max((r['settled'] for r in records if r['settled'] is not None), default=max(r['issue'] for r in records)),
    )
    dates = sorted({r['issue'] for r in records if r['issue'] <= max_obs})
    if len(dates) < 20:
        raise ValueError(f'Need at least 20 distinct issue dates for chronological splitting; got {len(dates)}.')
    cuts = [dates[int(len(dates) * q)] for q in (0.50, 0.65, 0.80)]
    bounds = [dates[0], *cuts, None]
    cohorts: list[list[dict[str, Any]]] = []
    raw_counts = []
    for start_d, end_d in zip(bounds[:-1], bounds[1:]):
        in_window = [
            r for r in records
            if start_d <= r['issue'] <= max_obs and (end_d is None or r['issue'] < end_d)
        ]
        raw_counts.append(len(in_window))
        matured = [
            r for r in in_window
            if r['settled'] is not None and (r['settled'] < end_d if end_d is not None else r['settled'] <= max_obs)
        ]
        cohorts.append(matured)

    meta = {
        'issue_min': str(dates[0]),
        'issue_max': str(dates[-1]),
        'as_of': str(max_obs),
        'cutoffs': [str(c) for c in cuts],
        'raw_cohort_counts': raw_counts,
        'matured_counts': [len(c) for c in cohorts],
        'excluded_censored_counts': [a - b for a, b in zip(raw_counts, [len(c) for c in cohorts])],
    }
    return cohorts, meta


def _build_classifier_candidates(
    selected: list[str] | None = None,
    seed: int = 42,
) -> list[tuple[str, dict[str, Any], Any]]:
    wanted = set(selected) if selected else None
    specs: list[tuple[str, dict[str, Any], Any]] = [
        ('Logistic Regression', {'C': 1.0, 'class_weight': None}, LogisticRegression(C=1.0, max_iter=1000, random_state=seed)),
        ('Logistic Regression (Balanced)', {'C': 0.5, 'class_weight': 'balanced'}, LogisticRegression(C=0.5, class_weight='balanced', max_iter=1000, random_state=seed)),
        ('Random Forest', {'n_estimators': 80, 'max_depth': 12, 'min_samples_leaf': 8}, RandomForestClassifier(n_estimators=80, max_depth=12, min_samples_leaf=8, n_jobs=1, random_state=seed)),
        ('Extra Trees', {'n_estimators': 80, 'max_depth': 12, 'min_samples_leaf': 8, 'class_weight': 'balanced_subsample'}, ExtraTreesClassifier(n_estimators=80, max_depth=12, min_samples_leaf=8, class_weight='balanced_subsample', n_jobs=1, random_state=seed)),
        ('HistGradientBoosting', {'max_depth': 4, 'learning_rate': 0.06, 'early_stopping': True}, HistGradientBoostingClassifier(max_depth=4, learning_rate=0.06, l2_regularization=1.0, early_stopping=True, validation_fraction=0.15, random_state=seed)),
        ('XGBoost', {'n_estimators': 120, 'max_depth': 3, 'learning_rate': 0.06, 'reg_lambda': 2.0}, XGBClassifier(n_estimators=120, max_depth=3, learning_rate=0.06, reg_lambda=2.0, n_jobs=1, random_state=seed, eval_metric='logloss')),
    ]
    if HAS_LIGHTGBM and LGBMClassifier is not None:
        specs.append((
            'LightGBM',
            {'n_estimators': 120, 'max_depth': 4, 'learning_rate': 0.06, 'num_leaves': 15},
            LGBMClassifier(n_estimators=120, max_depth=4, learning_rate=0.06, num_leaves=15, n_jobs=1, random_state=seed, verbose=-1),
        ))
    if HAS_CATBOOST and CatBoostClassifier is not None:
        specs.append((
            'CatBoost',
            {'iterations': 150, 'depth': 4, 'learning_rate': 0.06},
            CatBoostClassifier(iterations=150, depth=4, learning_rate=0.06, random_seed=seed, verbose=0, thread_count=1),
        ))

    if wanted is None:
        return specs
    out = [s for s in specs if s[0] in wanted or any(s[0].startswith(w) for w in wanted)]
    return out or specs


def _build_regressor_candidates(
    selected: list[str] | None = None,
    seed: int = 42,
) -> list[tuple[str, dict[str, Any], Any]]:
    wanted = set(selected) if selected else None
    specs: list[tuple[str, dict[str, Any], Any]] = [
        ('Ridge', {'alpha': 10.0}, Ridge(alpha=10.0)),
        ('Huber Regressor', {'alpha': 1.0, 'epsilon': 1.35}, HuberRegressor(alpha=1.0, epsilon=1.35, max_iter=500)),
        ('Random Forest', {'n_estimators': 80, 'max_depth': 12, 'max_features': 'sqrt', 'min_samples_leaf': 8}, RandomForestRegressor(n_estimators=80, max_depth=12, max_features='sqrt', min_samples_leaf=8, n_jobs=1, random_state=seed)),
        ('Extra Trees', {'n_estimators': 80, 'max_depth': 12, 'max_features': 'sqrt', 'min_samples_leaf': 8}, ExtraTreesRegressor(n_estimators=80, max_depth=12, max_features='sqrt', min_samples_leaf=8, n_jobs=1, random_state=seed)),
        ('HistGradientBoosting (MSE)', {'loss': 'squared_error', 'max_depth': 4, 'learning_rate': 0.06, 'min_samples_leaf': 15, 'l2_regularization': 2.0}, HistGradientBoostingRegressor(loss='squared_error', max_depth=4, learning_rate=0.06, min_samples_leaf=15, l2_regularization=2.0, early_stopping=True, validation_fraction=0.15, random_state=seed)),
        ('HistGradientBoosting (MAE)', {'loss': 'absolute_error', 'max_depth': 4, 'learning_rate': 0.06, 'min_samples_leaf': 15, 'l2_regularization': 2.0}, HistGradientBoostingRegressor(loss='absolute_error', max_depth=4, learning_rate=0.06, min_samples_leaf=15, l2_regularization=2.0, early_stopping=True, validation_fraction=0.15, random_state=seed)),
        ('XGBoost', {'n_estimators': 120, 'max_depth': 3, 'learning_rate': 0.05, 'reg_lambda': 4.0, 'subsample': 0.85}, XGBRegressor(n_estimators=120, max_depth=3, learning_rate=0.05, reg_lambda=4.0, subsample=0.85, n_jobs=1, random_state=seed)),
    ]
    if HAS_LIGHTGBM and LGBMRegressor is not None:
        specs.append((
            'LightGBM',
            {'n_estimators': 120, 'max_depth': 4, 'learning_rate': 0.06, 'num_leaves': 15},
            LGBMRegressor(n_estimators=120, max_depth=4, learning_rate=0.06, num_leaves=15, n_jobs=1, random_state=seed, verbose=-1),
        ))
    if HAS_CATBOOST and CatBoostRegressor is not None:
        specs.append((
            'CatBoost',
            {'iterations': 150, 'depth': 4, 'learning_rate': 0.06},
            CatBoostRegressor(iterations=150, depth=4, learning_rate=0.06, random_seed=seed, verbose=0, thread_count=1),
        ))

    if wanted is None:
        return specs
    out = [s for s in specs if s[0] in wanted or any(s[0].startswith(w) for w in wanted)]
    return out or specs


def _logit(p: np.ndarray) -> np.ndarray:
    c = np.clip(p, 1e-6, 1.0 - 1e-6)
    return np.log(c / (1.0 - c)).reshape(-1, 1)


def _records_to_arrays(
    recs: list[dict[str, Any]],
    feature_indices: list[int] | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    x = np.asarray([r['x'] for r in recs], dtype=float)
    if feature_indices is not None:
        x = x[:, feature_indices]
    y = np.asarray([r['delay'] for r in recs], dtype=float)
    return x, y


def _subgroup_eval(
    recs: list[dict[str, Any]],
    y_true: np.ndarray,
    probs: np.ndarray,
    reg_preds: np.ndarray,
    threshold: float,
) -> dict[str, Any]:
    """Evaluate classification & regression performance separately across key operational slices."""
    y_bin = (y_true > 0).astype(int)
    slices: dict[str, list[int]] = defaultdict(list)
    for idx, r in enumerate(recs):
        slices[f'source:{r["dataset_source"]}'].append(idx)
        slices[f'currency:{r["currency"]}'].append(idx)
        if r['prior_invoice_count'] == 0:
            slices['customer_history:unseen_customers'].append(idx)
        elif r['prior_invoice_count'] <= 3:
            slices['customer_history:sparse_history_1_to_3'].append(idx)
        else:
            slices['customer_history:established_4_plus'].append(idx)

        t = r['terms_days']
        if t <= 15:
            slices['terms:0_to_15d'].append(idx)
        elif t <= 30:
            slices['terms:16_to_30d'].append(idx)
        elif t <= 60:
            slices['terms:31_to_60d'].append(idx)
        else:
            slices['terms:61d_plus'].append(idx)

    # Chronological early vs late half of test cohort
    if len(recs) >= 20:
        mid = len(recs) // 2
        ordered = sorted(range(len(recs)), key=lambda k: recs[k]['issue'])
        slices['period:test_early_half'] = ordered[:mid]
        slices['period:test_late_half'] = ordered[mid:]

    report: dict[str, Any] = {}
    for key, idxs in sorted(slices.items()):
        if len(idxs) < 5:
            continue
        arr_i = np.asarray(idxs, dtype=int)
        cm = compute_classification_metrics(y_bin[arr_i], probs[arr_i], threshold=threshold)
        rm = compute_regression_metrics(y_true[arr_i], reg_preds[arr_i])
        report[key] = {'classification': cm, 'regression': rm}
    return report


def _single_model_shap(model: Any, model_name: str, sample_bg: np.ndarray, sample_te: np.ndarray) -> tuple[np.ndarray, str] | None:
    if 'Logistic' in model_name:
        expl = shap.LinearExplainer(model, sample_bg)
        vals = np.asarray(expl(sample_te).values)
        scale = 'raw log-odds (standardized)'
    elif model_name in ('Random Forest', 'Extra Trees', 'XGBoost', 'LightGBM', 'CatBoost', 'HistGradientBoosting'):
        expl = shap.TreeExplainer(model)
        vals = np.asarray(expl(sample_te).values)
        scale = 'tree margin / probability'
    else:
        return None
    if vals.ndim == 3:
        vals = vals[:, :, 1]
    return vals, scale


def _compute_shap_summary(
    model: Any,
    model_name: str,
    x_train_s: np.ndarray,
    x_test_s: np.ndarray,
    feature_names: list[str],
) -> dict[str, Any]:
    sample_te = x_test_s[:min(120, len(x_test_s))]
    sample_bg = x_train_s[:min(80, len(x_train_s))]
    try:
        if isinstance(model, SoftVotingEnsemble):
            member_vals = []
            for m_name, m_obj in model.members:
                res = _single_model_shap(m_obj, m_name, sample_bg, sample_te)
                if res is not None:
                    member_vals.append(np.abs(res[0]).mean(axis=0))
            if not member_vals:
                return {'scale': 'ensemble attribution', 'sample_count': int(len(sample_te)), 'features': []}
            means = np.mean(member_vals, axis=0)
            scale = 'mean |SHAP| across ensemble members'
        else:
            res = _single_model_shap(model, model_name, sample_bg, sample_te)
            if res is None:
                return {'scale': 'attribution unavailable', 'sample_count': int(len(sample_te)), 'features': []}
            vals, scale = res
            means = np.abs(vals).mean(axis=0)
        return {
            'scale': scale,
            'sample_count': int(len(sample_te)),
            'features': sorted(
                [{'feature': f, 'mean_abs_shap': round(float(m), 5)} for f, m in zip(feature_names, means)],
                key=lambda d: -d['mean_abs_shap'],
            )[:15],
        }
    except Exception as exc:
        return {'scale': 'unavailable', 'error': str(exc), 'features': []}


def run_benchmark_on_splits(
    train_recs: list[dict[str, Any]],
    val_recs: list[dict[str, Any]],
    cal_recs: list[dict[str, Any]],
    test_recs: list[dict[str, Any]],
    feature_names: list[str],
    feature_indices: list[int] | None = None,
    algorithms_filter: list[str] | None = None,
    seed: int = 42,
    progress=None,
) -> dict[str, Any]:
    """Train all classification & regression candidates strictly on train_recs, calibrate on cal_recs, evaluate on test_recs."""
    emit = progress or (lambda _m: None)
    t_start = time.perf_counter()

    for cohort_name, grp in [('train', train_recs), ('validation', val_recs), ('calibration', cal_recs), ('test', test_recs)]:
        if len(grp) < 10:
            raise ValueError(f'Insufficient matured invoices in {cohort_name} cohort ({len(grp)} < 10).')

    x_tr_raw, y_tr = _records_to_arrays(train_recs, feature_indices)
    x_va_raw, y_va = _records_to_arrays(val_recs, feature_indices)
    x_ca_raw, y_ca = _records_to_arrays(cal_recs, feature_indices)
    x_te_raw, y_te = _records_to_arrays(test_recs, feature_indices)

    # Mandatory train-only preprocessing fit
    imputer, scaler = build_train_only_preprocessor(x_tr_raw)
    x_tr = apply_preprocessor(imputer, scaler, x_tr_raw)
    x_va = apply_preprocessor(imputer, scaler, x_va_raw)
    x_ca = apply_preprocessor(imputer, scaler, x_ca_raw)
    x_te = apply_preprocessor(imputer, scaler, x_te_raw)

    y_tr_bin = (y_tr > 0).astype(int)
    y_va_bin = (y_va > 0).astype(int)
    y_ca_bin = (y_ca > 0).astype(int)
    y_te_bin = (y_te > 0).astype(int)

    # Train classifiers
    clf_specs = _build_classifier_candidates(algorithms_filter, seed=seed)
    clf_results: list[dict[str, Any]] = []
    fitted_clfs: list[tuple[str, Any, np.ndarray, np.ndarray, np.ndarray]] = []

    for name, params, model in clf_specs:
        emit(f'Training classifier: {name}')
        t0 = time.perf_counter()
        try:
            model.fit(x_tr, y_tr_bin)
            dur = round(time.perf_counter() - t0, 3)
            p_va = model.predict_proba(x_va)[:, 1]
            p_ca = model.predict_proba(x_ca)[:, 1]
            p_te = model.predict_proba(x_te)[:, 1]
            clf_results.append({
                'algorithm': name,
                'params': params,
                'train_seconds': dur,
                'status': 'OK',
                'validation': compute_classification_metrics(y_va_bin, p_va),
                'test_uncalibrated': compute_classification_metrics(y_te_bin, p_te),
            })
            fitted_clfs.append((name, model, p_va, p_ca, p_te))
        except Exception as exc:
            clf_results.append({
                'algorithm': name,
                'params': params,
                'train_seconds': round(time.perf_counter() - t0, 3),
                'status': 'FAILED',
                'error': str(exc),
            })

    # Soft-voting ensemble over top 3 validated base classifiers (fit strictly on train)
    ok_clfs = [c for c in clf_results if c['status'] == 'OK' and c['validation'].get('roc_auc') is not None]
    if len(fitted_clfs) >= 2 and (not algorithms_filter or 'Soft Voting Ensemble' in algorithms_filter):
        top_fitted = sorted(
            fitted_clfs,
            key=lambda item: roc_auc_score(y_va_bin, item[2]) if len(np.unique(y_va_bin)) >= 2 else 0.0,
            reverse=True,
        )[:3]
        p_va_ens = np.mean([t[2] for t in top_fitted], axis=0)
        p_ca_ens = np.mean([t[3] for t in top_fitted], axis=0)
        p_te_ens = np.mean([t[4] for t in top_fitted], axis=0)
        ensemble_model = SoftVotingEnsemble([(t[0], t[1]) for t in top_fitted])
        clf_results.append({
            'algorithm': 'Soft Voting Ensemble',
            'params': {'members': [t[0] for t in top_fitted]},
            'train_seconds': 0.0,
            'status': 'OK',
            'validation': compute_classification_metrics(y_va_bin, p_va_ens),
            'test_uncalibrated': compute_classification_metrics(y_te_bin, p_te_ens),
        })
        fitted_clfs.append(('Soft Voting Ensemble', ensemble_model, p_va_ens, p_ca_ens, p_te_ens))

    # Select winning classifier strictly on validation ROC-AUC (tie-break: -Brier)
    valid_clfs = [
        (i, r) for i, r in enumerate(clf_results)
        if r['status'] == 'OK' and r['validation'].get('roc_auc') is not None
    ]
    best_i, best_clf_row = max(
        valid_clfs,
        key=lambda item: (item[1]['validation']['roc_auc'], -item[1]['validation']['brier']),
    )
    best_clf_name, best_clf_obj, _, p_ca_best, p_te_best = next(
        f for f in fitted_clfs if f[0] == best_clf_row['algorithm']
    )

    # Sigmoid calibration + threshold tuning on calibration cohort (split chronologically when large enough, never test!)
    emit('Calibrating probabilities and tuning threshold on calibration cohort')
    cal_mid = len(y_ca_bin) // 2
    if len(y_ca_bin) >= 20 and len(np.unique(y_ca_bin[:cal_mid])) >= 2 and len(np.unique(y_ca_bin[cal_mid:])) >= 2:
        p_ca_fit, y_ca_fit = p_ca_best[:cal_mid], y_ca_bin[:cal_mid]
        p_ca_thr, y_ca_thr = p_ca_best[cal_mid:], y_ca_bin[cal_mid:]
    else:
        p_ca_fit, y_ca_fit = p_ca_best, y_ca_bin
        p_ca_thr, y_ca_thr = p_ca_best, y_ca_bin

    if len(np.unique(y_ca_fit)) >= 2:
        calibrator = LogisticRegression(random_state=seed).fit(_logit(p_ca_fit), y_ca_fit)
        p_ca_cal = calibrator.predict_proba(_logit(p_ca_thr))[:, 1]
        p_te_cal = calibrator.predict_proba(_logit(p_te_best))[:, 1]
    else:
        calibrator = None
        p_ca_cal = p_ca_thr
        p_te_cal = p_te_best

    # Choose F1-optimal threshold on held-out calibration threshold half (with tie-break favoring proximity to 0.5)
    best_thresh = max(
        np.linspace(0.15, 0.85, 29),
        key=lambda t: (f1_score(y_ca_thr, p_ca_cal >= t, zero_division=0), -abs(t - 0.5)),
    )
    selected_clf_test = compute_classification_metrics(
        y_te_bin, p_te_cal, threshold=float(best_thresh), include_curves=True, with_bootstrap=True
    )
    selected_clf_test_default05 = compute_classification_metrics(
        y_te_bin, p_te_cal, threshold=0.5, include_curves=False, with_bootstrap=False
    )

    # Regression baselines on test
    due_te_pred = np.zeros(len(y_te), dtype=float)
    hist_mean_te_pred = np.asarray([r['prior_mean_delay'] for r in test_recs], dtype=float)
    hist_median_te_pred = np.asarray([r['prior_median_delay'] for r in test_recs], dtype=float)

    due_val_mae = float(mean_absolute_error(y_va, np.zeros(len(y_va))))
    hist_mean_val_mae = float(mean_absolute_error(y_va, [r['prior_mean_delay'] for r in val_recs]))
    hist_median_val_mae = float(mean_absolute_error(y_va, [r['prior_median_delay'] for r in val_recs]))

    due_te_mae = float(mean_absolute_error(y_te, due_te_pred))
    hist_mean_te_mae = float(mean_absolute_error(y_te, hist_mean_te_pred))
    hist_median_te_mae = float(mean_absolute_error(y_te, hist_median_te_pred))

    # Train regressors
    reg_specs = _build_regressor_candidates(algorithms_filter, seed=seed)
    reg_results: list[dict[str, Any]] = []
    fitted_regs: list[tuple[str, Any, np.ndarray, np.ndarray, np.ndarray]] = []

    for name, params, model in reg_specs:
        emit(f'Training regressor: {name}')
        t0 = time.perf_counter()
        try:
            model.fit(x_tr, y_tr)
            dur = round(time.perf_counter() - t0, 3)
            pr_va = model.predict(x_va)
            pr_ca = model.predict(x_ca)
            pr_te = model.predict(x_te)
            reg_results.append({
                'algorithm': name,
                'params': params,
                'train_seconds': dur,
                'status': 'OK',
                'validation': compute_regression_metrics(
                    y_va, pr_va, due_val_mae, hist_mean_val_mae, hist_median_val_mae
                ),
                'test': compute_regression_metrics(
                    y_te, pr_te, due_te_mae, hist_mean_te_mae, hist_median_te_mae
                ),
            })
            fitted_regs.append((name, model, pr_va, pr_ca, pr_te))
        except Exception as exc:
            reg_results.append({
                'algorithm': name,
                'params': params,
                'train_seconds': round(time.perf_counter() - t0, 3),
                'status': 'FAILED',
                'error': str(exc),
            })

    valid_regs = [r for r in reg_results if r['status'] == 'OK']
    best_reg_row = min(valid_regs, key=lambda r: r['validation']['mae'])
    best_reg_name, best_reg_obj, _, pr_ca_best, pr_te_best = next(
        f for f in fitted_regs if f[0] == best_reg_row['algorithm']
    )

    # Prediction intervals: split conformal residuals from calibration cohort + quantile regression
    residuals_ca = y_ca - pr_ca_best
    q_lo, q_hi = np.quantile(residuals_ca, [0.10, 0.90])
    split_coverage = float(np.mean((y_te >= pr_te_best + q_lo) & (y_te <= pr_te_best + q_hi)))

    quantile_interval_info: dict[str, Any] = {}
    try:
        q10_m = HistGradientBoostingRegressor(loss='quantile', quantile=0.10, max_depth=4, learning_rate=0.06, random_state=seed).fit(x_tr, y_tr)
        q90_m = HistGradientBoostingRegressor(loss='quantile', quantile=0.90, max_depth=4, learning_rate=0.06, random_state=seed).fit(x_tr, y_tr)
        p10_te = q10_m.predict(x_te)
        p90_te = np.maximum(p10_te, q90_m.predict(x_te))
        quantile_interval_info = {
            'method': 'HistGradientBoosting Quantile (0.10 / 0.90)',
            'test_coverage_80pct': round(float(np.mean((y_te >= p10_te) & (y_te <= p90_te))), 4),
            'mean_interval_width_days': round(float(np.mean(p90_te - p10_te)), 2),
        }
    except Exception:
        pass

    selected_reg_test = compute_regression_metrics(
        y_te, pr_te_best, due_te_mae, hist_mean_te_mae, hist_median_te_mae, with_bootstrap=True
    )
    selected_reg_test['residual_bounds_80pct'] = [round(float(q_lo), 3), round(float(q_hi), 3)]
    selected_reg_test['split_conformal_coverage'] = round(split_coverage, 4)
    if quantile_interval_info:
        selected_reg_test['quantile_regression_interval'] = quantile_interval_info

    # Baselines summary
    maj_prob = float(np.mean(y_tr_bin) >= 0.5)
    prior_rate = float(np.mean(y_tr_bin))
    baselines = {
        'classification': {
            'always_majority_class': compute_classification_metrics(y_te_bin, np.full(len(y_te_bin), maj_prob)),
            'constant_prior_rate': compute_classification_metrics(y_te_bin, np.full(len(y_te_bin), prior_rate)),
        },
        'regression': {
            'contractual_due_date': compute_regression_metrics(y_te, due_te_pred),
            'historical_customer_mean': compute_regression_metrics(y_te, hist_mean_te_pred, due_te_mae),
            'historical_customer_median': compute_regression_metrics(y_te, hist_median_te_pred, due_te_mae),
        },
    }

    subgroups = _subgroup_eval(test_recs, y_te, p_te_cal, pr_te_best, float(best_thresh))
    used_features = [feature_names[i] for i in feature_indices] if feature_indices is not None else list(feature_names)
    shap_summary = _compute_shap_summary(best_clf_obj, best_clf_name, x_tr, x_te, used_features)

    # Build challenger bundle (compatible with inference inspection, never auto-activated)
    challenger_bundle = {
        'schema': 'experimental-challenger-v2',
        'feature_names': used_features,
        'feature_indices': feature_indices,
        'imputer': imputer,
        'scaler': scaler,
        'classifier': best_clf_obj,
        'calibrator': calibrator,
        'regressor': best_reg_obj,
        'classification_name': best_clf_name,
        'regression_name': best_reg_name,
        'decision_threshold': float(best_thresh),
        'residual_bounds': (float(q_lo), float(q_hi)),
        'background': x_tr[:min(100, len(x_tr))],
        'drift_reference': x_tr[:min(2000, len(x_tr))],
    }

    return {
        'runtime_seconds': round(time.perf_counter() - t_start, 3),
        'selected_classifier': best_clf_name,
        'selected_regressor': best_reg_name,
        'decision_threshold': round(float(best_thresh), 4),
        'selected_classification_test': selected_clf_test,
        'selected_classification_test_threshold_05': selected_clf_test_default05,
        'selected_regression_test': selected_reg_test,
        'classification_leaderboard': sorted(
            clf_results,
            key=lambda r: (-(r.get('validation', {}).get('roc_auc') or -1.0), r['algorithm']),
        ),
        'regression_leaderboard': sorted(
            reg_results,
            key=lambda r: (r.get('validation', {}).get('mae') or 1e9, r['algorithm']),
        ),
        'baselines': baselines,
        'subgroups': subgroups,
        'shap_summary': shap_summary,
        'challenger_bundle': challenger_bundle,
    }


def _load_schema_records(
    dataset_keys: list[str],
    currency: str | None,
    schema: str,
    exclude_extreme_gt_days: int | None = None,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, str], dict[str, int], list[str], list[dict[str, Any]]]:
    """Load harmonized records per source, compute leakage-safe features per source, and track fingerprints."""
    per_source_feats: dict[str, list[dict[str, Any]]] = {}
    fingerprints: dict[str, str] = {}
    versions: dict[str, int] = {}
    warnings_out: list[str] = []
    raw_harmonized_by_source: list[dict[str, Any]] = []

    for dk in dataset_keys:
        loaded = load_harmonized_dataset(dk)
        fingerprints[dk] = loaded['sha256']
        versions[dk] = 1
        recs = loaded['records']
        if currency and currency.upper() not in ('ALL', 'UNKNOWN'):
            cur = currency.upper().strip()
            recs = [r for r in recs if r['currency'] == cur]
        if exclude_extreme_gt_days is not None:
            before = len(recs)
            recs = [
                r for r in recs
                if r['signed_payment_delay'] is None or r['signed_payment_delay'] <= exclude_extreme_gt_days
            ]
            dropped = before - len(recs)
            if dropped:
                warnings_out.append(
                    f'Sensitivity filter on {dk}: excluded {dropped} settled invoices with delay > {exclude_extreme_gt_days}d.'
                )
        raw_harmonized_by_source.extend(recs)
        feats = compute_point_in_time_features(recs, schema=schema)
        per_source_feats[dk] = feats

    return per_source_feats, fingerprints, versions, warnings_out, raw_harmonized_by_source


def execute_experiment_spec(
    code: str,
    config: dict[str, Any],
    progress=None,
) -> dict[str, Any]:
    """Execute one controlled experiment specification (E1-E10 or custom)."""
    emit = progress or (lambda _m: None)
    seed = int(config.get('seed', 42))
    dataset_keys: list[str] = list(config.get('datasets') or ['dataset_project'])
    currency: str | None = config.get('currency')
    schema: str = config.get('feature_schema') or (
        SCHEMA_V2_MONETARY if len(dataset_keys) == 1 and dataset_keys[0] == 'dataset_project' and currency in ('USD', 'CAD')
        else SCHEMA_V2_AGNOSTIC
    )
    algorithms_filter: list[str] | None = config.get('algorithms')
    exclude_extreme: int | None = config.get('exclude_extreme_gt_days')
    drop_features: list[str] = list(config.get('drop_features') or [])
    keep_windows: list[int] | None = config.get('keep_windows')

    feature_names = list(SCHEMA_FEATURES[schema])
    feature_indices: list[int] | None = None
    if drop_features or keep_windows is not None:
        kept = []
        for idx, fname in enumerate(feature_names):
            if fname in drop_features:
                continue
            if keep_windows is not None and fname.endswith('d') and ('_30d' in fname or '_60d' in fname or '_90d' in fname or '_180d' in fname):
                if not any(f'_{w}d' in fname for w in keep_windows):
                    continue
            kept.append(idx)
        feature_indices = kept

    emit(f'Loading & harmonizing datasets for {code} ({dataset_keys})')
    per_source, fps, d_vers, extra_warnings, raw_harm = _load_schema_records(
        dataset_keys=dataset_keys,
        currency=currency,
        schema=schema,
        exclude_extreme_gt_days=exclude_extreme,
    )

    warnings_out = list(extra_warnings)
    if code == 'E10' or config.get('mode') == 'survival':
        # Survival analysis per selected dataset/currency
        surv_results = {}
        for dk, feats in per_source.items():
            loaded = load_harmonized_dataset(dk)
            # Determine observation_cutoff from harmonized records (only valid when unsettled invoices exist!)
            cutoffs = [r['observation_cutoff'] for r in loaded['records'] if r['observation_cutoff'] is not None]
            obs_cutoff = max(cutoffs) if cutoffs else None
            # Attach settlement_observed to feat dicts for survival helper
            settled_flags = {r['source_invoice_id']: r['settlement_observed'] for r in loaded['records']}
            for f in feats:
                f['settlement_observed'] = settled_flags.get(f['source_invoice_id'], f['settled'] is not None)
                f['settlement_date'] = f['settled']
                f['issue_date'] = f['issue']
            label = f'{dk} ({currency})' if currency else dk
            surv_results[dk] = run_survival_experiment(feats, feature_names, label, obs_cutoff)
        return {
            'experiment_code': code,
            'dataset_fingerprints': fps,
            'dataset_versions': d_vers,
            'feature_schema': schema,
            'feature_count': len(feature_indices) if feature_indices is not None else len(feature_names),
            'partition_summary': {'mode': 'survival_chronological_70_30'},
            'metrics': {'survival_by_dataset': surv_results},
            'warnings': warnings_out,
            'reproducibility': {'seed': seed, 'versions': {'sklearn': sklearn.__version__, 'xgboost': xgboost.__version__, 'numpy': np.__version__, 'shap': shap.__version__, 'joblib': joblib.__version__}},
        }

    # Leave-one-dataset-out (E7)
    if code == 'E7' or config.get('mode') == 'lodo':
        target_ds = config.get('held_out_dataset') or dataset_keys[-1]
        train_sources = [dk for dk in dataset_keys if dk != target_ds]
        if not train_sources or target_ds not in per_source:
            raise ValueError('LODO requires at least 2 datasets and a valid held_out_dataset.')

        tr_all, va_all, ca_all = [], [], []
        src_parts = {}
        for dk in train_sources:
            cohorts, pmeta = partition_chronological_source(per_source[dk])
            tr_all.extend(cohorts[0])
            va_all.extend(cohorts[1])
            ca_all.extend(cohorts[2])
            src_parts[dk] = pmeta

        te_target = [r for r in per_source[target_ds] if r['settled'] is not None]
        if len(te_target) > 10000:
            # Evaluate on full settled or chronological tail — keep full settled for honest LODO!
            pass
        src_parts[target_ds] = {
            'role': 'held_out_target_domain',
            'settled_count': len(te_target),
            'issue_min': str(min(r['issue'] for r in te_target)),
            'issue_max': str(max(r['issue'] for r in te_target)),
        }
        warnings_out.append(
            f'Leave-one-dataset-out transfer: trained on {train_sources}, evaluated cold on unseen source "{target_ds}". '
            'Historical date ranges and populations differ significantly across sources.'
        )
        bench = run_benchmark_on_splits(
            tr_all, va_all, ca_all, te_target,
            feature_names=feature_names,
            feature_indices=feature_indices,
            algorithms_filter=algorithms_filter,
            seed=seed,
            progress=emit,
        )
        challenger = bench.pop('challenger_bundle')
        return {
            'experiment_code': code,
            'dataset_fingerprints': fps,
            'dataset_versions': d_vers,
            'feature_schema': schema,
            'feature_count': len(feature_indices) if feature_indices is not None else len(feature_names),
            'partition_summary': {
                'mode': 'leave_one_dataset_out',
                'train_sources': train_sources,
                'held_out_dataset': target_ds,
                'train_count': len(tr_all),
                'validation_count': len(va_all),
                'calibration_count': len(ca_all),
                'test_count': len(te_target),
                'per_source': src_parts,
            },
            'metrics': bench,
            'warnings': warnings_out,
            'reproducibility': {
                'seed': seed,
                'runtime_seconds': bench['runtime_seconds'],
                'versions': {'sklearn': sklearn.__version__, 'xgboost': xgboost.__version__, 'numpy': np.__version__, 'shap': shap.__version__, 'joblib': joblib.__version__},
            },
            'challenger_bundle': challenger,
        }

    # Standard single-source or multi-source chronological partitioning (within each source!)
    tr_all, va_all, ca_all, te_all = [], [], [], []
    per_source_meta = {}
    for dk in dataset_keys:
        cohorts, pmeta = partition_chronological_source(per_source[dk])
        tr_all.extend(cohorts[0])
        va_all.extend(cohorts[1])
        ca_all.extend(cohorts[2])
        te_all.extend(cohorts[3])
        per_source_meta[dk] = pmeta

    if len(dataset_keys) > 1:
        warnings_out.append(
            'Multi-dataset pooled experiment: partitioned chronologically within each source to prevent '
            'source-time confounding; currency-agnostic ratio features used so monetary scales are never mixed.'
        )

    bench = run_benchmark_on_splits(
        tr_all, va_all, ca_all, te_all,
        feature_names=feature_names,
        feature_indices=feature_indices,
        algorithms_filter=algorithms_filter,
        seed=seed,
        progress=emit,
    )
    challenger = bench.pop('challenger_bundle')
    return {
        'experiment_code': code,
        'dataset_fingerprints': fps,
        'dataset_versions': d_vers,
        'feature_schema': schema,
        'feature_count': len(feature_indices) if feature_indices is not None else len(feature_names),
        'partition_summary': {
            'mode': 'chronological_within_source_50_15_15_20',
            'train_count': len(tr_all),
            'validation_count': len(va_all),
            'calibration_count': len(ca_all),
            'test_count': len(te_all),
            'per_source': per_source_meta,
        },
        'metrics': bench,
        'warnings': warnings_out,
        'reproducibility': {
            'seed': seed,
            'runtime_seconds': bench['runtime_seconds'],
            'versions': {'sklearn': sklearn.__version__, 'xgboost': xgboost.__version__, 'numpy': np.__version__, 'shap': shap.__version__, 'joblib': joblib.__version__},
        },
        'challenger_bundle': challenger,
    }


def serialize_experiment(exp: MLExperiment) -> dict[str, Any]:
    return {
        'id': exp.id,
        'experiment_code': exp.experiment_code,
        'name': exp.name,
        'business_id': exp.business_id,
        'status': exp.status,
        'progress_message': exp.progress_message,
        'config': exp.config,
        'dataset_fingerprints': exp.dataset_fingerprints,
        'dataset_versions': exp.dataset_versions,
        'feature_schema': exp.feature_schema,
        'feature_count': exp.feature_count,
        'partition_summary': exp.partition_summary,
        'metrics': exp.metrics,
        'warnings': exp.warnings,
        'reproducibility': exp.reproducibility,
        'created_at': exp.created_at.isoformat(),
    }


def start_experiment_job(
    session: Session,
    session_factory,
    experiment_code: str,
    name: str,
    config: dict[str, Any],
    business_id: int | None = None,
) -> MLExperiment:
    """Create a persisted experiment row and enqueue background execution without blocking FastAPI."""
    global _RUNNING_EXPERIMENT_ID
    with _ACTIVE_JOB_LOCK:
        running = session.scalar(
            select(MLExperiment).where(MLExperiment.status.in_(['queued', 'running']))
        )
        if running is not None:
            raise RuntimeError(
                f'Another training experiment (ID {running.id}: {running.name}) is already {running.status}. '
                'Wait for it to finish or cancel it before starting another.'
            )

        exp = MLExperiment(
            experiment_code=experiment_code,
            name=name,
            business_id=business_id,
            status='queued',
            progress_message='Queued for execution',
            config=config,
            dataset_fingerprints={},
            dataset_versions={},
            feature_schema=str(config.get('feature_schema') or SCHEMA_V2_AGNOSTIC),
            feature_count=len(SCHEMA_FEATURES.get(str(config.get('feature_schema') or SCHEMA_V2_AGNOSTIC), [])),
            partition_summary={},
            metrics={},
            warnings=[],
            reproducibility={'seed': int(config.get('seed', 42))},
            created_at=datetime.now(timezone.utc),
        )
        session.add(exp)
        session.commit()
        exp_id = exp.id
        _RUNNING_EXPERIMENT_ID = exp_id

    def _run_bg():
        global _RUNNING_EXPERIMENT_ID
        with session_factory() as bg_session:
            row = bg_session.get(MLExperiment, exp_id)
            if row is None:
                return
            if exp_id in _CANCEL_REQUESTED:
                row.status = 'cancelled'
                row.progress_message = 'Cancelled before start'
                bg_session.commit()
                return
            row.status = 'running'
            row.progress_message = 'Starting experiment pipeline'
            bg_session.commit()

            def _prog(msg: str):
                if exp_id in _CANCEL_REQUESTED:
                    raise InterruptedError('Experiment cancelled by user')
                row.progress_message = msg[:250]
                bg_session.commit()

            try:
                res = execute_experiment_spec(experiment_code, config, progress=_prog)
                if exp_id in _CANCEL_REQUESTED:
                    row.status = 'cancelled'
                    row.progress_message = 'Cancelled by user'
                else:
                    row.status = 'completed'
                    row.progress_message = 'Completed'
                    row.dataset_fingerprints = res['dataset_fingerprints']
                    row.dataset_versions = res['dataset_versions']
                    row.feature_schema = res['feature_schema']
                    row.feature_count = res['feature_count']
                    row.partition_summary = res['partition_summary']
                    row.metrics = res['metrics']
                    row.warnings = res['warnings']
                    row.reproducibility = res['reproducibility']
                bg_session.commit()
            except InterruptedError:
                row.status = 'cancelled'
                row.progress_message = 'Cancelled by user'
                bg_session.commit()
            except Exception as exc:
                row.status = 'failed'
                row.progress_message = f'Failed: {str(exc)[:220]}'
                row.reproducibility = {**row.reproducibility, 'error': str(exc)}
                bg_session.commit()
            finally:
                with _ACTIVE_JOB_LOCK:
                    _CANCEL_REQUESTED.discard(exp_id)
                    if _RUNNING_EXPERIMENT_ID == exp_id:
                        _RUNNING_EXPERIMENT_ID = None

    _JOB_EXECUTOR.submit(_run_bg)
    return exp


def cancel_experiment_job(session: Session, exp_id: int) -> MLExperiment | None:
    row = session.get(MLExperiment, exp_id)
    if row is None:
        return None
    if row.status in ('queued', 'running'):
        _CANCEL_REQUESTED.add(exp_id)
        if row.status == 'queued':
            row.status = 'cancelled'
            row.progress_message = 'Cancelled while queued'
            session.commit()
    return row
