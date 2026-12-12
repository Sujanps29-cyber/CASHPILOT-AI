"""Leakage-safe, point-in-time advanced feature engineering (v2) for multi-dataset research.

Preserves `ml_core.FEATURES` (issue-time-v1) untouched while providing versioned
monetary (`issue-time-v2-monetary`) and currency-agnostic (`issue-time-v2-currency-agnostic`)
feature schemas computed strictly from pre-issue events in O(N log N) time.
"""
from __future__ import annotations

import bisect
from collections import defaultdict, deque
from datetime import date, timedelta
import heapq
import math
from typing import Any

import numpy as np
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler

SCHEMA_V1 = 'issue-time-v1'
SCHEMA_V2_MONETARY = 'issue-time-v2-monetary'
SCHEMA_V2_AGNOSTIC = 'issue-time-v2-currency-agnostic'

FEATURES_V1 = [
    'log_amount_major',
    'payment_terms_days',
    'prior_invoice_count',
    'prior_settled_count',
    'prior_mean_delay_days',
    'prior_late_fraction',
    'log_prior_outstanding_major',
    'relationship_days',
    'issue_month_sin',
    'issue_month_cos',
]

_SHARED_BEHAVIOR_AND_CALENDAR = [
    # Customer payment behavior (strictly pre-issue)
    'prior_invoice_count',
    'prior_settled_count',
    'prior_late_fraction',
    'prior_mean_delay_days',
    'prior_median_delay_days',
    'prior_std_delay_days',
    'recent_late_fraction_5',
    'prior_max_delay_days',
    'consecutive_late_count',
    'recent_payment_trend_3',
    'days_since_last_invoice',
    'relationship_days',
    # Rolling settlement windows (30d, 60d, 90d, 180d strictly before issue_date)
    'late_frac_30d',
    'mean_delay_30d',
    'settled_count_30d',
    'late_frac_60d',
    'mean_delay_60d',
    'late_frac_90d',
    'mean_delay_90d',
    'settled_count_90d',
    'late_frac_180d',
    'mean_delay_180d',
    # Invoice characteristics
    'payment_terms_days',
    'issue_quarter',
    'issue_month_sin',
    'issue_month_cos',
    'issue_weekday_sin',
    'issue_weekday_cos',
    'due_weekday_sin',
    'due_weekday_cos',
]

FEATURES_V2_MONETARY = [
    'log_amount_major',
    'log_prior_outstanding_major',
    'prior_mean_amount_major',
    'amount_vs_prior_mean_ratio',
    'amount_percentile_customer_prior',
    *_SHARED_BEHAVIOR_AND_CALENDAR,
]

FEATURES_V2_AGNOSTIC = [
    'amount_vs_prior_mean_ratio',
    'amount_percentile_customer_prior',
    'outstanding_vs_prior_billed_ratio',
    'settled_to_issued_ratio',
    *_SHARED_BEHAVIOR_AND_CALENDAR,
]

SCHEMA_FEATURES: dict[str, list[str]] = {
    SCHEMA_V1: FEATURES_V1,
    SCHEMA_V2_MONETARY: FEATURES_V2_MONETARY,
    SCHEMA_V2_AGNOSTIC: FEATURES_V2_AGNOSTIC,
}


