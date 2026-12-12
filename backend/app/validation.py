"""Chronological research benchmark; never promotes a model using test outcomes."""
from datetime import date, datetime, timezone
import numpy as np
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import f1_score, roc_auc_score, brier_score_loss
from xgboost import XGBClassifier, XGBRegressor
from .ml_core import FEATURES, InsufficientData, arrays, class_metrics, reg_metrics, logit, fingerprint, versions, SCHEMA, global_shap

def cohorts(rows, as_of):
    dates=sorted({r['issue'] for r in rows if r['issue']<=as_of})
    if len(dates)<30: raise InsufficientData('Need at least 30 distinct issue dates.')
    cuts=[dates[int(len(dates)*q)] for q in (.50,.65,.80)]
    groups=[]
    for start,end in zip([dates[0]]+cuts,cuts+[None]):
        g=[r for r in rows if start<=r['issue'] and r['issue']<=as_of and (end is None or r['issue']<end) and r['settled'] is not None and (r['settled']<end if end else r['settled']<=as_of)]
        if len(g)<20 or len({r['delay']>0 for r in g})<2: raise InsufficientData('Each chronological cohort needs 20 matured invoices and both classes.')
        groups.append(g)
    return groups,cuts

def candidates():
    for c in (.1,1,10): yield 'Logistic Regression',{'C':c},make_pipeline(StandardScaler(),LogisticRegression(C=c,max_iter=1000,random_state=42))
    for leaf in (5,15): yield 'Random Forest',{'min_samples_leaf':leaf},RandomForestClassifier(n_estimators=80,min_samples_leaf=leaf,n_jobs=1,random_state=42)
    for depth in (2,4): yield 'XGBoost',{'max_depth':depth},XGBClassifier(n_estimators=60,max_depth=depth,learning_rate=.07,n_jobs=1,random_state=42,eval_metric='logloss')

def regressors():
    for a in (1,10):yield 'Ridge',{'alpha':a},make_pipeline(StandardScaler(),Ridge(alpha=a))
    for leaf in (5,15):yield 'Random Forest',{'min_samples_leaf':leaf},RandomForestRegressor(n_estimators=80,min_samples_leaf=leaf,n_jobs=1,random_state=42)
    for depth in (2,4):yield 'XGBoost',{'max_depth':depth},XGBRegressor(n_estimators=60,max_depth=depth,learning_rate=.07,n_jobs=1,random_state=42)

def score(y,p,t=.5):
    m=class_metrics(y,p); from sklearn.metrics import accuracy_score,precision_score,recall_score,confusion_matrix
    pred=p>=t;m.update(accuracy=float(accuracy_score(y,pred)),precision=float(precision_score(y,pred,zero_division=0)),recall=float(recall_score(y,pred,zero_division=0)),f1=float(f1_score(y,pred,zero_division=0)),confusion_matrix=confusion_matrix(y,pred,labels=[False,True]).tolist());return m

