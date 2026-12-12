"""Offline benchmark of user-supplied invoice export; no live ledger writes."""
import argparse, hashlib, json, time, sys
from pathlib import Path
from types import SimpleNamespace as N
import pandas as pd
from app.ml_core import prepare
from app.validation import benchmark

def run(path,currency,return_bundle=False,progress=None):
    emit=progress or (lambda message:None)
    emit("Reading and validating source CSV")
    raw=pd.read_csv(path,dtype={'cust_number':str,'business_code':str}); df=raw.drop_duplicates().copy()
    if df.duplicated(['business_code','doc_id']).any(): raise ValueError('Conflicting document keys')
    df=df[df.invoice_currency==currency].copy(); initial=len(df)
    df['issue']=pd.to_datetime(df.posting_date,format='%Y-%m-%d'); df['due']=pd.to_datetime(df.due_in_date.astype('int64').astype(str),format='%Y%m%d'); df['paid']=pd.to_datetime(df.clear_date)
    valid=(df.due>=df.issue)&(df.paid.isna()|(df.paid>=df.issue))&(df.total_open_amount>0)
    df=df[valid]; as_of=max(df.issue.max(),df.paid.max()).date(); parties={}; invoices=[]; entries=[]
    for j,r in enumerate(df.itertuples(),1):
        key=(r.business_code,r.cust_number); p=parties.setdefault(key,N(id=len(parties)+1,kind='customer',name=str(len(parties)+1)))
        amount=int(round(r.total_open_amount*100)); issue=r.issue.date(); due=r.due.date(); invoices.append(N(id=j,party_id=p.id,reference=str(j),issue_date=issue,due_date=due,amount=amount))
        if pd.notna(r.paid): entries.append(N(invoice_id=j,direction='inflow',day=r.paid.date(),amount=amount))
    start=time.perf_counter(); emit(f"Feature engineering: {len(invoices)} usable {currency} invoices"); data=prepare(list(parties.values()),invoices,entries,as_of,progress=emit)
    evaluated=benchmark(data,as_of,return_bundle=return_bundle,progress=emit)
    if return_bundle:bundle,meta=evaluated;result=meta["validation_report"]
    else:result=evaluated
    result.update(dataset=dict(source='User-supplied invoice export; origin and license unverified',sha256=hashlib.sha256(path.read_bytes()).hexdigest(),raw_rows=len(raw),exact_duplicates=len(raw)-len(raw.drop_duplicates()),currency=currency,currency_rows_after_dedup=initial,invalid_rows=initial-len(df),usable_rows=len(df),settled=len(entries),unsettled=len(df)-len(entries),customers=len(parties),issue_min=str(df.issue.min().date()),issue_max=str(df.issue.max().date()),assumptions='posting_date as issue date; clear_date as full settlement; total_open_amount as original invoice amount (unverified); no currency conversion'),runtime_seconds=round(time.perf_counter()-start,3))
    if return_bundle:
        meta.update(external_dataset=result["dataset"],validation_gate=result["validation_gate"],dataset_label=f"External {currency} invoice export (provenance unverified)")
        bundle["external_currency"]=currency
        return bundle,meta
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('csv',type=Path);p.add_argument('--currency',choices=['USD','CAD'],default='USD');p.add_argument('--output',type=Path,required=True);p.add_argument('--business-id',type=int,help='Stage a server-generated candidate for this matching-currency business; never activates automatically');a=p.parse_args()
    def progress(message):print(message,file=sys.stderr,flush=True)
    if a.business_id is not None:
        from sqlalchemy import create_engine,select
        from sqlalchemy.orm import Session
        from app.shared import Business,database_url
        from app.predictions import persist_model
        engine=create_engine(database_url())
        with Session(engine) as session:
            b=session.get(Business,a.business_id)
            if not b or b.currency!=a.currency: p.error('Business not found or currency mismatch; create a matching currency business first.')
        bundle,meta=run(a.csv,a.currency,return_bundle=True,progress=progress);r=meta['validation_report']
        with Session(engine) as session:
            b=session.scalar(select(Business).where(Business.id==a.business_id).with_for_update())
            if not b or b.currency!=a.currency:raise ValueError('Business missing or currency changed during training')
            m=persist_model(session,b,bundle,meta);r={**r,'staged_version':m.id,'business_id':b.id}
        engine.dispose();progress(f"Staged version {r['staged_version']} (not activated); development gate: {r['validation_gate']['passed']}")
    else:r=run(a.csv,a.currency,progress=progress)
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(r,indent=2));print(json.dumps({k:r[k] for k in ['dataset','counts','test','regression_test','baseline_classifier','baseline_regression','historical_delay_baseline','selected_classifier','selected_regressor','validation_gate']},indent=2));progress(f"Saved {a.output}")
if __name__=='__main__':main()
