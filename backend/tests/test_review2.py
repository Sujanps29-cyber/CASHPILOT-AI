from types import SimpleNamespace as N
import numpy as np
import pandas as pd
from app.data_science_core import build_feature_dataset, load_and_clean
from app.ml_core import prepare
from test_data_science_core import ds_fixture_csv
from test_finance import add_invoice, setup


def test_feature_parity_with_ml_core(ds_fixture_csv):
    cleaned = load_and_clean(ds_fixture_csv)
    df = cleaned['df']
    usd_df = df[df['invoice_currency'] == 'USD'].sort_values(['issue_dt', 'doc_id'])
    parties = {}
    invoices = []
    entries = []
    for idx, r in enumerate(usd_df.itertuples(), 1):
        key = (r.business_code, r.cust_number)
        p = parties.setdefault(key, N(id=len(parties) + 1, kind='customer', name=str(len(parties) + 1)))
        amt = int(round(r.amount_major * 100))
        invoices.append(N(id=idx, party_id=p.id, reference=str(idx), issue_date=r.issue_dt.date(), due_date=r.due_dt.date(), amount=amt))
        if r.is_settled:
            entries.append(N(invoice_id=idx, direction='inflow', day=r.paid_dt.date(), amount=amt))
    as_of = max(max(i.issue_date for i in invoices), max(e.day for e in entries))
    expected = prepare(list(parties.values()), invoices, entries, as_of)
    actual = build_feature_dataset(ds_fixture_csv, 'USD')['records']
    assert len(actual) == len(expected)
    for a, e in zip(actual, expected):
        assert np.allclose(a['x'], e['x'], atol=1e-9)
        assert a['delay'] == e['delay']


def test_review2_and_data_science_endpoints(setup):
    c, b, d = setup
    add_invoice(c, b, d)

    kr = c.get(b + '/review/knowledge')
    assert kr.status_code == 200, kr.text
    assert len(kr.json()['entities']) == 12 and len(kr.json()['rules']) == 8

    sm = c.get(b + '/review/summary')
    assert sm.status_code == 200, sm.text
    assert len(sm.json()['coverage_matrix']) == 8
    assert len(sm.json()['algorithms']) >= 10
    assert len(sm.json()['pipeline']) == 11

    assert c.get('/api/v1/data-science/eda?currency=EUR').status_code == 422
    c.post('/api/v1/auth/logout')
    assert c.get('/api/v1/data-science/overview').status_code == 401
    assert c.get(b + '/review/knowledge').status_code == 401
