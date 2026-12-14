"""Compare one or more NT session logs with a frozen Phase 12 directory."""
import argparse
from pathlib import Path
import pandas as pd

KEY=['Date','Contract']
TRADE=['Entry','Exit','EndET','Net','Gross','Peak','Low','WithinDD','ClosedAbove','LondonAbove','Reason']
DAY=['Status','MinuteET','Open','AsiaH','AsiaEndET']


def compare(reference,logs,start='',end='',contract=None):
    cal=pd.read_csv(reference/'calendar.csv')
    ledger=pd.read_csv(reference/'baseline_v1.csv')
    expected=cal.merge(ledger[KEY+TRADE],on=KEY,how='left',validate='1:1')
    observed=pd.concat([pd.read_csv(p) for p in logs],ignore_index=True)
    if not set(KEY+DAY+TRADE)<=set(observed):
        raise ValueError('Expected sessions.csv with Phase 13A fields')
    if observed[KEY].isna().any().any() or observed.duplicated(KEY).any():
        raise ValueError('Duplicate or empty session key. Use one run per date and expiry.')
    def restrict(x):
        if start:
            x=x[x.Date>=start]
        if end:
            x=x[x.Date<=end]
        if contract:
            x=x[x.Contract==contract]
        return x.set_index(KEY)
    e,a=map(restrict,(expected,observed))
    if e.empty:
        raise ValueError('No reference dates in requested window')
    errors=[]
    def record(key,col,old,new):
        errors.append([*key,col,old,new])
    for k in e.index.difference(a.index):
        record(k,'Missing',e.at[k,'Status'],'')
    for k in a.index.difference(e.index):
        record(k,'OutsideReference','',a.at[k,'Status'])
    for k in e.index.intersection(a.index):
        for col in DAY+(TRADE if e.at[k,'Status']=='Trade' else []):
            old,new=e.at[k,col],a.at[k,col]
            if col in ('LondonAbove','ClosedAbove'):
                old,new=str(old).lower(),str(new).lower()
            if old!=new and not (pd.isna(old) and pd.isna(new)):
                record(k,col,old,new)
    return len(e),int((e.Status=='Trade').sum()),pd.DataFrame(errors,columns=KEY+['Field','Expected','Actual'])


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('reference',type=Path)
    ap.add_argument('logs',nargs='+',type=Path)
    ap.add_argument('--start')
    ap.add_argument('--end')
    ap.add_argument('--contract')
    ap.add_argument('--out',default='differences.csv')
    args=ap.parse_args()
    n,t,errors=compare(args.reference,args.logs,args.start,args.end,args.contract)
    errors.to_csv(args.out,index=False)
    print(f'{n} expected sessions, {t} expected trades, {len(errors)} differences')
    raise SystemExit(int(not errors.empty))
