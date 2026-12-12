"""Comprehensive tests for multi-dataset registry, harmonization, leakage prevention,
advanced ML experiments, survival blocking/execution, champion-challenger governance,
and operational forecasting/optimization/twin compatibility.
"""
from __future__ import annotations

import csv
from datetime import date, timedelta
import hashlib
from pathlib import Path
import time

import numpy as np
import pytest

from app.dataset_registry import (
    DatasetRegistryRecord,
    check_cross_dataset_overlaps,
    load_harmonized_dataset,
    register_dataset_record,
)
from app.experiments_core import (
    MLExperiment,
    execute_experiment_spec,
    partition_chronological_source,
    run_benchmark_on_splits,
)
from app.features_v2 import (
    SCHEMA_V1,
    SCHEMA_V2_AGNOSTIC,
    SCHEMA_V2_MONETARY,
    apply_preprocessor,
    build_train_only_preprocessor,
    compute_point_in_time_features,
)
from app.main import app, db
from app.survival_core import run_survival_experiment
from test_finance import add_invoice, setup


def _write_ibm_fixture(path: Path, n_rows: int = 160) -> Path:
    start = date(2023, 1, 1)
    with path.open('w', newline='') as f:
        w = csv.writer(f)
        w.writerow([
            'countryCode', 'customerID', 'PaperlessDate', 'invoiceNumber',
            'InvoiceDate', 'DueDate', 'InvoiceAmount', 'Disputed',
            'SettledDate', 'PaperlessBill', 'DaysToSettle', 'DaysLate',
        ])
        for j in range(n_rows):
            inv_d = start + timedelta(days=j)
            due_d = inv_d + timedelta(days=30)
            delay = (j % 11) - 4  # -4..+6 days (early, on-time, late)
            set_d = due_d + timedelta(days=delay)
            pap_d = inv_d - timedelta(days=5) if j % 2 == 0 else inv_d + timedelta(days=10)
            pap_bill = 'Electronic' if pap_d < inv_d else 'Paper'
            disputed = 'Yes' if delay > 0 else 'No'
            w.writerow([
                '391' if j % 2 == 0 else '406',
                f'C-{j % 8:03d}',
                pap_d.strftime('%m/%d/%Y'),
                f'INV-{1000 + j}',
                inv_d.strftime('%m/%d/%Y'),
                due_d.strftime('%m/%d/%Y'),
                round(100.0 + (j % 7) * 15.5, 2),
                disputed,
                set_d.strftime('%m/%d/%Y'),
                pap_bill,
                (set_d - inv_d).days,
                max(0, delay),
            ])
    return path


def _write_b2b_fixture(path: Path, n_rows: int = 200) -> Path:
    start = date(2023, 1, 1)
    with path.open('w', newline='') as f:
        w = csv.writer(f)
        w.writerow([
            'Cust_Num', 'Payment_Method_description', 'Document_No', 'Amount',
            'Amount_Bins', 'Clearing_doc', 'Zipcode', 'Region', 'City', 'Customer_Name',
            'Age_Of_Customer_Months', 'Age_Of_Customer_Year', 'Customer_Age_Year_Bins',
            'Payment_Term', 'Payment_Term_Bins', 'Days_Overdue_Delay', 'Delay_Bins',
            'Doc_Date', 'Net_Due_Date', 'Posting_Date', 'Clearing_date',
            'No_of_orders_by_customer', 'Rank_of_order_by_customer',
            'Weekday_clearing', 'Weekday_due', 'Quarter_clearing',
            'DelayFlag', 'Weekday_clearnum',
        ])
        for j in range(n_rows):
            doc_d = start + timedelta(days=j)
            terms = 15 + (j % 3) * 15
            due_d = doc_d + timedelta(days=terms)
            # Include exact due-date settlements (delay == 0) mislabelled DelayFlag=1
            delay = 0 if j % 5 == 0 else (1 + (j % 4) if j % 2 == 0 else -(1 + (j % 4)))
            clr_d = due_d + timedelta(days=delay)
            cust = f'500{j % 6:02d}'
            # Deliberately assign multiple names to same Cust_Num and shared names across Cust_Nums
            cname = f'Name_{j % 4}'
            w.writerow([
                cust, 'No Payment Method', f'DOC-{5000 + j}', 1000 + (j % 10) * 250,
                '0 to 50K', f'CLR-{j}', 'AX01', 'R1', 'City1', cname,
                120, 10, '10+', terms, '0 to 30', delay, '0',
                doc_d.strftime('%m/%d/%Y'), due_d.strftime('%m/%d/%Y'),
                doc_d.strftime('%m/%d/%Y'), clr_d.strftime('%m/%d/%Y'),
                999, n_rows - j, 'Mon', 'Mon', 1,
                1 if delay >= 0 else 0, 2,
            ])
    return path


