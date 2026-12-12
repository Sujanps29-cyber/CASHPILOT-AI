from datetime import date,timedelta
from types import SimpleNamespace as N
import numpy as np
from app.collection import remaining_profile,profile_dates
from app.forecast_core import build_forecast,spread,fit_stream
from test_finance import setup,add_invoice
D=date(2026,11,28)
def test_matured_landmark_includes_unsettled():
    r=dict(id=0,issue=D-timedelta(days=30),due=D-timedelta(days=10));old=[dict(id=i+1,issue=D-timedelta(days=200),settled=D-timedelta(days=160) if i<10 else None) for i in range(20)]
    w,m,n=remaining_profile(r,old,D);assert (m,n)==('matured_landmark',20) and w=={10:.5};assert profile_dates(w,D)==('2026-12-08',)*3

def test_expired_fallback_future_and_bounded():
    r=dict(id=0,issue=D-timedelta(days=200),due=D-timedelta(days=100));w,m,n=remaining_profile(r,[],D);assert m=='conservative_policy' and min(w)==30 and abs(sum(w.values())-.1)<1e-9
    assert sum(spread(10000,w,90))==1000 and sum(spread(10000,w,14))==0

def test_forecast_cash_reconciliation_and_no_double_count():
    b=N(opening_date=D-timedelta(days=5),opening_balance=50000,reserve=10000,currency='INR');ps=[N(id=1,kind='customer',name='C'),N(id=2,kind='supplier',name='S')];inv=[N(id=1,party_id=1,reference='C1',amount=10000,issue_date=D-timedelta(days=4),due_date=D+timedelta(days=2)),N(id=2,party_id=2,reference='S1',amount=8000,issue_date=D-timedelta(days=4),due_date=D+timedelta(days=1))];e=[N(invoice_id=1,amount=4000,day=D,direction='inflow'),N(invoice_id=None,amount=600,day=D,direction='outflow')]
    f=build_forecast(b,ps,inv,e,D,30);assert f['opening_balance']==53400 and f['total_receivable']==6000 and f['payable_in_horizon']==8000
    assert f['scenarios']['expected']['invoice_receipts']==4800 and f['scenarios']['expected']['points'][0]['supplier_outflow']==8000
    for s in f['scenarios'].values():
        bal=f['opening_balance']
        for p in s['points']:
            assert p['operating_inflow']==0;bal+=p['operating_inflow']+p['invoice_inflow']-p['operating_outflow']-p['supplier_outflow'];assert bal==p['balance']
        assert bal==s['closing_balance']

def test_backtest_selection_and_short_history():
    a=np.tile([1.,2,3,4,5,0,0],12);p,m=fit_stream(a,14);assert m['selected']=='Seasonal naive' and m['models']['Seasonal naive']['test_mae']==0 and len(m['models'])==4 and len(p)==14
    p,m=fit_stream([10,20],7);assert m['models']=={} and np.all(p==15)

def test_forecast_api_and_isolation(setup):
    c,b,d=setup;i=add_invoice(c,b,d);r=c.get(b+'/forecast?horizon=7');assert r.status_code==200,r.text
    assert len(r.json()['scenarios']['expected']['points'])==7 and r.json()['model_version'] is None
    assert c.get(b+'/forecast?horizon=8').status_code==422
    c.post('/api/v1/auth/logout');c.post('/api/v1/auth/register',json={'email':'other@example.com','password':'unique-test-password'});assert c.get(b+'/forecast').status_code==404

def test_trained_demo_forecast_no_expired_same_day_and_read_only(setup):
    c,b,d=setup;demo=c.post(b+'/demo').json();base='/api/v1/business/'+str(demo['id']);before=c.get(base+'/finance').json();m=c.post(base+'/ml/train');assert m.status_code==201,m.text
    pp=c.get(base+'/ml/predictions').json()['predictions'];expired=[p for p in pp if p['collection_method']!='issue_time_model'];assert expired
    assert all(p['expected_date'] is None or p['expected_date']>d for p in expired)
    r=c.get(base+'/forecast?horizon=30');assert r.status_code==200,r.text;f=r.json();assert f['model_version']==m.json()['version'] and f['opening_balance']==before['metrics']['balance']
    assert f['total_receivable']==before['metrics']['receivable'] and f['total_payable']==before['metrics']['payable'];assert f['history'][-1]['balance']==f['opening_balance']
    assert sum(c['expected_in_horizon'] for c in f['collection'])==f['scenarios']['expected']['invoice_receipts']
    assert all(c['expected_in_horizon']+c['unallocated']==c['outstanding'] and c['expected_in_horizon']>=0 and c['unallocated']>=0 for c in f['collection'])
    assert c.get(base+'/finance').json()==before

def test_liquidity_shortage_and_horizon():
    b=N(opening_date=D,opening_balance=100,reserve=50,currency='INR');p=[N(id=1,kind='supplier',name='S')];inv=[N(id=1,party_id=1,reference='S1',amount=200,issue_date=D,due_date=D+timedelta(days=1)),N(id=2,party_id=1,reference='S2',amount=400,issue_date=D,due_date=D+timedelta(days=30))]
    for h in (7,14,30,60,90):
        f=build_forecast(b,p,inv,[],D,h);s=f['scenarios']['expected'];assert len(s['points'])==h and s['first_reserve_breach']=='2026-11-29' and s['reserve_breach_days']==h
        assert f['payable_in_horizon']==(200 if h<30 else 600) and s['funding_gap']==(150 if h<30 else 550)
