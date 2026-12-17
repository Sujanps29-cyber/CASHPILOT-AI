"""All monetary values are integer minor units. Plans are hypothetical, never executed."""
from dataclasses import dataclass
from time import perf_counter

@dataclass(frozen=True)
class Obligation:
    id:int
    reference:str
    supplier:str
    amount:int
    due:int # day relative to forecast as-of; may be negative
    priority:int=3
    late_bps:int=0 # daily rate; future incremental charge only
    discount_bps:int=0
    discount_day:int=0


def costs(i,t):
    late=max(0,t-max(0,i.due))
    fee=(i.amount*i.late_bps*late+9999)//10000
    discount=i.amount*i.discount_bps//10000 if t<=i.discount_day and t<=i.due else 0
    return i.amount+fee-discount,fee,discount


def defer_cost(i,h):
    # Policy cost, not a contractual bill: principal exposure plus priority weighting.
    return i.amount*(5+i.priority)//5+costs(i,h)[1]


def delay_score(i,t,h):
    # Priority-weighted avoidable days late within this planning horizon.
    return i.priority*max(0,(h+1 if t is None else t)-max(0,i.due))


def evaluate(opening,reserve,net,items,plan,status,elapsed,algorithm):
    h=len(net); by_day=[0]*h; schedule=[]; fees=discounts=deferred=objective=0
    for i in items:
        t=plan.get(i.id)
        if t is None:
            deferred+=i.amount; objective+=defer_cost(i,h)
            schedule.append(dict(invoice_id=i.id,reference=i.reference,supplier=i.supplier,amount=i.amount,due_day=i.due,payment_day=None,payment=0,penalty=0,discount=0,priority=i.priority));continue
        if not 1<=t<=h:raise ValueError('Invalid payment day')
        p,f,d=costs(i,t);by_day[t-1]+=p;fees+=f;discounts+=d;objective+=f-d
        schedule.append(dict(invoice_id=i.id,reference=i.reference,supplier=i.supplier,amount=i.amount,due_day=i.due,payment_day=t,payment=p,penalty=f,discount=d,priority=i.priority))
    balance=opening;points=[];shortfall=0
    for t,(n,p) in enumerate(zip(net,by_day),1):
        balance+=n-p;gap=max(0,reserve-balance);shortfall+=gap
        points.append(dict(day=t,net_before_suppliers=n,supplier_payment=p,balance=balance,reserve_shortfall=gap))
    minimum=min([opening]+[p['balance'] for p in points]);objective+=shortfall
    feasible=minimum>=0
    if not feasible:status='INFEASIBLE'
    return dict(algorithm=algorithm,status=status,feasible=feasible,objective=objective if feasible else None,penalties=fees,discounts=discounts,deferred=deferred,paid_count=sum(x['payment_day'] is not None for x in schedule),reserve_breach_days=sum(p['reserve_shortfall']>0 for p in points),minimum_balance=minimum,closing_balance=balance,funding_gap=max(0,-minimum),reserve_gap=max(0,reserve-minimum),execution_ms=(perf_counter()-elapsed)*1000,points=points,schedule=schedule)


def mandatory_gap(opening,net):
    b=opening;low=b
    for n in net:b+=n;low=min(low,b)
    return max(0,-low)


def heuristic(opening,reserve,net,items,algorithm):
    start=perf_counter();h=len(net);plan={};balance=opening
    if mandatory_gap(opening,net):return evaluate(opening,reserve,net,items,{},'INFEASIBLE',start,algorithm)
    for t,n in enumerate(net,1):
        balance+=n
        # Keep enough cash for all known subsequent mandatory net flows, even if no more invoices are paid.
        future=0;minimum=0
        for v in net[t:]:future+=v;minimum=min(minimum,future)
        capacity=balance+minimum
        eligible=[i for i in items if i.id not in plan and (i.due<=t or (i.discount_bps and t<=i.discount_day and t<=i.due))]
        if algorithm=='FIFO':eligible.sort(key=lambda i:(i.due,i.id))
        else:eligible.sort(key=lambda i:(-(i.priority+max(0,t-i.due)+i.late_bps/100+i.discount_bps/100*(t<=i.discount_day)),i.due,i.id))
        for i in eligible:
            p,_,_=costs(i,t)
            if p<=capacity:
                plan[i.id]=t;capacity-=p;balance-=p
    return evaluate(opening,reserve,net,items,plan,'HEURISTIC',start,algorithm)


def formulate(opening,reserve,net,items):
    """Solver-independent sparse linear model, for independent verification as well as CBC."""
    h=len(net);n=len(items);variables=[];constraints=[]
    # x[i,t] including t=0 (deferred); shortfall variables are continuous, integer optimum given integer cash.
    for i in items:
        variables.append((0,1,True,defer_cost(i,h)))
        for t in range(1,h+1):
            _,fee,disc=costs(i,t);variables.append((0,1,True,fee-disc))
    for t in range(h):variables.append((0,None,False,1))
    for k,i in enumerate(items):constraints.append(({k*(h+1)+t:1 for t in range(h+1)},1,1))
    cash=opening;coeff={}
    for t,v in enumerate(net,1):
        cash+=v
        for k,i in enumerate(items):coeff[k*(h+1)+t]=costs(i,t)[0]
        constraints.append((dict(coeff),None,cash))
        constraints.append(({**coeff,n*(h+1)+t-1:-1},None,cash-reserve))
    return variables,constraints


