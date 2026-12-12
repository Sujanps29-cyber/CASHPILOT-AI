from datetime import date,timedelta
from types import SimpleNamespace as N
from app.analytics_core import analyze
from test_finance import setup,add_invoice

D=date(2025,1,1)
def day(n):return D+timedelta(days=n)
def business():return N(opening_date=D,opening_balance=100000,reserve=90000,currency='INR')
def entry(i,d,amount,direction='inflow',invoice_id=None,category='sales'):
    return N(id=i,day=day(d),amount=amount,direction=direction,invoice_id=invoice_id,category=category)
def invoice(i,p,amount,issue,due):return N(id=i,party_id=p,amount=amount,issue_date=day(issue),due_date=day(due))
def party(i,kind='customer'):return N(id=i,kind=kind,name=f'Party {i}')

def test_range_cash_carry_and_zero_days():
    r=analyze(business(),[],[],[entry(1,0,10000),entry(2,2,30000,'outflow',category='rent'),entry(3,5,9999)],day(1),day(4))
    assert r['opening_balance']==110000 and r['closing_balance']==80000
    assert [p['balance'] for p in r['daily']]==[110000,80000,80000,80000]
    assert r['reserve_breach_days']==3 and r['quality']['active_days']==1
    assert r['monthly'][0]['outflow']==30000 and r['quality']['reconciled']

def test_aging_boundaries_and_future_exclusion():
    ps=[party(1),party(2,'supplier')]; inv=[invoice(i+1,1,1000,0,d) for i,d in enumerate([100,99,70,69,40,39,10,9])]+[invoice(9,2,5000,0,99),invoice(10,1,9999,101,102)]
    es=[entry(1,99,200,invoice_id=2),entry(2,101,800,invoice_id=2)]
    r=analyze(business(),ps,inv,es,day(95),day(100))
    assert [x['receivable'] for x in r['aging']]==[1000,1800,2000,2000,1000]
    assert r['aging'][1]['payable']==5000
    assert r['quality']['invoice_counts']['partial']==1 and r['quality']['invoice_counts']['invoices']==9

def test_settlement_date_not_first_payment_and_unpaid_excluded():
    ps=[party(1),party(2)]; inv=[invoice(1,1,1000,0,5),invoice(2,1,1000,0,10),invoice(3,1,1000,0,1)]
    es=[entry(1,2,400,invoice_id=1),entry(2,8,600,invoice_id=1),entry(3,9,1000,invoice_id=2),entry(4,3,100,invoice_id=3)]
    r=analyze(business(),ps,inv,es,day(0),day(20));c=r['customers'][0]
    assert c['settled']==2 and c['on_time_pct']==50 and c['average_delay_days']==1
    assert c['outstanding']==900 and c['overdue']==900
    assert r['customers'][1]['on_time_pct'] is None
    assert [x['count'] for x in r['delay_distribution']]==[1,1,0,0]

def test_empty_statistics_and_outlier():
    r=analyze(business(),[],[],[],D,D);assert r['transaction_stats']['mean'] is None and r['quality']['active_days']==0
    r=analyze(business(),[],[],[entry(i,0,a) for i,a in enumerate([100,100,100,100,10000])],D,D)
    assert r['transaction_stats']['large_outliers']==1 and r['transaction_stats']['median']==100

def test_analytics_api_reconciles(setup):
    c,b,d=setup;i=add_invoice(c,b,d);assert c.post(b+f'/invoices/{i}/payments',json={'reference':'P','amount':4000,'day':d}).status_code==201
    r=c.get(b+'/analytics');assert r.status_code==200;v=r.json();f=c.get(b+'/finance').json()['metrics']
    assert v['closing_balance']==f['balance'] and sum(x['receivable'] for x in v['aging'])==f['receivable']
    assert c.get(b+'/analytics?start=1900-01-01').status_code==422
    assert c.get(b+'/analytics?end=2999-01-01').status_code==422
    assert c.get('/api/v1/business/999999/analytics').status_code==404
    c.post('/api/v1/auth/logout');assert c.get(b+'/analytics').status_code==401

def test_month_boundary():
    r=analyze(business(),[],[],[entry(1,30,1000),entry(2,31,500,'outflow')],day(30),day(31))
    assert [p['date'] for p in r['monthly']]==['2025-01','2025-02']
    assert [p['balance'] for p in r['monthly']]==[101000,100500]

def test_demo_analytics_reconciles(setup):
    c,b,d=setup;r=c.post(b+'/demo');assert r.status_code==201
    base='/api/v1/business/'+str(r.json()['id']);a=c.get(base+'/analytics').json();f=c.get(base+'/finance').json()['metrics']
    assert a['closing_balance']==f['balance'] and sum(x['payable'] for x in a['aging'])==f['payable']
    assert sum(x['receivable'] for x in a['aging'])==f['receivable'] and a['quality']['issue_count']==0
    assert len(a['daily'])==365 and len(a['customers'])==50
