"""Local CPU timings on isolated synthetic ledger, not production throughput."""
import json,time,statistics,platform,argparse
from pathlib import Path
from datetime import date
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.main import Base,User
from app.demo import seed_demo
from app.finance import rows,Party,Invoice,Entry
from app.ml_core import prepare,infer
from app.validation import benchmark
from app.forecast_core import build_forecast
from app.advanced_core import report
from app.maintenance import health

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path);a=p.parse_args();d=date(2026,11,27);engine=create_engine('sqlite://');Base.metadata.create_all(engine)
    with Session(engine) as s:
        u=User(email='bench@example.test',password_hash='not-a-login');s.add(u);s.flush();b=seed_demo(s,u.id,end=d);s.flush();ps,inv,ent=(rows(s,k,b.id) for k in (Party,Invoice,Entry));data=prepare(ps,inv,ent,d);bundle,_=benchmark(data,d,return_bundle=True)
        tasks={'prepare':lambda:prepare(ps,inv,ent,d),'tuned_training':lambda:benchmark(data,d,return_bundle=True),'prediction':lambda:infer(bundle,data,d),'advanced_report':lambda:report(b,ps,inv,ent,d),'forecast_and_health':lambda:health(build_forecast(b,ps,inv,ent,d,30,bundle,1))};results={}
        for name,fn in tasks.items():
            timings=[]
            for _ in range(3):
                start=time.perf_counter();fn();timings.append(round((time.perf_counter()-start)*1000,2))
            results[name]={'runs_ms':timings,'median_ms':statistics.median(timings)}
        out={'platform':platform.platform(),'python':platform.python_version(),'scope':'In-process CPU wall clock, isolated synthetic fixture, not HTTP latency, PostgreSQL or concurrency','invoice_count':len(inv),'entry_count':len(ent),'results':results}
    text=json.dumps(out,indent=2);print(text)
    if a.output:a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(text)
if __name__=='__main__':main()
