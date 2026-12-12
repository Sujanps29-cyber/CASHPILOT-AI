from datetime import date, timedelta
import csv
import pytest
from app.data_science_core import (
    FEATURES,
    get_cleaning_report,
    get_eda,
    get_feature_selection,
    get_overview,
    get_pca,
    get_transformations,
    load_and_clean,
)
from app.knowledge_core import evaluate_rules


@pytest.fixture(scope='module')
def ds_fixture_csv(tmp_path_factory):
    """Controlled multi-currency CSV fixture with duplicates, empty column, invalid dates, and censored rows."""
    path = tmp_path_factory.mktemp('ds') / 'fixture_ds.csv'
    headers = [
        'business_code',
        'cust_number',
        'name_customer',
        'clear_date',
        'buisness_year',
        'doc_id',
        'posting_date',
        'document_create_date',
        'document_create_date.1',
        'due_in_date',
        'invoice_currency',
        'document type',
        'posting_id',
        'area_business',
        'total_open_amount',
        'baseline_create_date',
        'cust_payment_terms',
        'invoice_id',
        'isOpen',
    ]
    start = date(2023, 1, 1)
    rows = []
    for j in range(180):
        cur = 'USD' if j < 140 else 'CAD'
        bcode = 'U001' if cur == 'USD' else 'CA02'
        cust = f'02000{j % 10:02d}'
        issue = start + timedelta(days=j)
        due = issue + timedelta(days=3 + (j % 3) * 2)
        unsettled = j % 9 == 0
        paid = '' if unsettled else f'{due + timedelta(days=(j % 7) - 2)} 00:00:00'
        amt = round(500.0 * (1.08 ** (j % 12)), 2)
        rows.append(
            [
                bcode,
                cust,
                f'Private Customer {j % 10}',
                paid,
                float(issue.year),
                float(1000000 + j),
                str(issue),
                int(issue.strftime('%Y%m%d')),
                int(issue.strftime('%Y%m%d')),
                float(due.strftime('%Y%m%d')),
                cur,
                'RV',
                1.0,
                '',
                amt,
                float(issue.strftime('%Y%m%d')),
                'NAA8' if cur == 'USD' else 'CA10',
                '' if j == 5 else float(1000000 + j),
                1 if unsettled else 0,
            ]
        )

    # 3 exact duplicates
    rows.extend(rows[:3])
    # Invalid due < issue
    bad_due = list(rows[10])
    bad_due[5] = 9999001.0
    bad_due[9] = 20220101.0
    rows.append(bad_due)
    # Invalid amount <= 0
    bad_amt = list(rows[11])
    bad_amt[5] = 9999002.0
    bad_amt[14] = 0.0
    rows.append(bad_amt)
    # Invalid paid < issue
    bad_paid = list(rows[12])
    bad_paid[5] = 9999003.0
    bad_paid[3] = '2022-01-01 00:00:00'
    rows.append(bad_paid)

    with path.open('w', newline='') as f:
        w = csv.writer(f)
        w.writerow(headers)
        w.writerows(rows)
    return path


def test_preprocessing_duplicates_missing_and_privacy(ds_fixture_csv):
    cleaned = load_and_clean(ds_fixture_csv)
    assert cleaned['raw_rows'] == 186
    assert cleaned['exact_duplicates'] == 3
    assert cleaned['invalid_breakdown']['due_before_issue'] == 1
    assert cleaned['invalid_breakdown']['non_positive_amount'] == 1
    assert cleaned['invalid_breakdown']['paid_before_issue'] == 1
    assert cleaned['usable_rows'] == 180
    assert 'area_business' in cleaned['empty_columns']
    assert 'posting_id' in cleaned['constant_columns']

    cleaning = get_cleaning_report(ds_fixture_csv)
    assert cleaning['before']['rows'] == 186
    assert cleaning['after']['rows'] == 180
    assert cleaning['after']['columns'] == 18
    assert cleaning['after']['unsettled_rows'] == 20
    df = cleaned['df']
    assert df[~df['is_settled']]['delay_days'].isna().all()

    overview = get_overview(ds_fixture_csv, currency='USD', page=1, page_size=10)
    assert overview['usable_rows'] == 180
    assert len(overview['preview']['rows']) == 10
    for row in overview['preview']['rows']:
        assert 'name_customer' not in row
        assert 'cust_number' not in row
        assert row['customer_token'].startswith('CUST-')


