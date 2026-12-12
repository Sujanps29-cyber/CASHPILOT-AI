"""Reproducible illustrative controlled instance; no live business records used."""
import json,itertools
from pathlib import Path
from time import perf_counter
from app.optimization_core import Obligation,compare,evaluate

def run():
    # Amounts are paise, and all methods receive exactly the same inputs.
    invoices=[Obligation(1,'A','Supplier A',800000,1,1,20),Obligation(2,'B','Supplier B',700000,2,5,100,500,1),Obligation(3,'C','Supplier C',300000,3,3,50)]
    out={}
    for name,opening,net in [('constrained',900000,[0,200000,-200000]),('no_receipts',900000,[0,0,-200000]),('mandatory_shortage',100000,[0,0,-200000]),('ample',2500000,[0,200000,-200000])]:
        results=compare(opening,100000,net,invoices);start=perf_counter();best=None
        for choices in itertools.product(range(len(net)+1),repeat=len(invoices)):
            r=evaluate(opening,100000,net,invoices,{i.id:t for i,t in zip(invoices,choices) if t},'EXACT_ENUMERATION',start,'Enumeration reference (not CBC)')
            if r['feasible'] and (best is None or r['objective']<best['objective']):best=r
        out[name]={'opening':opening,'reserve':100000,'net':net,'results':results,'enumeration_reference':best}
    # Both heuristics make an irreversible cheap-but-low-priority day-one payment.
    items=[Obligation(1,'A','Supplier A',900000,1,1),Obligation(2,'B','Supplier B',500000,2,5,100),Obligation(3,'C','Supplier C',400000,2,5,100)]
    opening=1000000;reserve=100000;net=[0,0,0];start=perf_counter();best=None
    for choices in itertools.product(range(4),repeat=3):
        r=evaluate(opening,reserve,net,items,{i.id:t for i,t in zip(items,choices) if t},'EXACT_ENUMERATION',start,'Enumeration reference (not CBC)')
        if r['feasible'] and (best is None or r['objective']<best['objective']):best=r
    out['priority_tradeoff']={'opening':opening,'reserve':reserve,'net':net,'results':compare(opening,reserve,net,items),'enumeration_reference':best}
    return out
if __name__=='__main__':
    print(json.dumps(run(),indent=2))
