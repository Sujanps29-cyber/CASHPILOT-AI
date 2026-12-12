from datetime import date
from collections import defaultdict
from typing import Literal
import csv, io
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field, model_validator, ValidationError
from sqlalchemy import String, BigInteger, Date, ForeignKey, UniqueConstraint, select, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column
from .shared import Base, Business, Member, D, U

router=APIRouter(prefix='/api/v1/business/{business_id}')
class Party(Base):
    __tablename__='parties'
    __table_args__=(UniqueConstraint('business_id','kind','name'),)
    id:Mapped[int]=mapped_column(primary_key=True)
    business_id:Mapped[int]=mapped_column(ForeignKey('businesses.id'),index=True)
    kind:Mapped[str]=mapped_column(String(10))
    name:Mapped[str]=mapped_column(String(120))
    terms:Mapped[int]
    priority:Mapped[int]
class Invoice(Base):
    __tablename__='invoices'
    __table_args__=(UniqueConstraint('business_id','reference'),CheckConstraint('amount > 0'),CheckConstraint('due_date >= issue_date'))
    id:Mapped[int]=mapped_column(primary_key=True)
    business_id:Mapped[int]=mapped_column(ForeignKey('businesses.id'),index=True)
    party_id:Mapped[int]=mapped_column(ForeignKey('parties.id'))
    reference:Mapped[str]=mapped_column(String(100))
    amount:Mapped[int]=mapped_column(BigInteger)
    issue_date:Mapped[date]=mapped_column(Date)
    due_date:Mapped[date]=mapped_column(Date)
    late_bps:Mapped[int]=mapped_column(default=0,server_default="0")
    discount_bps:Mapped[int]=mapped_column(default=0,server_default="0")
    discount_deadline:Mapped[date|None]=mapped_column(Date,nullable=True)
class Entry(Base):
    __tablename__='transactions'
    __table_args__=(UniqueConstraint('business_id','reference'),CheckConstraint('amount > 0'))
    id:Mapped[int]=mapped_column(primary_key=True)
    business_id:Mapped[int]=mapped_column(ForeignKey('businesses.id'),index=True)
    reference:Mapped[str]=mapped_column(String(100))
    direction:Mapped[str]=mapped_column(String(10))
    amount:Mapped[int]=mapped_column(BigInteger)
    day:Mapped[date]=mapped_column(Date)
    category:Mapped[str]=mapped_column(String(100))
    invoice_id:Mapped[int|None]=mapped_column(ForeignKey('invoices.id'),nullable=True,index=True)
class PartyInput(BaseModel):
    kind:Literal['customer','supplier']
    name:str=Field(min_length=1,max_length=120)
    terms:int=Field(ge=0,le=365,default=30)
    priority:int=Field(ge=1,le=5,default=3)
class InvoiceInput(BaseModel):
    party_id:int
    reference:str=Field(min_length=1,max_length=100)
    amount:int=Field(gt=0,le=10**15)
    issue_date:date
    due_date:date
    @model_validator(mode='after')
    def dates(self):
        if self.due_date<self.issue_date: raise ValueError('Due date precedes issue date')
        return self
class EntryInput(BaseModel):
    reference:str=Field(min_length=1,max_length=100)
    direction:Literal['inflow','outflow']
    amount:int=Field(gt=0,le=10**15)
    day:date
    category:str=Field(min_length=1,max_length=100)
class PaymentInput(BaseModel):
    reference:str=Field(min_length=1,max_length=100)
    amount:int=Field(gt=0,le=10**15)
    day:date
class CSVInput(BaseModel):
    text:str=Field(max_length=1000000)
def access(session,user,bid,lock=False):
    q=select(Business).join(Member).where(Business.id==bid,Member.user_id==user.id)
    if lock:q=q.with_for_update(of=Business)
    b=session.scalar(q)
    if b is None:raise HTTPException(404,'Business not found')
    return b
