from datetime import date, timedelta
from fastapi import APIRouter, HTTPException
from .shared import D,U
from .finance import access,rows,Party,Invoice,Entry
from .analytics_core import analyze

router=APIRouter(prefix="/api/v1/business/{business_id}/analytics")
@router.get('')
def analytics(business_id:int,user:U,session:D,start:date|None=None,end:date|None=None):
    b=access(session,user,business_id,True);end=end or date.today();start=start or max(b.opening_date,end-timedelta(days=364))
    if start<b.opening_date or end>date.today() or start>end or (end-start).days>=3660:raise HTTPException(422,'Select a valid historical range within the business opening date and today (maximum 3660 days).')
    return analyze(b,rows(session,Party,business_id),rows(session,Invoice,business_id),rows(session,Entry,business_id),start,end)
