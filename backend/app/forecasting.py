from datetime import date

from fastapi import APIRouter,HTTPException
from .shared import D,U
from .finance import access,rows,Party,Invoice,Entry
from .predictions import latest,load
from .forecast_core import build_forecast
router=APIRouter(prefix='/api/v1/business/{business_id}/forecast')
@router.get('')
def forecast(business_id:int,user:U,session:D,horizon:int=30):
    if horizon not in (7,14,30,60,90):raise HTTPException(422,"Unsupported forecast horizon")
    b=access(session,user,business_id,True);m=latest(session,business_id);bundle=None
    if b.opening_date>date.today():raise HTTPException(422,"Business opening date is in the future.")
    if m:
        try:bundle=load(m)
        except HTTPException as e:
            if e.status_code!=409:raise
    try:return build_forecast(b,rows(session,Party,business_id),rows(session,Invoice,business_id),rows(session,Entry,business_id),date.today(),horizon,bundle,m.id if bundle else None)
    except ValueError as e:raise HTTPException(422,str(e))
