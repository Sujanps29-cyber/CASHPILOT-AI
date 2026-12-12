from datetime import date
from fastapi import APIRouter, Query
from .shared import D,U
from .finance import access,rows,Party,Invoice,Entry
from .advanced_core import report
router=APIRouter(prefix='/api/v1/business/{business_id}/advanced')
@router.get('')
def advanced(business_id:int,user:U,session:D,contamination:float=Query(.05,ge=.01,le=.2)):
    b=access(session,user,business_id,True)
    return report(b,rows(session,Party,business_id),rows(session,Invoice,business_id),rows(session,Entry,business_id),date.today(),contamination)
