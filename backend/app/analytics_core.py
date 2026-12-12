"""Historical analytics; all authoritative money is integer minor units."""
from collections import defaultdict
from datetime import date, timedelta
from statistics import mean, median, stdev
BUCKETS=('Not due','1–30','31–60','61–90','91+')

def analyze(b,parties,invoices,entries,start,end):
    party={p.id:p for p in parties}
    history=[e for e in entries if b.opening_date<=e.day<=end]
    window=[e for e in history if start<=e.day]
    daily=defaultdict(lambda:[0,0]); expenses=defaultdict(int); receipts=defaultdict(int); payments=defaultdict(list)
    for e in history:
        if e.invoice_id is not None: payments[e.invoice_id].append(e)
    for e in window:
        daily[e.day][0 if e.direction=='inflow' else 1]+=e.amount
        if e.direction=='outflow': expenses[e.category]+=e.amount
        else: receipts[e.category]+=e.amount
    opening=b.opening_balance+sum(e.amount if e.direction=='inflow' else -e.amount for e in history if e.day<start)
    balance=opening; series=[]; months={}; day=start
    while day<=end:
        inc,out=daily[day]; balance+=inc-out
        point={'date':day.isoformat(),'inflow':inc,'outflow':out,'net':inc-out,'balance':balance}
        series.append(point)
        m=months.setdefault(day.strftime('%Y-%m'),{'date':day.strftime('%Y-%m'),'inflow':0,'outflow':0,'net':0,'balance':0})
        for k in ('inflow','outflow','net'):m[k]+=point[k]
        m['balance']=balance;day+=timedelta(days=1)
    aging={k:{'bucket':k,'receivable':0,'payable':0,'receivable_count':0,'payable_count':0} for k in BUCKETS}
    customers={p.id:{'id':p.id,'name':p.name,'invoiced':0,'paid':0,'outstanding':0,'overdue':0,'settled':0,'on_time':0,'delays':[]} for p in parties if p.kind=='customer'}
    delays=[]; issues=[]; counts={'invoices':0,'settled':0,'open':0,'partial':0,'overdue':0}; invoice_ids={i.id for i in invoices}
    for i in invoices:
        if i.issue_date>end:continue
        counts['invoices']+=1; p=party.get(i.party_id)
        if p is None:issues.append(f'Missing party for invoice {i.id}');continue
        paid=0; settled=None
        for e in sorted(payments[i.id],key=lambda x:(x.day,x.id)):
            if e.day<i.issue_date or e.direction!=('inflow' if p.kind=='customer' else 'outflow'):issues.append(f'Invalid settlement for invoice {i.id}')
            paid+=e.amount
            if paid>=i.amount and settled is None:settled=e.day
        if paid>i.amount:issues.append(f'Overpaid invoice {i.id}')
        outstanding=max(0,i.amount-paid); late=(end-i.due_date).days
        if outstanding:
            counts['open']+=1;counts['partial']+=int(paid>0);counts['overdue']+=int(late>0)
            k=BUCKETS[0 if late<=0 else 1 if late<=30 else 2 if late<=60 else 3 if late<=90 else 4]; side='receivable' if p.kind=='customer' else 'payable'
            aging[k][side]+=outstanding;aging[k][side+'_count']+=1
        else:counts['settled']+=1
        if p.kind=='customer':
            c=customers[p.id];c['invoiced']+=i.amount;c['paid']+=paid;c['outstanding']+=outstanding;c['overdue']+=outstanding if late>0 else 0
            if settled is not None:
                delay=(settled-i.due_date).days;c['settled']+=1;c['on_time']+=int(delay<=0);c['delays'].append(delay);delays.append(delay)
    for e in history:
        if e.invoice_id is not None and e.invoice_id not in invoice_ids:issues.append(f'Orphan settlement {e.id}')
    customer_rows=[]
    for c in customers.values():
        ds=c.pop('delays');c['average_delay_days']=round(mean(ds),2) if ds else None;c['on_time_pct']=round(100*c['on_time']/c['settled'],2) if ds else None;customer_rows.append(c)
    customer_rows.sort(key=lambda c:(-c['overdue'],-c['outstanding'],c['name']))
    amounts=sorted(e.amount for e in window)
    def percentile(q):
        if not amounts:return None
        pos=(len(amounts)-1)*q; lo=int(pos); hi=min(lo+1,len(amounts)-1);return amounts[lo]+(amounts[hi]-amounts[lo])*(pos-lo)
    q1,q3=percentile(.25),percentile(.75); upper=q3+1.5*(q3-q1) if len(amounts)>=4 else None
    stats={'count':len(amounts),'mean':round(mean(amounts),2) if amounts else None,'median':median(amounts) if amounts else None,'stddev':round(stdev(amounts),2) if len(amounts)>1 else None,'q1':q1,'q3':q3,'upper_outlier_threshold':upper,'large_outliers':sum(a>upper for a in amounts) if upper is not None else None}
    buckets=[{'label':label,'count':sum(lo<=v<=hi for v in delays)} for label,lo,hi in [('Early/on time',-10**9,0),('1–7',1,7),('8–30',8,30),('31+',31,10**9)]]
    return {'start':start,'end':end,'currency':b.currency,'opening_balance':opening,'closing_balance':balance,'reserve':b.reserve,'minimum_balance':min(x['balance'] for x in series),'reserve_breach_days':sum(x['balance']<b.reserve for x in series),'daily':series,'monthly':list(months.values()),'aging':list(aging.values()),'customers':customer_rows,'expenses':[{'category':k,'amount':v} for k,v in sorted(expenses.items(),key=lambda x:-x[1])],'receipts':[{'category':k,'amount':v} for k,v in sorted(receipts.items(),key=lambda x:-x[1])],'transaction_stats':stats,'delay_distribution':buckets,'quality':{'transaction_count':len(window),'historical_transaction_count':len(history),'active_days':len({e.day for e in window}),'settled_receivables':len(delays),'invoice_counts':counts,'issue_count':len(issues),'issues':issues[:50],'history_days':(end-b.opening_date).days+1,'reconciled':balance==b.opening_balance+sum(e.amount if e.direction=='inflow' else -e.amount for e in history)}}