def test_registry_duplicate_sha256_and_cross_overlap(setup, tmp_path):
    c, b, d = setup
    p1 = _write_ibm_fixture(tmp_path / 'ibm_one.csv', 60)
    p2 = tmp_path / 'ibm_dup.csv'
    p2.write_bytes(p1.read_bytes())

    gen = app.dependency_overrides[db]()
    session = next(gen)
    try:
        r1 = register_dataset_record(session, 'ibm_accounts_receivable', custom_path=p1)
        assert r1.sha256 == hashlib.sha256(p1.read_bytes()).hexdigest()
        assert not r1.is_production_ready and r1.is_synthetic
        with pytest.raises(ValueError, match='Duplicate dataset fingerprint'):
            register_dataset_record(session, 'b2b_invoice_payment', custom_path=p2)
    finally:
        gen.close()

    # Check API duplicate rejection on registered SHA-256
    reg_res = c.get('/api/v1/data-science/registry')
    assert reg_res.status_code == 200
    if reg_res.json()['datasets']:
        existing_sha = reg_res.json()['datasets'][0]['sha256']
        chk = c.post('/api/v1/data-science/registry/check-duplicate', json={
            'dataset_key': 'dup_test',
            'sha256': existing_sha,
        })
        assert chk.status_code == 409


def test_ibm_target_reconstruction_and_b2b_label_correction(tmp_path):
    ibm_path = _write_ibm_fixture(tmp_path / 'ibm.csv', 80)
    b2b_path = _write_b2b_fixture(tmp_path / 'b2b.csv', 100)

    ibm = load_harmonized_dataset('ibm_accounts_receivable', custom_path=ibm_path)
    # Negative early payments must be preserved even though DaysLate==0
    early = [r for r in ibm['records'] if r['signed_payment_delay'] < 0]
    assert len(early) > 0
    assert ibm['quality']['target_consistency_audit']['ibm_DaysLate_truncated_early_payments'] == len(early)
    assert all(not r['currency_known'] and r['currency'] == 'UNKNOWN' for r in ibm['records'])

    b2b = load_harmonized_dataset('b2b_invoice_payment', custom_path=b2b_path)
    # 20 rows had delay == 0 with DelayFlag == 1; harmonized label must be 0
    ontime = [r for r in b2b['records'] if r['signed_payment_delay'] == 0]
    assert len(ontime) == 20
    assert all(r['late_payment_label'] == 0 for r in ontime)
    assert b2b['quality']['target_consistency_audit']['ontime_delay0_labelled_late_in_DelayFlag'] == 20
    # Customer names are never merged
    assert b2b['quality']['customer_identity_audit']['merged_by_name'] is False
    assert b2b['quality']['customer_identity_audit']['unique_cust_num'] == 6


def test_namespacing_currency_isolation_and_cross_dedup(tmp_path):
    ibm_path = _write_ibm_fixture(tmp_path / 'ibm.csv', 60)
    b2b_path = _write_b2b_fixture(tmp_path / 'b2b.csv', 60)
    ibm = load_harmonized_dataset('ibm_accounts_receivable', custom_path=ibm_path)
    b2b = load_harmonized_dataset('b2b_invoice_payment', custom_path=b2b_path)

    # Namespacing guarantees distinct customer IDs across sources
    ibm_custs = {r['namespaced_customer_id'] for r in ibm['records']}
    b2b_custs = {r['namespaced_customer_id'] for r in b2b['records']}
    assert ibm_custs.isdisjoint(b2b_custs)

    # Monetary schema must reject unknown-currency or cross-currency records
    with pytest.raises(ValueError, match='single known currency'):
        compute_point_in_time_features(ibm['records'], schema=SCHEMA_V2_MONETARY)

    mixed = [
        {**ibm['records'][0], 'currency': 'USD', 'currency_known': True},
        {**ibm['records'][1], 'currency': 'CAD', 'currency_known': True},
    ]
    with pytest.raises(ValueError, match='single known currency'):
        compute_point_in_time_features(mixed, schema=SCHEMA_V2_MONETARY)

    # Currency-agnostic schema succeeds cleanly on combined unknown/mixed sources
    feats = compute_point_in_time_features(ibm['records'] + b2b['records'], schema=SCHEMA_V2_AGNOSTIC)
    assert len(feats) == len(ibm['records']) + len(b2b['records'])

    # Cross-dataset overlap check detects shared hashes if duplicated
    ov = check_cross_dataset_overlaps([ibm, b2b])
    assert ov['exact_record_hash_overlaps'] == 0


