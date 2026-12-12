"""Conservative conditional collection estimates, separate from issue-time ML.
Historical landmark cohorts have a full 90-day observation window. Unsettled
invoices stay in the denominator, including invoices settled after that window.
"""
from collections import Counter
from datetime import timedelta
import math


def remaining_profile(row, rows, as_of):
    age=max(0,(as_of-row['issue']).days)
    sample=[]
    for old in rows:
        if old['id']==row['id']: continue
        landmark=old['issue']+timedelta(days=age)
        if landmark+timedelta(days=90)>as_of: continue
        settled=old['settled']
        if settled is not None and settled<=landmark: continue
        sample.append((settled-landmark).days if settled else None)
    if len(sample)>=20:
        counts=Counter(d for d in sample if d is not None and 1<=d<=90)
        return {d:n/len(sample) for d,n in sorted(counts.items())},'matured_landmark',len(sample)
    overdue=max(0,(as_of-row['due']).days)
    rate=.10 if overdue>=90 else .25 if overdue>=30 else .50
    # Policy assumptions, not learned probabilities. Spread over future weeks.
    return {d:rate/61 for d in range(30,91)},'conservative_policy',len(sample)


def profile_dates(profile,as_of):
    if not profile: return None,None,None
    total=sum(profile.values()); ordered=sorted(profile.items())
    def quantile(q):
        cumulative=0
        for d,w in ordered:
            cumulative+=w
            if cumulative>=q*total-1e-12:return str(as_of+timedelta(days=d))
        return str(as_of+timedelta(days=ordered[-1][0]))
    return quantile(.5),quantile(.1),quantile(.9)
