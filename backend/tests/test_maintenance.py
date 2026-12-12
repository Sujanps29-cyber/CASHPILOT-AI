from app.maintenance import health
from app.validation import cohorts,benchmark
from datetime import date,timedelta
from test_finance import setup
from scripts.evaluate_validation import external
import pytest

def test_health_breach_and_score():
    f={'opening_balance':100,'reserve':50,'scenarios':{k:{'points':[{'balance':100-10*i} for i in range(1,31)]} for k in ('expected','stress')}};r=health(f);assert 0<=r['score']<=100;assert r['early_warnings'][0]['first_breach_day']==6;assert r['early_warnings'][2]['funding_gap']==200;assert r['actions'][0]['priority']=='high'
    f['opening_balance']=0;assert health(f)['early_warnings'][0]['first_breach_day']==0

def test_chronological_validation():
    d=date(2024,1,1);rr=[]
    for i in range(400):
        delay=i%3-1;rr.append(dict(issue=d+timedelta(days=i),settled=d+timedelta(days=i+2+delay),delay=delay,x=[float(i%3)]*10))
    g,c=cohorts(rr,d+timedelta(days=410));assert all(max(x['settled'] for x in g[i])<c[i] for i in range(3));r=benchmark(rr,d+timedelta(days=410));assert len(r['classification_candidates'])==14;assert len(r['walk_forward'])==3;assert 0<=r['test']['roc_auc']<=1;assert .1<=r['threshold']<=.9

def test_access_and_readonly(setup):
    c,b,d=setup;before=c.get(b+'/finance').json();r=c.get(b+'/maintenance');assert r.status_code==200,r.text;assert r.json()['drift']['status']=='NO_COMPATIBLE_MODEL';assert c.get(b+'/finance').json()==before;assert c.post(b+'/maintenance/benchmark').status_code==422
    assert c.post(b+'/maintenance/benchmark',headers={'Origin':'https://untrusted.example'}).status_code==403
    c.post('/api/v1/auth/logout');assert c.get(b+'/maintenance').status_code==401;assert c.post(b+'/maintenance/benchmark').status_code==401
    c.post('/api/v1/auth/register',json={'email':'other-maintenance@example.com','password':'unique-test-password'});assert c.get(b+'/maintenance').status_code==404;assert c.post(b+'/maintenance/benchmark').status_code==404

def test_external_adapter(tmp_path):
    p=tmp_path/'data.csv';p.write_text('invoice_id,customer_id,issue_date,due_date,settlement_date,amount_minor\na,c,2024-01-01,2024-01-02,2024-01-03,100\nb,c,2024-01-04,2024-01-05,,200\n');r=external(p,date(2024,1,10));assert r[0]['delay']==1 and r[1]['delay'] is None and r[1]['outstanding']==200
    p.write_text(p.read_text()+'a,c,2024-01-04,2024-01-05,,200\n');with_error=False
    with pytest.raises(ValueError):external(p,date(2024,1,10))

def test_tuned_activation_inference_and_drift(setup):
    c,b,d=setup;demo=c.post(b+'/demo');assert demo.status_code==201
    url='/api/v1/business/'+str(demo.json()['id']);before=c.get(url+'/finance').json()
    r=c.post(url+'/maintenance/train-candidate');assert r.status_code==201,r.text;m=r.json();assert m['training_protocol']=='phase9-chronological';assert c.get(url+'/ml/model').json()['version']==m['version']
    p=c.get(url+'/ml/predictions');assert p.status_code==200,p.text;assert p.json()['predictions'];i=p.json()['predictions'][0]['invoice_id'];e=c.get(url+f'/ml/predictions/{i}/explanation');assert e.status_code==200,e.text;assert len(e.json()['features'])==10
    h=c.get(url+'/maintenance');assert h.status_code==200,h.text;assert h.json()['drift']['status']=='OK';assert len(h.json()['drift']['features'])==10;assert c.get(url+'/finance').json()==before
    c.post('/api/v1/auth/logout');assert c.post(url+'/maintenance/train-candidate').status_code==401