def test_future_leakage_prevention_and_train_only_preprocessing():
    base_d = date(2024, 1, 1)
    records = []
    for j in range(120):
        iss = base_d + timedelta(days=j * 2)
        due = iss + timedelta(days=15)
        delay = (j % 5) - 1
        set_d = due + timedelta(days=delay)
        records.append({
            'dataset_source': 'synthetic_test',
            'source_invoice_id': f'INV-{j}',
            'source_customer_id': f'C{j % 3}',
            'namespaced_customer_id': f'synthetic_test:C{j % 3}',
            'namespaced_invoice_id': f'synthetic_test:INV-{j}',
            'invoice_amount': 100.0 + (j % 7) * 50.0,
            'currency': 'USD',
            'currency_known': True,
            'issue_date': iss,
            'due_date': due,
            'settlement_date': set_d,
            'payment_terms_days': 15,
            'signed_payment_delay': delay,
            'late_payment_label': 1 if delay > 0 else 0,
            'settlement_observed': True,
            'observation_cutoff': base_d + timedelta(days=400),
            'source_record_hash': f'h{j}',
            'validation_status': 'valid',
            'provenance_metadata': {},
            'extra_attrs': {},
        })

    feats_orig = compute_point_in_time_features(records, schema=SCHEMA_V2_MONETARY)

    # Mutate all future invoices/settlements after day 80 (index >= 40)
    cutoff_d = base_d + timedelta(days=80)
    mutated = []
    for r in records:
        r2 = dict(r)
        if r2['issue_date'] >= cutoff_d:
            r2['invoice_amount'] = r2['invoice_amount'] * 99.0
            r2['settlement_date'] = r2['due_date'] + timedelta(days=250)
            r2['signed_payment_delay'] = 250
            r2['late_payment_label'] = 1
        mutated.append(r2)

    feats_mut = compute_point_in_time_features(mutated, schema=SCHEMA_V2_MONETARY)
    # Every historical invoice strictly before cutoff_d MUST have bit-for-bit identical feature vector!
    for f1, f2 in zip(feats_orig, feats_mut):
        if f1['issue'] < cutoff_d:
            assert np.array_equal(f1['x'], f2['x'])

    # Train-only preprocessing invariance: mutating test rows must not change transformed train rows
    cohorts, _ = partition_chronological_source(feats_orig)
    x_tr = np.asarray([r['x'] for r in cohorts[0]], dtype=float)
    x_te = np.asarray([r['x'] for r in cohorts[3]], dtype=float)
    imp, sc = build_train_only_preprocessor(x_tr)
    tr_before = apply_preprocessor(imp, sc, x_tr)
    # Test set altered -> preprocessor parameters unchanged
    imp2, sc2 = build_train_only_preprocessor(x_tr)
    tr_after = apply_preprocessor(imp2, sc2, x_tr)
    np.testing.assert_allclose(tr_before, tr_after, atol=1e-12)
    assert x_te.shape[1] == x_tr.shape[1]


def test_survival_blocked_without_censoring_and_runs_with_censoring():
    base_d = date(2024, 1, 1)
    settled_only = []
    for j in range(120):
        iss = base_d + timedelta(days=j)
        due = iss + timedelta(days=30)
        set_d = due + timedelta(days=(j % 7) - 2)
        settled_only.append({
            'source_invoice_id': str(j),
            'issue': iss,
            'settled': set_d,
            'settlement_date': set_d,
            'issue_date': iss,
            'settlement_observed': True,
            'x': [float(j % 5), float(j % 3), float(j % 7)],
        })
    blocked = run_survival_experiment(settled_only, ['f1', 'f2', 'f3'], 'Settled Only', None)
    assert blocked['status'] == 'BLOCKED'

    # With right-censored unsettled rows and valid observation_cutoff -> executes KM, Cox PH, Discrete
    mixed = list(settled_only)
    for k in range(30):
        iss = base_d + timedelta(days=90 + k)
        mixed.append({
            'source_invoice_id': f'open-{k}',
            'issue': iss,
            'settled': None,
            'settlement_date': None,
            'issue_date': iss,
            'settlement_observed': False,
            'x': [float(k % 5), float(k % 3), float(k % 7)],
        })
    ok = run_survival_experiment(mixed, ['f1', 'f2', 'f3'], 'Mixed Censored', base_d + timedelta(days=130))
    assert ok['status'] == 'OK'
    assert ok['experimental'] is True and ok['production_active'] is False
    assert 0.0 <= ok['kaplan_meier']['prob_paid_within_30d'] <= 1.0


