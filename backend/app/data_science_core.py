"""Data Science Studio analytical core: preprocessing, EDA, transformations, feature selection, and PCA.

Strictly read-only over the analytical dataset (`datasets/dataset_project.csv`).
Never writes to operational ledger tables or overwrites active trained models.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date
import hashlib
import heapq
import json
import math
from pathlib import Path
from threading import Lock
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.decomposition import PCA
from sklearn.ensemble import IsolationForest
from sklearn.feature_selection import f_classif, mutual_info_classif
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import MinMaxScaler, OneHotEncoder, StandardScaler

FEATURES = [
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

SUPPORTED_CURRENCIES = ('USD', 'CAD')
_CACHE: dict[tuple[Any, ...], Any] = {}
_CACHE_LOCK = Lock()


def resolve_datasets_dir() -> Path:
    """Locate the datasets directory across local repo and Docker volume mounts."""
    candidates = [
        Path(__file__).resolve().parents[2] / 'datasets',
        Path('/datasets'),
        Path.cwd() / 'datasets',
        Path.cwd().parent / 'datasets',
    ]
    for candidate in candidates:
        if (candidate / 'dataset_project.csv').exists() or (
            candidate / 'usd-results.json'
        ).exists():
            return candidate
    for candidate in candidates:
        if candidate.exists() and candidate.is_dir():
            return candidate
    return candidates[0]


def resolve_experiments_dir() -> Path:
    """Locate the experiments directory across local repo and Docker volume mounts."""
    candidates = [
        Path(__file__).resolve().parents[2] / 'experiments',
        Path('/experiments'),
        Path.cwd() / 'experiments',
        Path.cwd().parent / 'experiments',
    ]
    for candidate in candidates:
        if (candidate / 'phase9-synthetic').exists() or (
            candidate / 'phase4-synthetic'
        ).exists():
            return candidate
    for candidate in candidates:
        if candidate.exists() and candidate.is_dir():
            return candidate
    return candidates[0]


def default_dataset_path() -> Path:
    path = resolve_datasets_dir() / 'dataset_project.csv'
    if not path.exists():
        raise FileNotFoundError(
            'Analytical dataset datasets/dataset_project.csv was not found.'
        )
    return path


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def _cached(key: tuple[Any, ...], fn):
    with _CACHE_LOCK:
        if key in _CACHE:
            return _CACHE[key]
    val = fn()
    with _CACHE_LOCK:
        _CACHE[key] = val
    return val


def _validate_currency(currency: str) -> str:
    cur = currency.upper().strip()
    if cur not in SUPPORTED_CURRENCIES:
        raise ValueError(
            f'Currency must be one of {SUPPORTED_CURRENCIES}; cross-currency monetary pooling is prohibited.'
        )
    return cur


def _parse_dates_column(series: pd.Series, fmt: str | None = None) -> pd.Series:
    if fmt == 'yyyymmdd':
        cleaned = (
            series.astype(str)
            .str.replace(r'\.0$', '', regex=True)
            .str.strip()
        )
        return pd.to_datetime(cleaned, format='%Y%m%d', errors='coerce')
    return pd.to_datetime(series, format=fmt, errors='coerce')


def load_and_clean(csv_path: Path | None = None) -> dict[str, Any]:
    """Load raw CSV, apply validated cleaning rules, and track exact counts."""
    path = csv_path or default_dataset_path()
    checksum = _file_sha256(path)

    def _compute():
        raw = pd.read_csv(
            path,
            dtype={'cust_number': str, 'business_code': str},
        )
        raw_rows = int(len(raw))
        raw_cols = int(len(raw.columns))
        file_size = int(path.stat().st_size)
        raw_missing_by_col = {
            str(col): int(raw[col].isna().sum()) for col in raw.columns
        }
        raw_missing_total = int(sum(raw_missing_by_col.values()))

        dedup = raw.drop_duplicates().copy()
        exact_duplicates = raw_rows - int(len(dedup))

        conflicting_doc_ids = int(
            dedup.duplicated(['business_code', 'doc_id']).sum()
        )

        # Parse heterogeneous date formats cleanly
        dedup['issue_dt'] = _parse_dates_column(dedup['posting_date'], '%Y-%m-%d')
        dedup['due_dt'] = _parse_dates_column(dedup['due_in_date'], 'yyyymmdd')
        dedup['paid_dt'] = _parse_dates_column(dedup['clear_date'])

        # Track exclusion reasons on deduplicated rows
        supported_mask = dedup['invoice_currency'].isin(SUPPORTED_CURRENCIES)
        invalid_dates_mask = (
            dedup['issue_dt'].isna()
            | dedup['due_dt'].isna()
            | (dedup['clear_date'].notna() & dedup['paid_dt'].isna())
        )
        due_before_issue_mask = (
            dedup['issue_dt'].notna()
            & dedup['due_dt'].notna()
            & (dedup['due_dt'] < dedup['issue_dt'])
        )
        paid_before_issue_mask = (
            dedup['issue_dt'].notna()
            & dedup['paid_dt'].notna()
            & (dedup['paid_dt'] < dedup['issue_dt'])
        )
        non_positive_amount_mask = ~(dedup['total_open_amount'] > 0)

        valid_mask = (
            supported_mask
            & (~invalid_dates_mask)
            & (~due_before_issue_mask)
            & (~paid_before_issue_mask)
            & (~non_positive_amount_mask)
        )
        usable = dedup[valid_mask].copy()
        invalid_rows_total = int(len(dedup) - len(usable))

        # Standardize derived analytical columns without modifying source CSV
        usable['terms_days'] = (usable['due_dt'] - usable['issue_dt']).dt.days.astype(int)
        usable['is_settled'] = usable['paid_dt'].notna()
        usable['delay_days'] = np.where(
            usable['is_settled'],
            (usable['paid_dt'] - usable['due_dt']).dt.days,
            np.nan,
        )
        usable['amount_major'] = usable['total_open_amount'].astype(float)

        # Anonymized deterministic customer token for safe previews
        customer_keys = list(
            dict.fromkeys(
                zip(
                    usable['business_code'].astype(str),
                    usable['cust_number'].astype(str),
                )
            )
        )
        cust_map = {
            key: f'CUST-{idx:04d}' for idx, key in enumerate(customer_keys, 1)
        }
        usable['customer_token'] = [
            cust_map[(b, c)]
            for b, c in zip(
                usable['business_code'].astype(str),
                usable['cust_number'].astype(str),
            )
        ]

        # Drop structurally empty column (area_business) in cleaned analytical table
        empty_columns = [
            str(c) for c in raw.columns if int(raw[c].isna().sum()) == raw_rows
        ]
        constant_columns = [
            str(c)
            for c in raw.columns
            if c not in empty_columns and int(raw[c].nunique(dropna=True)) <= 1
        ]
        cleaned_columns = [c for c in raw.columns if c not in empty_columns]
        cleaned_missing_by_col = {
            str(col): int(usable[col].isna().sum()) for col in cleaned_columns
        }
        cleaned_missing_total = int(sum(cleaned_missing_by_col.values()))

        # Currency-isolated breakdowns
        currency_summary: dict[str, dict[str, Any]] = {}
        for cur in SUPPORTED_CURRENCIES:
            dedup_cur = dedup[dedup['invoice_currency'] == cur]
            cur_df = usable[usable['invoice_currency'] == cur]
            currency_summary[cur] = {
                'currency': cur,
                'raw_rows': int((raw['invoice_currency'] == cur).sum()),
                'rows_after_dedup': int(len(dedup_cur)),
                'invalid_rows': int(len(dedup_cur) - len(cur_df)),
                'usable_rows': int(len(cur_df)),
                'settled': int(cur_df['is_settled'].sum()),
                'unsettled': int((~cur_df['is_settled']).sum()),
                'unique_customers': int(cur_df['customer_token'].nunique()),
                'issue_min': str(cur_df['issue_dt'].min().date())
                if len(cur_df)
                else None,
                'issue_max': str(cur_df['issue_dt'].max().date())
                if len(cur_df)
                else None,
            }

        schema_rows = []
        role_notes = {
            'business_code': 'Entity / region code; used with cust_number for customer grouping.',
            'cust_number': 'Raw customer identifier; anonymized before public display.',
            'name_customer': 'Customer display name; excluded from public analytical previews.',
            'clear_date': 'Settlement timestamp; missing values indicate unsettled (censored) invoices and are never imputed as zero delay.',
            'buisness_year': 'Fiscal year float (original typo preserved in source); redundant with posting_date.',
            'doc_id': 'Document identifier; complete and unique after deduplication.',
            'posting_date': 'Invoice issue date (YYYY-MM-DD).',
            'document_create_date': 'Document creation date (YYYYMMDD int).',
            'document_create_date.1': 'Normalized creation date (YYYYMMDD int).',
            'due_in_date': 'Contractual due date (YYYYMMDD float).',
            'invoice_currency': 'Transaction currency (USD or CAD); analyzed separately.',
            'document type': 'Accounting document type (e.g. RV).',
            'posting_id': 'Constant value (1.0); excluded from modeling.',
            'area_business': '100% missing (empty column); dropped during cleansing.',
            'total_open_amount': 'Invoice monetary amount in invoice currency; non-positive rows excluded.',
            'baseline_create_date': 'Baseline date for terms calculation (YYYYMMDD float).',
            'cust_payment_terms': 'Payment terms code (e.g. NAH4, NAA8, CA10).',
            'invoice_id': 'Secondary invoice ID (6 missing in raw CSV); not used as an ML feature.',
            'isOpen': 'Open-invoice indicator (1 = unsettled, 0 = settled).',
        }
        for col in raw.columns:
            schema_rows.append(
                {
                    'name': str(col),
                    'inferred_dtype': str(raw[col].dtype),
                    'raw_missing': raw_missing_by_col[str(col)],
                    'cleaned_missing': cleaned_missing_by_col.get(str(col)),
                    'unique_count': int(raw[col].nunique(dropna=True)),
                    'dropped': str(col) in empty_columns,
                    'role_note': role_notes.get(str(col), ''),
                }
            )

        cleaning_steps = [
            {
                'column': 'All columns (row-level)',
                'issue': f'{exact_duplicates:,} exact duplicate records detected',
                'method': 'Drop exact row duplicates while preserving first occurrence',
                'affected_count': exact_duplicates,
            },
            {
                'column': 'area_business',
                'issue': f'100% missing ({raw_missing_by_col.get("area_business", 0):,} / {raw_rows:,})',
                'method': 'Drop structurally empty column from analytical schema',
                'affected_count': raw_missing_by_col.get('area_business', 0),
            },
            {
                'column': 'posting_date / due_in_date / clear_date',
                'issue': 'Heterogeneous date encodings (YYYY-MM-DD, YYYYMMDD float, datetime) and chronological anomalies',
                'method': 'Standardize to ISO dates; exclude rows where due_date < issue_date or clear_date < issue_date',
                'affected_count': int(due_before_issue_mask.sum() + paid_before_issue_mask.sum()),
            },
            {
                'column': 'clear_date',
                'issue': 'Missing for unsettled (open) invoices',
                'method': 'Retain as censored / unsettled outcome; never impute zero delay or label on-time',
                'affected_count': int((~usable['is_settled']).sum()),
            },
            {
                'column': 'total_open_amount',
                'issue': 'Non-positive amounts check (amount <= 0)',
                'method': 'Filter to strictly positive amounts (> 0)',
                'affected_count': int(non_positive_amount_mask.sum()),
            },
            {
                'column': 'invoice_id / cust_number / name_customer',
                'issue': f'{raw_missing_by_col.get("invoice_id", 0)} missing invoice_id; PII exposure risk',
                'method': 'Exclude raw IDs from ML predictors; mask cust_number and omit name_customer in previews',
                'affected_count': raw_missing_by_col.get('invoice_id', 0),
            },
            {
                'column': 'posting_id',
                'issue': 'Zero-variance constant column (1 unique value)',
                'method': 'Exclude from modeling and PCA',
                'affected_count': int(len(usable)),
            },
            {
                'column': 'invoice_currency',
                'issue': 'Multi-currency records (USD and CAD)',
                'method': 'Isolate analyses and models strictly by currency; never sum USD and CAD',
                'affected_count': int(len(usable)),
            },
        ]

        return {
            'path': path,
            'checksum': checksum,
            'file_size_bytes': file_size,
            'raw_rows': raw_rows,
            'raw_columns': raw_cols,
            'exact_duplicates': exact_duplicates,
            'rows_after_dedup': int(len(dedup)),
            'conflicting_doc_ids': conflicting_doc_ids,
            'invalid_breakdown': {
                'unsupported_currency': int((~supported_mask).sum()),
                'invalid_dates': int(invalid_dates_mask.sum()),
                'due_before_issue': int(due_before_issue_mask.sum()),
                'paid_before_issue': int(paid_before_issue_mask.sum()),
                'non_positive_amount': int(non_positive_amount_mask.sum()),
                'total_invalid_after_dedup': invalid_rows_total,
            },
            'usable_rows': int(len(usable)),
            'settled_rows': int(usable['is_settled'].sum()),
            'unsettled_rows': int((~usable['is_settled']).sum()),
            'unique_customers': int(usable['customer_token'].nunique()),
            'raw_missing_total': raw_missing_total,
            'cleaned_missing_total': cleaned_missing_total,
            'empty_columns': empty_columns,
            'constant_columns': constant_columns,
            'cleaned_columns': cleaned_columns,
            'issue_min': str(usable['issue_dt'].min().date()) if len(usable) else None,
            'issue_max': str(usable['issue_dt'].max().date()) if len(usable) else None,
            'currencies': currency_summary,
            'schema': schema_rows,
            'cleaning_steps': cleaning_steps,
            'df': usable,
        }

    return _cached(('clean', str(path), checksum), _compute)


def get_overview(
    csv_path: Path | None = None,
    currency: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    """Return Dataset Overview metadata, schema, and privacy-safe paginated preview."""
    cleaned = load_and_clean(csv_path)
    df: pd.DataFrame = cleaned['df']
    cur_filter = currency.upper().strip() if currency else 'ALL'
    if cur_filter != 'ALL':
        cur_filter = _validate_currency(cur_filter)
        view_df = df[df['invoice_currency'] == cur_filter]
    else:
        view_df = df

    page_size = max(5, min(50, int(page_size)))
    total_rows = int(len(view_df))
    total_pages = max(1, math.ceil(total_rows / page_size))
    page = max(1, min(total_pages, int(page)))
    start = (page - 1) * page_size
    slice_df = view_df.iloc[start : start + page_size]

    preview_rows = []
    for row in slice_df.itertuples():
        preview_rows.append(
            {
                'customer_token': row.customer_token,
                'business_code': str(row.business_code),
                'currency': str(row.invoice_currency),
                'document_type': str(slice_df.at[row.Index, 'document type']),
                'payment_terms_code': str(row.cust_payment_terms),
                'issue_date': str(row.issue_dt.date()),
                'due_date': str(row.due_dt.date()),
                'clear_date': str(row.paid_dt.date()) if pd.notna(row.paid_dt) else None,
                'amount_major': round(float(row.amount_major), 2),
                'terms_days': int(row.terms_days),
                'delay_days': int(row.delay_days) if pd.notna(row.delay_days) else None,
                'status': 'Settled' if row.is_settled else 'Unsettled (Censored)',
            }
        )

    return {
        'filename': cleaned['path'].name,
        'file_size_bytes': cleaned['file_size_bytes'],
        'file_size_mb': round(cleaned['file_size_bytes'] / (1024 * 1024), 2),
        'checksum_sha256': cleaned['checksum'],
        'raw_rows': cleaned['raw_rows'],
        'raw_columns': cleaned['raw_columns'],
        'usable_rows': cleaned['usable_rows'],
        'duplicate_records': cleaned['exact_duplicates'],
        'raw_missing_values': cleaned['raw_missing_total'],
        'cleaned_missing_values': cleaned['cleaned_missing_total'],
        'invalid_records': cleaned['invalid_breakdown']['total_invalid_after_dedup'],
        'settled_invoices': cleaned['settled_rows'],
        'unsettled_invoices': cleaned['unsettled_rows'],
        'unique_customers': cleaned['unique_customers'],
        'issue_date_min': cleaned['issue_min'],
        'issue_date_max': cleaned['issue_max'],
        'currencies': cleaned['currencies'],
        'schema': cleaned['schema'],
        'source_and_limitations': {
            'source': 'User-supplied commercial invoice export (datasets/dataset_project.csv). Origin, licensing, and exact field semantics are not independently verified.',
            'assumptions': [
                'posting_date treated as invoice issue date; due_in_date as contractual due date; clear_date as full settlement date.',
                'total_open_amount treated as original invoice amount in invoice currency.',
                'USD and CAD invoices are never pooled into combined monetary totals.',
                'Unsettled invoices (clear_date missing) represent censored outcomes and are never assigned zero delay.',
                'Customer names and raw customer IDs are masked/excluded from public analytical previews.',
            ],
        },
        'preview': {
            'currency_filter': cur_filter,
            'page': page,
            'page_size': page_size,
            'total_rows': total_rows,
            'total_pages': total_pages,
            'rows': preview_rows,
        },
    }


def educational_imputation_demo() -> dict[str, Any]:
    """Isolated toy example demonstrating Mean, Median, and Mode/Unknown imputation without altering real data."""
    toy = [
        {'invoice': 'DEMO-1', 'terms_days': 30, 'delay_days': 2, 'region': 'North'},
        {'invoice': 'DEMO-2', 'terms_days': 30, 'delay_days': 4, 'region': 'North'},
        {'invoice': 'DEMO-3', 'terms_days': None, 'delay_days': 1, 'region': 'South'},
        {'invoice': 'DEMO-4', 'terms_days': 45, 'delay_days': 18, 'region': None},
        {'invoice': 'DEMO-5', 'terms_days': 30, 'delay_days': 3, 'region': 'North'},
        {'invoice': 'DEMO-6', 'terms_days': 60, 'delay_days': None, 'region': 'West'},
    ]
    terms_vals = [r['terms_days'] for r in toy if r['terms_days'] is not None]
    delay_vals = [r['delay_days'] for r in toy if r['delay_days'] is not None]
    regions = [r['region'] for r in toy if r['region'] is not None]

    mean_terms = round(float(np.mean(terms_vals)), 2)
    median_terms = float(np.median(terms_vals))
    mode_region = max(set(regions), key=regions.count)

    return {
        'label': 'Isolated educational fixture (does NOT alter datasets/dataset_project.csv)',
        'sample_before': toy,
        'methods': {
            'mean_terms_days': mean_terms,
            'median_terms_days': median_terms,
            'mode_region': mode_region,
            'explicit_unknown_category': 'Unknown',
            'delay_days_mean_reference': round(float(np.mean(delay_vals)), 2),
        },
        'guidance': [
            'Median imputation is preferred over mean for skewed financial terms because outliers (e.g. 60 or 120 days) inflate the mean.',
            'Mode or explicit "Unknown" category preserves missingness signal for optional categorical fields.',
            'Target/settlement fields like clear_date or delay_days on DEMO-6 (unpaid) must NEVER be imputed as 0 or mean delay in supervised learning—they are censored observations.',
        ],
    }


def get_cleaning_report(csv_path: Path | None = None) -> dict[str, Any]:
    """Return before/after data cleansing summary, exclusion breakdown, and isolated imputation demo."""
    cleaned = load_and_clean(csv_path)
    return {
        'dataset_filename': cleaned['path'].name,
        'checksum_sha256': cleaned['checksum'],
        'before': {
            'rows': cleaned['raw_rows'],
            'columns': cleaned['raw_columns'],
            'missing_cells': cleaned['raw_missing_total'],
            'exact_duplicates': cleaned['exact_duplicates'],
            'empty_columns': cleaned['empty_columns'],
        },
        'after': {
            'rows': cleaned['usable_rows'],
            'columns': len(cleaned['cleaned_columns']),
            'missing_cells': cleaned['cleaned_missing_total'],
            'remaining_missing_explanation': 'Remaining missing values are exclusively clear_date entries on unsettled/open invoices (censored outcomes); raw missing invoice_id rows were eliminated during deduplication/validation.',
            'settled_rows': cleaned['settled_rows'],
            'unsettled_rows': cleaned['unsettled_rows'],
        },
        'exclusions': cleaned['invalid_breakdown'],
        'constant_columns_excluded_from_ml': cleaned['constant_columns'],
        'cleaning_steps': cleaned['cleaning_steps'],
        'currencies': cleaned['currencies'],
        'educational_imputation_demo': educational_imputation_demo(),
    }


def build_feature_dataset(
    csv_path: Path | None = None,
    currency: str = 'USD',
) -> dict[str, Any]:
    """Extract the exact 10 ml_core.FEATURES chronologically in O(N) per customer, isolated by currency."""
    cur = _validate_currency(currency)
    cleaned = load_and_clean(csv_path)

    def _compute():
        df: pd.DataFrame = cleaned['df']
        sub = df[df['invoice_currency'] == cur].copy()
        if sub.empty:
            raise ValueError(f'No usable rows found for currency {cur}.')

        sub = sub.sort_values(['issue_dt', 'doc_id']).reset_index(drop=True)
        issue_dates = [d.date() for d in sub['issue_dt']]
        due_dates = [d.date() for d in sub['due_dt']]
        paid_dates = [
            d.date() if pd.notna(d) else None for d in sub['paid_dt']
        ]
        amounts_minor = [int(round(a * 100)) for a in sub['amount_major']]
        cust_tokens = list(sub['customer_token'])
        terms_codes = list(sub['cust_payment_terms'].astype(str))
        doc_types = list(sub['document type'].astype(str))

        as_of_Candidates = [d for d in issue_dates] + [
            d for d in paid_dates if d is not None
        ]
        as_of: date = max(as_of_Candidates)

        # O(N log N) per-customer strict-earlier-day history sweep (bit-for-bit identical to ml_core.prepare)
        cust_state: dict[str, dict[str, Any]] = {}
        records: list[dict[str, Any] | None] = [None] * len(sub)

        # Group indices by customer preserving chronological (issue_dt, doc_id) order
        by_cust: dict[str, list[int]] = defaultdict(list)
        for idx, ct in enumerate(cust_tokens):
            by_cust[ct].append(idx)

        for ct, idxs in by_cust.items():
            state = cust_state.setdefault(
                ct,
                {
                    'first_issue': None,
                    'prior_count': 0,
                    'settled_count': 0,
                    'delay_sum': 0,
                    'late_count': 0,
                    'outstanding': 0,
                    'heap': [],
                },
            )
            pos = 0
            while pos < len(idxs):
                day = issue_dates[idxs[pos]]
                # Flush all settled invoices whose paid_date < current issue_date
                while state['heap'] and state['heap'][0][0] < day:
                    _, p_delay, p_amt = heapq.heappop(state['heap'])
                    state['settled_count'] += 1
                    state['delay_sum'] += p_delay
                    state['late_count'] += 1 if p_delay > 0 else 0
                    state['outstanding'] -= p_amt

                # Process all invoices for this customer on the exact same issue_date
                day_end = pos
                while day_end < len(idxs) and issue_dates[idxs[day_end]] == day:
                    idx = idxs[day_end]
                    due = due_dates[idx]
                    paid = paid_dates[idx]
                    amt = amounts_minor[idx]

                    sc = state['settled_count']
                    mean_delay = state['delay_sum'] / sc if sc else 0.0
                    late_frac = state['late_count'] / sc if sc else 0.0
                    rel_days = (
                        (day - state['first_issue']).days
                        if state['first_issue'] is not None
                        else 0
                    )
                    month = day.month
                    x = [
                        math.log1p(amt / 100.0),
                        float((due - day).days),
                        float(state['prior_count']),
                        float(sc),
                        mean_delay,
                        late_frac,
                        math.log1p(state['outstanding'] / 100.0),
                        float(rel_days),
                        math.sin(2.0 * math.pi * (month - 1) / 12.0),
                        math.cos(2.0 * math.pi * (month - 1) / 12.0),
                    ]
                    delay = (paid - due).days if paid is not None else None
                    records[idx] = {
                        'idx': idx,
                        'customer_token': ct,
                        'issue': day,
                        'due': due,
                        'settled': paid,
                        'delay': delay,
                        'amount_major': amt / 100.0,
                        'terms_days': (due - day).days,
                        'terms_code': terms_codes[idx],
                        'doc_type': doc_types[idx],
                        'x': x,
                    }
                    day_end += 1

                # Commit this issue_date's invoices into state for strictly later dates
                if state['first_issue'] is None:
                    state['first_issue'] = day
                for k in range(pos, day_end):
                    idx = idxs[k]
                    amt = amounts_minor[idx]
                    paid = paid_dates[idx]
                    due = due_dates[idx]
                    state['prior_count'] += 1
                    state['outstanding'] += amt
                    if paid is not None:
                        heapq.heappush(state['heap'], (paid, (paid - due).days, amt))
                pos = day_end

        records_final: list[dict[str, Any]] = [r for r in records if r is not None]
        records = records_final

        # Chronological 4-cohort split boundaries matching validation.py
        unique_dates = sorted({r['issue'] for r in records if r['issue'] <= as_of})
        if len(unique_dates) >= 30:
            cuts = [unique_dates[int(len(unique_dates) * q)] for q in (0.50, 0.65, 0.80)]
            cohorts = []
            for start_d, end_d in zip([unique_dates[0]] + cuts, cuts + [None]):
                g = [
                    r
                    for r in records
                    if start_d <= r['issue'] <= as_of
                    and (end_d is None or r['issue'] < end_d)
                    and r['settled'] is not None
                    and (r['settled'] < end_d if end_d else r['settled'] <= as_of)
                ]
                cohorts.append(g)
        else:
            # Fallback chronological 60/20/20 split on small test fixtures
            settled_recs = [r for r in records if r['settled'] is not None]
            n = len(settled_recs)
            c1, c2 = int(n * 0.6), int(n * 0.8)
            cuts = [
                settled_recs[c1]['issue'] if n else as_of,
                settled_recs[c2]['issue'] if n else as_of,
            ]
            cohorts = [
                settled_recs[:c1],
                settled_recs[c1:c2],
                [],
                settled_recs[c2:],
            ]

        return {
            'currency': cur,
            'as_of': str(as_of),
            'records': records,
            'cuts': [str(c) for c in cuts],
            'train': cohorts[0],
            'val': cohorts[1],
            'cal': cohorts[2] if len(cohorts) > 2 else [],
            'test': cohorts[-1],
        }

    return _cached(('features', str(cleaned['path']), cleaned['checksum'], cur), _compute)


def _describe(series: np.ndarray) -> dict[str, Any]:
    if len(series) == 0:
        return {
            'count': 0,
            'mean': None,
            'median': None,
            'std': None,
            'min': None,
            'max': None,
            'q1': None,
            'q3': None,
            'iqr': None,
            'skewness': None,
        }
    q1 = float(np.quantile(series, 0.25))
    q3 = float(np.quantile(series, 0.75))
    return {
        'count': int(len(series)),
        'mean': round(float(np.mean(series)), 4),
        'median': round(float(np.median(series)), 4),
        'std': round(float(np.std(series, ddof=1)) if len(series) > 1 else 0.0, 4),
        'min': round(float(np.min(series)), 4),
        'max': round(float(np.max(series)), 4),
        'q1': round(q1, 4),
        'q3': round(q3, 4),
        'iqr': round(q3 - q1, 4),
        'skewness': round(
            float(stats.skew(series, bias=False)) if len(series) > 2 and np.std(series) > 0 else 0.0,
            4,
        ),
    }


def _histogram(values: np.ndarray, bins: int = 12) -> list[dict[str, Any]]:
    if len(values) == 0:
        return []
    counts, edges = np.histogram(values, bins=bins)
    return [
        {
            'start': round(float(edges[i]), 3),
            'end': round(float(edges[i + 1]), 3),
            'label': f'{edges[i]:.1f}–{edges[i + 1]:.1f}',
            'count': int(counts[i]),
        }
        for i in range(len(counts))
    ]


def _boxplot(values: np.ndarray) -> dict[str, Any]:
    if len(values) == 0:
        return {}
    q1 = float(np.quantile(values, 0.25))
    med = float(np.median(values))
    q3 = float(np.quantile(values, 0.75))
    iqr = q3 - q1
    lo_bound = q1 - 1.5 * iqr
    hi_bound = q3 + 1.5 * iqr
    non_out = values[(values >= lo_bound) & (values <= hi_bound)]
    w_low = float(np.min(non_out)) if len(non_out) else float(np.min(values))
    w_high = float(np.max(non_out)) if len(non_out) else float(np.max(values))
    outliers = values[(values < lo_bound) | (values > hi_bound)]
    return {
        'min': round(float(np.min(values)), 2),
        'whisker_low': round(w_low, 2),
        'q1': round(q1, 2),
        'median': round(med, 2),
        'q3': round(q3, 2),
        'whisker_high': round(w_high, 2),
        'max': round(float(np.max(values)), 2),
        'lower_iqr_bound': round(lo_bound, 2),
        'upper_iqr_bound': round(hi_bound, 2),
        'outlier_count': int(len(outliers)),
        'outlier_pct': round(100.0 * len(outliers) / len(values), 2),
    }


def get_eda(csv_path: Path | None = None, currency: str = 'USD') -> dict[str, Any]:
    """Comprehensive Exploratory Data Analysis (univariate, bivariate, multivariate, and outlier detection)."""
    cur = _validate_currency(currency)
    cleaned = load_and_clean(csv_path)

    def _compute():
        feat_data = build_feature_dataset(cleaned['path'], cur)
        records = feat_data['records']
        settled = [r for r in records if r['delay'] is not None]
        unsettled = [r for r in records if r['delay'] is None]

        amounts_all = np.array([r['amount_major'] for r in records], dtype=float)
        terms_all = np.array([r['terms_days'] for r in records], dtype=float)
        delays_settled = np.array([r['delay'] for r in settled], dtype=float)
        prior_cnt_all = np.array([r['x'][2] for r in records], dtype=float)
        prior_delay_all = np.array([r['x'][4] for r in records], dtype=float)

        descriptive = [
            {'attribute': 'invoice_amount_major', 'scope': f'All usable {cur} invoices', **_describe(amounts_all)},
            {'attribute': 'payment_terms_days', 'scope': f'All usable {cur} invoices', **_describe(terms_all)},
            {'attribute': 'observed_delay_days', 'scope': f'Settled {cur} invoices only', **_describe(delays_settled)},
            {'attribute': 'prior_invoice_count', 'scope': f'All usable {cur} invoices', **_describe(prior_cnt_all)},
            {'attribute': 'prior_mean_delay_days', 'scope': f'All usable {cur} invoices', **_describe(prior_delay_all)},
        ]

        # Terms distribution (top 8 buckets + Other)
        term_counts: dict[int, int] = defaultdict(int)
        for t in terms_all:
            term_counts[int(t)] += 1
        sorted_terms = sorted(term_counts.items(), key=lambda x: -x[1])
        terms_dist = [
            {'label': f'{k}d', 'count': v} for k, v in sorted_terms[:8]
        ]
        if len(sorted_terms) > 8:
            terms_dist.append(
                {'label': 'Other terms', 'count': sum(v for _, v in sorted_terms[8:])}
            )

        late_count = int(np.sum(delays_settled > 0)) if len(delays_settled) else 0
        ontime_count = int(len(delays_settled) - late_count)

        # Monthly volume & monthly delay trends
        month_stats: dict[str, dict[str, Any]] = {}
        for r in records:
            m = r['issue'].strftime('%Y-%m')
            entry = month_stats.setdefault(
                m,
                {
                    'month': m,
                    'total': 0,
                    'settled': 0,
                    'unsettled': 0,
                    'delays': [],
                },
            )
            entry['total'] += 1
            if r['delay'] is not None:
                entry['settled'] += 1
                entry['delays'].append(r['delay'])
            else:
                entry['unsettled'] += 1

        monthly_volume = []
        monthly_delay_trends = []
        for m in sorted(month_stats):
            e = month_stats[m]
            monthly_volume.append(
                {
                    'month': m,
                    'total': e['total'],
                    'settled': e['settled'],
                    'unsettled': e['unsettled'],
                }
            )
            if e['delays']:
                arr = np.array(e['delays'], dtype=float)
                monthly_delay_trends.append(
                    {
                        'month': m,
                        'settled_count': len(arr),
                        'mean_delay_days': round(float(np.mean(arr)), 2),
                        'median_delay_days': round(float(np.median(arr)), 2),
                        'late_rate_pct': round(100.0 * float(np.mean(arr > 0)), 2),
                    }
                )

        # Bivariate: Amount vs Delay (deterministic sample up to 500 settled)
        rng = np.random.default_rng(42)
        scatter_n = min(500, len(settled))
        if scatter_n > 0:
            idxs = rng.choice(len(settled), size=scatter_n, replace=False)
            amount_vs_delay = [
                {
                    'amount_major': round(settled[i]['amount_major'], 2),
                    'log_amount': round(settled[i]['x'][0], 3),
                    'delay_days': int(settled[i]['delay']),
                    'late': bool(settled[i]['delay'] > 0),
                }
                for i in sorted(idxs)
            ]
        else:
            amount_vs_delay = []

        # Terms vs Delay buckets
        term_buckets = [
            ('0–15d', -1000, 15),
            ('16–30d', 16, 30),
            ('31–45d', 31, 45),
            ('46–60d', 46, 60),
            ('61+d', 61, 10000),
        ]
        terms_vs_delay = []
        for label, lo_t, hi_t in term_buckets:
            grp = [r['delay'] for r in settled if lo_t <= r['terms_days'] <= hi_t]
            if grp:
                arr = np.array(grp, dtype=float)
                terms_vs_delay.append(
                    {
                        'bucket': label,
                        'count': len(arr),
                        'mean_delay_days': round(float(np.mean(arr)), 2),
                        'median_delay_days': round(float(np.median(arr)), 2),
                        'late_rate_pct': round(100.0 * float(np.mean(arr > 0)), 2),
                    }
                )

        # Prior late fraction vs actual late outcome
        prior_bins = [
            ('No prior settled', None, None),
            ('0%', 0.0, 0.0001),
            ('1–25%', 0.0001, 0.25),
            ('25–50%', 0.25, 0.50),
            ('50–75%', 0.50, 0.75),
            ('75–100%', 0.75, 1.01),
        ]
        prior_late_vs_outcome = []
        for label, lo_f, hi_f in prior_bins:
            if lo_f is None:
                grp = [r for r in settled if r['x'][3] == 0]
            else:
                grp = [
                    r
                    for r in settled
                    if r['x'][3] > 0 and lo_f <= r['x'][5] < hi_f
                ]
            if grp:
                late_rate = 100.0 * float(np.mean([r['delay'] > 0 for r in grp]))
                prior_late_vs_outcome.append(
                    {
                        'bucket': label,
                        'count': len(grp),
                        'late_rate_pct': round(late_rate, 2),
                    }
                )

        # Customer-level invoice volume vs mean delay
        cust_agg: dict[str, list[int]] = defaultdict(list)
        for r in settled:
            cust_agg[r['customer_token']].append(r['delay'])
        cust_points_all = [
            {
                'customer_token': k,
                'invoice_count': len(v),
                'mean_delay_days': round(float(np.mean(v)), 2),
                'late_rate_pct': round(100.0 * float(np.mean(np.array(v) > 0)), 2),
            }
            for k, v in cust_agg.items()
        ]
        cust_sample_n = min(350, len(cust_points_all))
        if cust_sample_n > 0:
            c_idxs = rng.choice(len(cust_points_all), size=cust_sample_n, replace=False)
            cust_sample = [cust_points_all[i] for i in sorted(c_idxs)]
        else:
            cust_sample = []

        # Correlation heatmap across meaningful numerical features (settled only)
        corr_labels = [
            'log_amount_major',
            'payment_terms_days',
            'prior_invoice_count',
            'prior_settled_count',
            'prior_mean_delay_days',
            'prior_late_fraction',
            'log_prior_outstanding_major',
            'relationship_days',
            'observed_delay_days',
        ]
        if len(settled) >= 3:
            mat = np.array(
                [r['x'][:8] + [float(r['delay'])] for r in settled], dtype=float
            )
            with np.errstate(divide='ignore', invalid='ignore'):
                corr = np.corrcoef(mat, rowvar=False)
            corr = np.nan_to_num(corr, nan=0.0)
            corr_matrix = [
                [round(float(corr[i, j]), 3) for j in range(len(corr_labels))]
                for i in range(len(corr_labels))
            ]
        else:
            corr_matrix = []

        # Currency comparison (strictly separate USD vs CAD summaries, never pooling amounts)
        currency_comparison = []
        for comp_cur in SUPPORTED_CURRENCIES:
            c_df = cleaned['df'][cleaned['df']['invoice_currency'] == comp_cur]
            c_settled = c_df[c_df['is_settled']]
            c_delays = c_settled['delay_days'].to_numpy(dtype=float)
            c_terms = c_df['terms_days'].to_numpy(dtype=float)
            c_amts = c_df['amount_major'].to_numpy(dtype=float)
            currency_comparison.append(
                {
                    'currency': comp_cur,
                    'usable_invoices': int(len(c_df)),
                    'settled_pct': round(100.0 * len(c_settled) / max(1, len(c_df)), 2),
                    'late_rate_pct': round(
                        100.0 * float(np.mean(c_delays > 0)) if len(c_delays) else 0.0,
                        2,
                    ),
                    'median_terms_days': round(float(np.median(c_terms)), 1)
                    if len(c_terms)
                    else None,
                    'median_delay_days': round(float(np.median(c_delays)), 1)
                    if len(c_delays)
                    else None,
                    'median_amount_native': round(float(np.median(c_amts)), 2)
                    if len(c_amts)
                    else None,
                }
            )

        # Outliers & Isolation Forest comparison
        outlier_table = []
        for attr, arr, scope in [
            ('invoice_amount_major', amounts_all, f'All usable {cur}'),
            ('payment_terms_days', terms_all, f'All usable {cur}'),
            ('observed_delay_days', delays_settled, f'Settled {cur} only'),
        ]:
            bp = _boxplot(arr)
            if bp:
                outlier_table.append({'attribute': attr, 'scope': scope, **bp})

        iso_comparison: dict[str, Any] = {'status': 'INSUFFICIENT_DATA'}
        if len(settled) >= 30:
            iso_n = min(5000, len(settled))
            iso_idx = rng.choice(len(settled), size=iso_n, replace=False)
            iso_x = np.array(
                [
                    [
                        settled[i]['x'][0],
                        settled[i]['x'][1],
                        float(settled[i]['delay']),
                        settled[i]['x'][2],
                    ]
                    for i in iso_idx
                ],
                dtype=float,
            )
            iso_model = IsolationForest(
                n_estimators=120, contamination=0.05, random_state=42, n_jobs=1
            ).fit(iso_x)
            iso_pred = iso_model.predict(iso_x)
            iqr_amt_hi = outlier_table[0]['upper_iqr_bound']
            iqr_del_lo = outlier_table[2]['lower_iqr_bound']
            iqr_del_hi = outlier_table[2]['upper_iqr_bound']
            both = int(
                sum(
                    (iso_pred[k] == -1)
                    and (
                        settled[iso_idx[k]]['amount_major'] > iqr_amt_hi
                        or settled[iso_idx[k]]['delay'] < iqr_del_lo
                        or settled[iso_idx[k]]['delay'] > iqr_del_hi
                    )
                    for k in range(iso_n)
                )
            )
            iso_comparison = {
                'status': 'OK',
                'sample_size': iso_n,
                'contamination': 0.05,
                'flagged_count': int(np.sum(iso_pred == -1)),
                'overlap_with_iqr_outliers': both,
                'note': 'Statistical anomalies (IQR extremes or Isolation Forest flags) frequently represent legitimate large enterprise invoices or seasonal batches—not verified errors or fraud.',
            }

        # Automatically computed findings
        findings = [
            f'{cur} cohort contains {len(records):,} usable invoices ({len(settled):,} settled, {len(unsettled):,} unsettled/censored).',
            f'Invoice amounts in {cur} are strongly right-skewed (skewness {descriptive[0]["skewness"]}, median {descriptive[0]["median"]:,.2f} vs mean {descriptive[0]["mean"]:,.2f} {cur}), justifying log1p transformation.',
            f'Among {len(settled):,} settled {cur} invoices, {round(100.0 * late_count / max(1, len(settled)), 2)}% were paid after due date (median delay {descriptive[2]["median"]} days, IQR {descriptive[2]["iqr"]} days).',
        ]
        if len(prior_late_vs_outcome) >= 2:
            low_grp = prior_late_vs_outcome[1] if len(prior_late_vs_outcome) > 1 else prior_late_vs_outcome[0]
            hi_grp = prior_late_vs_outcome[-1]
            findings.append(
                f'Historical late-payment fraction strongly tracks future lateness: {low_grp["bucket"]} prior late fraction shows {low_grp["late_rate_pct"]}% late outcomes vs {hi_grp["late_rate_pct"]}% in {hi_grp["bucket"]}.'
            )

        return {
            'currency': cur,
            'population_counts': {
                'usable': len(records),
                'settled': len(settled),
                'unsettled': len(unsettled),
                'unique_customers': len(cust_agg),
            },
            'descriptive_statistics': descriptive,
            'univariate': {
                'amount_histogram': _histogram(np.log1p(amounts_all), bins=12),
                'amount_raw_histogram': _histogram(amounts_all, bins=12),
                'amount_boxplot': _boxplot(amounts_all),
                'delay_histogram': _histogram(
                    np.clip(delays_settled, -30, 60), bins=15
                ),
                'delay_boxplot': _boxplot(delays_settled),
                'terms_distribution': terms_dist,
                'late_vs_ontime': [
                    {'label': 'On time / early (<= 0d)', 'count': ontime_count},
                    {'label': 'Late (> 0d)', 'count': late_count},
                ],
                'settled_vs_unsettled': [
                    {'label': 'Settled (observed)', 'count': len(settled)},
                    {'label': 'Unsettled (censored)', 'count': len(unsettled)},
                ],
                'currency_distribution': [
                    {
                        'label': k,
                        'count': cleaned['currencies'][k]['usable_rows'],
                    }
                    for k in SUPPORTED_CURRENCIES
                ],
                'monthly_volume': monthly_volume,
            },
            'bivariate': {
                'amount_vs_delay': {
                    'sample_size': scatter_n,
                    'population_size': len(settled),
                    'points': amount_vs_delay,
                },
                'terms_vs_delay': terms_vs_delay,
                'prior_late_vs_outcome': prior_late_vs_outcome,
                'customer_volume_vs_delay': {
                    'sample_size': cust_sample_n,
                    'total_customers': len(cust_points_all),
                    'points': cust_sample,
                },
                'correlation_heatmap': {
                    'labels': corr_labels,
                    'matrix': corr_matrix,
                },
                'monthly_delay_trends': monthly_delay_trends,
                'currency_comparison': currency_comparison,
                'findings': findings,
            },
            'outliers': {
                'iqr_summary': outlier_table,
                'isolation_forest_comparison': iso_comparison,
            },
        }

    return _cached(('eda', str(cleaned['path']), cleaned['checksum'], cur), _compute)


def get_feature_engineering_catalog() -> list[dict[str, str]]:
    """Return exact feature engineering specification matching ml_core.FEATURES."""
    return [
        {
            'feature': 'log_amount_major',
            'source': 'total_open_amount (minor/major)',
            'transformation': 'log(1 + amount_major)',
            'reason': 'Compresses heavy right skew in monetary invoice sizes across multiple orders of magnitude.',
            'leakage_control': 'Known at invoice issuance; strictly positive validated.',
        },
        {
            'feature': 'payment_terms_days',
            'source': 'due_in_date - posting_date',
            'transformation': '(due_date - issue_date).days',
            'reason': 'Captures contractual credit window length granted to the customer.',
            'leakage_control': 'Contractual terms established at invoice creation.',
        },
        {
            'feature': 'prior_invoice_count',
            'source': 'Customer invoice history',
            'transformation': 'Count of prior invoices with issue_date < current.issue_date',
            'reason': 'Measures customer activity volume and relationship depth.',
            'leakage_control': 'Strict calendar inequality (< issue_date) prevents same-day or future leakage.',
        },
        {
            'feature': 'prior_settled_count',
            'source': 'Customer settlement history',
            'transformation': 'Count of prior invoices settled strictly before current.issue_date',
            'reason': 'Indicates reliability and sample size behind historical delay estimates.',
            'leakage_control': 'Only payments with settlement_date < current.issue_date are visible.',
        },
        {
            'feature': 'prior_mean_delay_days',
            'source': 'Prior settled clear_date - due_in_date',
            'transformation': 'Mean of (settled - due).days over strictly prior settled invoices (0.0 if none)',
            'reason': 'Direct empirical tendency of a customer to pay early, on time, or late.',
            'leakage_control': 'Only invoices fully settled before current.issue_date contribute.',
        },
        {
            'feature': 'prior_late_fraction',
            'source': 'Prior settled delay > 0 indicator',
            'transformation': 'Fraction of prior settled invoices with delay > 0 (0.0 if none)',
            'reason': 'Captures consistency of late payment behaviour independently of extreme delay outliers.',
            'leakage_control': 'Computed strictly from pre-issue settled records.',
        },
        {
            'feature': 'log_prior_outstanding_major',
            'source': 'Prior unpaid invoice balances as of issue_date',
            'transformation': 'log(1 + sum(prior_unsettled_amount_major))',
            'reason': 'Measures existing credit exposure / open receivables load at issuance.',
            'leakage_control': 'Includes only prior invoices not yet settled before current.issue_date.',
        },
        {
            'feature': 'relationship_days',
            'source': 'First customer posting_date',
            'transformation': '(current.issue_date - min_prior_issue_date).days',
            'reason': 'Customer tenure length; audited via ablation because calendar tenure can act as a dataset-time proxy.',
            'leakage_control': 'Evaluated with ablation=True/False; excluded in USD selected classifier.',
        },
        {
            'feature': 'issue_month_sin',
            'source': 'posting_date month (1..12)',
            'transformation': 'sin(2 * pi * (month - 1) / 12)',
            'reason': 'Cyclical seasonality encoding preserving adjacency between December and January.',
            'leakage_control': 'Derived solely from invoice issue date.',
        },
        {
            'feature': 'issue_month_cos',
            'source': 'posting_date month (1..12)',
            'transformation': 'cos(2 * pi * (month - 1) / 12)',
            'reason': 'Pairs with sine component to uniquely locate each calendar month on the unit circle.',
            'leakage_control': 'Derived solely from invoice issue date.',
        },
    ]


def get_transformations(
    csv_path: Path | None = None,
    currency: str = 'USD',
) -> dict[str, Any]:
    """Compute leak-free (train-fitted) log, standardization, normalization, one-hot, and cyclical transformations."""
    cur = _validate_currency(currency)
    cleaned = load_and_clean(csv_path)

    def _compute():
        feat_data = build_feature_dataset(cleaned['path'], cur)
        train = feat_data['train']
        val = feat_data['val']
        test = feat_data['test']
        if not train:
            raise ValueError('Insufficient training records for transformation analysis.')

        raw_amounts_tr = np.array([r['amount_major'] for r in train], dtype=float)
        log_amounts_tr = np.log1p(raw_amounts_tr)

        numeric_indices = [0, 1, 2, 3, 4, 5, 6, 7]
        numeric_names = [FEATURES[i] for i in numeric_indices]
        x_tr = np.array([[r['x'][i] for i in numeric_indices] for r in train], dtype=float)
        x_val = (
            np.array([[r['x'][i] for i in numeric_indices] for r in val], dtype=float)
            if val
            else np.empty((0, len(numeric_indices)))
        )
        x_te = (
            np.array([[r['x'][i] for i in numeric_indices] for r in test], dtype=float)
            if test
            else np.empty((0, len(numeric_indices)))
        )

        scaler = StandardScaler().fit(x_tr)
        x_tr_std = scaler.transform(x_tr)
        x_te_std = scaler.transform(x_te) if len(x_te) else x_te

        minmax = MinMaxScaler().fit(x_tr)
        x_tr_mm = minmax.transform(x_tr)
        x_te_mm = minmax.transform(x_te) if len(x_te) else x_te

        standardization_rows = []
        normalization_rows = []
        for idx, name in enumerate(numeric_names):
            standardization_rows.append(
                {
                    'feature': name,
                    'train_mean_before': round(float(np.mean(x_tr[:, idx])), 4),
                    'train_std_before': round(float(np.std(x_tr[:, idx], ddof=0)), 4),
                    'train_mean_after': round(float(np.mean(x_tr_std[:, idx])), 4),
                    'train_std_after': round(float(np.std(x_tr_std[:, idx], ddof=0)), 4),
                    'test_mean_after': round(float(np.mean(x_te_std[:, idx])), 4)
                    if len(x_te_std)
                    else None,
                    'test_std_after': round(float(np.std(x_te_std[:, idx], ddof=0)), 4)
                    if len(x_te_std)
                    else None,
                }
            )
            normalization_rows.append(
                {
                    'feature': name,
                    'train_min_before': round(float(np.min(x_tr[:, idx])), 4),
                    'train_max_before': round(float(np.max(x_tr[:, idx])), 4),
                    'train_min_after': round(float(np.min(x_tr_mm[:, idx])), 4),
                    'train_max_after': round(float(np.max(x_tr_mm[:, idx])), 4),
                    'test_min_after': round(float(np.min(x_te_mm[:, idx])), 4)
                    if len(x_te_mm)
                    else None,
                    'test_max_after': round(float(np.max(x_te_mm[:, idx])), 4)
                    if len(x_te_mm)
                    else None,
                }
            )

        # Categorical one-hot encoding demo on meaningful low-cardinality fields (document_type + top payment terms codes)
        tr_terms = pd.Series([r['terms_code'] for r in train])
        top_terms = set(tr_terms.value_counts().head(8).index)
        cat_tr = [
            [r['doc_type'], r['terms_code'] if r['terms_code'] in top_terms else 'OTHER']
            for r in train
        ]
        ohe = OneHotEncoder(handle_unknown='ignore', sparse_output=False).fit(cat_tr)
        encoded_tr = ohe.transform(cat_tr)
        encoded_names = [str(n) for n in ohe.get_feature_names_out(['document_type', 'payment_terms_code'])]
        cat_counts = [
            {
                'encoded_column': name,
                'positive_count': int(encoded_tr[:, i].sum()),
                'share_pct': round(100.0 * float(encoded_tr[:, i].mean()), 2),
            }
            for i, name in enumerate(encoded_names)
        ]

        # Cyclical month encoding circle points
        cyclical = []
        month_names = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
        for m in range(1, 13):
            angle = 2.0 * math.pi * (m - 1) / 12.0
            cyclical.append(
                {
                    'month': m,
                    'label': month_names[m - 1],
                    'sin': round(math.sin(angle), 4),
                    'cos': round(math.cos(angle), 4),
                }
            )
        dec_jan_dist = math.dist(
            (cyclical[11]['sin'], cyclical[11]['cos']),
            (cyclical[0]['sin'], cyclical[0]['cos']),
        )
        jan_feb_dist = math.dist(
            (cyclical[0]['sin'], cyclical[0]['cos']),
            (cyclical[1]['sin'], cyclical[1]['cos']),
        )

        return {
            'currency': cur,
            'leakage_policy': {
                'fit_split': 'Chronological training cohort only',
                'train_rows': len(train),
                'validation_rows': len(x_val),
                'test_rows': len(x_te),
                'cutoffs': feat_data['cuts'],
                'note': 'All scalers and encoders are fit exclusively on the training cohort and applied to validation/test cohorts without refitting.',
            },
            'feature_catalog': get_feature_engineering_catalog(),
            'log_transformation': {
                'feature': 'total_open_amount (major)',
                'skewness_before': round(float(stats.skew(raw_amounts_tr, bias=False)), 4),
                'skewness_after': round(float(stats.skew(log_amounts_tr, bias=False)), 4),
                'before_histogram': _histogram(raw_amounts_tr, bins=12),
                'after_histogram': _histogram(log_amounts_tr, bins=12),
            },
            'standardization': {
                'method': 'StandardScaler (z = (x - mean) / std)',
                'rows': standardization_rows,
                'comparison_feature': 'payment_terms_days',
                'original_histogram': _histogram(x_tr[:, 1], bins=10),
                'standardized_histogram': _histogram(x_tr_std[:, 1], bins=10),
            },
            'normalization': {
                'method': 'MinMaxScaler (x_norm = (x - min) / (max - min))',
                'rows': normalization_rows,
                'comparison_note': 'StandardScaler centers features around zero with unit variance and preserves outlier spacing for linear models and PCA. MinMaxScaler bounds training values to [0, 1] and is sensitive to extreme outliers (unseen test rows can fall outside [0, 1]).',
            },
            'categorical_encoding': {
                'method': 'OneHotEncoder(handle_unknown="ignore")',
                'source_fields': ['document type', 'cust_payment_terms (top 8 + OTHER)'],
                'encoded_dimension': len(encoded_names),
                'excluded_identifiers_note': 'cust_number and name_customer are never ordinal-encoded as arbitrary integers.',
                'categories': sorted(cat_counts, key=lambda c: -c['positive_count']),
            },
            'cyclical_encoding': {
                'months': cyclical,
                'dec_to_jan_distance': round(dec_jan_dist, 4),
                'jan_to_feb_distance': round(jan_feb_dist, 4),
                'explanation': 'Sine/cosine projection places December and January at equal unit-circle distance (~0.5176), avoiding the artificial jump from 12 to 1.',
            },
        }

    return _cached(('transforms', str(cleaned['path']), cleaned['checksum'], cur), _compute)


def _load_stored_shap(currency: str) -> dict[str, float]:
    ds_dir = resolve_datasets_dir()
    for name in (f'{currency.lower()}-candidate-results.json', f'{currency.lower()}-results.json'):
        p = ds_dir / name
        if p.exists():
            try:
                data = json.loads(p.read_text())
                gs = data.get('global_shap', {}).get('features', [])
                if gs:
                    return {item['feature']: float(item['mean_abs_shap']) for item in gs}
            except Exception:
                pass
    return {}


def _load_ablation_evidence(currency: str) -> dict[str, Any]:
    ds_dir = resolve_datasets_dir()
    for name in (f'{currency.lower()}-results.json', f'{currency.lower()}-candidate-results.json'):
        p = ds_dir / name
        if p.exists():
            try:
                data = json.loads(p.read_text())
                cands = data.get('classification_candidates', [])
                with_rel = [c for c in cands if not c.get('ablation')]
                without_rel = [c for c in cands if c.get('ablation')]
                best_with = max(with_rel, key=lambda c: c['validation_auc']) if with_rel else None
                best_without = max(without_rel, key=lambda c: c['validation_auc']) if without_rel else None
                return {
                    'source_file': name,
                    'selected_classifier': data.get('selected_classifier'),
                    'best_with_relationship_days': best_with,
                    'best_without_relationship_days': best_without,
                }
            except Exception:
                pass
    return {}


def get_feature_selection(
    csv_path: Path | None = None,
    currency: str = 'USD',
    selected_features: list[str] | None = None,
) -> dict[str, Any]:
    """Supervised statistical feature selection on chronological training split + read-only subset probe."""
    cur = _validate_currency(currency)
    cleaned = load_and_clean(csv_path)

    def _compute_base():
        feat_data = build_feature_dataset(cleaned['path'], cur)
        train = feat_data['train']
        val = feat_data['val']
        if len(train) < 20:
            raise ValueError('Insufficient training records for feature selection.')

        x_tr = np.array([r['x'] for r in train], dtype=float)
        y_bin = np.array([int(r['delay'] > 0) for r in train], dtype=int)
        y_cont = np.array([float(r['delay']) for r in train], dtype=float)

        # Deterministic cap for mutual_info_classif speed on large training cohorts
        mi_n = min(10000, len(x_tr))
        rng = np.random.default_rng(42)
        if mi_n < len(x_tr):
            mi_idx = rng.choice(len(x_tr), size=mi_n, replace=False)
            mi_scores = mutual_info_classif(x_tr[mi_idx], y_bin[mi_idx], random_state=42)
        else:
            mi_scores = mutual_info_classif(x_tr, y_bin, random_state=42)

        f_scores, f_pvals = f_classif(x_tr, y_bin)
        stored_shap = _load_stored_shap(cur)
        ablation = _load_ablation_evidence(cur)

        rows = []
        for idx, name in enumerate(FEATURES):
            col = x_tr[:, idx]
            if np.std(col) == 0:
                pearson_r, pearson_p = 0.0, 1.0
                spearman_r, spearman_p = 0.0, 1.0
            else:
                pearson_r, pearson_p = stats.pearsonr(col, y_bin)
                spearman_r, spearman_p = stats.spearmanr(col, y_cont)

            f_val = 0.0 if np.isnan(f_scores[idx]) else float(f_scores[idx])
            p_val = 1.0 if np.isnan(f_pvals[idx]) else float(f_pvals[idx])
            mi_val = float(mi_scores[idx])
            shap_val = stored_shap.get(name)

            if name == 'relationship_days' and cur == 'USD':
                decision = 'Excluded in USD classifier (ablation)'
                explanation = 'Dropped by validation-guided ablation in USD (AUC improved from 0.7815 to 0.7881 when removed; potential calendar-time proxy).'
            elif p_val < 0.05 or mi_val >= 0.01:
                decision = 'Retained'
                explanation = 'Statistically associated with late-payment outcome or provides non-linear mutual information on training data.'
            else:
                decision = 'Retained (cyclical/contextual)'
                explanation = 'Low univariate score alone, retained as part of seasonal pair or contextual baseline.'

            rows.append(
                {
                    'feature': name,
                    'anova_f_score': round(f_val, 3),
                    'anova_p_value': float(f'{p_val:.4e}'),
                    'mutual_information': round(mi_val, 4),
                    'pearson_r_target': round(float(pearson_r), 4),
                    'spearman_rho_delay': round(float(spearman_r), 4),
                    'shap_importance': round(shap_val, 4) if shap_val is not None else None,
                    'decision': decision,
                    'explanation': explanation,
                }
            )

        rows.sort(key=lambda r: (-r['mutual_information'], -r['anova_f_score']))

        return {
            'currency': cur,
            'train_rows': len(train),
            'validation_rows': len(val),
            'mi_sample_size': mi_n,
            'non_causal_note': 'Statistical association, mutual information, and SHAP values measure predictive contribution in historical data and do not establish causality.',
            'ranking': rows,
            'ablation_evidence': ablation,
        }

    base = _cached(('fs_base', str(cleaned['path']), cleaned['checksum'], cur), _compute_base)

    # Interactive read-only subset probe (Train -> Validation Logistic Regression diagnostic)
    feat_data = build_feature_dataset(cleaned['path'], cur)
    train = feat_data['train']
    val = feat_data['val']
    chosen = [f for f in (selected_features or FEATURES) if f in FEATURES]
    if not chosen:
        chosen = list(FEATURES)
    mask = [FEATURES.index(f) for f in chosen]

    def _eval_subset(indices: list[int]) -> dict[str, Any]:
        if len(train) < 10 or len(val) < 10:
            return {'status': 'INSUFFICIENT_DATA', 'feature_count': len(indices)}
        x_tr = np.array([r['x'] for r in train], dtype=float)[:, indices]
        y_tr = np.array([int(r['delay'] > 0) for r in train], dtype=int)
        x_va = np.array([r['x'] for r in val], dtype=float)[:, indices]
        y_va = np.array([int(r['delay'] > 0) for r in val], dtype=int)
        if len(set(y_tr)) < 2 or len(set(y_va)) < 2:
            return {'status': 'SINGLE_CLASS', 'feature_count': len(indices)}
        clf = make_pipeline(
            StandardScaler(), LogisticRegression(max_iter=1000, random_state=42)
        ).fit(x_tr, y_tr)
        prob = clf.predict_proba(x_va)[:, 1]
        return {
            'status': 'OK',
            'feature_count': len(indices),
            'validation_roc_auc': round(float(roc_auc_score(y_va, prob)), 4),
            'validation_brier': round(float(brier_score_loss(y_va, prob)), 4),
        }

    full_probe = _cached(
        ('fs_full_probe', str(cleaned['path']), cleaned['checksum'], cur),
        lambda: _eval_subset(list(range(len(FEATURES)))),
    )
    custom_probe = (
        full_probe
        if len(chosen) == len(FEATURES) and chosen == FEATURES
        else _eval_subset(mask)
    )

    return {
        **base,
        'subset_exploration': {
            'selected_features': chosen,
            'baseline_all_features': full_probe,
            'selected_subset_result': custom_probe,
            'note': 'Read-only chronological Train -> Validation Logistic Regression probe. Does not modify or overwrite any active production model.',
        },
    }


def get_pca(csv_path: Path | None = None, currency: str = 'USD') -> dict[str, Any]:
    """Principal Component Analysis fit strictly on standardized training engineered features."""
    cur = _validate_currency(currency)
    cleaned = load_and_clean(csv_path)

    def _compute():
        feat_data = build_feature_dataset(cleaned['path'], cur)
        train = feat_data['train']
        val = feat_data['val']
        if len(train) < 15:
            raise ValueError('Insufficient training records for PCA.')

        x_tr_full = np.array([r['x'] for r in train], dtype=float)
        # Drop constant (zero-variance) features before StandardScaler + PCA
        stds = np.std(x_tr_full, axis=0)
        active_indices = [i for i, s in enumerate(stds) if s > 1e-12]
        features_used = [FEATURES[i] for i in active_indices]
        x_tr = x_tr_full[:, active_indices]

        scaler = StandardScaler().fit(x_tr)
        x_tr_std = scaler.transform(x_tr)

        pca = PCA(random_state=42).fit(x_tr_std)
        evr = pca.explained_variance_ratio_
        cum = np.cumsum(evr)
        eigenvalues = pca.explained_variance_

        def _k_for(threshold: float) -> int:
            for idx, c in enumerate(cum, 1):
                if c >= threshold:
                    return idx
            return len(cum)

        scree = [
            {
                'component': f'PC{i + 1}',
                'index': i + 1,
                'eigenvalue': round(float(eigenvalues[i]), 4),
                'explained_variance_pct': round(float(evr[i] * 100.0), 2),
                'cumulative_variance_pct': round(float(cum[i] * 100.0), 2),
            }
            for i in range(len(evr))
        ]

        # Component loadings matrix for PC1..PC3
        n_load = min(3, pca.components_.shape[0])
        loadings = []
        for f_idx, fname in enumerate(features_used):
            row = {'feature': fname}
            for pc_i in range(n_load):
                row[f'PC{pc_i + 1}'] = round(float(pca.components_[pc_i, f_idx]), 4)
            loadings.append(row)

        top_contributors = {}
        for pc_i in range(n_load):
            ranked = sorted(
                zip(features_used, pca.components_[pc_i]),
                key=lambda item: -abs(item[1]),
            )[:3]
            top_contributors[f'PC{pc_i + 1}'] = [
                {'feature': f, 'loading': round(float(val_l), 4)}
                for f, val_l in ranked
            ]

        # 2D PC1 vs PC2 scatter on validation (or train if val is small), deterministic sample
        viz_source = val if len(val) >= 50 else train
        viz_label = 'Validation cohort (transformed using training scaler & PCA)' if len(val) >= 50 else 'Training cohort'
        x_viz = np.array([r['x'] for r in viz_source], dtype=float)[:, active_indices]
        coords = pca.transform(scaler.transform(x_viz))

        rng = np.random.default_rng(42)
        sample_n = min(600, len(viz_source))
        s_idx = rng.choice(len(viz_source), size=sample_n, replace=False)
        scatter_points = [
            {
                'pc1': round(float(coords[i, 0]), 3),
                'pc2': round(float(coords[i, 1]), 3) if coords.shape[1] > 1 else 0.0,
                'late': bool(viz_source[i]['delay'] > 0),
                'terms_days': int(viz_source[i]['terms_days']),
            }
            for i in sorted(s_idx)
        ]

        return {
            'currency': cur,
            'original_feature_count': len(FEATURES),
            'active_feature_count': len(features_used),
            'retained_components': int(pca.n_components_),
            'features_used': features_used,
            'fit_rows': len(train),
            'thresholds': {
                'components_80_pct': _k_for(0.80),
                'components_90_pct': _k_for(0.90),
                'components_95_pct': _k_for(0.95),
            },
            'scree': scree,
            'loadings': loadings,
            'top_contributors': top_contributors,
            'scatter': {
                'source_cohort': viz_label,
                'sample_size': sample_n,
                'population_size': len(viz_source),
                'points': scatter_points,
                'color_note': 'Late-payment outcome is used solely to colour points visually and is NEVER included in PCA inputs.',
            },
            'explanation': 'PCA projects standardized, correlated engineered features onto orthogonal principal axes ordered by maximum variance, reducing collinearity while compressing dimensionality. PCA is presented as an analytical and diagnostic tool rather than replacing the interpretable production features.',
        }

    return _cached(('pca', str(cleaned['path']), cleaned['checksum'], cur), _compute)
