from datetime import date,datetime,timezone
import io,joblib
from fastapi import APIRouter, HTTPException
from .shared import D,U
from .finance import access,rows,Party,Invoice,Entry
from .predictions import latest,load,snapshot,ModelVersion,view,persist_model
from .forecast_core import build_forecast
from .validation import benchmark
from .ml_core import InsufficientData,fingerprint,FEATURES,SCHEMA
import numpy as np
router=APIRouter(prefix='/api/v1/business/{business_id}/maintenance')

def health(f):
    cash=f['opening_balance']; reserve=f['reserve']; scenarios=f['scenarios']; out=[]
    for name in ('expected','stress'):
        points=scenarios[name]['points']
        for h in (7,15,30):
            p=points[:h]; low=min([cash]+[x['balance'] for x in p]);out.append(dict(scenario=name,horizon=h,minimum_cash=low,reserve_gap=max(0,reserve-low),funding_gap=max(0,-low),first_breach_day=0 if cash<reserve else next((i+1 for i,x in enumerate(p) if x['balance']<reserve),None)))
    expected=out[2]; stress=out[5]; scale=max(1,reserve,abs(cash))
    # Transparent heuristic, not learned default probability.
    components={'current_liquidity':round(40*max(0,min(1,1-max(0,reserve-cash)/scale)),2),'expected_reserve':round(40*max(0,1-expected['reserve_gap']/scale),2),'stress_reserve':round(20*max(0,1-stress['reserve_gap']/scale),2)}
    actions=[]
    if expected['reserve_gap']:actions.append({'priority':'high','message':'Review overdue collections and discretionary expenses; run constrained optimization.','amount':expected['reserve_gap']})
    if stress['reserve_gap']:actions.append({'priority':'warning','message':'Stress reserve shortfall: test payment deferrals and potential funding in Digital Twin.','amount':stress['reserve_gap']})
    if not actions:actions.append({'priority':'info','message':'No projected reserve shortfall under selected assumptions; continue reviewing collections.','amount':0})
    return dict(score=round(sum(components.values()),2),components=components,early_warnings=out,actions=actions,score_label='Heuristic liquidity resilience score, not default probability',warnings=f.get('warnings',[]))

@router.get('')
def maintenance(business_id:int,user:U,session:D):
    b=access(session,user,business_id);m=latest(session,business_id);bundle=None
    if m:
        try:bundle=load(m)
        except HTTPException as e:
            if e.status_code!=409:raise
    today=date.today()
    if b.opening_date>today:raise HTTPException(422,'Business opening date is in the future.')
    parties_list=rows(session,Party,business_id);invoices_list=rows(session,Invoice,business_id);entries_list=rows(session,Entry,business_id)
    from .ml_core import prepare
    try:data=prepare(parties_list,invoices_list,entries_list,today)
    except ValueError as e:raise HTTPException(422,str(e))
    f=build_forecast(b,parties_list,invoices_list,entries_list,today,30,bundle,m.id if bundle else None)
    drift={'status':'NO_COMPATIBLE_MODEL'}
    if bundle:
        if bundle.get('schema') == 'issue-time-v2-monetary':
            from .predictions import _business_v2_features
            from .features_v2 import apply_preprocessor
            open_ids = {str(r['id']) for r in data if r['outstanding'] > 0}
            feats_v2 = _business_v2_features(parties_list, invoices_list, entries_list, today, b.currency)
            current = apply_preprocessor(bundle['imputer'], bundle['scaler'], np.array([feats_v2[oid]['x'] for oid in open_ids if oid in feats_v2], dtype=float)) if open_ids else np.empty((0, len(bundle.get('feature_names', []))))
            feat_names = bundle.get('feature_names', [])
        else:
            current=np.array([r['x'] for r in data if r['outstanding']>0])
            feat_names = FEATURES
        ref=np.asarray(bundle.get('drift_reference',bundle['background']));metrics=[]
        if len(current)>=10 and len(ref)>=10 and current.shape[1] == ref.shape[1]:
            for i,name in enumerate(feat_names):
                edges=np.unique(np.quantile(ref[:,i],[.2,.4,.6,.8]));bins=np.r_[-np.inf,edges,np.inf];a=np.histogram(ref[:,i],bins)[0]+.5;c=np.histogram(current[:,i],bins)[0]+.5;a=a/a.sum();c=c/c.sum();psi=float(np.sum((c-a)*np.log(c/a)));metrics.append({'feature':name,'psi':psi,'flag':psi>=.25})
        drift=dict(status='OK' if metrics else 'INSUFFICIENT_DATA',model_version=m.id,data_changed=fingerprint(data)!=m.metrics.get('data_hash', fingerprint(data)),external_model=bool(m.metrics.get('external_dataset')),reference_count=len(ref),current_count=len(current),features=metrics,warning='PSI compares saved training reference (background sample for older models) to open invoices; cohort differences may explain shifts. Not proof of performance drift.')
    return {**health(f),'drift':drift,'as_of':str(today),'currency':b.currency,'dataset_label':f['dataset_label']}

@router.post('/benchmark')
def evaluate(business_id:int,user:U,session:D):
    b=access(session,user,business_id);data=snapshot(session,business_id)
    if len(data)>10000:raise HTTPException(422,'Maximum 10,000 invoices per benchmark.')
    try:r=benchmark(data,date.today())
    except InsufficientData as e:raise HTTPException(422,str(e))
    return {**r,'dataset_label':'Synthetic demo' if b.industry=='Wholesale (synthetic)' else 'Business-provided history; provenance unverified'}

@router.post('/train-candidate',status_code=201)
def train_candidate(business_id:int,user:U,session:D):
    # Explicit user action only; previous model versions remain stored.
    b=access(session,user,business_id,True);data=snapshot(session,business_id)
    if len(data)>10000:raise HTTPException(422,'Maximum 10,000 invoices per benchmark.')
    try:bundle,meta=benchmark(data,date.today(),return_bundle=True)
    except InsufficientData as e:raise HTTPException(422,str(e))
    meta['dataset_label']='Synthetic demo' if b.industry=='Wholesale (synthetic)' else 'Business-provided history (provenance not independently verified)'
    return view(persist_model(session,b,bundle,meta,activate=True))
