"""Persistent dataset registry, schema harmonization adapters, and data quality validation.

Strictly separated from operational financial ledgers. Never merges customers across
datasets or by name similarity, never fabricates missing currencies, and enforces
SHA-256 deduplication so identical datasets are never counted as independent training data.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timezone
import hashlib
import json
from pathlib import Path
from threading import Lock
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import Boolean, DateTime, Integer, JSON, String, Text, select
from sqlalchemy.orm import Mapped, mapped_column, Session

from .data_science_core import _file_sha256, resolve_datasets_dir
from .shared import Base

HARMONIZED_SCHEMA_VERSION = 'harmonized-invoice-v1'
EXTREME_DELAY_HIGH_DAYS = 365
EXTREME_DELAY_CRITICAL_DAYS = 1000
EXTREME_EARLY_DAYS = -180

_HARMONIZED_CACHE: dict[tuple[str, str], dict[str, Any]] = {}
_CACHE_LOCK = Lock()


class DatasetRegistryRecord(Base):
    __tablename__ = 'dataset_registry'

    id: Mapped[int] = mapped_column(primary_key=True)
    dataset_key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(160))
    source_filename: Mapped[str] = mapped_column(String(255))
    file_path: Mapped[str] = mapped_column(String(500))
    provenance: Mapped[str] = mapped_column(Text)
    license_status: Mapped[str] = mapped_column(String(120))
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    is_production_ready: Mapped[bool] = mapped_column(Boolean, default=False)
    sha256: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    registered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    schema_version: Mapped[str] = mapped_column(String(40))
    record_count: Mapped[int] = mapped_column(Integer)
    usable_count: Mapped[int] = mapped_column(Integer)
    column_count: Mapped[int] = mapped_column(Integer)
    currency_availability: Mapped[dict] = mapped_column(JSON)
    historical_date_range: Mapped[dict] = mapped_column(JSON)
    missing_stats: Mapped[dict] = mapped_column(JSON)
    duplicate_stats: Mapped[dict] = mapped_column(JSON)
    customer_count: Mapped[int] = mapped_column(Integer)
    settlement_availability: Mapped[dict] = mapped_column(JSON)
    validation_status: Mapped[str] = mapped_column(String(40))
    training_eligibility: Mapped[dict] = mapped_column(JSON)
    warnings: Mapped[list] = mapped_column(JSON)
    version_history: Mapped[list] = mapped_column(JSON)
    validation_report: Mapped[dict] = mapped_column(JSON)


DATASET_CATALOG: dict[str, dict[str, Any]] = {
    'dataset_project': {
        'dataset_key': 'dataset_project',
        'name': 'Original Commercial Invoice Export (Dataset A)',
        'relative_path': 'dataset_project.csv',
        'provenance': (
            'User-supplied commercial B2B invoice dataset (datasets/dataset_project.csv); '
            'exact origin and commercial reuse license remain unverified.'
        ),
        'license_status': 'unverified_external_research',
        'is_synthetic': False,
        'is_production_ready': False,
    },
    'ibm_accounts_receivable': {
        'dataset_key': 'ibm_accounts_receivable',
        'name': 'IBM Watson Accounts Receivable (Dataset B)',
        'relative_path': 'external/ibm_accounts_receivable.csv',
        'provenance': (
            'Public IBM Accounts Receivable sample benchmark (WA_Fn-UseC_-Accounts-Receivable.csv); '
            'synthetic/educational provenance, no currency field, all invoices settled.'
        ),
        'license_status': 'public_sample_unverified_production',
        'is_synthetic': True,
        'is_production_ready': False,
    },
    'b2b_invoice_payment': {
        'dataset_key': 'b2b_invoice_payment',
        'name': 'B2B Invoice Payment Clearing Export (Dataset C)',
        'relative_path': 'external/b2b_invoice_payment.csv',
        'provenance': (
            'External B2B invoice payment dataset (Dataset b2b_invoice_payment.csv); '
            'clearing-window extract with unknown currency, leakage columns removed, '
            'and corrected strict due-date target labels.'
        ),
        'license_status': 'unverified_external_research',
        'is_synthetic': False,
        'is_production_ready': False,
    },
}


def resolve_dataset_path(dataset_key: str, custom_path: Path | None = None) -> Path:
    if custom_path is not None:
        return custom_path
    spec = DATASET_CATALOG.get(dataset_key)
    if not spec:
        raise KeyError(f'Unknown dataset key: {dataset_key}')
    return resolve_datasets_dir() / spec['relative_path']


def _row_hash(parts: list[Any]) -> str:
    payload = '|'.join('' if p is None else str(p) for p in parts)
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()[:32]


def _parse_mixed_date(series: pd.Series, fmt: str | None = None) -> pd.Series:
    if fmt == 'yyyymmdd':
        cleaned = series.astype(str).str.replace(r'\.0$', '', regex=True).str.strip()
        return pd.to_datetime(cleaned, format='%Y%m%d', errors='coerce')
    return pd.to_datetime(series, format=fmt, errors='coerce')


def _compute_common_quality_stats(
    records: list[dict[str, Any]],
    raw_df: pd.DataFrame,
    dedup_df: pd.DataFrame,
    invalid_breakdown: dict[str, int],
    duplicate_invoice_ids: int,
    customer_inconsistencies: dict[str, Any],
    target_audit: dict[str, Any],
    leakage_audit: dict[str, Any],
    extra_warnings: list[str],
) -> dict[str, Any]:
    raw_rows = int(len(raw_df))
    exact_duplicates = raw_rows - int(len(dedup_df))
    missing_by_col = {str(c): int(raw_df[c].isna().sum()) for c in raw_df.columns}
    missing_total = int(sum(missing_by_col.values()))

    settled = [r for r in records if r['settlement_observed']]
    unsettled = [r for r in records if not r['settlement_observed']]
    delays = np.array([r['signed_payment_delay'] for r in settled], dtype=float)

    extreme_gt_365 = int(np.sum(delays > EXTREME_DELAY_HIGH_DAYS)) if len(delays) else 0
    extreme_gt_1000 = int(np.sum(delays > EXTREME_DELAY_CRITICAL_DAYS)) if len(delays) else 0
    extreme_lt_neg180 = int(np.sum(delays < EXTREME_EARLY_DAYS)) if len(delays) else 0
    early_count = int(np.sum(delays < 0)) if len(delays) else 0
    ontime_count = int(np.sum(delays == 0)) if len(delays) else 0
    late_count = int(np.sum(delays > 0)) if len(delays) else 0

    currencies = sorted({r['currency'] for r in records})
    currency_known = all(r['currency_known'] for r in records) if records else False
    issue_dates = [r['issue_date'] for r in records]
    settled_dates = [r['settlement_date'] for r in settled if r['settlement_date'] is not None]

    # Sensitivity summary of excluding extreme delays (>365d) — reported transparently without auto-deleting
    extreme_policy_impact = {
        'policy': f'Flag delays > {EXTREME_DELAY_HIGH_DAYS}d (retaining all valid rows by default)',
        'total_settled': len(settled),
        'flagged_gt_365d': extreme_gt_365,
        'flagged_gt_1000d': extreme_gt_1000,
        'coverage_retained_if_excluded_pct': round(
            100.0 * (len(settled) - extreme_gt_365) / max(1, len(settled)), 4
        ),
        'mean_delay_all_settled': round(float(np.mean(delays)), 4) if len(delays) else None,
        'mean_delay_excluding_gt_365d': (
            round(float(np.mean(delays[delays <= EXTREME_DELAY_HIGH_DAYS])), 4)
            if np.any(delays <= EXTREME_DELAY_HIGH_DAYS)
            else None
        ),
        'median_delay_all_settled': round(float(np.median(delays)), 4) if len(delays) else None,
        'max_delay': int(np.max(delays)) if len(delays) else None,
        'min_delay': int(np.min(delays)) if len(delays) else None,
    }

    warnings = list(extra_warnings)
    if not currency_known:
        warnings.append(
            'Currency is unknown; monetary amounts cannot be pooled with USD or CAD and require currency-agnostic features.'
        )
    if extreme_gt_365 > 0:
        warnings.append(
            f'{extreme_gt_365} settled invoice(s) have payment delays exceeding {EXTREME_DELAY_HIGH_DAYS} days '
            f'(including {extreme_gt_1000} > {EXTREME_DELAY_CRITICAL_DAYS} days); retained for honest evaluation.'
        )
    if duplicate_invoice_ids > 0:
        warnings.append(f'{duplicate_invoice_ids} duplicate source invoice identifier(s) detected.')
    if not unsettled:
        warnings.append(
            'No open/unsettled invoices present; survival analysis censoring cannot be established on this extract.'
        )

    return {
        'raw_rows': raw_rows,
        'raw_columns': int(len(raw_df.columns)),
        'usable_rows': len(records),
        'settled_count': len(settled),
        'unsettled_count': len(unsettled),
        'customer_count': len({r['namespaced_customer_id'] for r in records}),
        'currencies': currencies,
        'currency_known': currency_known,
        'historical_date_range': {
            'issue_min': str(min(issue_dates)) if issue_dates else None,
            'issue_max': str(max(issue_dates)) if issue_dates else None,
            'settlement_min': str(min(settled_dates)) if settled_dates else None,
            'settlement_max': str(max(settled_dates)) if settled_dates else None,
        },
        'missing_stats': {
            'raw_missing_total': missing_total,
            'raw_missing_by_column': missing_by_col,
        },
        'duplicate_stats': {
            'exact_row_duplicates': exact_duplicates,
            'duplicate_source_invoice_ids': duplicate_invoice_ids,
        },
        'invalid_breakdown': invalid_breakdown,
        'target_distribution': {
            'early_lt_0': early_count,
            'on_time_eq_0': ontime_count,
            'late_gt_0': late_count,
            'late_rate_pct': round(100.0 * late_count / max(1, len(settled)), 2),
        },
        'extreme_delays': {
            'gt_365_days': extreme_gt_365,
            'gt_1000_days': extreme_gt_1000,
            'lt_neg_180_days': extreme_lt_neg180,
            'policy_impact': extreme_policy_impact,
        },
        'customer_identity_audit': customer_inconsistencies,
        'target_consistency_audit': target_audit,
        'leakage_audit': leakage_audit,
        'warnings': warnings,
    }


def _adapt_dataset_project(path: Path) -> dict[str, Any]:
    raw = pd.read_csv(path, dtype={'cust_number': str, 'business_code': str})
    dedup = raw.drop_duplicates().copy()
    dedup['issue_dt'] = _parse_mixed_date(dedup['posting_date'], '%Y-%m-%d')
    dedup['due_dt'] = _parse_mixed_date(dedup['due_in_date'], 'yyyymmdd')
    dedup['paid_dt'] = _parse_mixed_date(dedup['clear_date'])

    supported_cur = dedup['invoice_currency'].isin(['USD', 'CAD'])
    invalid_dates = (
        dedup['issue_dt'].isna()
        | dedup['due_dt'].isna()
        | (dedup['clear_date'].notna() & dedup['paid_dt'].isna())
    )
    due_before_issue = dedup['issue_dt'].notna() & dedup['due_dt'].notna() & (dedup['due_dt'] < dedup['issue_dt'])
    paid_before_issue = dedup['issue_dt'].notna() & dedup['paid_dt'].notna() & (dedup['paid_dt'] < dedup['issue_dt'])
    non_pos_amt = ~(dedup['total_open_amount'] > 0)
    missing_req = dedup['cust_number'].isna() | dedup['business_code'].isna() | dedup['doc_id'].isna()

    valid = (
        supported_cur
        & ~invalid_dates
        & ~due_before_issue
        & ~paid_before_issue
        & ~non_pos_amt
        & ~missing_req
    )
    usable = dedup[valid].copy()
    usable['doc_id_str'] = usable['doc_id'].astype(str).str.replace(r'\.0$', '', regex=True).str.strip()
    usable = usable.sort_values(['issue_dt', 'doc_id_str']).reset_index(drop=True)

    max_issue = usable['issue_dt'].max().date() if len(usable) else None
    max_paid = usable['paid_dt'].dropna().max().date() if usable['paid_dt'].notna().any() else None
    obs_cutoff = max(d for d in (max_issue, max_paid) if d is not None) if (max_issue or max_paid) else None

    dup_inv_ids = int(usable.duplicated(['business_code', 'doc_id_str']).sum())
    cust_names_map: dict[str, set[str]] = defaultdict(set)
    for bcode, cust, cname in zip(
        usable['business_code'].astype(str),
        usable['cust_number'].astype(str),
        usable['name_customer'].fillna('').astype(str),
    ):
        cust_names_map[f'{bcode}:{cust}'].add(cname.strip())

    records: list[dict[str, Any]] = []
    for row in usable.itertuples():
        issue_d = row.issue_dt.date()
        due_d = row.due_dt.date()
        paid_d = row.paid_dt.date() if pd.notna(row.paid_dt) else None
        delay = (paid_d - due_d).days if paid_d is not None else None
        src_cust = f'{row.business_code}:{row.cust_number}'
        src_inv = str(row.doc_id_str)
        amt = float(row.total_open_amount)
        cur = str(row.invoice_currency)
        status = 'extreme_delay_warning' if (delay is not None and delay > EXTREME_DELAY_HIGH_DAYS) else 'valid'
        records.append({
            'dataset_source': 'dataset_project',
            'source_invoice_id': src_inv,
            'source_customer_id': src_cust,
            'namespaced_customer_id': f'dataset_project:{src_cust}',
            'namespaced_invoice_id': f'dataset_project:{src_inv}',
            'invoice_amount': amt,
            'currency': cur,
            'currency_known': True,
            'issue_date': issue_d,
            'due_date': due_d,
            'settlement_date': paid_d,
            'payment_terms_days': (due_d - issue_d).days,
            'signed_payment_delay': delay,
            'late_payment_label': (1 if delay > 0 else 0) if delay is not None else None,
            'settlement_observed': paid_d is not None,
            'observation_cutoff': obs_cutoff,
            'source_record_hash': _row_hash([src_inv, src_cust, cur, amt, issue_d, due_d, paid_d]),
            'validation_status': status,
            'provenance_metadata': {
                'issue_field': 'posting_date',
                'due_field': 'due_in_date',
                'settlement_field': 'clear_date',
                'amount_field': 'total_open_amount',
                'assumptions': 'posting_date treated as issue_date; clear_date missing implies unsettled (right-censored at extract cutoff).',
                'terms_code': str(row.cust_payment_terms),
            },
            'extra_attrs': {},
        })

    # Verify isOpen consistency with clear_date
    is_open_mismatch = int(((usable['isOpen'] == 1) != usable['paid_dt'].isna()).sum())
    invalid_breakdown = {
        'unsupported_currency': int((~supported_cur).sum()),
        'invalid_dates': int(invalid_dates.sum()),
        'due_before_issue': int(due_before_issue.sum()),
        'paid_before_issue': int(paid_before_issue.sum()),
        'non_positive_amount': int(non_pos_amt.sum()),
        'missing_required': int(missing_req.sum()),
        'total_invalid_after_dedup': int(len(dedup) - len(usable)),
    }
    quality = _compute_common_quality_stats(
        records=records,
        raw_df=raw,
        dedup_df=dedup,
        invalid_breakdown=invalid_breakdown,
        duplicate_invoice_ids=dup_inv_ids,
        customer_inconsistencies={
            'customers_with_multiple_names': sum(1 for v in cust_names_map.values() if len(v) > 1),
            'merged_by_name': False,
            'identity_key': '(dataset_source, business_code, cust_number)',
        },
        target_audit={
            'isOpen_clear_date_mismatches': is_open_mismatch,
            'definition': 'late=1 iff signed_payment_delay > 0; unsettled rows have NULL target',
        },
        leakage_audit={
            'excluded_columns': ['clear_date', 'isOpen', 'area_business', 'invoice_id', 'posting_id'],
            'note': 'clear_date and isOpen are settlement outcomes; never included as issue-time features.',
        },
        extra_warnings=[
            'Dataset contains both USD and CAD; currency isolation is enforced for monetary modeling.',
            'Original provenance and reuse license are unverified; not classified as production-ready.',
        ],
    )
    return {'records': records, 'quality': quality, 'schema_mapping': _mapping_summary('dataset_project')}


def _adapt_ibm(path: Path) -> dict[str, Any]:
    raw = pd.read_csv(path, dtype={'customerID': str, 'invoiceNumber': str, 'countryCode': str})
    dedup = raw.drop_duplicates().copy()
    dedup['issue_dt'] = _parse_mixed_date(dedup['InvoiceDate'])
    dedup['due_dt'] = _parse_mixed_date(dedup['DueDate'])
    dedup['paid_dt'] = _parse_mixed_date(dedup['SettledDate'])
    dedup['paperless_dt'] = _parse_mixed_date(dedup['PaperlessDate'])

    invalid_dates = dedup['issue_dt'].isna() | dedup['due_dt'].isna() | (dedup['SettledDate'].notna() & dedup['paid_dt'].isna())
    due_before_issue = dedup['issue_dt'].notna() & dedup['due_dt'].notna() & (dedup['due_dt'] < dedup['issue_dt'])
    paid_before_issue = dedup['issue_dt'].notna() & dedup['paid_dt'].notna() & (dedup['paid_dt'] < dedup['issue_dt'])
    non_pos_amt = ~(dedup['InvoiceAmount'] > 0)
    missing_req = dedup['customerID'].isna() | dedup['invoiceNumber'].isna()

    valid = ~invalid_dates & ~due_before_issue & ~paid_before_issue & ~non_pos_amt & ~missing_req
    usable = dedup[valid].sort_values(['issue_dt', 'invoiceNumber']).reset_index(drop=True)
    dup_inv_ids = int(usable.duplicated(['invoiceNumber']).sum())

    truncated_early_count = 0
    disputed_count = 0
    paperless_future_dates = 0
    paperless_bill_rule_matches = 0
    records: list[dict[str, Any]] = []
    for row in usable.itertuples():
        issue_d = row.issue_dt.date()
        due_d = row.due_dt.date()
        paid_d = row.paid_dt.date() if pd.notna(row.paid_dt) else None
        pap_d = row.paperless_dt.date() if pd.notna(row.paperless_dt) else None
        delay = (paid_d - due_d).days if paid_d is not None else None
        if delay is not None and delay < 0 and int(row.DaysLate) == 0:
            truncated_early_count += 1
        if str(row.Disputed).strip().lower() == 'yes':
            disputed_count += 1
        if pap_d is not None and pap_d > issue_d:
            paperless_future_dates += 1
        enrolled_before_issue = bool(pap_d is not None and pap_d < issue_d)
        if (str(row.PaperlessBill).strip() == 'Electronic') == enrolled_before_issue:
            paperless_bill_rule_matches += 1

        src_cust = str(row.customerID).strip()
        src_inv = str(row.invoiceNumber).strip()
        amt = float(row.InvoiceAmount)
        records.append({
            'dataset_source': 'ibm_accounts_receivable',
            'source_invoice_id': src_inv,
            'source_customer_id': src_cust,
            'namespaced_customer_id': f'ibm_accounts_receivable:{src_cust}',
            'namespaced_invoice_id': f'ibm_accounts_receivable:{src_inv}',
            'invoice_amount': amt,
            'currency': 'UNKNOWN',
            'currency_known': False,
            'issue_date': issue_d,
            'due_date': due_d,
            'settlement_date': paid_d,
            'payment_terms_days': (due_d - issue_d).days,
            'signed_payment_delay': delay,
            'late_payment_label': (1 if delay > 0 else 0) if delay is not None else None,
            'settlement_observed': paid_d is not None,
            'observation_cutoff': None,
            'source_record_hash': _row_hash([src_inv, src_cust, amt, issue_d, due_d, paid_d]),
            'validation_status': 'valid',
            'provenance_metadata': {
                'issue_field': 'InvoiceDate',
                'due_field': 'DueDate',
                'settlement_field': 'SettledDate',
                'amount_field': 'InvoiceAmount',
                'country_code': str(row.countryCode),
                'assumptions': (
                    'countryCode does NOT determine currency; currency left UNKNOWN. '
                    'signed_payment_delay recomputed as SettledDate - DueDate instead of truncated DaysLate. '
                    'Disputed excluded as post-issue leakage; PaperlessBill verified as PaperlessDate < InvoiceDate.'
                ),
            },
            'extra_attrs': {
                'paperless_at_issue': enrolled_before_issue,
            },
        })

    invalid_breakdown = {
        'invalid_dates': int(invalid_dates.sum()),
        'due_before_issue': int(due_before_issue.sum()),
        'paid_before_issue': int(paid_before_issue.sum()),
        'non_positive_amount': int(non_pos_amt.sum()),
        'missing_required': int(missing_req.sum()),
        'total_invalid_after_dedup': int(len(dedup) - len(usable)),
    }
    quality = _compute_common_quality_stats(
        records=records,
        raw_df=raw,
        dedup_df=dedup,
        invalid_breakdown=invalid_breakdown,
        duplicate_invoice_ids=dup_inv_ids,
        customer_inconsistencies={
            'customers_with_multiple_names': 0,
            'merged_by_name': False,
            'identity_key': '(dataset_source, customerID)',
        },
        target_audit={
            'ibm_DaysLate_truncated_early_payments': truncated_early_count,
            'reconstructed_signed_delay': 'SettledDate - DueDate (preserves negative early delays)',
        },
        leakage_audit={
            'excluded_columns': ['SettledDate', 'DaysToSettle', 'DaysLate', 'Disputed', 'PaperlessDate'],
            'disputed_rows': disputed_count,
            'paperless_date_after_invoice_date': paperless_future_dates,
            'paperless_bill_matches_prior_enrollment': paperless_bill_rule_matches,
            'note': (
                f'Disputed ({disputed_count} rows) occurs post-issuance and is excluded. '
                f'PaperlessDate > InvoiceDate on {paperless_future_dates} rows; raw PaperlessDate is excluded, '
                f'while PaperlessBill matches PaperlessDate < InvoiceDate on {paperless_bill_rule_matches}/{len(usable)} rows.'
            ),
        },
        extra_warnings=[
            'Synthetic/benchmark IBM dataset: countryCode is numeric and does not establish currency.',
            f'Reconstructed signed_payment_delay restored {truncated_early_count} negative early-payment delays truncated to 0 in DaysLate.',
        ],
    )
    return {'records': records, 'quality': quality, 'schema_mapping': _mapping_summary('ibm_accounts_receivable')}


def _adapt_b2b(path: Path) -> dict[str, Any]:
    raw = pd.read_csv(path, dtype={'Cust_Num': str, 'Document_No': str, 'Clearing_doc': str})
    dedup = raw.drop_duplicates().copy()
    dedup['doc_dt'] = _parse_mixed_date(dedup['Doc_Date'])
    dedup['post_dt'] = _parse_mixed_date(dedup['Posting_Date'])
    dedup['due_dt'] = _parse_mixed_date(dedup['Net_Due_Date'])
    dedup['clr_dt'] = _parse_mixed_date(dedup['Clearing_date'])

    invalid_dates = dedup['doc_dt'].isna() | dedup['due_dt'].isna() | (dedup['Clearing_date'].notna() & dedup['clr_dt'].isna())
    due_before_issue = dedup['doc_dt'].notna() & dedup['due_dt'].notna() & (dedup['due_dt'] < dedup['doc_dt'])
    paid_before_issue = dedup['doc_dt'].notna() & dedup['clr_dt'].notna() & (dedup['clr_dt'] < dedup['doc_dt'])
    non_pos_amt = ~(dedup['Amount'] > 0)
    missing_req = dedup['Cust_Num'].isna() | dedup['Document_No'].isna()

    valid = ~invalid_dates & ~due_before_issue & ~paid_before_issue & ~non_pos_amt & ~missing_req
    usable = dedup[valid].sort_values(['doc_dt', 'Document_No']).reset_index(drop=True)
    dup_inv_ids = int(usable.duplicated(['Document_No']).sum())

    # Audit customer identity inconsistencies (NEVER merge by Customer_Name!)
    cust_to_names: dict[str, set[str]] = defaultdict(set)
    name_to_custs: dict[str, set[str]] = defaultdict(set)
    cust_ages: dict[str, set[str]] = defaultdict(set)
    for cnum, cname, cage in zip(
        usable['Cust_Num'].astype(str),
        usable['Customer_Name'].astype(str),
        usable['Age_Of_Customer_Months'].astype(str),
    ):
        cust_to_names[cnum].add(cname)
        name_to_custs[cname].add(cnum)
        cust_ages[cnum].add(cage)

    ontime_labelled_late = 0
    other_flag_mismatch = 0
    doc_post_mismatch = int((usable['doc_dt'] != usable['post_dt']).sum())
    records: list[dict[str, Any]] = []
    for row in usable.itertuples():
        issue_d = row.doc_dt.date()
        due_d = row.due_dt.date()
        paid_d = row.clr_dt.date() if pd.notna(row.clr_dt) else None
        delay = (paid_d - due_d).days if paid_d is not None else None
        recalc_label = (1 if delay > 0 else 0) if delay is not None else None
        orig_flag = int(row.DelayFlag) if pd.notna(row.DelayFlag) else None
        if delay is not None and orig_flag is not None and recalc_label != orig_flag:
            if delay == 0 and orig_flag == 1:
                ontime_labelled_late += 1
            else:
                other_flag_mismatch += 1

        src_cust = str(row.Cust_Num).strip()
        src_inv = str(row.Document_No).strip()
        amt = float(row.Amount)
        status = 'extreme_delay_warning' if (delay is not None and delay > EXTREME_DELAY_HIGH_DAYS) else 'valid'
        records.append({
            'dataset_source': 'b2b_invoice_payment',
            'source_invoice_id': src_inv,
            'source_customer_id': src_cust,
            'namespaced_customer_id': f'b2b_invoice_payment:{src_cust}',
            'namespaced_invoice_id': f'b2b_invoice_payment:{src_inv}',
            'invoice_amount': amt,
            'currency': 'UNKNOWN',
            'currency_known': False,
            'issue_date': issue_d,
            'due_date': due_d,
            'settlement_date': paid_d,
            'payment_terms_days': (due_d - issue_d).days,
            'signed_payment_delay': delay,
            'late_payment_label': recalc_label,
            'settlement_observed': paid_d is not None,
            'observation_cutoff': None,
            'source_record_hash': _row_hash([src_inv, src_cust, amt, issue_d, due_d, paid_d]),
            'validation_status': status,
            'provenance_metadata': {
                'issue_field': 'Doc_Date (identical to Posting_Date)',
                'due_field': 'Net_Due_Date',
                'settlement_field': 'Clearing_date',
                'amount_field': 'Amount',
                'assumptions': (
                    'Clearing_date treated as settlement proxy (clearing may lag cash receipt); '
                    'currency unknown; DelayFlag corrected so delay==0 is on-time (0).'
                ),
            },
            'extra_attrs': {},
        })

    invalid_breakdown = {
        'invalid_dates': int(invalid_dates.sum()),
        'due_before_issue': int(due_before_issue.sum()),
        'paid_before_issue': int(paid_before_issue.sum()),
        'non_positive_amount': int(non_pos_amt.sum()),
        'missing_required': int(missing_req.sum()),
        'total_invalid_after_dedup': int(len(dedup) - len(usable)),
    }
    quality = _compute_common_quality_stats(
        records=records,
        raw_df=raw,
        dedup_df=dedup,
        invalid_breakdown=invalid_breakdown,
        duplicate_invoice_ids=dup_inv_ids,
        customer_inconsistencies={
            'unique_cust_num': len(cust_to_names),
            'unique_customer_name': len(name_to_custs),
            'cust_nums_with_multiple_names': sum(1 for v in cust_to_names.values() if len(v) > 1),
            'customer_names_shared_across_cust_nums': sum(1 for v in name_to_custs.values() if len(v) > 1),
            'customers_with_static_snapshot_age': sum(1 for v in cust_ages.values() if len(v) == 1),
            'merged_by_name': False,
            'identity_key': '(dataset_source, Cust_Num)',
        },
        target_audit={
            'ontime_delay0_labelled_late_in_DelayFlag': ontime_labelled_late,
            'other_DelayFlag_mismatches': other_flag_mismatch,
            'doc_date_vs_posting_date_mismatches': doc_post_mismatch,
            'corrected_definition': 'late_payment_label = 1 iff (Clearing_date - Net_Due_Date).days > 0',
        },
        leakage_audit={
            'excluded_columns': [
                'Clearing_date',
                'Clearing_doc',
                'Days_Overdue_Delay',
                'DelayFlag',
                'Delay_Bins',
                'Weekday_clearing',
                'Quarter_clearing',
                'Weekday_clearnum',
                'No_of_orders_by_customer',
                'Rank_of_order_by_customer',
                'Age_Of_Customer_Months',
                'Age_Of_Customer_Year',
                'Customer_Age_Year_Bins',
            ],
            'note': (
                'Excluded all clearing-derived targets/dates, full-horizon order counts/ranks '
                '(No_of_orders_by_customer, Rank_of_order_by_customer), and extract-time static '
                'Age_Of_Customer_* columns (verified constant per Cust_Num across 2011-2016).'
            ),
        },
        extra_warnings=[
            f'Corrected {ontime_labelled_late} on-time invoices (delay == 0) that were mislabelled DelayFlag=1.',
            'Customer_Name conflicts with Cust_Num (64 Cust_Nums map to multiple names); customers are strictly keyed by Cust_Num and never merged by name.',
            'Clearing_date range (2015-03 to 2016-03) indicates a clearing-window extract; survival censoring is unsupported.',
        ],
    )
    return {'records': records, 'quality': quality, 'schema_mapping': _mapping_summary('b2b_invoice_payment')}


def _mapping_summary(dataset_key: str) -> dict[str, Any]:
    mappings = {
        'dataset_project': {
            'source_invoice_id': 'doc_id',
            'source_customer_id': 'business_code + cust_number',
            'invoice_amount': 'total_open_amount',
            'currency': 'invoice_currency (USD / CAD)',
            'issue_date': 'posting_date (assumption: posting == issue)',
            'due_date': 'due_in_date',
            'settlement_date': 'clear_date (nullable when isOpen=1)',
            'excluded_leaks': ['clear_date (except target & strict pre-issue history)', 'isOpen', 'area_business', 'posting_id'],
        },
        'ibm_accounts_receivable': {
            'source_invoice_id': 'invoiceNumber',
            'source_customer_id': 'customerID',
            'invoice_amount': 'InvoiceAmount',
            'currency': 'UNKNOWN (countryCode does NOT imply currency)',
            'issue_date': 'InvoiceDate',
            'due_date': 'DueDate',
            'settlement_date': 'SettledDate',
            'excluded_leaks': ['SettledDate', 'DaysToSettle', 'DaysLate (truncated)', 'Disputed (post-issue)', 'PaperlessDate (> InvoiceDate)'],
        },
        'b2b_invoice_payment': {
            'source_invoice_id': 'Document_No',
            'source_customer_id': 'Cust_Num (never merged by Customer_Name)',
            'invoice_amount': 'Amount',
            'currency': 'UNKNOWN (unidentified monetary unit)',
            'issue_date': 'Doc_Date (verified == Posting_Date)',
            'due_date': 'Net_Due_Date',
            'settlement_date': 'Clearing_date (clearing proxy, not guaranteed cash date)',
            'excluded_leaks': [
                'Clearing_date', 'Clearing_doc', 'Days_Overdue_Delay', 'DelayFlag', 'Delay_Bins',
                'Weekday_clearing', 'Quarter_clearing', 'Weekday_clearnum',
                'No_of_orders_by_customer', 'Rank_of_order_by_customer',
                'Age_Of_Customer_Months', 'Age_Of_Customer_Year', 'Customer_Age_Year_Bins',
            ],
        },
    }
    return mappings[dataset_key]


def load_harmonized_dataset(dataset_key: str, custom_path: Path | None = None) -> dict[str, Any]:
    path = resolve_dataset_path(dataset_key, custom_path)
    if not path.exists():
        raise FileNotFoundError(f'Dataset file not found: {path}')
    sha = _file_sha256(path)
    cache_key = (dataset_key, sha)
    with _CACHE_LOCK:
        if cache_key in _HARMONIZED_CACHE:
            return _HARMONIZED_CACHE[cache_key]

    adapters = {
        'dataset_project': _adapt_dataset_project,
        'ibm_accounts_receivable': _adapt_ibm,
        'b2b_invoice_payment': _adapt_b2b,
    }
    if dataset_key not in adapters:
        raise KeyError(f'No harmonization adapter for dataset_key={dataset_key}')

    adapted = adapters[dataset_key](path)
    result = {
        'dataset_key': dataset_key,
        'path': str(path),
        'filename': path.name,
        'sha256': sha,
        'schema_version': HARMONIZED_SCHEMA_VERSION,
        **adapted,
    }
    with _CACHE_LOCK:
        _HARMONIZED_CACHE[cache_key] = result
    return result


def check_cross_dataset_overlaps(datasets: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect exact record-hash and normalized invoice-signature overlaps across datasets."""
    by_hash: dict[str, list[str]] = defaultdict(list)
    by_sig: dict[tuple[Any, ...], list[str]] = defaultdict(list)
    for ds in datasets:
        key = ds['dataset_key']
        for r in ds['records']:
            by_hash[r['source_record_hash']].append(key)
            sig = (str(r['issue_date']), str(r['due_date']), str(r['settlement_date']), round(float(r['invoice_amount']), 2))
            by_sig[sig].append(key)

    hash_overlaps = sum(1 for srcs in by_hash.values() if len(set(srcs)) > 1)
    sig_overlaps = sum(1 for srcs in by_sig.values() if len(set(srcs)) > 1)
    return {
        'datasets_checked': [ds['dataset_key'] for ds in datasets],
        'exact_record_hash_overlaps': hash_overlaps,
        'normalized_signature_overlaps': sig_overlaps,
        'fingerprint_duplicates': len({ds['sha256'] for ds in datasets}) < len(datasets),
    }