def milp(opening,reserve,net,items,time_limit=4000):
    start=perf_counter()
    if mandatory_gap(opening,net):return evaluate(opening,reserve,net,items,{},'INFEASIBLE',start,'CBC MILP')
    try:from ortools.linear_solver import pywraplp
    except ImportError:return dict(algorithm='CBC MILP',status='SOLVER_UNAVAILABLE',feasible=False,objective=None,execution_ms=(perf_counter()-start)*1000)
    solver=pywraplp.Solver.CreateSolver('CBC')
    if solver is None:return dict(algorithm='CBC MILP',status='SOLVER_UNAVAILABLE',feasible=False,objective=None,execution_ms=(perf_counter()-start)*1000)
    solver.SetTimeLimit(time_limit);h=len(net);variables, constraints=formulate(opening,reserve,net,items);vs=[];inf=solver.infinity();obj=solver.Objective()
    for k,(lo,hi,integer,c) in enumerate(variables):
        v=(solver.IntVar if integer else solver.NumVar)(lo,inf if hi is None else hi,str(k));vs.append(v);obj.SetCoefficient(v,c)
    for coeff,lo,hi in constraints:
        c=solver.RowConstraint(-inf if lo is None else lo,inf if hi is None else hi,'')
        for k,v in coeff.items():c.SetCoefficient(vs[k],v)
    obj.SetMinimization();s=solver.Solve();statuses={solver.OPTIMAL:'OPTIMAL',solver.FEASIBLE:'FEASIBLE',solver.INFEASIBLE:'INFEASIBLE',solver.NOT_SOLVED:'NOT_SOLVED',solver.ABNORMAL:'ABNORMAL',solver.UNBOUNDED:'UNBOUNDED'};status=statuses.get(s,'UNKNOWN')
    if s not in (solver.OPTIMAL,solver.FEASIBLE):return dict(algorithm='CBC MILP',status=status,feasible=False,objective=None,execution_ms=(perf_counter()-start)*1000)
    plan={i.id:t for k,i in enumerate(items) for t in range(1,h+1) if vs[k*(h+1)+t].solution_value()>.5}
    result=evaluate(opening,reserve,net,items,plan,status,start,'CBC MILP')
    # Never publish an invalid schedule, regardless of solver numerical tolerance.
    if not result['feasible'] or abs(result['objective']-obj.Value())>1: return dict(algorithm='CBC MILP',status='VALIDATION_FAILED',feasible=False,objective=None,execution_ms=result['execution_ms'])
    result['best_bound']=obj.BestBound()
    result['secondary_status']='NOT_RUN_PRIMARY_NOT_OPTIMAL'
    result['delay_score']=sum(delay_score(i,plan.get(i.id),h) for i in items)
    # True lexicographic optimization: do not trade any primary cost for the tie-break.
    remaining=min(1500, time_limit-int((perf_counter()-start)*1000))
    if s==solver.OPTIMAL and remaining>0:
        primary=result['objective']; bound=solver.RowConstraint(primary,primary,'primary_optimum')
        for k,(_,_,_,c) in enumerate(variables):
            if c:bound.SetCoefficient(vs[k],c)
        obj.Clear()
        for k,i in enumerate(items):
            for t in range(h+1):obj.SetCoefficient(vs[k*(h+1)+t],delay_score(i,t or None,h))
        obj.SetMinimization();solver.SetTimeLimit(remaining);second=solver.Solve()
        result['secondary_status']=statuses.get(second,'UNKNOWN')
        if second in (solver.OPTIMAL,solver.FEASIBLE):
            candidate={i.id:t for k,i in enumerate(items) for t in range(1,h+1) if vs[k*(h+1)+t].solution_value()>.5}
            trial=evaluate(opening,reserve,net,items,candidate,'OPTIMAL',start,'CBC MILP')
            score=sum(delay_score(i,candidate.get(i.id),h) for i in items)
            if trial['feasible'] and trial['objective']==primary and score<=result['delay_score']:
                trial.update(best_bound=result['best_bound'],secondary_status=result['secondary_status'],delay_score=score);result=trial
            else:result['secondary_status']='RETAINED_PRIMARY_SCHEDULE'
    elif s==solver.OPTIMAL:result['secondary_status']='TIME_BUDGET_EXHAUSTED'
    result['execution_ms']=(perf_counter()-start)*1000
    return result


def compare(opening,reserve,net,items):
    return [heuristic(opening,reserve,net,items,'FIFO'),heuristic(opening,reserve,net,items,'Greedy'),milp(opening,reserve,net,items)]