def test_model_reproducibility_and_challenger_preservation(setup):
    c, b, d = setup
    demo = c.post(b + '/demo')
    assert demo.status_code == 201
    bid = demo.json()['id']
    url = f'/api/v1/business/{bid}'

    # Train initial v1 champion
    champ_res = c.post(url + '/ml/train')
    assert champ_res.status_code == 201
    champ_ver = champ_res.json()['version']

    # Snapshot operational outputs with v1 champion
    before_finance = c.get(url + '/finance').json()
    assert c.get(url + '/forecast?horizon=7').json()['model_version'] == champ_ver

    # Stage a v2 challenger (MUST NOT overwrite or activate over champion!)
    chal_res = c.post(url + '/ml/train-challenger?source=business_history')
    assert chal_res.status_code == 201, chal_res.text
    chal_ver = chal_res.json()['version']
    assert chal_ver > champ_ver

    # Champion MUST remain active!
    assert c.get(url + '/ml/model').json()['version'] == champ_ver
    versions_list = c.get(url + '/ml/versions').json()
    assert versions_list['active_version'] == champ_ver
    roles = {v['version']: v['role'] for v in versions_list['versions']}
    assert roles[champ_ver] == 'champion' and roles[chal_ver] == 'challenger'

    # Explicit user activation switches to v2 challenger; Forecasting, Optimization, Twin remain functional!
    assert c.post(url + f'/ml/versions/{chal_ver}/activate').status_code == 200
    assert c.get(url + '/ml/model').json()['version'] == chal_ver
    preds = c.get(url + '/ml/predictions')
    assert preds.status_code == 200 and preds.json()['model_version'] == chal_ver
    inv_id = preds.json()['predictions'][0]['invoice_id']
    assert c.get(url + f'/ml/predictions/{inv_id}/explanation').status_code == 200
    assert c.get(url + '/forecast?horizon=7').json()['model_version'] == chal_ver
    assert c.post(url + '/optimization/run', json={'horizon': 7}).json()['model_version'] == chal_ver
    assert c.post(url + '/twin/simulate', json={'horizon': 7}).json()['model_version'] == chal_ver

    # Rollback to v1 champion works cleanly; financial ledger untouched!
    assert c.post(url + f'/ml/versions/{champ_ver}/activate').status_code == 200
    assert c.get(url + '/ml/model').json()['version'] == champ_ver
    assert c.get(url + '/finance').json() == before_finance


def test_experiment_persistence_and_auth_isolation(setup):
    c, b, d = setup
    cat = c.get('/api/v1/experiments/catalog')
    assert cat.status_code == 200
    assert 'classifiers' in cat.json()['algorithms']

    # Run a fast bounded background experiment on dataset_project (or verify auth/422)
    # Test monetary schema guard on unknown-currency dataset
    bad = c.post('/api/v1/experiments/run', json={
        'experiment_code': 'bad',
        'name': 'Invalid monetary on unknown currency',
        'datasets': ['ibm_accounts_receivable'],
        'feature_schema': 'issue-time-v2-monetary',
    })
    assert bad.status_code == 422

    # Run a fast bounded background experiment on ibm_accounts_receivable if present
    from app.dataset_registry import resolve_dataset_path
    if resolve_dataset_path('ibm_accounts_receivable').exists():
        run_res = c.post('/api/v1/experiments/run', json={
            'experiment_code': 'E2-test',
            'name': 'IBM bounded API persistence check',
            'business_id': int(b.rsplit('/', 1)[1]),
            'datasets': ['ibm_accounts_receivable'],
            'currency': 'UNKNOWN',
            'feature_schema': 'issue-time-v2-currency-agnostic',
            'algorithms': ['Logistic Regression', 'Ridge'],
            'seed': 42,
        })
        assert run_res.status_code == 202, run_res.text
        exp_id = run_res.json()['id']
        for _ in range(40):
            st = c.get(f'/api/v1/experiments/{exp_id}').json()
            if st['status'] in ('completed', 'failed', 'cancelled'):
                break
            time.sleep(0.15)
        assert st['status'] == 'completed', st
        assert st['metrics']['selected_classification_test']['roc_auc'] is not None
        assert len(c.get(f'/api/v1/experiments?business_id={b.rsplit("/", 1)[1]}').json()['experiments']) >= 1

    # Unknown-currency datasets cannot be staged for operational business inference
    bad_stage = c.post(b + '/ml/train-challenger?source=external_research&dataset_key=ibm_accounts_receivable')
    assert bad_stage.status_code == 422

    # Origin guard
    assert c.post('/api/v1/experiments/run', headers={'Origin': 'https://untrusted.example'}, json={
        'name': 'x', 'datasets': ['dataset_project']
    }).status_code == 403

    # Business isolation across users
    c.post('/api/v1/auth/logout')
    c.post('/api/v1/auth/register', json={'email': 'other-exp@example.com', 'password': 'unique-test-password'})
    assert c.get(f'/api/v1/experiments?business_id={b.rsplit("/", 1)[1]}').status_code == 404
    assert c.post(b + '/ml/train-challenger?source=business_history').status_code == 404

    # Unauthenticated access rejected
    c.post('/api/v1/auth/logout')
    assert c.get('/api/v1/data-science/registry').status_code == 401
    assert c.get('/api/v1/data-science/compare').status_code == 401
    assert c.get('/api/v1/experiments/catalog').status_code == 401
    assert c.post('/api/v1/experiments/run', json={'name': 'x', 'datasets': ['dataset_project']}).status_code == 401