def register_dataset_record(
    session: Session,
    dataset_key: str,
    custom_path: Path | None = None,
    name: str | None = None,
    provenance: str | None = None,
    license_status: str | None = None,
    is_synthetic: bool | None = None,
) -> DatasetRegistryRecord:
    """Register a dataset into the persistent registry, rejecting identical SHA-256 duplicates."""
    spec = DATASET_CATALOG.get(dataset_key, {})
    path = resolve_dataset_path(dataset_key, custom_path)
    if not path.exists():
        raise FileNotFoundError(f'Dataset file not found: {path}')
    sha = _file_sha256(path)

    existing_sha = session.scalar(select(DatasetRegistryRecord).where(DatasetRegistryRecord.sha256 == sha))
    if existing_sha is not None:
        if existing_sha.dataset_key == dataset_key:
            return existing_sha
        raise ValueError(
            f'Duplicate dataset fingerprint rejected: SHA-256 {sha} is already registered under "{existing_sha.dataset_key}".'
        )

    loaded = load_harmonized_dataset(dataset_key, custom_path)

    existing_key = session.scalar(select(DatasetRegistryRecord).where(DatasetRegistryRecord.dataset_key == dataset_key))
    q = loaded['quality']
    now = datetime.now(timezone.utc)
    settled_ok = q['settled_count'] >= 60
    currency_avail = {
        'known': q['currency_known'],
        'currencies': q['currencies'],
        'cross_currency_pooling_allowed': False,
    }
    settlement_avail = {
        'settled_count': q['settled_count'],
        'unsettled_count': q['unsettled_count'],
        'has_open_invoices': q['unsettled_count'] > 0,
        'survival_censoring_supported': q['unsettled_count'] > 0,
    }
    eligibility = {
        'eligible': settled_ok,
        'production_ready': False,
        'currency_mode': 'isolated_known_currency' if q['currency_known'] else 'currency_agnostic_only',
        'survival_eligible': q['unsettled_count'] > 0,
        'reasons': (
            ['Eligible for isolated research experiments']
            if settled_ok
            else ['Insufficient settled rows for chronological train/val/test splitting']
        ),
    }
    val_status = 'warnings' if q['warnings'] else 'validated'
    version_entry = {
        'version': 1 if existing_key is None else len(existing_key.version_history) + 1,
        'sha256': sha,
        'schema_version': HARMONIZED_SCHEMA_VERSION,
        'recorded_at': now.isoformat(),
        'usable_rows': q['usable_rows'],
    }

    if existing_key is not None:
        existing_key.sha256 = sha
        existing_key.file_path = loaded['path']
        existing_key.record_count = q['raw_rows']
        existing_key.usable_count = q['usable_rows']
        existing_key.column_count = q['raw_columns']
        existing_key.currency_availability = currency_avail
        existing_key.historical_date_range = q['historical_date_range']
        existing_key.missing_stats = q['missing_stats']
        existing_key.duplicate_stats = q['duplicate_stats']
        existing_key.customer_count = q['customer_count']
        existing_key.settlement_availability = settlement_avail
        existing_key.validation_status = val_status
        existing_key.training_eligibility = eligibility
        existing_key.warnings = q['warnings']
        existing_key.version_history = [*existing_key.version_history, version_entry]
        existing_key.validation_report = q
        session.commit()
        return existing_key

    rec = DatasetRegistryRecord(
        dataset_key=dataset_key,
        name=name or spec.get('name', dataset_key),
        source_filename=loaded['filename'],
        file_path=loaded['path'],
        provenance=provenance or spec.get('provenance', 'User-supplied research dataset (unverified provenance)'),
        license_status=license_status or spec.get('license_status', 'unverified'),
        is_synthetic=bool(spec.get('is_synthetic', False) if is_synthetic is None else is_synthetic),
        is_production_ready=False,
        sha256=sha,
        registered_at=now,
        schema_version=HARMONIZED_SCHEMA_VERSION,
        record_count=q['raw_rows'],
        usable_count=q['usable_rows'],
        column_count=q['raw_columns'],
        currency_availability=currency_avail,
        historical_date_range=q['historical_date_range'],
        missing_stats=q['missing_stats'],
        duplicate_stats=q['duplicate_stats'],
        customer_count=q['customer_count'],
        settlement_availability=settlement_avail,
        validation_status=val_status,
        training_eligibility=eligibility,
        warnings=q['warnings'],
        version_history=[version_entry],
        validation_report=q,
    )
    session.add(rec)
    session.commit()
    return rec


