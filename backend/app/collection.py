"""Conservative conditional collection estimates, separate from issue-time ML.
Historical landmark cohorts have a full 90-day observation window. Unsettled
invoices stay in the denominator, including invoices settled after that window.
"""
from collections import Counter
from datetime import timedelta
import math


def remaining_profile(row, rows, as_of):
    age=max(0,(as_of-row['issue']).days)
    as_of_ord=as_of.toordinal()
    cutoff_ord=as_of_ord-90-age
    row_id=row['id']
    sample=[]
    for old in rows:
        old_issue_ord=old['issue'].toordinal()
        if old_issue_ord>cutoff_ord or old['id']==row_id: continue
        landmark_ord=old_issue_ord+age
        settled=old['settled']
        if settled is not None:
            settled_ord=settled.toordinal()
            if settled_ord<=landmark_ord: continue
            sample.append(settled_ord-landmark_ord)
        else:
            sample.append(None)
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
