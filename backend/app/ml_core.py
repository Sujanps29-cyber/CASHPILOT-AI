"""Issue-time payment models. Money stays in minor units outside model features."""
from collections import defaultdict
from datetime import date, timedelta, datetime, timezone
import hashlib, json, math
import numpy as np
from sklearn.linear_model import LogisticRegression, LinearRegression
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import (accuracy_score, precision_score, recall_score, f1_score, roc_auc_score,
    confusion_matrix, brier_score_loss, mean_absolute_error, mean_squared_error, median_absolute_error)
from xgboost import XGBClassifier, XGBRegressor
import sklearn, xgboost, joblib, shap
from .collection import remaining_profile, profile_dates

FEATURES=['log_amount_major','payment_terms_days','prior_invoice_count','prior_settled_count','prior_mean_delay_days','prior_late_fraction','log_prior_outstanding_major','relationship_days','issue_month_sin','issue_month_cos']
SCHEMA='issue-time-v1'
class InsufficientData(ValueError): pass

def prepare(parties,invoices,entries,as_of,progress=None):
    """Use strictly earlier calendar days for historical features; no same-day ordering assumptions."""
    customers={p.id:p for p in parties if p.kind=='customer'}
    invs=sorted([i for i in invoices if i.party_id in customers and i.issue_date<=as_of],key=lambda i:(i.issue_date,i.id))
    byid={i.id:i for i in invs}; payments=defaultdict(list)
    for e in entries:
        if e.invoice_id in byid and e.direction=='inflow' and byid[e.invoice_id].issue_date<=e.day<=as_of:
            payments[e.invoice_id].append((e.day,e.amount))
    history=defaultdict(list); result=[]
    for idx,i in enumerate(invs,1):
        if progress and (idx==1 or idx%5000==0 or idx==len(invs)):progress(f"Preparing invoice {idx}/{len(invs)}")
        prior=[p for p in history[i.party_id] if p.issue_date<i.issue_date]
        delays=[]; outstanding=0
        for p in prior:
            pp=[(d,a) for d,a in payments[p.id] if d<i.issue_date]
            paid=sum(a for _,a in pp)
            outstanding+=max(0,p.amount-paid)
            if paid==p.amount:delays.append((max(d for d,_ in pp)-p.due_date).days)
        pps=payments[i.id]; paid=sum(a for _,a in pps)
        if paid>i.amount:raise ValueError('Invoice payments exceed amount; reconcile the ledger before training.')
        settled=max(d for d,_ in pps) if paid==i.amount and pps else None
        month=i.issue_date.month
        x=[math.log1p(i.amount/100),(i.due_date-i.issue_date).days,len(prior),len(delays),float(np.mean(delays)) if delays else 0.,sum(d>0 for d in delays)/len(delays) if delays else 0.,math.log1p(outstanding/100),(i.issue_date-min(p.issue_date for p in prior)).days if prior else 0,math.sin(2*math.pi*(month-1)/12),math.cos(2*math.pi*(month-1)/12)]
        result.append(dict(id=i.id,reference=i.reference,customer=customers[i.party_id].name,issue=i.issue_date,due=i.due_date,settled=settled,delay=(settled-i.due_date).days if settled else None,outstanding=i.amount-paid,x=x))
        history[i.party_id].append(i)
    return result

def fingerprint(rows):
    return hashlib.sha256(json.dumps(rows,sort_keys=True,default=str,separators=(',',':')).encode()).hexdigest()

def partition(rows,as_of):
    dates=sorted({r['issue'] for r in rows})
    if len(dates)<20:raise InsufficientData('Need at least 20 distinct customer invoice issue dates and sufficient settled history.')
    # Split by all issue dates, not by label or final settlement. The label must be known at the next boundary.
    a,b=dates[int(len(dates)*.60)],dates[int(len(dates)*.80)]
    cohorts=[[r for r in rows if r['issue']<a],[r for r in rows if a<=r['issue']<b],[r for r in rows if b<=r['issue']<=as_of]]
    groups=[[r for r in c if r['settled'] is not None and (r['settled']<cut if j<2 else r['settled']<=cut)] for j,(c,cut) in enumerate(zip(cohorts,[a,b,as_of]))]
    for group,n,label in zip(groups,[60,20,20],['training','validation','test']):
        if len(group)<n or len({r['delay']>0 for r in group})<2:raise InsufficientData(f'Insufficient matured {label} invoices: need at least {n} settled examples and both payment classes. Try the synthetic demo business or collect more history.')
    meta={'validation_start':str(a),'test_start':str(b),'as_of':str(as_of),'cohort_counts':[len(c) for c in cohorts],'settled_counts':[len(g) for g in groups],'excluded_counts':[len(c)-len(g) for c,g in zip(cohorts,groups)]}
    return groups,meta