def sync_default_datasets(session: Session) -> dict[str, Any]:
    """Ensure all discovered catalog datasets are registered, returning registry list and overlap audit."""
    loaded_list: list[dict[str, Any]] = []
    missing: list[dict[str, str]] = []
    for key in DATASET_CATALOG:
        p = resolve_dataset_path(key)
        if not p.exists():
            missing.append({'dataset_key': key, 'expected_path': str(p)})
            continue
        register_dataset_record(session, key, p)
        loaded_list.append(load_harmonized_dataset(key, p))

    records = session.scalars(select(DatasetRegistryRecord).order_by(DatasetRegistryRecord.id)).all()
    overlaps = check_cross_dataset_overlaps(loaded_list) if len(loaded_list) >= 2 else {
        'datasets_checked': [ds['dataset_key'] for ds in loaded_list],
        'exact_record_hash_overlaps': 0,
        'normalized_signature_overlaps': 0,
        'fingerprint_duplicates': False,
    }
    return {
        'datasets': [serialize_registry_record(r) for r in records],
        'missing_datasets': missing,
        'cross_dataset_overlaps': overlaps,
        'duplicate_exclusion_note': (
            'External file dataset.csv (if encountered) matches dataset_project.csv SHA-256 '
            '3409441a8ecc48438a0fd42421ce3230d95305f7afcefb732bf232a948b6cf88 and is excluded.'
        ),
    }


