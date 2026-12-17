"""Read-only cash forecast in minor currency units. Expected receipts are not cash guarantees."""
from collections import OrderedDict, defaultdict
from copy import deepcopy
from datetime import timedelta,date
import hashlib,math,warnings
from threading import Lock
import numpy as np
from xgboost import XGBRegressor
from statsmodels.tsa.arima.model import ARIMA
from .collection import remaining_profile
from .ml_core import prepare,infer
from .features_v2 import SCHEMA_V2_MONETARY

METHODS=('Seasonal naive','Moving average','ARIMA','XGBoost')
_STREAM_CACHE: OrderedDict[tuple[str, int, int], tuple[np.ndarray, dict]] = OrderedDict()
_STREAM_CACHE_LOCK = Lock()
_MAX_STREAM_CACHE = 64

def predict_series(history,h,method):
    a=np.asarray(history,dtype=float); scale=max(1,float(np.mean(a)))
    if method=='Seasonal naive': return np.resize(a[-7:],h).clip(0)
    if method=='Moving average': return np.full(h,max(0,float(a[-28:].mean())))
    if method=='ARIMA':
        if np.ptp(a)==0:return np.full(h,a[-1])
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            pred=np.asarray(ARIMA(a/scale,order=(1,0,1)).fit().forecast(h))*scale
        if not np.isfinite(pred).all():raise ValueError('Nonfinite ARIMA forecast')
        return pred.clip(0)
    if method!='XGBoost':raise ValueError('Unknown forecasting method')
    def feat(v):return [v[-1],v[-7],v[-14],np.mean(v[-7:]),np.mean(v[-28:])]
    norm=list(a/scale); x=[feat(norm[:i]) for i in range(28,len(norm))]
    m=XGBRegressor(n_estimators=50,max_depth=2,learning_rate=.08,n_jobs=1,random_state=42)
    m.fit(np.array(x),np.array(norm[28:])); out=[]
    for _ in range(h):
        v=max(0,float(m.predict(np.array([feat(norm)]))[0]));norm.append(v);out.append(v*scale)
    return np.asarray(out)


def fit_stream(a,h):
    """Three nonoverlapping 7-day rolling validation blocks, final 7 days untouched until selection."""
    a=np.asarray(a,dtype=float)
    if len(a)<70:
        return np.full(h,float(a.mean()) if len(a) else 0),{'selected':'Short-history mean (unvalidated)','history_days':len(a),'warning':'Need 70 calendar days for model comparison.','models':{},'residual_q10':None,'residual_q90':None}
    cache_key=(hashlib.sha256(a.tobytes()).hexdigest(),len(a),int(h))
    with _STREAM_CACHE_LOCK:
        cached=_STREAM_CACHE.get(cache_key)
        if cached is not None:
            _STREAM_CACHE.move_to_end(cache_key)
            return cached[0].copy(),deepcopy(cached[1])
    scores={};residuals={}
    for name in METHODS:
        try:
            errors=[]
            for end in (len(a)-28,len(a)-21,len(a)-14):
                errors.extend(a[end:end+7]-predict_series(a[:end],7,name))
            err=np.array(errors);residuals[name]=err
            scores[name]={'validation_mae':float(np.abs(err).mean()),'validation_rmse':float(np.sqrt(np.mean(err**2)))}
        except (ValueError,RuntimeError,ArithmeticError,np.linalg.LinAlgError) as e:scores[name]={'error':str(e)}
    selected=min(residuals,key=lambda name:scores[name]['validation_mae'])
    for name in residuals:
        try:
            err=a[-7:]-predict_series(a[:-7],7,name)
            scores[name].update(test_mae=float(np.abs(err).mean()),test_rmse=float(np.sqrt(np.mean(err**2))))
        except (ValueError,RuntimeError,ArithmeticError,np.linalg.LinAlgError) as e:scores[name]['test_error']=str(e)
    lo,hi=np.quantile(residuals[selected],[.1,.9]);pred=predict_series(a,h,selected)
    meta={'selected':selected,'history_days':len(a),'models':scores,'residual_q10':float(lo),'residual_q90':float(hi),'validation_days':21,'test_days':7}
    with _STREAM_CACHE_LOCK:
        _STREAM_CACHE[cache_key]=(pred.copy(),deepcopy(meta))
        _STREAM_CACHE.move_to_end(cache_key)
        while len(_STREAM_CACHE)>_MAX_STREAM_CACHE:
            _STREAM_CACHE.popitem(last=False)
    return pred,meta


