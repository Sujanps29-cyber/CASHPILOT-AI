from datetime import date,timedelta
from types import SimpleNamespace as S
from app.advanced_core import segment,anomalies
from test_finance import setup,add_invoice

def sample():
    d=date(2026,1,1);p=[];i=[];e=[]
    for n in range(12):
        p.append(S(id=n,kind='customer',name=f'C{n}'))
        i.append(S(id=n,party_id=n,amount=1000+n*100,issue_date=d-timedelta(days=60),due_date=d-timedelta(days=30 if n<6 else 0)))
        if n>=6:e.append(S(invoice_id=n,amount=1000+n*100,day=d))
    return d,p,i,e

def test_segments_deterministic():
    d,p,i,e=sample();r=segment(p,i,e,d);assert r['status']=='OK' and r['selected_k']>=2
    assert r==segment(p,i,e,d);assert sum(x['count'] for x in r['clusters'])==12
    assert r['customers'][0]['overdue_ratio']==1 and r['customers'][-1]['outstanding']==0
    assert r['diagnostics'][0]['silhouette'] is None
    assert all(a['inertia']>=b['inertia']-1e-8 for a,b in zip(r['diagnostics'],r['diagnostics'][1:]))

def test_segment_small():
    d,p,i,e=sample();assert segment(p[:1],i,e,d)['status']=='INSUFFICIENT_DATA'

def test_anomaly_deterministic():
    d=date(2026,1,1);e=[S(id=n,reference=str(n),day=d,amount=1000+n%5,direction='inflow',invoice_id=None,category='sales') for n in range(100)]
    e.append(S(id=100,reference='extreme',day=d,amount=100000000,direction='outflow',invoice_id=None,category='test'))
    r=anomalies(e,d);assert r==anomalies(e,d);assert any(x['id']==100 for x in r['flagged']);assert anomalies(e[:4],d)['status']=='INSUFFICIENT_DATA'

def test_advanced_api_readonly_and_access(setup):
    c,b,d=setup;add_invoice(c,b,d);before=c.get(b+'/finance').json();r=c.get(b+'/advanced');assert r.status_code==200,r.text
    assert r.json()['totals']['cash']==before['metrics']['balance'];assert r.json()['totals']['receivable']==10000
    assert c.get(b+'/finance').json()==before;assert c.get(b+'/advanced?contamination=0').status_code==422
    c.post('/api/v1/auth/logout');assert c.get(b+'/advanced').status_code==401
    c.post('/api/v1/auth/register',json={'email':'advanced-other@example.com','password':'unique-test-password'});assert c.get(b+'/advanced').status_code==404