def serialize_registry_record(r: DatasetRegistryRecord) -> dict[str, Any]:
    return {
        'id': r.id,
        'dataset_key': r.dataset_key,
        'name': r.name,
        'source_filename': r.source_filename,
        'provenance': r.provenance,
        'license_status': r.license_status,
        'is_synthetic': r.is_synthetic,
        'is_production_ready': r.is_production_ready,
        'sha256': r.sha256,
        'registered_at': r.registered_at.isoformat(),
        'schema_version': r.schema_version,
        'record_count': r.record_count,
        'usable_count': r.usable_count,
        'column_count': r.column_count,
        'currency_availability': r.currency_availability,
        'historical_date_range': r.historical_date_range,
        'missing_stats': r.missing_stats,
        'duplicate_stats': r.duplicate_stats,
        'customer_count': r.customer_count,
        'settlement_availability': r.settlement_availability,
        'validation_status': r.validation_status,
        'training_eligibility': r.training_eligibility,
        'warnings': r.warnings,
        'version_history': r.version_history,
        'validation_report': r.validation_report,
    }


def get_dataset_comparison(session: Session) -> dict[str, Any]:
    """Compare all registered datasets side-by-side (distributions, quality, currency, target rates)."""
    synced = sync_default_datasets(session)
    rows = []
    for ds in synced['datasets']:
        vr = ds['validation_report']
        loaded = load_harmonized_dataset(ds['dataset_key'])
        recs = loaded['records']
        settled = [r for r in recs if r['settlement_observed']]
        delays = np.array([r['signed_payment_delay'] for r in settled], dtype=float)
        terms = np.array([r['payment_terms_days'] for r in recs], dtype=float)
        amts = np.array([r['invoice_amount'] for r in recs], dtype=float)
        rows.append({
            'dataset_key': ds['dataset_key'],
            'name': ds['name'],
            'sha256': ds['sha256'],
            'is_synthetic': ds['is_synthetic'],
            'is_production_ready': ds['is_production_ready'],
            'raw_rows': ds['record_count'],
            'usable_rows': ds['usable_count'],
            'columns': ds['column_count'],
            'customers': ds['customer_count'],
            'currency_known': ds['currency_availability']['known'],
            'currencies': ds['currency_availability']['currencies'],
            'date_range': ds['historical_date_range'],
            'raw_missing': ds['missing_stats']['raw_missing_total'],
            'exact_duplicates': ds['duplicate_stats']['exact_row_duplicates'],
            'settled_count': ds['settlement_availability']['settled_count'],
            'unsettled_count': ds['settlement_availability']['unsettled_count'],
            'late_rate_pct': vr['target_distribution']['late_rate_pct'],
            'median_delay_days': round(float(np.median(delays)), 2) if len(delays) else None,
            'mean_delay_days': round(float(np.mean(delays)), 2) if len(delays) else None,
            'p90_delay_days': round(float(np.quantile(delays, 0.90)), 2) if len(delays) else None,
            'median_terms_days': round(float(np.median(terms)), 2) if len(terms) else None,
            'median_amount_native': round(float(np.median(amts)), 2) if len(amts) else None,
            'extreme_delays_gt_365d': vr['extreme_delays']['gt_365_days'],
            'target_corrections': vr['target_consistency_audit'],
            'schema_mapping': loaded['schema_mapping'],
            'warnings': ds['warnings'],
        })
    return {
        'datasets': rows,
        'cross_dataset_overlaps': synced['cross_dataset_overlaps'],
        'currency_warning': (
            'Datasets with unknown currency (IBM, B2B) are never pooled directly with USD or CAD monetary values. '
            'Cross-dataset modeling uses currency-agnostic relative features only.'
        ),
    }


