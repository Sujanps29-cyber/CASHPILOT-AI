"""Reproduce EDA from an authenticated Analytics JSON export; no database credentials needed.
Run: python backend/scripts/analyze_export.py export.json --out analysis-output
Optional matplotlib generates PNG charts; CSV and summary JSON need only stdlib.
"""
import argparse,csv,json,statistics
from pathlib import Path

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('snapshot',type=Path);p.add_argument('--out',type=Path,default=Path('analysis-output'));args=p.parse_args()
    d=json.loads(args.snapshot.read_text(encoding='utf-8'));args.out.mkdir(parents=True,exist_ok=True)
    for key in ('daily','monthly','aging','customers','expenses','receipts','delay_distribution'):
        rows=d[key]
        if rows:
            with (args.out/f'{key}.csv').open('w',encoding='utf-8',newline='') as f:
                w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    def corr(a,b):
        try:return statistics.correlation(a,b)
        except statistics.StatisticsError:return None
    daily=d['daily'];keys=['inflow','outflow','net','balance'];matrix={a:{b:corr([x[a] for x in daily],[x[b] for x in daily]) for b in keys} for a in keys}
    summary={'source':str(args.snapshot),'range':[d['start'],d['end']],'currency':d['currency'],'monetary_unit':'minor units','quality':d['quality'],'transaction_stats':d['transaction_stats'],'customer_missing_values':{k:sum(c.get(k) is None for c in d['customers']) for k in ('average_delay_days','on_time_pct')},'daily_pearson_correlations':matrix,'limitations':'Aggregate snapshot, not raw invoice-level data. Correlations are descriptive, not causal; net and balance are mechanically related to flows. Data provenance is not independently verified.'}
    (args.out/'summary.json').write_text(json.dumps(summary,indent=2,allow_nan=False),encoding='utf-8')
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except ImportError:
        print('CSV and summary generated. Install matplotlib in a separate research environment for PNG charts.');return
    def save(name):plt.tight_layout();plt.savefig(args.out/f'{name}.png',dpi=160);plt.close()
    plt.figure(figsize=(10,4));plt.plot([x['date'] for x in daily],[x['balance']/100 for x in daily],label='Closing balance');plt.axhline(d['reserve']/100,linestyle='--',label='Configured reserve');plt.xticks(range(0,len(daily),max(1,len(daily)//6)),rotation=30);plt.ylabel(d['currency']);plt.legend();plt.title('Historical cash balance');save('cash_balance')
    monthly=d['monthly'];x=list(range(len(monthly)));plt.figure(figsize=(10,4));plt.bar([i-.2 for i in x],[m['inflow']/100 for m in monthly],width=.4,label='Inflow');plt.bar([i+.2 for i in x],[m['outflow']/100 for m in monthly],width=.4,label='Outflow');plt.xticks(x,[m['date'] for m in monthly],rotation=45);plt.ylabel(d['currency']);plt.legend();plt.title('Monthly cash movement');save('monthly_cash')
    aging=d['aging'];x=list(range(len(aging)));plt.figure(figsize=(8,4));plt.bar([i-.2 for i in x],[m['receivable']/100 for m in aging],width=.4,label='Receivable');plt.bar([i+.2 for i in x],[m['payable']/100 for m in aging],width=.4,label='Payable');plt.xticks(x,[m['bucket'] for m in aging]);plt.ylabel(d['currency']);plt.legend();plt.title('Invoice aging');save('aging')
    delay=d['delay_distribution'];plt.figure(figsize=(7,4));plt.bar([x['label'] for x in delay],[x['count'] for x in delay]);plt.ylabel('Fully settled invoices');plt.title('Settlement delay distribution');save('delays')
    print(f'EDA outputs saved to {args.out}')
if __name__=='__main__':main()
