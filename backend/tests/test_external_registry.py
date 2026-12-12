from datetime import date,timedelta
from pathlib import Path
import csv
import pytest
from fastapi import HTTPException
from app.shared import Business,db
from app.main import app
from app.predictions import persist_model,latest,load
from app.ml_core import SCHEMA,versions
from scripts.evaluate_supplied import run
from test_finance import setup,add_invoice

@pytest.fixture(scope='module')
def external_candidate(tmp_path_factory):
    # Controlled CSV fixture, not the supplied commercial dataset. Alternating customer-specific delays.
    path=tmp_path_factory.mktemp('external')/'fixture.csv';start=date(2023,1,1)
    with path.open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['cust_number','business_code','doc_id','invoice_currency','posting_date','due_in_date','clear_date','total_open_amount'])
        for j in range(400):
            d=start+timedelta(days=j);due=d+timedelta(days=3);paid=due+timedelta(days=j%3-1)
            w.writerow([str(j%12),'B',j,'USD',d,due.strftime('%Y%m%d'),paid,100+j%3*200])
    progress=[];bundle,meta=run(path,'USD',return_bundle=True,progress=progress.append)
    assert meta['external_dataset']['usable_rows']==400 and meta['validation_report']['validation_gate']==meta['validation_gate']
    assert any('Classifier' in x for x in progress) and any('Regressor' in x for x in progress)
    assert meta['schema']==SCHEMA and bundle['external_currency']=='USD'
    return bundle,meta

def make_business(c,d,currency='USD'):
    r=c.post('/api/v1/business',json={'name':'External fixture','industry':'IT','size':'small','currency':currency,'opening_date':d,'opening_balance':100000,'reserve':1000})
    assert r.status_code==201,r.text
    return r.json()['id'], '/api/v1/business/'+str(r.json()['id'])

def stage(bid,bundle,meta):
    # The server-side CLI uses the same persist_model function. Direct DB access here is a test fixture only.
    gen=app.dependency_overrides[db]();session=next(gen)
    try:
        b=session.get(Business,bid);return persist_model(session,b,bundle,meta).id
    finally:gen.close()

def test_external_gate_and_currency(setup,external_candidate):
    c,b,d=setup;bundle,meta=external_candidate;bid,path=make_business(c,d)
    with pytest.raises(ValueError,match='currency mismatch'):stage(int(b.rsplit('/',1)[1]),bundle,meta)
    bad=stage(bid,bundle,{**meta,'validation_gate':{'passed':False}})
    assert c.get(path+'/ml/model').json() is None
    assert c.post(path+f'/ml/versions/{bad}/activate').status_code==409
    assert c.post(b+f'/ml/versions/{bad}/activate').status_code==404
    assert c.get(path+'/ml/versions').json()['versions'][0]['version']==bad

def test_registry_activation_rollback_and_integration(setup,external_candidate):
    c,b,d=setup;bundle,meta=external_candidate;bid,path=make_business(c,d);add_invoice(c,path,d)
    # Force a passing policy fixture only to exercise activation independently of benchmark quality.
    allowed={**meta,'validation_gate':{**meta['validation_gate'],'passed':True}}
    first=stage(bid,bundle,allowed);second=stage(bid,bundle,allowed)
    before=c.get(path+'/finance').json()
    assert c.get(path+'/ml/model').json() is None
    assert c.post(path+f'/ml/versions/{first}/activate').status_code==200
    p=c.get(path+'/ml/predictions');assert p.status_code==200,p.text;assert p.json()['model_version']==first and p.json()['external_model']
    inv=p.json()['predictions'][0]['invoice_id'];assert c.get(path+f'/ml/predictions/{inv}/explanation').status_code==200
    f=c.get(path+'/forecast?horizon=7');assert f.status_code==200,f.text;assert f.json()['model_version']==first and any('External invoice model' in x for x in f.json()['warnings'])
    t=c.post(path+'/twin/simulate',json={'horizon':7,'save_name':'before switch'});assert t.status_code==200,t.text;assert t.json()['model_version']==first
    assert c.post(path+'/optimization/run',json={'horizon':7}).json()['model_version']==first
    assert c.post(path+f'/ml/versions/{second}/activate').status_code==200
    assert c.get(path+'/ml/model').json()['version']==second
    assert c.get(path+'/twin/scenarios/'+str(t.json()['saved_id'])).json()['model_version']==first
    assert c.post(path+f'/ml/versions/{first}/activate').status_code==200
    assert c.get(path+'/forecast?horizon=7').json()['model_version']==first
    assert c.post(path+'/ml/versions/active/deactivate').status_code==204
    assert c.get(path+'/ml/model').json() is None
    assert c.get(path+'/forecast?horizon=7').json()['model_version'] is None
    assert c.get(path+'/finance').json()==before

def test_registry_auth_and_cad_creation(setup,external_candidate):
    c,b,d=setup;bid,path=make_business(c,d,'CAD');assert c.get(path+'/ml/versions').json()['currency']=='CAD'
    bid,path=make_business(c,d);bundle,meta=external_candidate;v=stage(bid,bundle,meta)
    assert c.post(path+f'/ml/versions/{v}/activate',headers={'Origin':'https://untrusted.example'}).status_code==403
    c.post('/api/v1/auth/logout');assert c.get(path+'/ml/versions').status_code==401
    c.post('/api/v1/auth/register',json={'email':'other-registry@example.com','password':'unique-test-password'})
    assert c.get(path+'/ml/versions').status_code==404 and c.post(path+f'/ml/versions/{v}/activate').status_code==404 and c.post(path+'/ml/versions/active/deactivate').status_code==404

def test_legacy_local_version_not_replaced_by_staged_candidate(setup,external_candidate):
    c,b,d=setup;bid,path=make_business(c,d);bundle,meta=external_candidate
    local_bundle={k:v for k,v in bundle.items() if k!='external_currency'}
    local_meta={k:v for k,v in meta.items() if k not in ('external_dataset','validation_gate')};local_meta['dataset_label']='Legacy business history'
    local=stage(bid,local_bundle,local_meta)
    assert c.get(path+'/ml/model').json()['version']==local
    external=stage(bid,bundle,meta)
    assert external>local and c.get(path+'/ml/model').json()['version']==local
    assert c.get(path+'/ml/versions').json()['active_version']==local
