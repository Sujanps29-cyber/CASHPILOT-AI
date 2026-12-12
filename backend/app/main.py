import os, re, hashlib, secrets
from datetime import datetime, timedelta, timezone, date
from typing import Annotated, Literal
from fastapi import FastAPI, Depends, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import create_engine, String, BigInteger, Date, DateTime, ForeignKey, UniqueConstraint, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker, Session
from sqlalchemy.exc import IntegrityError
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError

from .shared import Base, User, LoginSession, Business, Member, database_url, db, D, U, digest, token_for, current
ph=PasswordHasher()
app=FastAPI(title='CashPilot AI',version='0.1.0')
app.add_middleware(CORSMiddleware,allow_origins=[os.getenv('FRONTEND_ORIGIN','http://localhost:5173')],allow_credentials=True,allow_methods=['GET','POST','PATCH','DELETE'],allow_headers=['Content-Type','Authorization'])
class Credentials(BaseModel):
    email: str=Field(max_length=254)
    password: str=Field(min_length=12,max_length=128)
    @field_validator('email')
    @classmethod
    def email_valid(cls,v):
        v=v.strip().lower()
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',v): raise ValueError('Invalid email')
        return v
class BusinessInput(BaseModel):
    name: str=Field(min_length=1,max_length=120)
    industry: str=Field(min_length=1,max_length=100)
    size: Literal['micro','small','medium']
    currency: Literal['INR','USD','EUR','GBP','CAD']='INR'
    opening_balance: int=Field(ge=0,le=10**15)
    opening_date: date
    reserve: int=Field(ge=0,le=10**15)
    horizon: Literal[7,14,30,60,90]=30
    @field_validator('name','industry')
    @classmethod
    def nonblank(cls,v):
        if not v.strip(): raise ValueError('Cannot be blank')
        return v.strip()

@app.middleware('http')
async def origin_guard(request,call_next):
    if request.method in ('POST','PATCH','DELETE') and request.headers.get('origin') not in (None,os.getenv('FRONTEND_ORIGIN','http://localhost:5173')):
        from fastapi.responses import JSONResponse
        return JSONResponse({'detail':'Origin not allowed'},status_code=403)
    return await call_next(request)
@app.get('/health')
def health(): return {'status':'ok','database':'not checked'}
@app.post('/api/v1/auth/register',status_code=201)
def register(data:Credentials,session:D,response:Response):
    user=User(email=data.email,password_hash=ph.hash(data.password)); session.add(user)
    try: session.flush()
    except IntegrityError: session.rollback(); raise HTTPException(409,'Email already registered')
    return token_for(user,session,response)
@app.post('/api/v1/auth/login')
def login(data:Credentials,session:D,response:Response):
    user=session.scalar(select(User).where(User.email==data.email))
    try: valid=bool(user and ph.verify(user.password_hash,data.password))
    except (VerificationError,VerifyMismatchError): valid=False
    if not valid: raise HTTPException(401,'Invalid credentials')
    return token_for(user,session,response)
@app.get('/api/v1/auth/me')
def me(user:U): return {'id':user.id,'email':user.email}
@app.post('/api/v1/auth/logout',status_code=204)
def logout(request:Request,session:D):
    token=request.cookies.get('cashpilot_session'); record=session.get(LoginSession,digest(token)) if token else None
    if record: session.delete(record); session.commit()
    response=Response(status_code=204); response.delete_cookie('cashpilot_session',path='/api/v1'); return response

def serialize(b): return {'id':b.id,**{k:getattr(b,k) for k in BusinessInput.model_fields}}
@app.get('/api/v1/business')
def businesses(user:U,session:D):
    rows=session.scalars(select(Business).join(Member,Member.business_id==Business.id).where(Member.user_id==user.id)).all()
    return [serialize(b) for b in rows]
@app.post('/api/v1/business',status_code=201)
def create_business(data:BusinessInput,user:U,session:D):
    b=Business(**data.model_dump()); session.add(b); session.flush(); session.add(Member(user_id=user.id,business_id=b.id,role='owner')); session.commit(); return serialize(b)

from .finance import router as finance_router
app.include_router(finance_router)

from .analytics import router as analytics_router
app.include_router(analytics_router)

from .predictions import router as ml_router
app.include_router(ml_router)

from .forecasting import router as forecast_router
app.include_router(forecast_router)

from .optimization import router as optimization_router
app.include_router(optimization_router)

from .twin import router as twin_router
app.include_router(twin_router)

from .advanced import router as advanced_router
app.include_router(advanced_router)

from .maintenance import router as maintenance_router
app.include_router(maintenance_router)

from .data_science import router as data_science_router
app.include_router(data_science_router)

from .review import router as review_router
app.include_router(review_router)

from .experiments import router as experiments_router
app.include_router(experiments_router)