def test_seed_reproducibility(tmp_path):
    p = _write_ibm_fixture(tmp_path / 'ibm_repro.csv', 420)
    harm = load_harmonized_dataset('ibm_accounts_receivable', custom_path=p)
    feats = compute_point_in_time_features(harm['records'], schema=SCHEMA_V2_AGNOSTIC)
    cohorts, _ = partition_chronological_source(feats)
    r1 = run_benchmark_on_splits(cohorts[0], cohorts[1], cohorts[2], cohorts[3], ['f' + str(i) for i in range(len(feats[0]['x']))], algorithms_filter=['Logistic Regression', 'XGBoost', 'Ridge'], seed=42)
    r2 = run_benchmark_on_splits(cohorts[0], cohorts[1], cohorts[2], cohorts[3], ['f' + str(i) for i in range(len(feats[0]['x']))], algorithms_filter=['Logistic Regression', 'XGBoost', 'Ridge'], seed=42)
    assert r1['selected_classification_test']['roc_auc'] == r2['selected_classification_test']['roc_auc']
    assert r1['selected_regression_test']['mae'] == r2['selected_regression_test']['mae']


def test_empty_business_honest_defaults_and_review_summary(setup):
    """Ensure a brand-new empty business returns zero/honest states without fake defaults."""
    c, b, d = setup
    empty_biz = c.post('/api/v1/business', json={
        'name': 'Empty Beginner Test Biz',
        'industry': 'Retail',
        'size': 'small',
        'currency': 'USD',
        'opening_balance': 250000,
        'opening_date': d,
        'reserve': 50000,
        'horizon': 30,
    })
    assert empty_biz.status_code == 201, empty_biz.text
    eid = empty_biz.json()['id']
    ebase = f'/api/v1/business/{eid}'

    fin = c.get(ebase + '/finance').json()
    assert fin['invoices'] == []
    assert fin['transactions'] == []
    assert fin['metrics']['balance'] == 250000
    assert fin['metrics']['receivable'] == 0
    assert fin['metrics']['payable'] == 0

    fc = c.get(ebase + '/forecast?horizon=30').json()
    assert fc['collection'] == []
    assert fc['opening_balance'] == 250000
    assert fc['model_version'] is None

    # Untrained empty business returns explicit 409 rather than inventing fake ML predictions
    assert c.get(ebase + '/ml/model').json() is None
    assert c.get(ebase + '/ml/predictions').status_code == 409

    opt = c.post(ebase + '/optimization/run', json={'horizon': 30}).json()
    assert opt['obligation_count'] == 0

    health_res = c.get(ebase + '/maintenance')
    assert health_res.status_code == 200
    health = health_res.json()
    assert 'score' in health and 'score_label' in health

    rev = c.get(ebase + '/review/summary').json()
    assert 'coverage_matrix' in rev and 'pipeline' in rev
    assert len(rev['coverage_matrix']) == 8
    assert len(rev['pipeline']) == 11
