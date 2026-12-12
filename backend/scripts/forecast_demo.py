"""Reproduce Phase 5 synthetic forecast; run from backend: python -m scripts.forecast_demo --output ../experiments/phase5-synthetic/forecast.json"""
import argparse,json
from datetime import date
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.main import Base,User
from app.finance import rows,Party,Invoice,Entry
from app.demo import seed_demo
from app.ml_core import prepare,train
from app.forecast_core import build_forecast

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--end',type=date.fromisoformat,default=date(2026,11,28));a=p.parse_args()
    engine=create_engine('sqlite://');Base.metadata.create_all(engine)
    with Session(engine) as s:
        u=User(email='synthetic@example.test',password_hash='not-a-login');s.add(u);s.flush();b=seed_demo(s,u.id,end=a.end);s.flush();ps,iv,en=(rows(s,k,b.id) for k in (Party,Invoice,Entry));bundle,meta=train(prepare(ps,iv,en,a.end),a.end);f=build_forecast(b,ps,iv,en,a.end,30,bundle,1)
    f['dataset_label']='Synthetic demo; seed 42; no future actuals available';a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(f,indent=2));print(json.dumps({'models':f['models'],'opening_balance':f['opening_balance'],'total_receivable':f['total_receivable'],'scenarios':{k:{a:b for a,b in v.items() if a!='points'} for k,v in f['scenarios'].items()}},indent=2))
if __name__=='__main__':main()