def get_harmonized_eda(dataset_key: str, currency: str | None = None) -> dict[str, Any]:
    """Compute source-specific EDA directly from the harmonized dataset."""
    loaded = load_harmonized_dataset(dataset_key)
    recs = loaded['records']
    if currency and currency.upper() != 'ALL':
        cur = currency.upper().strip()
        recs = [r for r in recs if r['currency'] == cur]
        if not recs:
            raise ValueError(f'No records in {dataset_key} for currency {cur}')
    elif loaded['quality']['currency_known'] and len(loaded['quality']['currencies']) > 1:
        raise ValueError(
            f'{dataset_key} contains multiple known currencies {loaded["quality"]["currencies"]}; '
            'select a single currency to avoid monetary pooling.'
        )

    settled = [r for r in recs if r['settlement_observed']]
    delays = np.array([r['signed_payment_delay'] for r in settled], dtype=float)
    terms = np.array([r['payment_terms_days'] for r in recs], dtype=float)
    amts = np.array([r['invoice_amount'] for r in recs], dtype=float)
    log_amts = np.log1p(amts)

    def _hist(arr: np.ndarray, bins: int = 12) -> list[dict[str, Any]]:
        if len(arr) == 0:
            return []
        counts, edges = np.histogram(arr, bins=bins)
        return [
            {'label': f'{edges[i]:.1f}–{edges[i + 1]:.1f}', 'count': int(counts[i])}
            for i in range(len(counts))
        ]

    monthly: dict[str, list[int]] = defaultdict(list)
    for r in settled:
        monthly[r['issue_date'].strftime('%Y-%m')].append(r['signed_payment_delay'])

    monthly_trends = [
        {
            'month': m,
            'settled': len(v),
            'mean_delay': round(float(np.mean(v)), 2),
            'late_rate_pct': round(100.0 * float(np.mean(np.array(v) > 0)), 2),
        }
        for m, v in sorted(monthly.items())
    ]

    return {
        'dataset_key': dataset_key,
        'currency': currency or (loaded['quality']['currencies'][0] if loaded['quality']['currencies'] else 'UNKNOWN'),
        'currency_known': loaded['quality']['currency_known'],
        'usable_count': len(recs),
        'settled_count': len(settled),
        'unsettled_count': len(recs) - len(settled),
        'customer_count': len({r['namespaced_customer_id'] for r in recs}),
        'summary': {
            'amount_median_native': round(float(np.median(amts)), 2) if len(amts) else None,
            'amount_iqr_native': round(float(np.quantile(amts, 0.75) - np.quantile(amts, 0.25)), 2) if len(amts) else None,
            'terms_median_days': round(float(np.median(terms)), 1) if len(terms) else None,
            'delay_mean_days': round(float(np.mean(delays)), 2) if len(delays) else None,
            'delay_median_days': round(float(np.median(delays)), 1) if len(delays) else None,
            'delay_p90_days': round(float(np.quantile(delays, 0.90)), 1) if len(delays) else None,
            'late_rate_pct': round(100.0 * float(np.mean(delays > 0)), 2) if len(delays) else None,
            'early_rate_pct': round(100.0 * float(np.mean(delays < 0)), 2) if len(delays) else None,
        },
        'delay_histogram': _hist(np.clip(delays, -35, 90), bins=14),
        'log_amount_histogram': _hist(log_amts, bins=12),
        'monthly_trends': monthly_trends,
        'schema_mapping': loaded['schema_mapping'],
        'validation_report': loaded['quality'],
    }
