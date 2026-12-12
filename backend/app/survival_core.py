"""Experimental survival analysis for invoice time-to-payment modeling.

Only executes when right-censoring and observation_cutoff semantics can be verified.
Never activated in production forecasting without independent validation.
"""
from __future__ import annotations

from datetime import date
import math
from typing import Any

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from statsmodels.duration.hazard_regression import PHReg
from statsmodels.duration.survfunc import SurvfuncRight


def _concordance_index(times: np.ndarray, events: np.ndarray, risk_scores: np.ndarray) -> float | None:
    """Compute Harrell's C-index (higher risk_score = shorter time / faster payment)."""
    n = len(times)
    if n < 10 or np.sum(events) < 5:
        return None
    # Bound computation on very large sets deterministically for responsiveness
    if n > 3000:
        rng = np.random.default_rng(42)
        idx = rng.choice(n, size=3000, replace=False)
        times, events, risk_scores = times[idx], events[idx], risk_scores[idx]
        n = 3000

    concordant = 0.0
    permissible = 0.0
    for i in range(n):
        if events[i] != 1:
            continue
        ti = times[i]
        ri = risk_scores[i]
        # Compare against j with strictly larger time (or equal time if j is censored)
        mask = (times > ti) | ((times == ti) & (events == 0))
        if not np.any(mask):
            continue
        rj = risk_scores[mask]
        permissible += float(len(rj))
        concordant += float(np.sum(ri > rj)) + 0.5 * float(np.sum(ri == rj))
    if permissible == 0:
        return None
    return round(float(concordant / permissible), 4)