def test_eda_currency_isolation_and_stats(ds_fixture_csv):
    with pytest.raises(ValueError, match='cross-currency'):
        get_eda(ds_fixture_csv, currency='ALL')
    eda = get_eda(ds_fixture_csv, currency='USD')
    assert eda['population_counts']['usable'] == 140
    stats_map = {s['attribute']: s for s in eda['descriptive_statistics']}
    assert stats_map['invoice_amount_major']['count'] == 140
    assert stats_map['observed_delay_days']['count'] < 140
    assert stats_map['invoice_amount_major']['iqr'] >= 0
    assert len(eda['bivariate']['correlation_heatmap']['labels']) == 9
    assert len(eda['outliers']['iqr_summary']) == 3


def test_transformations_selection_and_pca(ds_fixture_csv):
    tr = get_transformations(ds_fixture_csv, currency='USD')
    assert tr['log_transformation']['skewness_after'] < tr['log_transformation']['skewness_before']
    std_row = tr['standardization']['rows'][0]
    assert abs(std_row['train_mean_after']) < 1e-6
    assert abs(std_row['train_std_after'] - 1.0) < 1e-6
    assert abs(tr['cyclical_encoding']['dec_to_jan_distance'] - tr['cyclical_encoding']['jan_to_feb_distance']) < 1e-3

    fs = get_feature_selection(ds_fixture_csv, currency='USD', selected_features=['log_amount_major', 'payment_terms_days'])
    assert len(fs['ranking']) == len(FEATURES)
    assert fs['subset_exploration']['selected_subset_result']['status'] == 'OK'
    assert fs['subset_exploration']['selected_subset_result']['feature_count'] == 2
    assert fs['subset_exploration']['selected_subset_result']['validation_roc_auc'] >= 0.0

    pca = get_pca(ds_fixture_csv, currency='USD')
    assert pca['original_feature_count'] == len(FEATURES)
    total_var = sum(s['explained_variance_pct'] for s in pca['scree'])
    assert abs(total_var - 100.0) < 0.2
    assert pca['thresholds']['components_80_pct'] <= pca['thresholds']['components_90_pct'] <= pca['thresholds']['components_95_pct']


def test_symbolic_rule_reasoning():
    distressed = evaluate_rules({
        'business_id': 1,
        'business_name': 'Demo',
        'currency': 'INR',
        'as_of': '2026-12-01',
        'actual_cash': 1000,
        'reserve': 5000,
        'expected_min_cash': -200,
        'stress_min_cash': -1000,
        'expected_funding_gap': 200,
        'stress_funding_gap': 1000,
        'expected_first_breach_day': 1,
        'overdue_receivable': 400,
        'overdue_receivable_count': 2,
        'overdue_payable': 300,
        'overdue_payable_count': 1,
        'active_model_version': None,
        'eligible_obligations': 1,
        'optimization_infeasible': True,
        'optimization_funding_gap': 200,
        'flagged_drift_features': [{'feature': 'log_amount_major', 'psi': 0.42}],
    })
    assert len(distressed) == 8
    assert all(r['triggered'] for r in distressed)

    healthy = evaluate_rules({
        'business_id': 1,
        'business_name': 'Demo',
        'currency': 'INR',
        'as_of': '2026-12-01',
        'actual_cash': 10000,
        'reserve': 5000,
        'expected_min_cash': 8000,
        'stress_min_cash': 6000,
        'expected_funding_gap': 0,
        'stress_funding_gap': 0,
        'expected_first_breach_day': None,
        'overdue_receivable': 0,
        'overdue_receivable_count': 0,
        'overdue_payable': 0,
        'overdue_payable_count': 0,
        'active_model_version': 3,
        'eligible_obligations': 1,
        'optimization_infeasible': False,
        'optimization_funding_gap': 0,
        'flagged_drift_features': [],
    })
    assert len(healthy) == 8
    assert not any(r['triggered'] for r in healthy)
