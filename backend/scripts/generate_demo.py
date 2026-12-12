"""Generate standalone, explicitly synthetic transaction CSV; no database writes."""
import argparse,csv,random
from datetime import date,timedelta
from pathlib import Path

def generate(path,seed,days,end):
    rng=random.Random(seed);path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',newline='',encoding='utf-8') as f:
        w=csv.writer(f);w.writerow(['reference','direction','amount','day','category'])
        for i in range(days):
            d=end-timedelta(days=days-1-i)
            if d.weekday()<5:w.writerow([f'SYN-{seed}-{i}-R','inflow',rng.randint(100000,700000),d,'Synthetic operating revenue'])
            w.writerow([f'SYN-{seed}-{i}-E','outflow',rng.randint(30000,120000),d,'Synthetic operating expense'])
            if d.day==1:w.writerow([f'SYN-{seed}-{i}-M','outflow',2500000,d,'Synthetic rent'])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',default='synthetic_transactions.csv');p.add_argument('--seed',type=int,default=42);p.add_argument('--days',type=int,default=365);p.add_argument('--end',type=date.fromisoformat,default=date.today());a=p.parse_args();
    if not 1<=a.days<=1000:p.error('days must be 1–1000')
    generate(a.output,a.seed,a.days,a.end)
