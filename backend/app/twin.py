"""Scenario snapshots are separate from the ledger; baseline and shock share one forecast."""
from collections import defaultdict
from datetime import date, timedelta, datetime, timezone
from dataclasses import replace
from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, String, JSON, DateTime
from sqlalchemy.orm import Mapped, mapped_column
from .shared import Base,U,D
from .finance import access,rows,get,commit,Party,Invoice,Entry
from .predictions import latest,load
from .forecast_core import build_forecast
from .optimization_core import Obligation,compare

router=APIRouter(prefix='/api/v1/business/{business_id}/twin')
class Snapshot(Base):
    __tablename__='twin_scenarios'
    id:Mapped[int]=mapped_column(primary_key=True)
    business_id:Mapped[int]=mapped_column(ForeignKey('businesses.id',ondelete='CASCADE'),index=True)
    name:Mapped[str]=mapped_column(String(100))
    created:Mapped[datetime]=mapped_column(DateTime(timezone=True))
    result:Mapped[dict]=mapped_column(JSON)
class Assumptions(BaseModel):
    horizon:Literal[7,14,30,60,90]=30
    receipt_percent:int=Field(default=50,ge=0,le=100)
    collection_recovery_percent:int=Field(default=100,ge=0,le=100)
    collection_delay:int=Field(default=0,ge=0,le=90)
    revenue_change:int=Field(default=0,ge=-100,le=100)
    expense_change:int=Field(default=0,ge=-100,le=200)
    emergency_cost:int=Field(default=0,ge=0,le=10**12)
    emergency_day:int=Field(default=1,ge=1,le=90)
    opening_override:int|None=Field(default=None,ge=0,le=10**12)
    reserve_override:int|None=Field(default=None,ge=0,le=10**12)
    supplier_deadline_shift:int=Field(default=0,ge=-30,le=30)
    major_delay:int=Field(default=0,ge=0,le=90)
    discounts_enabled:bool=True
class Simulate(Assumptions):
    save_name:str|None=Field(default=None,min_length=1,max_length=100)
class Rename(BaseModel):
    name:str=Field(min_length=1,max_length=100)

def simulate_core(f,items,a):
    h=a.horizon; raw=f['scenarios']['expected']['points']; start=f['opening_balance']; reserve=f['reserve']
    exposure=defaultdict(int)
    for c in f['collection']:exposure[c.get('customer_id',c['invoice_id'])]+=c['outstanding']
    major_id=max(exposure,key=exposure.get,default=None)
    major=next((c for c in f['collection'] if c.get('customer_id',c['invoice_id'])==major_id),None)
    def plan(shock):
        x=a if shock else Assumptions(horizon=h,receipt_percent=a.receipt_percent)
        opening=start if x.opening_override is None else x.opening_override
        target=reserve if x.reserve_override is None else x.reserve_override
        collections=[0]*h
        for c in f['collection']:
            delay=x.collection_delay+(x.major_delay if major and c.get('customer_id',c['invoice_id'])==major_id else 0)
            for p in c['schedule']:
                d=p['day']+delay
                if d<=h:collections[d-1]+=p['amount']*x.collection_recovery_percent//100
        net=[]; ledger=[]
        for j,p in enumerate(raw):
            # revenue change affects standalone operating receipts only, not existing invoice principal.
            op=p['operating_inflow']*(100+x.revenue_change)//100
            receipts=(op+collections[j])*x.receipt_percent//100
            expense=p['operating_outflow']*(100+x.expense_change)//100+(x.emergency_cost if j+1==x.emergency_day else 0)
            net.append(receipts-expense);ledger.append(dict(day=j+1,assumed_receipts=receipts,operating_cost=expense,invoice_receipts_before_haircut=collections[j]))
        adjusted=[replace(i,due=i.due+x.supplier_deadline_shift,discount_bps=i.discount_bps if x.discounts_enabled else 0,discount_day=min(i.discount_day,i.due+x.supplier_deadline_shift)) for i in items]
        eligible=[i for i in adjusted if i.due<=h];outside=[dict(reference=i.reference,amount=i.amount,due_day=i.due) for i in adjusted if i.due>h]
        if len(eligible)*h>18000:raise ValueError('Too many invoice-day combinations; choose a shorter horizon')
        results=compare(opening,target,net,eligible)
        # Contractual due-date forecast before optimization; diagnostic even if negative.
        payments=[0]*h
        for i in eligible:payments[max(1,i.due)-1]+=i.amount
        cash=opening;trajectory=[]
        for j,n in enumerate(net):
            cash+=n-payments[j];trajectory.append(dict(day=j+1,balance=cash,supplier_payment=payments[j],**{k:v for k,v in ledger[j].items() if k!='day'}))
        low=min([opening]+[p['balance'] for p in trajectory]);first=next((p['day'] for p in trajectory if p['balance']<target),None)
        return dict(opening=opening,reserve=target,forecast=trajectory,minimum_balance=low,closing_balance=cash,first_reserve_breach=first,reserve_gap=max(0,target-low),funding_gap=max(0,-low),collection_before_haircut=sum(collections),assumed_receipts=sum(p['assumed_receipts'] for p in ledger),eligible_total=sum(i.amount for i in eligible),outside_horizon=outside,results=results)
    return dict(as_of=f['as_of'],currency=f['currency'],dataset_label=f['dataset_label'],model_version=f.get('model_version'),assumptions=a.model_dump(),major_customer=major.get('customer_name',major['reference']) if major else None,baseline=plan(False),scenario=plan(True),warnings=f['warnings']+['Baseline and scenario use the same receipt haircut. Revenue change affects standalone receipts only. Major delay targets all open invoices of the customer with the largest outstanding exposure. Collection recovery reduction applies only to existing forecast receipts. Deadline shifts are hypothetical; no contractual or ledger changes. Due-date forecast uses principal only; optimized schedules include contractual fees and discounts.'])

