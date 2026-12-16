from datetime import date,timedelta
from types import SimpleNamespace as N
import numpy as np
from app.ml_core import prepare,partition,train,infer,explain,FEATURES,InsufficientData
from test_finance import setup,add_invoice
import pytest
D=date(2025,1,1)
def day(n):return D+timedelta(days=n)
def test_point_in_time_features_and_partial_labels():
    ps=[N(id=1,kind='customer',name='C')]; inv=[N(id=i,party_id=1,reference=str(i),amount=1000,issue_date=day(n),due_date=day(n+5)) for i,n in [(1,0),(2,10),(3,10),(4,30)]]
    es=[N(invoice_id=1,amount=400,day=day(3),direction='inflow'),N(invoice_id=1,amount=600,day=day(12),direction='inflow')]
    r=prepare(ps,inv,es,day(40));assert r[1]['x'][2:5]==[1,0,0.] and r[2]['x'][2]==1
    assert r[0]['delay']==7 and r[1]['delay'] is None and r[3]['x'][3:5]==[1,7.]
    assert prepare(ps,inv,es,day(10))[0]['settled'] is None

def test_split_uses_settlement_cutoffs():
    rr=[dict(issue=day(i),settled=day(i+1),delay=i%2,x=[0]*len(FEATURES)) for i in range(200)]
    rr[0]['settled']=day(190);rr[125]['settled']=day(199)
    g,m=partition(rr,day(220));assert rr[0] not in g[0] and rr[125] not in g[1]
    assert max(r['settled'] for r in g[0])<min(r['issue'] for r in g[1])
    assert max(r['settled'] for r in g[1])<min(r['issue'] for r in g[2])

def test_insufficient_and_untrained(setup):
    c,b,d=setup;assert c.get(b+'/ml/model').json() is None
    assert c.post(b+'/ml/train').status_code==422
    assert c.get(b+'/ml/predictions').status_code==409

def test_full_model_workflow(setup):
    c,b,d=setup;demo=c.post(b+'/demo');assert demo.status_code==201
    url='/api/v1/business/'+str(demo.json()['id'])+'/ml'
    r=c.post(url+'/train');assert r.status_code==201,r.text
    m=r.json();assert len(m['classification'])==len(m['regression'])==3 and m['dataset_label']=='Synthetic demo'
    assert m['version']==c.get(url+'/model').json()['version'];assert 0<=m['selected_calibrated_test']['brier']<=1
    p=c.get(url+'/predictions').json();assert p['predictions'] and not p['data_changed']
    assert all((x['expected_date'] is None or (x['expected_date']>=d and x['window_start']<=x['expected_date']<=x['window_end'])) and 0<=x['late_probability']<=1 for x in p['predictions'])
    assert all(x['late_probability']==1 for x in p['predictions'] if x['observed_overdue'])
    inv=p['predictions'][0]['invoice_id'];e=c.get(url+f'/predictions/{inv}/explanation');assert e.status_code==200,e.text
    assert len(e.json()['features'])==len(FEATURES) and all(np.isfinite(x['shap']) for x in e.json()['features'])
    assert c.get(url+'/predictions/999999/explanation').status_code==404
    c.post('/api/v1/auth/logout');c.post('/api/v1/auth/register',json={'email':'different@example.com','password':'unique-test-password'})
    assert c.get(url+'/model').status_code==404 and c.post(url+'/train').status_code==404 and c.get(url+'/predictions').status_code==404

def test_shap_output_additivity_all_candidate_types():
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LogisticRegression
    from sklearn.ensemble import RandomForestClassifier
    from xgboost import XGBClassifier
    rng=np.random.default_rng(42);x=rng.normal(size=(60,len(FEATURES)));y=(x[:,0]+x[:,1]>0).astype(int)
    for name,model in [('Logistic Regression',make_pipeline(StandardScaler(),LogisticRegression())),('Random Forest',RandomForestClassifier(n_estimators=8,random_state=42)),('XGBoost',XGBClassifier(n_estimators=8,max_depth=2,n_jobs=1,random_state=42))]:
        model.fit(x,y);v,base,scale=explain({'classifier':model,'classification_name':name,'background':x},x[:4]);assert v.shape==(4,len(FEATURES))
        expected=model.predict_proba(x[:4])[:,1] if name=='Random Forest' else model.decision_function(x[:4]) if name=='Logistic Regression' else model.predict(x[:4],output_margin=True)
        np.testing.assert_allclose(base+v.sum(axis=1),expected,atol=1e-5)

def test_saved_model_reuse_and_changed_data(setup):
    c,b,d=setup;r=c.post(b+'/demo');base='/api/v1/business/'+str(r.json()['id']);url=base+'/ml'
    m=c.post(url+'/train').json();p=c.get(url+'/predictions').json();assert m['version']==p['model_version']
    # Same model and snapshot produce identical predictions; no training on GET.
    assert c.get(url+'/predictions').json()['predictions']==p['predictions']
    q=next(i for i in c.get(base+'/finance').json()['invoices'] if i['kind']=='customer' and i['outstanding']>0)
    assert c.post(base+f"/invoices/{q['id']}/payments",json={'reference':'ML-TEST-SETTLEMENT','amount':q['outstanding'],'day':d}).status_code==201
    p2=c.get(url+'/predictions').json();assert p2['model_version']==m['version'] and p2['data_changed']
    assert q['id'] not in {x['invoice_id'] for x in p2['predictions']}

def test_soft_voting_ensemble_picklable_and_shap_summary():
    import io, joblib
    from sklearn.linear_model import LogisticRegression
    from sklearn.ensemble import RandomForestClassifier
    from app.experiments_core import SoftVotingEnsemble, _compute_shap_summary
    rng=np.random.default_rng(7); x=rng.normal(size=(50,len(FEATURES))); y=(x[:,0]+0.5*x[:,1]>0).astype(int)
    lr=LogisticRegression().fit(x,y); rf=RandomForestClassifier(n_estimators=10,random_state=7).fit(x,y)
    ens=SoftVotingEnsemble([('Logistic Regression',lr),('Random Forest',rf)])
    buf=io.BytesIO(); joblib.dump(ens,buf); buf.seek(0); loaded=joblib.load(buf)
    probs=loaded.predict_proba(x[:5])
    assert probs.shape==(5,2) and np.all((probs>=0)&(probs<=1))
    summary=_compute_shap_summary(loaded,'Soft Voting Ensemble',x,x[:10],FEATURES)
    assert len(summary['features'])==len(FEATURES) and any(f['mean_abs_shap']>0 for f in summary['features'])
