"""Run: python -m scripts.train_demo --output ../experiments/phase4-synthetic/metrics.json"""
import argparse,json
from datetime import date
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.main import Base,User
from app.finance import rows,Party,Invoice,Entry
from app.demo import seed_demo
from app.ml_core import prepare,train,infer,explain
import numpy as np

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--end',type=date.fromisoformat,default=date(2026,11,27));a=p.parse_args()
    engine=create_engine('sqlite://');Base.metadata.create_all(engine)
    with Session(engine) as s:
        u=User(email='synthetic@example.test',password_hash='not-a-login');s.add(u);s.flush();b=seed_demo(s,u.id,end=a.end);s.flush()
        data=prepare(rows(s,Party,b.id),rows(s,Invoice,b.id),rows(s,Entry,b.id),a.end);bundle,meta=train(data,a.end);pred=infer(bundle,data,a.end)
        meta['dataset_label']='Synthetic demo';meta['open_predictions']=len(pred);meta['first_prediction_example']=pred[0] if pred else None
        if pred:
            r=next(r for r in data if r['id']==pred[0]['invoice_id']);v,base,scale=explain(bundle,np.array([r['x']]));meta['example_shap']={'scale':scale,'base':float(base[0]),'contributions':dict(zip(meta['features'],map(float,v[0])))}
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(meta,indent=2));print(json.dumps({'classifier':meta['selected_classifier'],'regressor':meta['selected_regressor'],'split':meta['split'],'test':meta['selected_calibrated_test'],'regression':meta['selected_regression_test'],'coverage':meta['interval_coverage'],'open':len(pred)},indent=2))
if __name__=='__main__':main()
