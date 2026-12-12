"""Synthetic financial fixture, for development only; not empirical SME data."""
import random
from datetime import date,timedelta
from .shared import Business,Member
from .finance import Party,Invoice,Entry

def seed_demo(session,user_id,seed=42,end=None):
    r=random.Random(seed);end=end or date.today();start=end-timedelta(days=364)
    b=Business(name='Synthetic SME — demo',industry='Wholesale (synthetic)',size='small',currency='INR',opening_balance=50000000,opening_date=start,reserve=10000000,horizon=30)
    session.add(b);session.flush();session.add(Member(user_id=user_id,business_id=b.id,role='owner'))
    parties=[]
    for kind,n in [('customer',50),('supplier',20)]:
        for i in range(n):
            p=Party(business_id=b.id,kind=kind,name=f'Synthetic {kind} {i+1:02}',terms=r.choice([15,30,45,60]),priority=r.randint(1,5));session.add(p);parties.append(p)
    session.flush();profiles={p.id:r.uniform(-8,25) for p in parties}
    invoices=[]
    for j in range(2000):
        # Customer/supplier mix and noisy settlement patterns, not deterministic labels.
        p=r.choice(parties[:50] if r.random()<.65 else parties[50:]);issue=start+timedelta(days=r.randrange(365));due=issue+timedelta(days=p.terms)
        amount=r.randint(100000,2500000);i=Invoice(business_id=b.id,party_id=p.id,reference=f'SYN-I{j:04}',amount=amount,issue_date=issue,due_date=due);session.add(i);invoices.append((i,p))
    session.flush()
    for j,(i,p) in enumerate(invoices):
        day=max(i.issue_date,i.due_date+timedelta(days=round(r.gauss(profiles[p.id],15))))
        if day>end or r.random()<.08:continue
        direction='inflow' if p.kind=='customer' else 'outflow'
        first=i.amount if r.random()<.82 else i.amount//2
        session.add(Entry(business_id=b.id,reference=f'SYN-P{j:04}-1',direction=direction,amount=first,day=day,category='invoice settlement',invoice_id=i.id))
        second=day+timedelta(days=r.randint(1,30))
        if first<i.amount and second<=end and r.random()<.85:session.add(Entry(business_id=b.id,reference=f'SYN-P{j:04}-2',direction=direction,amount=i.amount-first,day=second,category='invoice settlement',invoice_id=i.id))
    for k in range(365):
        d=start+timedelta(days=k)
        if d.day==1:session.add(Entry(business_id=b.id,reference=f'SYN-E{k}-rent',direction='outflow',amount=3500000,day=d,category='Synthetic rent'))
        if d.weekday()<5:session.add(Entry(business_id=b.id,reference=f'SYN-E{k}-ops',direction='outflow',amount=r.randint(30000,150000),day=d,category='Synthetic operations'))
    return b
