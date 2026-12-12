from datetime import date,timedelta
import pytest
from sqlalchemy import create_engine,event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient
from app.main import Base,app,db

@pytest.fixture
def setup():
    # Isolated SQLite test double only; production remains PostgreSQL.
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    @event.listens_for(engine,'connect')
    def fk(conn,_):conn.execute('PRAGMA foreign_keys=ON')
    Base.metadata.create_all(engine);factory=sessionmaker(bind=engine,expire_on_commit=False)
    def override():
        with factory() as s:yield s
    app.dependency_overrides[db]=override
    c=TestClient(app);d=date.today().isoformat();c.post('/api/v1/auth/register',json={'email':'test@example.com','password':'unique-test-password'})
    r=c.post('/api/v1/business',json={'name':'Fixture','industry':'IT','size':'small','opening_balance':50000,'opening_date':d,'reserve':10000});assert r.status_code==201
    base='/api/v1/business/'+str(r.json()['id'])
    yield c,base,d
    app.dependency_overrides.clear();engine.dispose()

def add_invoice(c,b,d,kind='customer'):
    assert c.post(b+'/parties',json={'kind':kind,'name':'Party'}).status_code==201
    pid=c.get(b+'/finance').json()['parties'][0]['id'];assert c.post(b+'/invoices',json={'party_id':pid,'reference':'I1','amount':10000,'issue_date':d,'due_date':d}).status_code==201
    return c.get(b+'/finance').json()['invoices'][0]['id']

def test_receivable_reconciliation(setup):
    c,b,d=setup;i=add_invoice(c,b,d);p=b+f'/invoices/{i}/payments'
    assert c.post(p,json={'reference':'P1','amount':4000,'day':d}).status_code==201
    x=c.get(b+'/finance').json();assert x['metrics']['balance']==54000 and x['metrics']['receivable']==6000 and len(x['transactions'])==1
    assert c.post(p,json={'reference':'P2','amount':6001,'day':d}).status_code==422
    assert c.post(p,json={'reference':'P1','amount':1000,'day':d}).status_code==409
    assert c.post(p,json={'reference':'P2','amount':6000,'day':d}).status_code==201
    x=c.get(b+'/finance').json();assert x['metrics']['balance']==60000 and x['invoices'][0]['status']=='paid'
    assert c.delete(b+'/transactions/'+str(x['transactions'][0]['id'])).status_code==409
    assert c.delete(b+f'/invoices/{i}').status_code==409

def test_payable(setup):
    c,b,d=setup;i=add_invoice(c,b,d,'supplier');assert c.post(b+f'/invoices/{i}/payments',json={'reference':'P1','amount':2000,'day':d}).status_code==201
    x=c.get(b+'/finance').json();assert x['metrics']['balance']==48000 and x['metrics']['payable']==8000

def test_isolation(setup):
    c,b,d=setup;c.post('/api/v1/auth/logout');c.post('/api/v1/auth/register',json={'email':'other@example.com','password':'unique-test-password'})
    assert c.get(b+'/finance').status_code==404
    assert c.post(b+'/parties',json={'kind':'customer','name':'No'}).status_code==404

def test_csv_atomic(setup):
    c,b,d=setup;header='reference,direction,amount,day,category\n';line=f'A,inflow,100,{d},sales\n';assert c.post(b+'/transactions/import',json={'text':header+line+f'B,outflow,-1,{d},rent\n'}).status_code==422
    assert c.get(b+'/finance').json()['transactions']==[]
    assert c.post(b+'/transactions/import',json={'text':header+line}).status_code==200
    assert c.post(b+'/transactions/import',json={'text':header+line}).status_code==409
    assert c.get(b+'/transactions/export').status_code==200

def test_transaction_edit_delete(setup):
    c,b,d=setup;body={'reference':'T','direction':'outflow','amount':200,'day':d,'category':'rent'};assert c.post(b+'/transactions',json=body).status_code==201
    i=c.get(b+'/finance').json()['transactions'][0]['id'];assert c.patch(b+f'/transactions/{i}',json={**body,'amount':300}).status_code==200
    assert c.get(b+'/finance').json()['metrics']['balance']==49700
    assert c.delete(b+f'/transactions/{i}').status_code==204
    assert c.get(b+'/finance').json()['metrics']['balance']==50000

def test_demo_separate_reconciled(setup):
    c,b,d=setup;r=c.post(b+'/demo');assert r.status_code==201
    new='/api/v1/business/'+str(r.json()['id']);x=c.get(new+'/finance').json()
    assert len(x['parties'])==70 and len(x['invoices'])==2000
    assert all(0<=i['paid']<=i['amount'] and i['outstanding']==i['amount']-i['paid'] for i in x['invoices'])
    assert x['metrics']['balance']==50000000+x['metrics']['inflow']-x['metrics']['outflow']
    assert c.get(b+'/finance').json()['invoices']==[]
