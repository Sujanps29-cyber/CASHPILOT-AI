"""Deterministic, read-only financial analytics. Money is in integer minor units."""
from collections import defaultdict
from datetime import date
import math
import numpy as np
from sklearn.cluster import KMeans
from sklearn.ensemble import IsolationForest
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

SEED=42
FEATURES=['invoice_count','billed','outstanding_ratio','overdue_ratio','mean_days_past_due']

def segment(parties,invoices,entries,as_of):
    paid=defaultdict(int); by_party=defaultdict(list)
    for e in entries:
        if e.day<=as_of and e.invoice_id is not None: paid[e.invoice_id]+=e.amount
    for i in invoices:
        if i.issue_date<=as_of: by_party[i.party_id].append(i)
    customers=[]; excluded=0
    for p in sorted(parties,key=lambda p:p.id):
        if p.kind!='customer': continue
        inv=by_party[p.id]
        if not inv: excluded+=1; continue
        billed=sum(i.amount for i in inv)
        amounts=[max(0,i.amount-paid[i.id]) for i in inv]
        outstanding=sum(amounts); overdue=sum(a for i,a in zip(inv,amounts) if i.due_date<as_of)
        days=sum(a*max(0,(as_of-i.due_date).days) for i,a in zip(inv,amounts))/max(1,outstanding)
        customers.append(dict(id=p.id,name=p.name,invoice_count=len(inv),billed=billed,outstanding=outstanding,overdue=overdue,outstanding_ratio=outstanding/billed,overdue_ratio=overdue/billed,mean_days_past_due=days))
    result=dict(customers=customers,excluded_no_invoices=excluded,features=FEATURES,diagnostics=[],selected_k=None,clusters=[],seed=SEED)
    if len(customers)<3: return {**result,'status':'INSUFFICIENT_DATA'}
    raw=np.array([[c[f] for f in FEATURES] for c in customers],dtype=float); raw[:,:2]=np.log1p(raw[:,:2]); x=StandardScaler().fit_transform(raw)
    distinct=len(np.unique(x,axis=0)); models={}
    with threadpool_limits(limits=1):
        for k in range(1,min(8,len(x),distinct)+1):
            m=KMeans(n_clusters=k,random_state=SEED,n_init=20).fit(x); labels=m.labels_
            score=float(silhouette_score(x,labels,sample_size=min(2000,len(x)),random_state=SEED)) if 1<len(set(labels))<len(x) else None
            result['diagnostics'].append(dict(k=k,inertia=float(m.inertia_),silhouette=score));models[k]=m
    candidates=[d for d in result['diagnostics'] if d['silhouette'] is not None]
    if not candidates:return {**result,'status':'INSUFFICIENT_VARIATION'}
    k=max(candidates,key=lambda d:(d['silhouette'],-d['k']))['k'];labels=models[k].labels_
    # Stable ordering by mean overdue exposure, not arbitrary sklearn label.
    order=sorted(set(labels),key=lambda j:(np.mean([c['overdue_ratio'] for c,l in zip(customers,labels) if l==j]),int(j)))
    for rank,j in enumerate(order,1):
        group=[c for c,l in zip(customers,labels) if l==j]
        for c in group:c['cluster']=rank
        result['clusters'].append(dict(cluster=rank,count=len(group),mean_overdue_ratio=float(np.mean([c['overdue_ratio'] for c in group])),total_outstanding=sum(c['outstanding'] for c in group)))
    return {**result,'selected_k':k,'status':'OK'}

def anomalies(entries,as_of,contamination=.05):
    entries=sorted([e for e in entries if e.day<=as_of],key=lambda e:(e.day,e.id))
    result=dict(status='INSUFFICIENT_DATA',sample_count=len(entries),contamination=contamination,seed=SEED,flagged=[],features=['log_amount','direction','weekday','linked_invoice'])
    if len(entries)<20:return result
    x=np.array([[math.log1p(e.amount),int(e.direction=='inflow'),e.day.weekday(),int(e.invoice_id is not None)] for e in entries]);
    if len(np.unique(x,axis=0))<2:return {**result,'status':'INSUFFICIENT_VARIATION'}
    model=IsolationForest(n_estimators=150,contamination=contamination,random_state=SEED,n_jobs=1).fit(x)
    scores=model.decision_function(x); predictions=model.predict(x)
    for e,s,p in zip(entries,scores,predictions):
        if p==-1:result['flagged'].append(dict(id=e.id,reference=e.reference,day=e.day.isoformat(),amount=e.amount,direction=e.direction,category=e.category,score=float(s)))
    result['flagged'].sort(key=lambda r:(r['score'],r['id']))
    return {**result,'status':'OK'}

def report(b,parties,invoices,entries,as_of,contamination=.05):
    entries=[e for e in entries if e.day<=as_of]; invoices=[i for i in invoices if i.issue_date<=as_of]
    seg=segment(parties,invoices,entries,as_of); anomaly=anomalies(entries,as_of,contamination)
    cash=b.opening_balance+sum(e.amount if e.direction=='inflow' else -e.amount for e in entries)
    paid=defaultdict(int); kinds={p.id:p.kind for p in parties}
    for e in entries:
        if e.invoice_id is not None:paid[e.invoice_id]+=e.amount
    totals=dict(cash=cash,reserve=b.reserve,receivable=0,payable=0,overdue_receivable=0,overdue_payable=0)
    for i in invoices:
        key='receivable' if kinds[i.party_id]=='customer' else 'payable'; amount=max(0,i.amount-paid[i.id]);totals[key]+=amount
        if i.due_date<as_of:totals['overdue_'+key]+=amount
    alerts=[]
    def alert(code,severity,message,amount=None):alerts.append(dict(code=code,severity=severity,message=message,amount=amount))
    if cash<b.reserve:alert('RESERVE','critical','Actual cash is below the configured reserve.',b.reserve-cash)
    if totals['overdue_receivable']:alert('COLLECTION','warning','Overdue customer balances require follow-up.',totals['overdue_receivable'])
    if totals['overdue_payable']:alert('PAYABLE','warning','Overdue supplier balances require review.',totals['overdue_payable'])
    if anomaly['flagged']:alert('ANOMALY','review',f"{len(anomaly['flagged'])} unusual transactions require human review; not proof of fraud.")
    if seg['status']!='OK':alert('SEGMENT_DATA','info','More varied customer invoice history is needed for clustering.')
    return dict(as_of=as_of.isoformat(),business=b.name,currency=b.currency,totals=totals,segmentation=seg,anomalies=anomaly,alerts=alerts)
