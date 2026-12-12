import itertools
import pytest
from time import perf_counter
from app.optimization_core import Obligation,costs,heuristic,milp,evaluate,formulate,mandatory_gap
from test_finance import setup,add_invoice

def sample():
    return [Obligation(1,'A','A',8000,1,1,20),Obligation(2,'B','B',7000,2,5,100,500,1),Obligation(3,'C','C',3000,3,3,50)]

def test_contract_costs():
    i=Obligation(1,'A','S',10000,3,3,100,500,2)
    assert costs(i,2)==(9500,0,500);assert costs(i,3)==(10000,0,0);assert costs(i,5)==(10200,200,0)
    assert costs(Obligation(2,'B','S',10000,-5,3,100),1)==(10100,100,0)

def test_heuristics_cash_and_deferred():
    for name in ('FIFO','Greedy'):
        r=heuristic(9000,1000,[0,2000,-2000],sample(),name)
        assert r['feasible'] and r['minimum_balance']>=0 and r['deferred']>0
        cash=9000
        for p in r['points']:
            cash+=p['net_before_suppliers']-p['supplier_payment'];assert cash==p['balance']>=0
        assert sum(x['amount'] for x in r['schedule'])==18000
        assert len({x['invoice_id'] for x in r['schedule']})==3

def test_future_mandatory_expenses_protected():
    i=Obligation(1,'A','S',100,1)
    for name in ('FIFO','Greedy'):
        r=heuristic(100,0,[0,-100],[i],name);assert r['feasible'] and r['deferred']==100

def test_infeasible_mandatory():
    assert mandatory_gap(100,[0,-150])==50
    for r in [heuristic(100,0,[0,-150],sample(),'FIFO'),milp(100,0,[0,-150],sample())]:
        assert r['status']=='INFEASIBLE' and r['funding_gap']==50 and not r['feasible']

def test_formulation_independent_scipy_and_exhaustive():
    import numpy as np
    from scipy.optimize import milp as solve,Bounds,LinearConstraint
    from scipy.sparse import lil_matrix
    items=sample();net=[0,2000,-2000];opening=9000;reserve=1000;h=len(net)
    v,c=formulate(opening,reserve,net,items);a=lil_matrix((len(c),len(v)))
    for row,(co,_,_) in enumerate(c):
        for k,z in co.items():a[row,k]=z
    result=solve(np.array([z[3] for z in v],float),integrality=np.array([z[2] for z in v],int),bounds=Bounds([z[0] for z in v],[np.inf if z[1] is None else z[1] for z in v]),constraints=LinearConstraint(a.tocsc(),[-np.inf if z[1] is None else z[1] for z in c],[np.inf if z[2] is None else z[2] for z in c]))
    vals=[]
    for choices in itertools.product(range(h+1),repeat=len(items)):
        r=evaluate(opening,reserve,net,items,{i.id:t for i,t in zip(items,choices) if t},'ENUM',perf_counter(),'ENUM')
        if r['feasible']:vals.append(r['objective'])
    assert result.success and abs(result.fun-min(vals))<.01

def test_cbc_matches_exhaustive():
    pytest.importorskip('ortools.linear_solver.pywraplp')
    items=sample();net=[0,2000,-2000];opening=9000;reserve=1000
    r=milp(opening,reserve,net,items);assert r['status']=='OPTIMAL' and r['feasible']
    vals=[evaluate(opening,reserve,net,items,{i.id:t for i,t in zip(items,choices) if t},'ENUM',perf_counter(),'ENUM') for choices in itertools.product(range(4),repeat=3)]
    assert r['objective']==min(v['objective'] for v in vals if v['feasible'])

def test_optimization_api_readonly_and_terms(setup):
    c,b,d=setup;i=add_invoice(c,b,d,'supplier');assert c.patch(b+f'/optimization/terms/{i}',json={'late_bps':20,'discount_bps':100,'discount_deadline':d}).status_code==200
    assert c.patch(b+f'/optimization/terms/{i}',json={'discount_bps':100}).status_code==422
    before=c.get(b+'/finance').json();r=c.post(b+'/optimization/run',json={'horizon':7,'receipt_percent':0,'opening_override':5000});assert r.status_code==200,r.text
    v=r.json();assert v['obligation_total']==10000 and v['opening']==5000 and all(x['deferred']==10000 for x in v['results'] if x['feasible']);assert c.get(b+'/finance').json()==before
    assert c.post(b+'/optimization/run',json={'horizon':8}).status_code==422
    c.post('/api/v1/auth/logout');c.post('/api/v1/auth/register',json={'email':'other@example.com','password':'unique-test-password'});assert c.post(b+'/optimization/run',json={}).status_code==404
