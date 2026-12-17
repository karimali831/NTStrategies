"""Price the frozen baseline and expansion from newly recorded ES minutes. No native MES fills."""
import argparse
import csv
from collections import defaultdict
from datetime import date
from pathlib import Path
import sys

import structural_phase4 as p4
import structural_phase5 as p5
from check_mes_structural_playback import ES, SHORT, LONG, calendar, check, lines, marker, read


def latest(path):
    if (path/'actions.csv').is_file():
        return path
    root=path/ES if (path/ES).is_dir() else path
    runs=[p.parent for p in root.glob('PlaybackDates/ES_??-??/*/rth.csv')]
    check(runs, 'Need a new ES PlaybackDates recording')
    return max(runs, key=lambda d:(d.name[:15],(d/'actions.csv').stat().st_mtime_ns))


def simulate(ds, symbol, rows):
    bars={}
    core=[]
    shorts=[]
    d=date.fromisoformat(ds)
    for r in rows:
        t=int(r['Minute'])
        check(r['Contract']==symbol and r['Date']==ds and t==571+len(bars), 'Unmatched ES minute on '+ds)
        prices=tuple(float(r[k])*4 for k in ('Open','High','Low','Close'))
        check(all(x.is_integer() and x>0 for x in prices), 'Bad ES tick on '+ds)
        bars[t]=tuple(map(int,prices))
        o,h,l,c=bars[t]
        check(h>=max(o,c) and l<=min(o,c), 'Bad ES OHLC on '+ds)
        setup=r['Setup']
        if not setup:
            continue
        if setup in SHORT:
            check(not core and not shorts and 575<=t<=720 and t%5==0, 'Short priority on '+ds)
            shorts.append(p5.Signal(t,setup,-1))
        else:
            check(setup in LONG and 575<=t<=900 and (not core or t>=core[-1][0]+60),'Core reservation on '+ds)
            core.append((t,setup))
    check(len(bars)==390,'Incomplete ES recording on '+ds)
    slots=[]
    for j,(t,setup) in enumerate(core):
        entry=bars[t+1][0]
        path=[tuple(x-entry for x in bars[i]) for i in range(t+1,t+61)]
        slots.append(p4.Slot(j,d,symbol,setup,t,entry/4,0,0,path))
    events=[]
    if shorts:
        day=p5.Day(d,symbol,0,0,bars,{},False,shorts,core[0][0] if core else 999,False)
        events.append(p5.execute(day,shorts[0],p5.EXITS['B18']))
    for s,trade in zip(slots,p4.run(slots,p5.BASE)):
        if trade.Qty:
            events.append(p5.Fill(d,s.setup,s.minute,1,trade,False))
    return events


def review(run, full=False):
    actions=read(run,'actions')
    symbol=marker(actions,'Contract')
    check(marker(actions,'Window')=='PlaybackDates' and actions[-1]['Action'] in ('Captured','Finished','Published')
          and not lines(actions,'Fault'), 'Need a finalized ES PlaybackDates recording')
    ds=[a['TimeET'][:10] for a in lines(actions,'Session')]
    check(ds and ds==sorted(set(ds)),'No sessions or unordered dates')
    if full:
        check(marker(actions,'Calendar')=='Phase5', '--full requires Match Phase 5 dates')
        wanted=calendar('M'+symbol)
        if ds!=wanted:
            missing=sorted(set(wanted)-set(ds))
            extra=sorted(set(ds)-set(wanted))
            raise ValueError(f'Incomplete Phase 5 expiry for {symbol}. '
                             f'{len(wanted)-len(missing)}/{len(wanted)} study sessions captured. '
                             f'Missing {missing}, extra {extra}')
    rows=defaultdict(list)
    for r in read(run,'rth'):
        rows[r['Date']].append(r)
    check(list(rows)==ds,'Recorded dates differ from ES session markers')
    check([int(a['Value']) for a in lines(actions,'Session')]==
          [sum(r['Setup'] in LONG for r in rows[d]) for d in ds],'ES core count mismatch')
    events=[e for day in ds for e in simulate(day,symbol,rows[day])]
    print(f'{symbol} | {ds[0]} to {ds[-1]} | {len(ds)} sessions | ES prices at MES size, modeled costs only')
    for label, included in [('Longs', [e for e in events if e.side==1]),('Combined',events)]:
        stats=p4.metrics([e.trade for e in included])
        print(f'{label} | {len(included)} trades | net {stats["Net"]:,.2f} | open DD {stats["OpenDD"]:,.2f}')
    return events


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path',type=Path,help='NinjexData, ES parent or exact ES run')
    parser.add_argument('--full',action='store_true',help='require the complete Phase 5 expiry')
    parser.add_argument('--out',type=Path,help='optional new modeled CSV, never overwrites an existing file')
    args=parser.parse_args()
    try:
        directory=latest(args.path)
        print('Source',directory)
        result=review(directory,args.full)
        if args.out and result:
            p4.write(args.out,[dict(Date=e.day,Setup=e.setup,Minute=e.minute,Side=e.side,
                                   Pricing='ES proxy',**e.trade._asdict()) for e in result])
    except (ValueError,TypeError,KeyError,csv.Error,IndexError,OSError) as exc:
        sys.exit('REVIEW | '+str(exc))
