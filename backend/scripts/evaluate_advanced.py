"""Reproducible controlled synthetic experiment; run from backend with python -m scripts.evaluate_advanced."""
import json
from datetime import date,timedelta
from types import SimpleNamespace as S
import numpy as np
from sklearn.metrics import adjusted_rand_score,precision_score,recall_score,f1_score
from app.advanced_core import segment,anomalies

def evaluate():
    rng=np.random.default_rng(42);d=date(2026,1,1);p=[];inv=[];entries=[];truth=[]
    for n in range(60):
        group=n//20;truth.append(group);p.append(S(id=n,kind='customer',name=f'C{n}'))
        for j in range([3,8,15][group]):
            id=len(inv);amount=int(rng.integers(900,1100))*[1,5,20][group];inv.append(S(id=id,party_id=n,amount=amount,issue_date=d-timedelta(days=90),due_date=d-timedelta(days=[1,20,60][group])))
            paid=int(amount*[1,.7,.05][group]);entries.append(S(invoice_id=id,amount=paid,day=d))
    r=segment(p,inv,entries,d);labels=[c['cluster'] for c in r['customers']]
    tx=[S(id=n,reference=f'T{n}',day=d-timedelta(days=n%30),amount=int(rng.integers(900,1100)) if n<190 else int(rng.integers(1000000,2000000)),direction='inflow' if n<190 else 'outflow',invoice_id=None,category='synthetic') for n in range(200)]
    a=anomalies(tx,d,.05); flagged={x['id'] for x in a['flagged']};y=[int(n>=190) for n in range(200)];pred=[int(n in flagged) for n in range(200)]
    return dict(seed=42,scope='Controlled synthetic in-sample evaluation; deliberately separated groups and injected amount anomalies, not real-world accuracy',selected_k=r['selected_k'],diagnostics=r['diagnostics'],adjusted_rand_index=float(adjusted_rand_score(truth,labels)),anomaly=dict(n=200,injected=10,flagged=len(flagged),precision=float(precision_score(y,pred,zero_division=0)),recall=float(recall_score(y,pred,zero_division=0)),f1=float(f1_score(y,pred,zero_division=0))))
if __name__=='__main__':print(json.dumps(evaluate(),indent=2))