def spread(amount,weights,h):
    """Allocate rounded minor units deterministically without exceeding the total expected receipt."""
    out=[0]*h; cumulative=0.; prior=0
    for d,w in sorted(weights.items()):
        cumulative+=amount*w; nxt=min(amount,round(cumulative)); v=max(0,nxt-prior);prior=nxt
        if 1<=d<=h:out[d-1]+=v
    return out


def build_forecast(b,parties,invoices,entries,as_of,h,bundle=None,model_version=None):
    hist_start=max(b.opening_date,as_of-timedelta(days=364));n=max(0,(as_of-hist_start).days+1)
    a={k:[0]*n for k in ('inflow','outflow')};balance=b.opening_balance;carry=b.opening_balance;actual_daily=[0]*n;paid=defaultdict(int); warnings_out=[]
    for e in entries:
        if e.day>as_of:continue
        movement=e.amount if e.direction=='inflow' else -e.amount
        balance+=movement
        if e.day<hist_start:carry+=movement
        else:actual_daily[(e.day-hist_start).days]+=movement
        if e.invoice_id is not None:paid[e.invoice_id]+=e.amount
        elif hist_start<=e.day:a[e.direction][(e.day-hist_start).days]+=e.amount
    historical=[]
    for j,movement in enumerate(actual_daily):
        carry+=movement;historical.append({'date':str(hist_start+timedelta(days=j)),'balance':carry,'operating_inflow':a['inflow'][j],'operating_outflow':a['outflow'][j]})
    pin,mi=fit_stream(a['inflow'],h);pout,mo=fit_stream(a['outflow'],h)
    if n<70:warnings_out.append('Limited history: operating flows use an unvalidated mean, not a reliable statistical forecast.')
    if not any(a['inflow']):warnings_out.append('No standalone inflows in history; future sales invoices are not projected.')
    if not any(a['outflow']):warnings_out.append('No standalone outflows in history; unknown future expenses are not included.')
    if bundle is None:warnings_out.append('No compatible trained ML model: expected receipts use contractual dates and conservative collection assumptions.')
    if bundle and bundle.get('external_currency'):
        if bundle['external_currency']!=b.currency:raise ValueError('External model currency mismatch')
        warnings_out.append('External invoice model: matching currency only, transfer to this business not independently validated. Local ledger remains the forecast basis.')
    data=prepare(parties,invoices,entries,as_of)
    if bundle and bundle.get('schema') == SCHEMA_V2_MONETARY:
        from .predictions import _infer_v2
        pred={p['invoice_id']:p for p in _infer_v2(bundle,parties,invoices,entries,as_of,b.currency)}
    else:
        pred={p['invoice_id']:p for p in infer(bundle,data,as_of)} if bundle else {}
    party_kind={p.id:p.kind for p in parties};obligations=[0]*h;total_payable=0
    for i in invoices:
        if i.issue_date>as_of or party_kind[i.party_id]!='supplier':continue
        amount=max(0,i.amount-paid[i.id]);total_payable+=amount;d=max(1,(i.due_date-as_of).days)
        if d<=h:obligations[d-1]+=amount
    scenarios={};collection=[]
    open_rows=[r for r in data if r['outstanding']>0]
    profile_cache={}
    def cached_profile(r):
        age=max(0,(as_of-r['issue']).days)
        overdue=max(0,(as_of-r['due']).days)
        tier=2 if overdue>=90 else 1 if overdue>=30 else 0
        key=(age,tier) if r['issue']<=as_of else (age,tier,r['id'])
        if key not in profile_cache:
            profile_cache[key]=remaining_profile(r,data,as_of)
        return profile_cache[key]
    for name in ('baseline','expected','optimistic','stress'):
        receipts=[0]*h
        for r in open_rows:
            p=pred.get(r['id']) if name!='baseline' else None
            if (p and p['collection_method']!='issue_time_model') or (not p and r['due']<=as_of):
                weights,method,sample=cached_profile(r)
            else:
                # Non-expired issue-time estimates use residual window; contractual fallback uses a 7-day spread.
                center=max(1,(date.fromisoformat(p['expected_date'])-as_of).days) if p else max(1,(r['due']-as_of).days)
                lo=max(1,(date.fromisoformat(p['window_start'])-as_of).days) if p else center
                hi=max(lo,center,(date.fromisoformat(p['window_end'])-as_of).days) if p else center+6
                weights={d:.8/(hi-lo+1) for d in range(lo,hi+1)};method='issue_time_window' if p else 'contractual_window';sample=None
            if name in ('optimistic','stress'):
                modified=defaultdict(float)
                for d,w in weights.items():modified[max(1,d-7) if name=='optimistic' else d+14]+=w*(1.2 if name=='optimistic' else .5)
                total=sum(modified.values());weights={d:w/max(1,total) for d,w in modified.items()}
            alloc=spread(r['outstanding'],weights,h)
            for idx_d,val_d in enumerate(alloc):
                if val_d:receipts[idx_d]+=val_d
            if name=='expected':collection.append({'invoice_id':r['id'],'reference':r['reference'],'outstanding':r['outstanding'],'method':method,'cohort_size':sample,'expected_in_horizon':sum(alloc),'unallocated':r['outstanding']-sum(alloc),'schedule':[{'day':d+1,'amount':v} for d,v in enumerate(alloc) if v]})
        points=[];cash=balance
        for j in range(h):
            op_in=max(0,round(pin[j]*(1.1 if name=='optimistic' else .8 if name=='stress' else 1)))
            op_out=max(0,round(pout[j]*(.95 if name=='optimistic' else 1.2 if name=='stress' else 1)))
            cash+=op_in+receipts[j]-op_out-obligations[j]
            points.append({'date':str(as_of+timedelta(days=j+1)),'operating_inflow':op_in,'invoice_inflow':receipts[j],'operating_outflow':op_out,'supplier_outflow':obligations[j],'balance':cash})
        mincash=min([balance]+[p['balance'] for p in points]);first=next((p['date'] for p in points if p['balance']<b.reserve),None)
        scenarios[name]={'points':points,'closing_balance':cash,'minimum_balance':mincash,'first_reserve_breach':first,'reserve_breach_days':sum(p['balance']<b.reserve for p in points),'funding_gap':max(0,b.reserve-mincash),'invoice_receipts':sum(receipts)}
    if any(c['method']=='conservative_policy' for c in collection):warnings_out.append('Some expired estimates have too few matured comparison invoices; age-tier recovery assumptions are used, not learned probabilities.')
    warnings_out.append('Nonexpired invoice windows allocate 80% of outstanding balance uniformly over the estimated dates; this is a policy assumption, not a calibrated collection probability.')
    warnings_out.append('Scenario range is sensitivity analysis, not a calibrated cash-balance prediction interval. Future unissued invoices, unknown expenses and financing are omitted.')
    return {'dataset_label':'Synthetic demo' if getattr(b,'industry',None)=='Wholesale (synthetic)' else 'Business-provided history (provenance not independently verified)','as_of':str(as_of),'horizon':h,'currency':b.currency,'opening_balance':balance,'reserve':b.reserve,'model_version':model_version,'models':{'inflow':mi,'outflow':mo},'scenarios':scenarios,'collection':collection,'total_receivable':sum(c['outstanding'] for c in collection),'total_payable':total_payable,'payable_in_horizon':sum(obligations),'warnings':warnings_out,'history':historical}