def rows(session,cls,bid):return session.scalars(select(cls).where(cls.business_id==bid).order_by(cls.id)).all()
def get(session,cls,bid,id):
    obj=session.scalar(select(cls).where(cls.business_id==bid,cls.id==id))
    if obj is None:raise HTTPException(404,'Record not found')
    return obj
def dump(obj):return {c.name:getattr(obj,c.name) for c in obj.__table__.columns}
def commit(session):
    from sqlalchemy.exc import IntegrityError
    try:session.commit()
    except IntegrityError:session.rollback();raise HTTPException(409,'Duplicate reference or linked record conflict')
def validate_day(b,day):
    if day<b.opening_date or day>date.today():raise HTTPException(422,'Transaction date must be between opening date and today')
def invoice_view(i,paid_by_invoice,parties):
    paid=paid_by_invoice[i.id]
    outstanding=i.amount-paid
    return {**dump(i),'kind':parties[i.party_id].kind,'party_name':parties[i.party_id].name,'paid':paid,'outstanding':outstanding,'status':'paid' if not outstanding else 'overdue' if i.due_date<date.today() else 'partial' if paid else 'pending'}
@router.get('/finance')
def finance(business_id:int,user:U,session:D):
    b=access(session,user,business_id,True); p=rows(session,Party,business_id); e=rows(session,Entry,business_id)
    paid=defaultdict(int)
    for x in e:
        if x.invoice_id is not None:paid[x.invoice_id]+=x.amount
    parties={x.id:x for x in p}; inv=[invoice_view(i,paid,parties) for i in rows(session,Invoice,business_id)]
    inflow=sum(x.amount for x in e if x.direction=='inflow');outflow=sum(x.amount for x in e if x.direction=='outflow')
    return {'parties':[dump(x) for x in p],'invoices':inv,'transactions':[dump(x) for x in e],'metrics':{'balance':b.opening_balance+inflow-outflow,'inflow':inflow,'outflow':outflow,'receivable':sum(i['outstanding'] for i in inv if i['kind']=='customer'),'payable':sum(i['outstanding'] for i in inv if i['kind']=='supplier'),'overdue':sum(i['outstanding'] for i in inv if i['kind']=='customer' and i['status']=='overdue')}}
@router.post('/parties',status_code=201)
def party(business_id:int,data:PartyInput,user:U,session:D):
    access(session,user,business_id,True);session.add(Party(business_id=business_id,**data.model_dump()));commit(session);return {'ok':True}
@router.patch('/parties/{id}')
def edit_party(business_id:int,id:int,data:PartyInput,user:U,session:D):
    access(session,user,business_id,True);p=get(session,Party,business_id,id)
    if p.kind!=data.kind:raise HTTPException(422,'Party kind cannot change')
    for k,v in data.model_dump().items():setattr(p,k,v)
    commit(session);return {'ok':True}
@router.post('/invoices',status_code=201)
def invoice(business_id:int,data:InvoiceInput,user:U,session:D):
    access(session,user,business_id,True);get(session,Party,business_id,data.party_id);session.add(Invoice(business_id=business_id,**data.model_dump()));commit(session);return {'ok':True}
@router.patch('/invoices/{id}')
def edit_invoice(business_id:int,id:int,data:InvoiceInput,user:U,session:D):
    access(session,user,business_id,True);i=get(session,Invoice,business_id,id);get(session,Party,business_id,data.party_id)
    if any(e.invoice_id==id for e in rows(session,Entry,business_id)):raise HTTPException(409,'Settled or partially settled invoice cannot be edited')
    if i.discount_bps and (i.discount_deadline is None or not data.issue_date<=i.discount_deadline<=data.due_date):raise HTTPException(422,'Clear or revise the discount terms before changing invoice dates')
    if i.party_id!=data.party_id and (i.late_bps or i.discount_bps):raise HTTPException(422,'Clear contractual terms before changing supplier')
    for k,v in data.model_dump().items():setattr(i,k,v)
    commit(session);return {'ok':True}