def run_survival_experiment(
    records: list[dict[str, Any]],
    feature_names: list[str],
    dataset_label: str,
    observation_cutoff: date | None,
) -> dict[str, Any]:
    """Run Kaplan-Meier, Cox PH, and Discrete-Time Survival models where censoring is valid."""
    if not records:
        return {
            'status': 'BLOCKED',
            'experimental': True,
            'production_active': False,
            'dataset_label': dataset_label,
            'reason': 'No harmonized records available for survival analysis.',
        }

    unsettled = [r for r in records if not r['settlement_observed']]
    if len(unsettled) == 0 or observation_cutoff is None:
        return {
            'status': 'BLOCKED',
            'experimental': True,
            'production_active': False,
            'dataset_label': dataset_label,
            'censoring_stats': {
                'total': len(records),
                'observed_settled': len(records) - len(unsettled),
                'right_censored': len(unsettled),
                'censoring_rate_pct': round(100.0 * len(unsettled) / len(records), 2),
                'observation_cutoff': str(observation_cutoff) if observation_cutoff else None,
            },
            'reason': (
                'Censoring semantics cannot be verified: dataset contains 0 unsettled/open invoices '
                '(clearing-window extract) or lacks a verified observation_cutoff. '
                'Survival analysis is reported as BLOCKED rather than inventing a cutoff.'
            ),
        }

    # Chronological 70/30 split by issue_date (using observation_cutoff for censoring)
    sorted_recs = sorted(records, key=lambda r: (r['issue_date'], r['source_invoice_id']))
    unique_dates = sorted({r['issue_date'] for r in sorted_recs})
    if len(unique_dates) < 20:
        return {
            'status': 'BLOCKED',
            'experimental': True,
            'production_active': False,
            'dataset_label': dataset_label,
            'reason': 'Need at least 20 distinct issue dates for chronological survival evaluation.',
        }

    split_date = unique_dates[int(len(unique_dates) * 0.70)]
    # Training rows see events only up to split_date (no future settlement leakage!)
    train_recs = [r for r in sorted_recs if r['issue_date'] < split_date]
    test_recs = [r for r in sorted_recs if r['issue_date'] >= split_date]
    if len(train_recs) < 50 or len(test_recs) < 20:
        return {
            'status': 'BLOCKED',
            'experimental': True,
            'production_active': False,
            'dataset_label': dataset_label,
            'reason': 'Insufficient training or evaluation cohort for survival modeling.',
        }

    def _to_te(rs: list[dict[str, Any]], cutoff: date) -> tuple[np.ndarray, np.ndarray]:
        t_list = []
        e_list = []
        for r in rs:
            s_d = r['settlement_date']
            if s_d is not None and s_d <= cutoff:
                t_list.append(max(0.5, float((s_d - r['issue_date']).days)))
                e_list.append(1)
            else:
                t_list.append(max(0.5, float((cutoff - r['issue_date']).days)))
                e_list.append(0)
        return np.asarray(t_list, dtype=float), np.asarray(e_list, dtype=int)

    # Strict chronological cutoff for train cohort: split_date - 1 day
    train_cutoff = date.fromordinal(split_date.toordinal() - 1)
    t_tr, e_tr = _to_te(train_recs, train_cutoff)
    t_te, e_te = _to_te(test_recs, observation_cutoff)

    # 1. Kaplan-Meier on full dataset (descriptive) and train vs test
    sf_all = SurvfuncRight(
        np.concatenate([t_tr, t_te]),
        np.concatenate([e_tr, e_te]),
    )
    sf_tr = SurvfuncRight(t_tr, e_tr)

    def _km_prob_paid_by(sf: SurvfuncRight, day_k: float) -> float:
        idx = np.searchsorted(sf.surv_times, day_k, side='right') - 1
        if idx < 0:
            return 0.0
        return round(float(1.0 - sf.surv_prob[idx]), 4)

    curve_days = [0, 3, 7, 10, 14, 21, 30, 45, 60, 75, 90, 120]
    km_curve = []
    for d in curve_days:
        idx = np.searchsorted(sf_all.surv_times, d, side='right') - 1
        surv_p = 1.0 if idx < 0 else float(sf_all.surv_prob[idx])
        se = 0.0 if idx < 0 else float(sf_all.surv_prob_se[idx])
        km_curve.append({
            'day': d,
            'unpaid_probability': round(surv_p, 4),
            'paid_probability': round(1.0 - surv_p, 4),
            'ci_low_paid': round(max(0.0, 1.0 - min(1.0, surv_p + 1.96 * se)), 4),
            'ci_high_paid': round(min(1.0, 1.0 - max(0.0, surv_p - 1.96 * se)), 4),
        })

    # Median time to payment from KM
    median_time = None
    for t_val, s_val in zip(sf_all.surv_times, sf_all.surv_prob):
        if s_val <= 0.5:
            median_time = round(float(t_val), 1)
            break

    # 2. Cox Proportional Hazards (train-fit only, subset of stable features)
    x_tr_raw = np.array([r['x'] for r in train_recs], dtype=float)
    x_te_raw = np.array([r['x'] for r in test_recs], dtype=float)
    stds = np.std(x_tr_raw, axis=0)
    active_cols = [i for i, s in enumerate(stds) if s > 1e-6][:12]
    scaler = StandardScaler().fit(x_tr_raw[:, active_cols])
    x_tr_s = scaler.transform(x_tr_raw[:, active_cols])
    x_te_s = scaler.transform(x_te_raw[:, active_cols])

    cox_summary: dict[str, Any]
    try:
        # Small ridge-like stability check via clean covariates
        ph = PHReg(t_tr, x_tr_s, status=e_tr, ties='breslow')
        ph_res = ph.fit(disp=False)
        cox_lp_te = x_te_s @ ph_res.params
        cox_c = _concordance_index(t_te, e_te, cox_lp_te)
        top_hr = sorted(
            [
                {
                    'feature': feature_names[col_i],
                    'coef': round(float(b), 4),
                    'hazard_ratio': round(float(math.exp(np.clip(b, -10, 10))), 4),
                    'p_value': round(float(pv), 6) if np.isfinite(pv) else None,
                }
                for col_i, b, pv in zip(active_cols, ph_res.params, ph_res.pvalues)
            ],
            key=lambda item: -abs(item['coef']),
        )[:8]
        cox_summary = {
            'status': 'OK',
            'test_c_index': cox_c,
            'top_hazard_ratios': top_hr,
        }
    except Exception as exc:
        cox_summary = {'status': 'FAILED', 'error': str(exc)}

    # 3. Discrete-Time Survival Model (logistic hazard over intervals)
    bins = [(0, 7), (7, 14), (14, 30), (30, 45), (45, 60), (60, 90), (90, 10000)]
    dt_rows_x = []
    dt_rows_y = []
    # Cap training person-periods deterministically for fast reproducible training
    max_dt_recs = min(len(train_recs), 6000)
    step_idx = np.linspace(0, len(train_recs) - 1, max_dt_recs, dtype=int)
    for idx in step_idx:
        t_val = t_tr[idx]
        ev = e_tr[idx]
        feats = x_tr_s[idx]
        for b_idx, (lo_b, hi_b) in enumerate(bins):
            if t_val <= lo_b:
                break
            event_in_bin = int(ev == 1 and lo_b < t_val <= hi_b)
            one_hot_bin = [1.0 if j == b_idx else 0.0 for j in range(len(bins))]
            dt_rows_x.append(np.concatenate([feats, one_hot_bin]))
            dt_rows_y.append(event_in_bin)

    dt_summary: dict[str, Any]
    try:
        dt_clf = LogisticRegression(C=1.0, max_iter=500, random_state=42)
        dt_clf.fit(np.asarray(dt_rows_x, dtype=float), np.asarray(dt_rows_y, dtype=int))
        # Predict survival curve per test invoice up to 30d
        p_paid_7 = []
        p_paid_14 = []
        p_paid_30 = []
        risk_scores_dt = []
        for idx in range(len(test_recs)):
            feats = x_te_s[idx]
            surv = 1.0
            h_probs = []
            for b_idx in range(len(bins)):
                one_hot_bin = [1.0 if j == b_idx else 0.0 for j in range(len(bins))]
                row_x = np.concatenate([feats, one_hot_bin]).reshape(1, -1)
                hz = float(dt_clf.predict_proba(row_x)[0, 1])
                surv *= (1.0 - hz)
                h_probs.append(1.0 - surv)
            p_paid_7.append(h_probs[0])
            p_paid_14.append(h_probs[1])
            p_paid_30.append(h_probs[2])
            risk_scores_dt.append(h_probs[2])
        dt_c = _concordance_index(t_te, e_te, np.asarray(risk_scores_dt, dtype=float))
        dt_summary = {
            'status': 'OK',
            'test_c_index': dt_c,
            'mean_pred_paid_within_7d': round(float(np.mean(p_paid_7)), 4),
            'mean_pred_paid_within_14d': round(float(np.mean(p_paid_14)), 4),
            'mean_pred_paid_within_30d': round(float(np.mean(p_paid_30)), 4),
            'mean_pred_unpaid_at_30d': round(1.0 - float(np.mean(p_paid_30)), 4),
        }
    except Exception as exc:
        dt_summary = {'status': 'FAILED', 'error': str(exc)}

    return {
        'status': 'OK',
        'experimental': True,
        'production_active': False,
        'dataset_label': dataset_label,
        'split_date': str(split_date),
        'observation_cutoff': str(observation_cutoff),
        'censoring_stats': {
            'total': len(records),
            'observed_settled': int(np.sum(e_tr) + np.sum(e_te)),
            'right_censored': int(len(records) - (np.sum(e_tr) + np.sum(e_te))),
            'censoring_rate_pct': round(
                100.0 * (len(records) - int(np.sum(e_tr) + np.sum(e_te))) / len(records), 2
            ),
            'train_rows': len(train_recs),
            'train_censored': int(np.sum(e_tr == 0)),
            'test_rows': len(test_recs),
            'test_censored': int(np.sum(e_te == 0)),
        },
        'kaplan_meier': {
            'median_days_to_payment': median_time,
            'prob_paid_within_7d': _km_prob_paid_by(sf_tr, 7.0),
            'prob_paid_within_14d': _km_prob_paid_by(sf_tr, 14.0),
            'prob_paid_within_30d': _km_prob_paid_by(sf_tr, 30.0),
            'prob_unpaid_at_30d': round(1.0 - _km_prob_paid_by(sf_tr, 30.0), 4),
            'curve': km_curve,
        },
        'cox_ph': cox_summary,
        'discrete_time_survival': dt_summary,
        'warning': (
            'Experimental survival module: right-censored at extract observation_cutoff. '
            'Not activated in production cashflow forecasting.'
        ),
    }