@router.post('/simulate')
def simulate(business_id:int,data:Simulate,user:U,session:D):
    b=access(session,user,business_id,bool(data.save_name))
    if b.opening_date>date.today():raise HTTPException(422,'Business opening date is in the future.')
    if data.emergency_cost and data.emergency_day>data.horizon:raise HTTPException(422,'Emergency day must be within horizon')
    m=latest(session,business_id);bundle=None
    if m:
        try:bundle=load(m)
        except HTTPException as e:
            if e.status_code!=409:raise
    parties_list=rows(session,Party,business_id);invoices=rows(session,Invoice,business_id);entries=rows(session,Entry,business_id)
    today=date.today()
    try:f=build_forecast(b,parties_list,invoices,entries,today,data.horizon,bundle,m.id if bundle else None)
    except ValueError as e:raise HTTPException(422,str(e))
    ps={p.id:p for p in parties_list};paid=defaultdict(int)
    for e in entries:
        if e.invoice_id is not None and e.day<=today:paid[e.invoice_id]+=e.amount
    by_id={i.id:i for i in invoices}
    for c in f['collection']:
        p=ps[by_id[c['invoice_id']].party_id];c.update(customer_id=p.id,customer_name=p.name)
    items=[]
    for i in invoices:
        p=ps[i.party_id];amount=i.amount-paid[i.id]
        if p.kind=='supplier' and amount>0 and i.issue_date<=today:
            items.append(Obligation(i.id,i.reference,p.name,amount,(i.due_date-today).days,p.priority,i.late_bps,i.discount_bps,(i.discount_deadline-today).days if i.discount_deadline else 0))
    try:result=simulate_core(f,items,Assumptions(**data.model_dump(exclude={'save_name'})))
    except ValueError as e:raise HTTPException(422,str(e))
    if data.save_name:
        name=data.save_name.strip()
        if not name:raise HTTPException(422,'Scenario name cannot be blank')
        s=Snapshot(business_id=business_id,name=name,created=datetime.now(timezone.utc),result=result);session.add(s);session.flush();sid=s.id;commit(session);return {**result,'saved_id':sid}
    return result
@router.get('/scenarios')
def list_scenarios(business_id:int,user:U,session:D):
    access(session,user,business_id);return [dict(id=s.id,name=s.name,created=s.created) for s in rows(session,Snapshot,business_id)]
@router.get('/scenarios/{id}')
def read_scenario(business_id:int,id:int,user:U,session:D):
    access(session,user,business_id);s=get(session,Snapshot,business_id,id);return {**s.result,'saved_id':s.id,'name':s.name}
@router.patch('/scenarios/{id}')
def rename_scenario(business_id:int,id:int,data:Rename,user:U,session:D):
    access(session,user,business_id,True);s=get(session,Snapshot,business_id,id);name=data.name.strip()
    if not name:raise HTTPException(422,'Scenario name cannot be blank')
    s.name=name;commit(session);return {'ok':True}
@router.delete('/scenarios/{id}',status_code=204)
def delete_scenario(business_id:int,id:int,user:U,session:D):
    access(session,user,business_id,True);session.delete(get(session,Snapshot,business_id,id));commit(session)