def benchmark(rows,as_of,return_bundle=False,progress=None):
    emit=progress or (lambda message:None)
    emit("Building chronological cohorts")
    groups,cuts=cohorts(rows,as_of);(xt,yt),(xv,yv),(xc,yc),(xs,ys)=map(arrays,groups)
    # Tune on validation only. Ablation competes on exactly the same data.
    results=[]; models=[]
    for ablate in (False,True):
        mask=np.ones(len(FEATURES),dtype=bool);mask[FEATURES.index('relationship_days')]=not ablate
        for name,params,m in candidates():
            emit(f"Classifier {name} {params}, ablation={ablate}")
            m.fit(xt[:,mask],yt>0);p=m.predict_proba(xv[:,mask])[:,1];results.append(dict(name=name,params=params,ablation=ablate,validation_auc=float(roc_auc_score(yv>0,p)),validation_brier=float(brier_score_loss(yv>0,p))));models.append((m,mask))
    j=max(range(len(results)),key=lambda k:(results[k]['validation_auc'],-results[k]['validation_brier']));m,mask=models[j]
    # Calibrate on the first half of calibration cohort; choose threshold on later matured examples only.
    emit("Calibrating probabilities and selecting threshold")
    cd=sorted({r['issue'] for r in groups[2]});cut=cd[len(cd)//2];ca=[r for r in groups[2] if r['issue']<cut and r['settled']<cut];th=[r for r in groups[2] if r['issue']>=cut]
    if min(len(ca),len(th))<10 or any(len({r['delay']>0 for r in g})<2 for g in (ca,th)):
        # Long payment terms can make disjoint matured calibration impossible. Explicitly reuse calibration, never test.
        ca=th=groups[2]; calibration_mode='shared calibration/threshold cohort (limited matured history)'
    else: calibration_mode='disjoint chronological calibration and threshold cohorts'
    xa,ya=arrays(ca);xh,yh=arrays(th);cal=LogisticRegression(random_state=42).fit(logit(m.predict_proba(xa[:,mask])[:,1]),ya>0)
    def prob(x):return cal.predict_proba(logit(m.predict_proba(x[:,mask])[:,1]))[:,1]
    ph=prob(xh);threshold=max(np.linspace(.1,.9,33),key=lambda t:(f1_score(yh>0,ph>=t,zero_division=0),-abs(t-.5)))
    regress=[];rm=[]
    for name,params,r in regressors():
        emit(f"Regressor {name} {params}")
        r.fit(xt,yt);regress.append(dict(name=name,params=params,validation_mae=reg_metrics(yv,r.predict(xv))['mae']));rm.append(r)
    k=min(range(len(rm)),key=lambda j:regress[j]['validation_mae']);r=rm[k];p=prob(xs)
    # Walk-forward diagnostic using a fixed predeclared logistic specification; each training label matured before evaluation starts.
    emit("Walk-forward evaluation")
    folds=[];dates=sorted({q['issue'] for q in rows if q['issue']<cuts[-1]})
    for a,b in ((.45,.65),(.65,.85),(.85,1.0)):
        start=dates[int(len(dates)*a)];end=dates[int(len(dates)*b)] if b<1 else cuts[-1]
        tr=[q for q in rows if q['issue']<start and q['settled'] is not None and q['settled']<start];te=[q for q in rows if start<=q['issue']<end and q['settled'] is not None and q['settled']<end]
        if min(len(tr),len(te))<10 or any(len({q['delay']>0 for q in g})<2 for g in (tr,te)):continue
        xx,yy=arrays(tr);zz,ww=arrays(te);f=make_pipeline(StandardScaler(),LogisticRegression(max_iter=1000,random_state=42)).fit(xx,yy>0);folds.append(dict(start=str(start),end=str(end),train=len(tr),test=len(te),auc=float(roc_auc_score(ww>0,f.predict_proba(zz)[:,1]))))
    result=dict(seed=42,versions=versions(),data_hash=fingerprint(rows),as_of=str(as_of),cutoffs=list(map(str,cuts)),counts=list(map(len,groups)),excluded=len(rows)-sum(map(len,groups)),classification_candidates=results,regression_candidates=regress,selected_classifier=results[j],selected_regressor=regress[k],calibration_mode=calibration_mode,threshold=float(threshold),test=score(ys>0,p,threshold),uncalibrated_test=score(ys>0,m.predict_proba(xs[:,mask])[:,1]),baseline_classifier=score(ys>0,np.full(len(ys),float(np.mean(yt>0)))),regression_test=reg_metrics(ys,r.predict(xs)),baseline_regression=reg_metrics(ys,np.zeros(len(ys))),historical_delay_baseline=reg_metrics(ys,xs[:,4]),walk_forward=folds,limitations='Settled-only evaluation; censored invoices excluded. No automatic model promotion; final test is diagnostic, not a tuning input.')
    # Development-only promotion screen; test outcomes are diagnostic, never a selection criterion.
    dev=score(yh>0,ph,threshold);constant=score(yh>0,np.full(len(yh),float(np.mean(yt>0))))
    reg_dev=reg_metrics(yv,r.predict(xv));due_dev=reg_metrics(yv,np.zeros(len(yv)));history_dev=reg_metrics(yv,xv[:,4])
    checks={'classifier_discrimination':dev['roc_auc']>0.5,'classifier_brier':dev['brier']<constant['brier'],'regression_mae':reg_dev['mae']<min(due_dev['mae'],history_dev['mae'])}
    result['validation_gate']=dict(passed=all(checks.values()),checks=checks,classification=dev,constant_classifier=constant,regression=reg_dev,due_date=due_dev,historical_delay=history_dev,warning='Development screen only; threshold cohort was used to tune threshold. Not independent evidence of transferability.')
    if not return_bundle:return result
    emit("Preparing compatible model artifact and explanations")
    # Compatible saved model: keep original feature schema, mask classifier inputs only.
    residual=yc-r.predict(xc);lo,hi=np.quantile(residual,[.1,.9]);pred=r.predict(xs)
    bundle=dict(schema=SCHEMA,classifier=m,regressor=r,calibrator=cal,classification_name=results[j]['name'],regression_name=regress[k]['name'],background=xt[:min(100,len(xt))],drift_reference=xt,feature_mask=mask,residual_bounds=(float(lo),float(hi)),decision_threshold=float(threshold))
    # Per-family winner is chosen solely on validation; test comparisons are diagnostic.
    cm={};rm_meta={}
    for name in sorted({v['name'] for v in results}):
        idx=max((q for q,v in enumerate(results) if v['name']==name),key=lambda q:(results[q]['validation_auc'],-results[q]['validation_brier']));clf,ms=models[idx];cm[name]={'validation':score(yv>0,clf.predict_proba(xv[:,ms])[:,1]),'test':score(ys>0,clf.predict_proba(xs[:,ms])[:,1])}
    for name in sorted({v['name'] for v in regress}):
        idx=min((q for q,v in enumerate(regress) if v['name']==name),key=lambda q:regress[q]['validation_mae']);model=rm[idx];rm_meta[name]={'validation':reg_metrics(yv,model.predict(xv)),'test':reg_metrics(ys,model.predict(xs))}
    all_dates=sorted({q['issue'] for q in rows if q['issue']<=as_of});bound=[all_dates[0]]+cuts;raw=[sum(start<=q['issue'] and q['issue']<=as_of and (end is None or q['issue']<end) for q in rows) for start,end in zip(bound,cuts+[None])]
    # Legacy UI's three columns aggregate tuning and calibration into development validation.
    counts=[len(groups[0]),len(groups[1])+len(groups[2]),len(groups[3])];raw3=[raw[0],raw[1]+raw[2],raw[3]]
    meta=dict(schema=SCHEMA,features=FEATURES,seed=42,training_protocol='phase9-chronological',decision_threshold=float(threshold),split=dict(validation_start=str(cuts[0]),test_start=str(cuts[-1]),as_of=str(as_of),cohort_counts=raw3,settled_counts=counts,excluded_counts=[a-b for a,b in zip(raw3,counts)]),classification=cm,regression=rm_meta,selected_classifier=results[j]['name'],selected_regressor=regress[k]['name'],selected_calibrated_test=result['test'],selected_regression_test=result['regression_test'],interval_coverage=float(np.mean((ys>=pred+lo)&(ys<=pred+hi))),residual_bounds=[float(lo),float(hi)],data_hash=fingerprint(rows),trained_at=datetime.now(timezone.utc).isoformat(),versions=versions(),baselines={'always_majority_class':result['baseline_classifier'],'due_date_regression':result['baseline_regression']},validation_report=result)
    meta['calibration_bins']=[{'count':int(ms.sum()),'mean_probability':float(p[ms].mean()),'observed_fraction':float((ys[ms]>0).mean())} for q in range(5) if (ms:=((p>=q/5)&(p<((q+1)/5 if q<4 else 1.000001)))).any()]
    meta['global_shap']=global_shap(bundle,xs)
    return bundle,meta
