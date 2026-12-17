from datetime import date
from collections import defaultdict
from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel,Field
from .shared import U,D
from .finance import access,rows,Party,Invoice,Entry,get,commit
from .predictions import latest,load
from .forecast_core import build_forecast
from .optimization_core import Obligation,compare
router=APIRouter(prefix='/api/v1/business/{business_id}/optimization')
class Terms(BaseModel):
    late_bps:int=Field(default=0,ge=0,le=1000)
    discount_bps:int=Field(default=0,ge=0,le=10000)
    discount_deadline:date|None=None
class Run(BaseModel):
    horizon:Literal[7,14,30,60,90]=30
    scenario:Literal['baseline','expected','optimistic','stress']='expected'
    receipt_percent:int=Field(default=50,ge=0,le=100)
    opening_override:int|None=Field(default=None,ge=0,le=10**12)
    emergency_cost:int=Field(default=0,ge=0,le=10**12)
@router.patch('/terms/{invoice_id}')
def terms(business_id:int,invoice_id:int,data:Terms,user:U,session:D):
    access(session,user,business_id,True);i=get(session,Invoice,business_id,invoice_id);p=get(session,Party,business_id,i.party_id)
    if p.kind!='supplier':raise HTTPException(422,'Only supplier invoices have optimization terms')
    if data.discount_bps and (data.discount_deadline is None or not i.issue_date<=data.discount_deadline<=i.due_date):raise HTTPException(422,'Discount deadline must be within invoice issue and due dates')
    for k,v in data.model_dump().items():setattr(i,k,v)
    commit(session);return {'ok':True}
@router.post('/run')
def run(business_id:int,data:Run,user:U,session:D):
    b=access(session,user,business_id);today=date.today()
    if b.opening_date>today:raise HTTPException(422,'Business opening date is in the future.')
    m=latest(session,business_id);bundle=None
    if m:
        try:bundle=load(m)
        except HTTPException as e:
            if e.status_code!=409:raise
    parties_list=rows(session,Party,business_id);invoices_list=rows(session,Invoice,business_id);entries_list=rows(session,Entry,business_id)
    try:f=build_forecast(b,parties_list,invoices_list,entries_list,today,data.horizon,bundle,m.id if bundle else None)
    except ValueError as e:raise HTTPException(422,str(e))
    ps={p.id:p for p in parties_list};paid=defaultdict(int)
    for e in entries_list:
        if e.invoice_id is not None and e.day<=today:paid[e.invoice_id]+=e.amount
    items=[];outside=[]
    for i in invoices_list:
        p=ps[i.party_id];a=i.amount-paid[i.id];due=(i.due_date-today).days;deadline=(i.discount_deadline-today).days if i.discount_deadline else 0
        if p.kind!='supplier' or a<=0:continue
        if i.issue_date>today or due>data.horizon:
            outside.append(dict(reference=i.reference,amount=a,due_date=str(i.due_date)));continue
        items.append(Obligation(i.id,i.reference,p.name,a,due,p.priority,i.late_bps,i.discount_bps,deadline))
    if len(items)*data.horizon>18000:raise HTTPException(422,'Too many invoice-day combinations; choose shorter horizon')
    opening=f['opening_balance'] if data.opening_override is None else data.opening_override
    points=f['scenarios'][data.scenario]['points'];net=[(p['operating_inflow']+p['invoice_inflow'])*data.receipt_percent//100-p['operating_outflow']-(data.emergency_cost if j==0 else 0) for j,p in enumerate(points)]
    return dict(model_version=f.get('model_version'),as_of=f['as_of'],currency=f['currency'],dataset_label=f['dataset_label'],horizon=data.horizon,scenario=data.scenario,opening=opening,reserve=f['reserve'],receipt_percent=data.receipt_percent,emergency_cost=data.emergency_cost,opening_override=data.opening_override,net=net,obligation_count=len(items),obligation_total=sum(i.amount for i in items),outside_horizon=outside,results=compare(opening,f['reserve'],net,items),warning='Hypothetical daily cash feasibility under assumed receipts; not actual available cash. Verify realized funds before any payment. No ledger changes.')