@router.post('/invoices/{id}/payments',status_code=201)
def payment(business_id:int,id:int,data:PaymentInput,user:U,session:D):
    b=access(session,user,business_id,True);i=get(session,Invoice,business_id,id);p=get(session,Party,business_id,i.party_id);validate_day(b,data.day)
    if data.day<i.issue_date:raise HTTPException(422,'Payment precedes invoice')
    paid=sum(e.amount for e in rows(session,Entry,business_id) if e.invoice_id==id)
    if paid+data.amount>i.amount:raise HTTPException(422,'Payment exceeds outstanding balance')
    session.add(Entry(business_id=business_id,invoice_id=id,direction='inflow' if p.kind=='customer' else 'outflow',category='invoice settlement',**data.model_dump()));commit(session);return {'ok':True}
@router.post('/transactions',status_code=201)
def transaction(business_id:int,data:EntryInput,user:U,session:D):
    b=access(session,user,business_id,True);validate_day(b,data.day);session.add(Entry(business_id=business_id,**data.model_dump()));commit(session);return {'ok':True}
@router.patch('/transactions/{id}')
def edit_transaction(business_id:int,id:int,data:EntryInput,user:U,session:D):
    b=access(session,user,business_id,True);e=get(session,Entry,business_id,id);validate_day(b,data.day)
    if e.invoice_id is not None:raise HTTPException(409,'Invoice settlement cannot be edited directly')
    for k,v in data.model_dump().items():setattr(e,k,v)
    commit(session);return {'ok':True}
@router.delete('/{collection}/{id}',status_code=204)
def remove(business_id:int,collection:Literal['parties','invoices','transactions'],id:int,user:U,session:D):
    access(session,user,business_id,True);obj=get(session,{'parties':Party,'invoices':Invoice,'transactions':Entry}[collection],business_id,id)
    if isinstance(obj,Entry) and obj.invoice_id is not None:raise HTTPException(409,'Invoice settlements cannot be deleted directly')
    session.delete(obj);commit(session);return Response(status_code=204)
@router.post('/transactions/import')
def import_csv(business_id:int,data:CSVInput,user:U,session:D):
    b=access(session,user,business_id,True);reader=csv.DictReader(io.StringIO(data.text.lstrip('\ufeff')));fields=list(EntryInput.model_fields)
    if reader.fieldnames is None or set(reader.fieldnames)!=set(fields) or len(reader.fieldnames)!=len(fields):raise HTTPException(422,'CSV must contain '+','.join(fields))
    count=0
    for row in reader:
        count+=1
        if count>5000:raise HTTPException(422,'Maximum 5000 rows')
        try:
            if None in row or any(v is None for v in row.values()):raise HTTPException(422,'Incorrect CSV row width')
            d=EntryInput.model_validate(row);validate_day(b,d.day)
        except (ValidationError,HTTPException):raise HTTPException(422,f'Invalid transaction at CSV row {count+1}')
        session.add(Entry(business_id=business_id,**d.model_dump()))
    commit(session);return {'imported':count}
@router.get('/transactions/export')
def export_csv(business_id:int,user:U,session:D):
    access(session,user,business_id);out=io.StringIO();fields=[*EntryInput.model_fields,'invoice_id'];w=csv.DictWriter(out,fieldnames=fields);w.writeheader()
    for e in rows(session,Entry,business_id):
        row={k:getattr(e,k) for k in fields}
        for k in ('reference','category'):
            if row[k].lstrip().startswith(('=','+','-','@')) or row[k].startswith(('\t','\r')):row[k]="'"+row[k]
        w.writerow(row)
    return Response(out.getvalue(),media_type='text/csv',headers={'Content-Disposition':'attachment; filename=transactions.csv'})

@router.post('/demo',status_code=201)
def demo(business_id:int,user:U,session:D):
    """Create a separate synthetic business; never change selected business data."""
    from .demo import seed_demo
    access(session,user,business_id,True)
    b=seed_demo(session,user.id)
    commit(session)
    return {'id':b.id,'name':b.name}