def arrays(group):return np.asarray([r['x'] for r in group],dtype=float),np.asarray([r['delay'] for r in group],dtype=float)
def class_metrics(y,p):
    pred=p>=.5
    return dict(accuracy=float(accuracy_score(y,pred)),precision=float(precision_score(y,pred,zero_division=0)),recall=float(recall_score(y,pred,zero_division=0)),f1=float(f1_score(y,pred,zero_division=0)),roc_auc=float(roc_auc_score(y,p)),brier=float(brier_score_loss(y,p)),confusion_matrix=confusion_matrix(y,pred,labels=[False,True]).tolist())
def reg_metrics(y,p):return dict(mae=float(mean_absolute_error(y,p)),rmse=float(np.sqrt(mean_squared_error(y,p))),median_ae=float(median_absolute_error(y,p)))
def logit(p):
    p=np.clip(p,1e-6,1-1e-6);return np.log(p/(1-p)).reshape(-1,1)
def calibrated(bundle,x):
    mask=bundle.get('feature_mask'); x=x[:,mask] if mask is not None else x
    return bundle['calibrator'].predict_proba(logit(bundle['classifier'].predict_proba(x)[:,1]))[:,1]

def train(rows,as_of):
    groups,split=partition(rows,as_of);(xt,yt),(xv,yv),(xs,ys)=map(arrays,groups)
    classifiers={'Logistic Regression':make_pipeline(StandardScaler(),LogisticRegression(max_iter=1000,random_state=42)), 'Random Forest':RandomForestClassifier(n_estimators=100,min_samples_leaf=5,random_state=42,n_jobs=1), 'XGBoost':XGBClassifier(n_estimators=80,max_depth=3,learning_rate=.07,random_state=42,n_jobs=1,eval_metric='logloss')}
    regressors={'Linear Regression':make_pipeline(StandardScaler(),LinearRegression()),'Random Forest':RandomForestRegressor(n_estimators=100,min_samples_leaf=5,random_state=42,n_jobs=1),'XGBoost':XGBRegressor(n_estimators=80,max_depth=3,learning_rate=.07,random_state=42,n_jobs=1)}
    cm={};rm={}
    for name,m in classifiers.items():
        m.fit(xt,yt>0);cm[name]={'validation':class_metrics(yv>0,m.predict_proba(xv)[:,1])}
    for name,m in regressors.items():
        m.fit(xt,yt);rm[name]={'validation':reg_metrics(yv,m.predict(xv))}
    cn=max(cm,key=lambda k:(cm[k]['validation']['f1'],-cm[k]['validation']['brier']))
    rn=min(rm,key=lambda k:rm[k]['validation']['mae'])
    clf=classifiers[cn];reg=regressors[rn]
    # Validation reused for selection and sigmoid calibration; held-out test is never fitted.
    cal=LogisticRegression(random_state=42).fit(logit(clf.predict_proba(xv)[:,1]),yv>0)
    residual=yv-reg.predict(xv);lo,hi=np.quantile(residual,[.1,.9])
    bundle=dict(schema=SCHEMA,classifier=clf,regressor=reg,calibrator=cal,classification_name=cn,regression_name=rn,background=xt[:min(100,len(xt))],residual_bounds=(float(lo),float(hi)))
    for name,m in classifiers.items():cm[name]['test']=class_metrics(ys>0,m.predict_proba(xs)[:,1])
    for name,m in regressors.items():rm[name]['test']=reg_metrics(ys,m.predict(xs))
    p=calibrated(bundle,xs);pred=reg.predict(xs)
    meta=dict(schema=SCHEMA,features=FEATURES,seed=42,split=split,classification=cm,regression=rm,selected_classifier=cn,selected_regressor=rn,selected_calibrated_test=class_metrics(ys>0,p),selected_regression_test=reg_metrics(ys,pred),interval_coverage=float(np.mean((ys>=pred+lo)&(ys<=pred+hi))),residual_bounds=[float(lo),float(hi)],data_hash=fingerprint(rows),trained_at=datetime.now(timezone.utc).isoformat(),versions=versions())
    meta['baselines']={'always_majority_class':class_metrics(ys>0,np.full(len(ys),float(np.mean(yt>0)>=.5))),'due_date_regression':reg_metrics(ys,np.zeros(len(ys)))}
    # Reliability diagram bins; empty bins omitted.
    meta['calibration_bins']=[{'count':int(mask.sum()),'mean_probability':float(p[mask].mean()),'observed_fraction':float((ys[mask]>0).mean())} for j in range(5) if (mask:=((p>=j/5)&(p<((j+1)/5 if j<4 else 1.000001)))).any()]
    meta['global_shap']=global_shap(bundle,xs)
    return bundle,meta