def compute_point_in_time_features(
    harmonized_records: list[dict[str, Any]],
    schema: str = SCHEMA_V2_MONETARY,
    as_of: date | None = None,
) -> list[dict[str, Any]]:
    """Compute strictly pre-issue point-in-time features in O(N log N) per customer.

    Guarantees:
    - Same-day invoices for the same customer never observe each other's outcomes or existence.
    - Settlements are visible iff settlement_date < current.issue_date.
    - Never reads Disputed, Clearing_doc, DelayFlag, or extract-time static customer ages.
    """
    if schema not in SCHEMA_FEATURES:
        raise ValueError(f'Unsupported feature schema: {schema}')

    # Validate currency rule: monetary schema prohibited when unknown/mixed currencies exist
    currencies = {r['currency'] for r in harmonized_records}
    if schema in (SCHEMA_V1, SCHEMA_V2_MONETARY):
        if 'UNKNOWN' in currencies or len(currencies) > 1:
            raise ValueError(
                f'Schema {schema} requires a single known currency; got {sorted(currencies)}. '
                f'Use {SCHEMA_V2_AGNOSTIC} for unknown or cross-currency datasets.'
            )

    eligible = [
        r for r in harmonized_records
        if as_of is None or r['issue_date'] <= as_of
    ]
    # Sort deterministically by issue_date, dataset_source, source_invoice_id
    eligible.sort(key=lambda r: (r['issue_date'], r['dataset_source'], r['source_invoice_id']))

    by_cust: dict[str, list[int]] = defaultdict(list)
    for idx, r in enumerate(eligible):
        by_cust[r['namespaced_customer_id']].append(idx)

    out: list[dict[str, Any] | None] = [None] * len(eligible)
    windows = (30, 60, 90, 180)

    for cust_id, idxs in by_cust.items():
        first_issue: date | None = None
        last_issue: date | None = None
        prior_count = 0
        prior_billed = 0.0
        outstanding = 0.0
        sorted_amounts: list[float] = []

        settled_count = 0
        delay_sum = 0.0
        delay_m2 = 0.0
        late_count = 0
        max_delay = 0.0
        consecutive_late = 0
        sorted_delays: list[float] = []
        recent5: deque[int] = deque(maxlen=5)
        recent3_delays: deque[float] = deque(maxlen=3)

        # Heap of (settlement_date, delay, amount) for invoices issued on earlier days
        heap: list[tuple[date, float, float]] = []
        # Rolling window queues holding (settlement_date, delay)
        win_queues: dict[int, deque[tuple[date, float]]] = {w: deque() for w in windows}
        win_delay_sum: dict[int, float] = {w: 0.0 for w in windows}
        win_late_cnt: dict[int, int] = {w: 0 for w in windows}

        pos = 0
        while pos < len(idxs):
            day = eligible[idxs[pos]]['issue_date']

            # Flush all settlements strictly before `day` (chronological settlement_date order)
            while heap and heap[0][0] < day:
                s_date, s_delay, s_amt = heapq.heappop(heap)
                settled_count += 1
                delta = s_delay - (delay_sum / (settled_count - 1) if settled_count > 1 else 0.0)
                delay_sum += s_delay
                new_mean = delay_sum / settled_count
                delay_m2 += delta * (s_delay - new_mean)
                is_late = 1 if s_delay > 0 else 0
                late_count += is_late
                outstanding = max(0.0, outstanding - s_amt)
                max_delay = s_delay if settled_count == 1 else max(max_delay, s_delay)
                consecutive_late = (consecutive_late + 1) if is_late else 0
                bisect.insort(sorted_delays, s_delay)
                recent5.append(is_late)
                recent3_delays.append(s_delay)
                for w in windows:
                    win_queues[w].append((s_date, s_delay))
                    win_delay_sum[w] += s_delay
                    win_late_cnt[w] += is_late

            # Expire rolling window entries older than [day - w, day - 1]
            for w in windows:
                cutoff_d = day - timedelta(days=w)
                q = win_queues[w]
                while q and q[0][0] < cutoff_d:
                    _, old_delay = q.popleft()
                    win_delay_sum[w] -= old_delay
                    if old_delay > 0:
                        win_late_cnt[w] -= 1

            # Aggregate statistics before processing same-day batch
            mean_delay = delay_sum / settled_count if settled_count else 0.0
            late_frac = late_count / settled_count if settled_count else 0.0
            if settled_count:
                mid = settled_count // 2
                median_delay = (
                    sorted_delays[mid]
                    if settled_count % 2 == 1
                    else 0.5 * (sorted_delays[mid - 1] + sorted_delays[mid])
                )
                std_delay = math.sqrt(max(0.0, delay_m2 / settled_count))
                recent_late_5 = sum(recent5) / len(recent5)
                recent_trend_3 = (sum(recent3_delays) / len(recent3_delays)) - mean_delay
            else:
                median_delay = 0.0
                std_delay = 0.0
                recent_late_5 = 0.0
                recent_trend_3 = 0.0

            rel_days = (day - first_issue).days if first_issue is not None else 0
            days_since_prev = (day - last_issue).days if last_issue is not None else 0
            prior_mean_amt = prior_billed / prior_count if prior_count else 0.0
            settled_ratio = settled_count / prior_count if prior_count else 0.0
            out_ratio = outstanding / prior_billed if prior_billed > 0 else 0.0

            win_stats: dict[int, tuple[float, float, int]] = {}
            for w in windows:
                cnt = len(win_queues[w])
                win_stats[w] = (
                    win_late_cnt[w] / cnt if cnt else 0.0,
                    win_delay_sum[w] / cnt if cnt else 0.0,
                    cnt,
                )

            day_end = pos
            while day_end < len(idxs) and eligible[idxs[day_end]]['issue_date'] == day:
                idx = idxs[day_end]
                r = eligible[idx]
                amt = float(r['invoice_amount'])
                terms = int(r['payment_terms_days'])
                due = r['due_date']

                # Relative amount vs customer's strictly prior invoices
                amt_ratio = (amt / prior_mean_amt) if prior_mean_amt > 0 else 1.0
                if sorted_amounts:
                    rank = bisect.bisect_right(sorted_amounts, amt)
                    amt_pct = rank / len(sorted_amounts)
                else:
                    amt_pct = 0.5

                month_ang = 2.0 * math.pi * (day.month - 1) / 12.0
                i_wd_ang = 2.0 * math.pi * day.weekday() / 7.0
                d_wd_ang = 2.0 * math.pi * due.weekday() / 7.0
                quarter = (day.month - 1) // 3 + 1

                if schema == SCHEMA_V1:
                    x = [
                        math.log1p(amt),
                        float(terms),
                        float(prior_count),
                        float(settled_count),
                        mean_delay,
                        late_frac,
                        math.log1p(outstanding),
                        float(rel_days),
                        math.sin(month_ang),
                        math.cos(month_ang),
                    ]
                else:
                    shared = [
                        float(prior_count),
                        float(settled_count),
                        late_frac,
                        mean_delay,
                        median_delay,
                        std_delay,
                        recent_late_5,
                        float(max_delay),
                        float(consecutive_late),
                        recent_trend_3,
                        float(days_since_prev),
                        float(rel_days),
                        win_stats[30][0], win_stats[30][1], float(win_stats[30][2]),
                        win_stats[60][0], win_stats[60][1],
                        win_stats[90][0], win_stats[90][1], float(win_stats[90][2]),
                        win_stats[180][0], win_stats[180][1],
                        float(terms),
                        float(quarter),
                        math.sin(month_ang),
                        math.cos(month_ang),
                        math.sin(i_wd_ang),
                        math.cos(i_wd_ang),
                        math.sin(d_wd_ang),
                        math.cos(d_wd_ang),
                    ]
                    if schema == SCHEMA_V2_MONETARY:
                        x = [
                            math.log1p(amt),
                            math.log1p(outstanding),
                            prior_mean_amt,
                            amt_ratio,
                            amt_pct,
                            *shared,
                        ]
                    else:
                        x = [
                            amt_ratio,
                            amt_pct,
                            out_ratio,
                            settled_ratio,
                            *shared,
                        ]

                # Mask settlement if beyond `as_of`
                s_date = r['settlement_date']
                if s_date is not None and as_of is not None and s_date > as_of:
                    s_date = None
                    s_delay = None
                else:
                    s_delay = r['signed_payment_delay']

                out[idx] = {
                    'dataset_source': r['dataset_source'],
                    'source_invoice_id': r['source_invoice_id'],
                    'customer_id': r['namespaced_customer_id'],
                    'currency': r['currency'],
                    'issue': day,
                    'due': due,
                    'settled': s_date,
                    'delay': s_delay,
                    'late_label': (1 if s_delay > 0 else 0) if s_delay is not None else None,
                    'amount': amt,
                    'terms_days': terms,
                    'prior_invoice_count': prior_count,
                    'prior_settled_count': settled_count,
                    'prior_mean_delay': mean_delay,
                    'prior_median_delay': median_delay,
                    'x': x,
                }
                day_end += 1

            # Commit same-day batch after processing all same-day invoices
            if first_issue is None:
                first_issue = day
            last_issue = day
            for k in range(pos, day_end):
                r = eligible[idxs[k]]
                amt = float(r['invoice_amount'])
                prior_count += 1
                prior_billed += amt
                outstanding += amt
                bisect.insort(sorted_amounts, amt)
                s_date = r['settlement_date']
                if s_date is not None and (as_of is None or s_date <= as_of):
                    heapq.heappush(heap, (s_date, float(r['signed_payment_delay']), amt))
            pos = day_end

    return [r for r in out if r is not None]


def build_train_only_preprocessor(x_train: np.ndarray) -> tuple[SimpleImputer, StandardScaler]:
    """Fit imputation and standardization strictly on training data."""
    imputer = SimpleImputer(strategy='median')
    x_imp = imputer.fit_transform(x_train)
    scaler = StandardScaler()
    scaler.fit(x_imp)
    return imputer, scaler


def apply_preprocessor(
    imputer: SimpleImputer,
    scaler: StandardScaler,
    x: np.ndarray,
) -> np.ndarray:
    return scaler.transform(imputer.transform(x))
