from app.twin import Assumptions,simulate_core
from app.optimization_core import Obligation,milp,delay_score
from test_finance import setup,add_invoice
import pytest

def fixture():
    return dict(as_of='2026-11-29',currency='INR',dataset_label='Synthetic test',opening_balance=10000,reserve=1000,warnings=[],collection=[dict(invoice_id=1,reference='R1',outstanding=6000,schedule=[dict(day=1,amount=4000),dict(day=7,amount=2000)])],scenarios={'expected':{'points':[dict(operating_inflow=100,operating_outflow=200) for _ in range(7)]}})

def test_twin_neutral_and_reconciliation():
    a=Assumptions(horizon=7);r=simulate_core(fixture(),[Obligation(1,'P','Supplier',5000,2)],a)
    b,s=r['baseline'],r['scenario'];assert b['forecast']==s['forecast']
    cash=s['opening']
    for p in s['forecast']:
        cash+=p['assumed_receipts']-p['operating_cost']-p['supplier_payment'];assert cash==p['balance']
    assert s['collection_before_haircut']==6000

def test_twin_delay_and_shocks():
    a=Assumptions(horizon=7,receipt_percent=100,collection_delay=1,major_delay=1,revenue_change=-50,expense_change=50,emergency_cost=1000,emergency_day=3,supplier_deadline_shift=-2,reserve_override=2000,discounts_enabled=False)
    r=simulate_core(fixture(),[Obligation(1,'P','Supplier',5000,9,3,0,100,8)],a);s=r['scenario'];assert s['collection_before_haircut']==4000 and s['forecast'][2]['assumed_receipts']==4050 and s['forecast'][2]['operating_cost']==1300
    assert s['eligible_total']==5000 and r['baseline']['eligible_total']==0 and s['reserve']==2000

def test_twin_infeasible_diagnostic():
    r=simulate_core(fixture(),[Obligation(1,'P','Supplier',5000,2)],Assumptions(horizon=7,receipt_percent=0,opening_override=100,emergency_cost=1000))['scenario']
    assert r['funding_gap']>0
    for v in r['results']:assert v['status']=='INFEASIBLE' and v['points'] and v['deferred']==5000

def test_twin_snapshot_and_isolation(setup):
    c,b,d=setup;add_invoice(c,b,d,'supplier');before=c.get(b+'/finance').json()
    r=c.post(b+'/twin/simulate',json={'horizon':7,'save_name':'Stress','collection_delay':2});assert r.status_code==200,r.text
    sid=r.json()['saved_id'];path=b+'/twin/scenarios/'+str(sid)
    assert c.get(path).json()['assumptions']['collection_delay']==2
    assert c.patch(path,json={'name':'Renamed'}).status_code==200
    assert c.get(b+'/twin/scenarios').json()[0]['name']=='Renamed'
    assert c.get(b+'/finance').json()==before
    assert c.post(b+'/twin/simulate',json={'horizon':7,'emergency_day':8,'emergency_cost':1}).status_code==422
    c.post('/api/v1/auth/logout');c.post('/api/v1/auth/register',json={'email':'other@example.com','password':'unique-test-password'})
    assert c.get(path).status_code==404 and c.delete(path).status_code==404 and c.get(b+'/twin/scenarios').status_code==404
    c.post('/api/v1/auth/logout');c.post('/api/v1/auth/login',json={'email':'test@example.com','password':'unique-test-password'});assert c.delete(path).status_code==204 and c.get(path).status_code==404

def test_cbc_tie_break():
    pytest.importorskip('ortools.linear_solver.pywraplp')
    items=[Obligation(1,'P','Supplier',1000,1,5),Obligation(2,'Q','Supplier',2000,-1,3)]
    r=milp(10000,100,[0]*5,items);assert r['status']=='OPTIMAL' and r['secondary_status']=='OPTIMAL' and r['objective']==0
    assert all(p['payment_day']==1 for p in r['schedule']) and r['delay_score']==3

def test_secondary_score():
    i=Obligation(1,'P','Supplier',1000,2,5)
    assert delay_score(i,1,7)==0 and delay_score(i,4,7)==10 and delay_score(i,None,7)==30

def test_major_customer_and_recovery():
    f=fixture();f['collection'][0].update(customer_id=3,customer_name='Major')
    f['collection'].append(dict(invoice_id=2,reference='R2',customer_id=3,customer_name='Major',outstanding=1000,schedule=[dict(day=1,amount=1000)]))
    f['collection'].append(dict(invoice_id=3,reference='R3',customer_id=4,customer_name='Other',outstanding=6500,schedule=[dict(day=1,amount=2000)]))
    r=simulate_core(f,[],Assumptions(horizon=7,receipt_percent=100,major_delay=2,collection_recovery_percent=50))
    assert r['major_customer']=='Major' and r['scenario']['forecast'][0]['invoice_receipts_before_haircut']==1000
    assert r['scenario']['forecast'][2]['invoice_receipts_before_haircut']==2500
    assert r['scenario']['collection_before_haircut']==3500