def versions():return {'sklearn':sklearn.__version__,'xgboost':xgboost.__version__,'numpy':np.__version__,'shap':shap.__version__,'joblib':joblib.__version__}

def explain(bundle,x):
    m=bundle['classifier'];name=bundle['classification_name'];bg=bundle['background'];mask=bundle.get('feature_mask')
    if mask is not None:x=x[:,mask];bg=bg[:,mask]
    if name=='Logistic Regression':
        scaler=m[0]; expl=shap.LinearExplainer(m[1],scaler.transform(bg));values=expl(scaler.transform(x));scale='raw log-odds (before calibration)'
    elif name=='Random Forest':
        expl=shap.TreeExplainer(m);values=expl(x);scale='uncalibrated probability'
    else:
        expl=shap.TreeExplainer(m);values=expl(x);scale='raw log-odds (before calibration)'
    v=np.asarray(values.values);base=np.asarray(values.base_values)
    if v.ndim==3:v=v[:,:,1];base=base[:,1]
    if mask is not None:
        full=np.zeros((len(v),len(FEATURES)));full[:,mask]=v;v=full
    return v,base.reshape(-1),scale

def global_shap(bundle,x):
    v,_,scale=explain(bundle,x[:100]);means=np.abs(v).mean(axis=0)
    return {'scale':scale,'sample_count':len(v),'features':sorted([{'feature':k,'mean_abs_shap':float(a)} for k,a in zip(FEATURES,means)],key=lambda a:-a['mean_abs_shap'])}

def infer(bundle,rows,as_of):
    active=[r for r in rows if r['outstanding']>0]
    if not active:return []
    x=np.array([r['x'] for r in active]);p=calibrated(bundle,x);delays=bundle['regressor'].predict(x);lo,hi=bundle['residual_bounds'];out=[]
    for r,prob,d in zip(active,p,delays):
        # Model is issue-time, not a conditional survival model. Dates are operationally clamped, not recalibrated.
        earliest=max(as_of,r['issue']);raw=r['due']+timedelta(days=int(round(float(np.clip(d,-3650,3650)))))
        start=max(earliest,r['due']+timedelta(days=int(math.floor(float(np.clip(d+lo,-3650,3650))))));end=max(start,r['due']+timedelta(days=int(math.ceil(float(np.clip(d+hi,-3650,3650))))))
        expected=max(earliest,raw);end=max(expected,end);start=min(expected,start)
        overdue=r['due']<as_of; effective=1. if overdue else float(prob)
        # Transparent heuristic exposure, not an estimate of recoverable cash or causal benefit of contact.
        score=r['outstanding']*effective*(1+min(90,max(0,(as_of-r['due']).days))/30)
        expired=raw<=as_of or end<=as_of
        method='issue_time_model'; recovery=None; cohort=None
        if expired:
            profile,method,cohort=remaining_profile(r,rows,as_of)
            expected_s,start_s,end_s=profile_dates(profile,as_of); recovery=sum(profile.values())
        else:
            expected_s,start_s,end_s=map(str,(expected,start,end))
        out.append(dict(risk_flag=bool(effective>=bundle.get('decision_threshold',.5)),decision_threshold=float(bundle.get('decision_threshold',.5)),collection_method=method,recovery_90d=recovery,landmark_sample=cohort,invoice_id=r['id'],reference=r['reference'],customer=r['customer'],due_date=str(r['due']),outstanding=r['outstanding'],issue_time_probability=float(prob),late_probability=effective,observed_overdue=overdue,predicted_delay_days=float(d),expected_date=expected_s,window_start=start_s,window_end=end_s,date_clamped=False,prior_settled=int(r['x'][3]),priority_score=float(score)))
    return sorted(out,key=lambda r:(-r['priority_score'],r['invoice_id']))
