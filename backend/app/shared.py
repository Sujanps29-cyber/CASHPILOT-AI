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

class Base(DeclarativeBase): pass
class User(Base):
    __tablename__='users'
    id: Mapped[int]=mapped_column(primary_key=True)
    email: Mapped[str]=mapped_column(String(254),unique=True)
    password_hash: Mapped[str]=mapped_column(String(512))
class LoginSession(Base):
    __tablename__='login_sessions'
    token_hash: Mapped[str]=mapped_column(String(64),primary_key=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id',ondelete='CASCADE'),index=True)
    expires: Mapped[datetime]=mapped_column(DateTime(timezone=True))
class Business(Base):
    __tablename__='businesses'
    id: Mapped[int]=mapped_column(primary_key=True)
    name: Mapped[str]=mapped_column(String(120))
    industry: Mapped[str]=mapped_column(String(100))
    size: Mapped[str]=mapped_column(String(20))
    currency: Mapped[str]=mapped_column(String(3))
    opening_balance: Mapped[int]=mapped_column(BigInteger)
    opening_date: Mapped[date]=mapped_column(Date)
    reserve: Mapped[int]=mapped_column(BigInteger)
    horizon: Mapped[int]
class Member(Base):
    __tablename__='business_members'
    __table_args__=(UniqueConstraint('user_id','business_id'),)
    id: Mapped[int]=mapped_column(primary_key=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id',ondelete='CASCADE'),index=True)
    business_id: Mapped[int]=mapped_column(ForeignKey('businesses.id',ondelete='CASCADE'),index=True)
    role: Mapped[str]=mapped_column(String(20),default='owner')

def database_url():
    if 'POSTGRES_PASSWORD' in os.environ:
        from sqlalchemy import URL
        return URL.create('postgresql+psycopg',username='cashpilot',password=os.environ['POSTGRES_PASSWORD'],host='db',port=5432,database='cashpilot')
    url=os.environ['DATABASE_URL']
    if url.startswith('postgres://'):
        url='postgresql+psycopg://'+url[len('postgres://'):]
    elif url.startswith('postgresql://'):
        url='postgresql+psycopg://'+url[len('postgresql://'):]
    if not url.startswith('postgresql+psycopg://'): raise RuntimeError('PostgreSQL via psycopg required')
    return url

def db():
    # Lazy connection allows health and schema inspection without a running database.
    global factory
    if factory is None: factory=sessionmaker(bind=create_engine(database_url(),pool_pre_ping=True),expire_on_commit=False)
    with factory() as session: yield session
factory=None
D=Annotated[Session,Depends(db)]
def digest(token): return hashlib.sha256(token.encode()).hexdigest()
def token_for(user,session,response):
    token=secrets.token_urlsafe(32)
    session.add(LoginSession(token_hash=digest(token),user_id=user.id,expires=datetime.now(timezone.utc)+timedelta(hours=12)))
    session.commit()
    secure_cookie=os.getenv('COOKIE_SECURE','true' if os.getenv('RENDER')=='true' else 'false').lower()=='true'
    response.set_cookie('cashpilot_session',token,httponly=True,secure=secure_cookie,samesite='strict',max_age=43200,path='/api/v1')
    return {'id':user.id,'email':user.email}
def current(request:Request,session:D):
    token=request.cookies.get('cashpilot_session')
    record=session.get(LoginSession,digest(token)) if token else None
    if not record or record.expires.replace(tzinfo=timezone.utc)<=datetime.now(timezone.utc): raise HTTPException(401,'Authentication required')
    user=session.get(User,record.user_id)
    if not user: raise HTTPException(401,'Authentication required')
    return user
U=Annotated[User,Depends(current)]
