"""Reproducible offline evaluation; external CSV never modifies the live ledger."""
import argparse,csv,json,time,hashlib
from datetime import date
from pathlib import Path
from types import SimpleNamespace as N
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.main import Base,User
from app.finance import rows,Party,Invoice,Entry
from app.demo import seed_demo
from app.ml_core import prepare
from app.validation import benchmark

def external(path,as_of):
    parties={};invoices=[];entries=[];seen=set()
    with path.open(encoding='utf-8-sig',newline='') as f:
        for j,r in enumerate(csv.DictReader(f),1):
            if j>10000:raise ValueError('Maximum 10,000 rows; use a documented chronological sample.')
            ref=r['invoice_id'];customer=r['customer_id'];issue=date.fromisoformat(r['issue_date']);due=date.fromisoformat(r['due_date']);paid=date.fromisoformat(r['settlement_date']) if r['settlement_date'] else None;amount=int(r['amount_minor'])
            if ref in seen or not ref or not customer or amount<=0 or due<issue or issue>as_of or (paid and not issue<=paid<=as_of):raise ValueError(f'Invalid or duplicate row {j}')
            seen.add(ref);p=parties.setdefault(customer,N(id=len(parties)+1,kind='customer',name=customer));invoices.append(N(id=j,party_id=p.id,reference=ref,issue_date=issue,due_date=due,amount=amount))
            if paid:entries.append(N(invoice_id=j,direction='inflow',day=paid,amount=amount))
    return prepare(list(parties.values()),invoices,entries,as_of)

def main():
    p=argparse.ArgumentParser();p.add_argument('--csv',type=Path);p.add_argument('--source',help='Dataset provenance, license and currency');p.add_argument('--as-of',type=date.fromisoformat,default=date(2026,11,27));p.add_argument('--output',type=Path);a=p.parse_args()
    if a.csv:
        if not a.source:p.error('--source is required for external CSV')
        data=external(a.csv,a.as_of);provenance={'label':'External supplied dataset (provenance not independently verified)','source':a.source,'sha256':hashlib.sha256(a.csv.read_bytes()).hexdigest()}
    else:
        engine=create_engine('sqlite://');Base.metadata.create_all(engine)
        with Session(engine) as s:
            u=User(email='synthetic@example.test',password_hash='not-a-login');s.add(u);s.flush();b=seed_demo(s,u.id,end=a.as_of);s.flush();data=prepare(rows(s,Party,b.id),rows(s,Invoice,b.id),rows(s,Entry,b.id),a.as_of)
        provenance={'label':'Synthetic demo','seed':42}
    start=time.perf_counter();r=benchmark(data,a.as_of);r.update(provenance=provenance,runtime_seconds=round(time.perf_counter()-start,3));out=json.dumps(r,indent=2);print(out)
    if a.output:a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(out)
if __name__=='__main__':main()
