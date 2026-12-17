"""Price protected and legacy MES portfolios from ES minutes. No native MES fills."""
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


def reduced(bars, t):
    """ES opening range and rolling range. Keys are ET close minutes, prices in ticks."""
    def width(end):
        window=[bars[m] for m in range(end-4,end+1)]
        return max(b[1] for b in window)-min(b[2] for b in window)
    check(t>=575, 'Need five complete ES bars for sizing')
    return width(575)>=80 or width(t)>=60


def size(hot, net, stopped=False, es=False, small=False):
    budget=600 if small else 1400
    if stopped or net<=-budget:
        return 0
    if es:
        return int(not hot and net+1400>=1030)
    maximum=(1 if hot else 3) if small else (2 if hot else 7)
    return min(maximum, int((budget+net)//164))


def simulate(ds, symbol, rows, protected=False, expanded=True, partial=False, es=False, small=False):
    check(not small or (protected and not es), 'Smaller sizes require the protected MES model')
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
    check(len(bars)==390 or (partial and 0<len(bars)<390),'Incomplete ES recording on '+ds)
    check(all(t+60 in bars for t,_ in core) and all(sig.minute+55 in bars for sig in shorts),
          'Incomplete position window on '+ds)
    if es:
        check(protected and not expanded,'ES control must use protected longs only')
    slots=[]
    for j,(t,setup) in enumerate(core):
        entry=bars[t+1][0]
        path=[tuple(x-entry for x in bars[i]) for i in range(t+1,t+61)]
        slots.append(p4.Slot(j,d,symbol,setup,t,entry/4,0,0,path))
    events=[]
    if shorts and expanded:
        day=p5.Day(d,symbol,0,0,bars,{},False,shorts,core[0][0] if core else 999,False)
        plan=p5.EXITS['B18']
        events.append(p5.execute(day,shorts[0],plan._replace(qty=2) if small else plan))
    if protected:
        net=sum(e.trade.Net for e in events)
        for s in slots:
            qty=size(reduced(bars,s.minute),net,es=es,small=small)
            if not qty:
                continue
            rule=p4.Rule('ES','P20','L2') if es else p4.Rule('M'+str(qty),'P32','L2')
            trade=p4.trade(s,rule)
            events.append(p5.Fill(d,s.setup,s.minute,1,trade,False))
            net+=trade.Net
            if trade.Reason=='Initial' or net<=-(600 if small else 1400):
                break
        return events
    for s,trade in zip(slots,p4.run(slots,p5.BASE)):
        if trade.Qty:
            events.append(p5.Fill(d,s.setup,s.minute,1,trade,False))
    return events


def review(run, full=False, protected=None, expanded=True, partials=False, small=False):
    actions=read(run,'actions')
    symbol=marker(actions,'Contract')
    tagged=bool(lines(actions,'Risk'))
    if tagged:
        check(marker(actions,'Risk')=='Protected1','Unknown risk version')
    if protected is None:
        protected=tagged or small
    check(not small or protected, 'Smaller sizes require the protected model')
    partial={a['TimeET'][:10] for a in lines(actions,'Partial')}
    if partials:
        check(not full and partial and actions[-1]['Action']=='Incomplete',
              'Research mode requires a partial recording without --full')
        print('RESEARCH ONLY | Incomplete recording. Including available windows on',sorted(partial))
    else:
        check(not partial and actions[-1]['Action'] in ('Captured','Finished','Published'),
              'Need a finalized ES PlaybackDates recording')
    check(marker(actions,'Window')=='PlaybackDates' and not lines(actions,'Fault'),
          'Need a fault-free ES PlaybackDates recording')
    ds=[a['TimeET'][:10] for a in actions if a['Action'] in ('Session','Partial')]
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
          [sum(r['Setup'] in LONG for r in rows[d]) for d in ds if d not in partial],'ES core count mismatch')
    print(f'{symbol} | {ds[0]} to {ds[-1]} | {len(ds)} dates | ES prices at MES size, modeled costs only',
          'ProtectedSmall1' if small else 'Protected1' if protected else 'Phase5')
    # Shorts can reduce the long budget. A core-only run must start from raw signals.
    for both in ([False, True] if expanded else [False]):
        events=[e for day in ds for e in simulate(day,symbol,rows[day],protected,both,day in partial,small=small)]
        stats=p4.metrics([e.trade for e in events])
        label='Combined' if both else 'Longs'
        print(f'{label} | {len(events)} trades | net {stats["Net"]:,.2f} | open DD {stats["OpenDD"]:,.2f}')
    return events


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path',type=Path,help='NinjexData, ES parent or exact ES run')
    parser.add_argument('--full',action='store_true',help='require the complete Phase 5 expiry')
    parser.add_argument('--out',type=Path,help='optional new modeled CSV, never overwrites an existing file')
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--protected',action='store_true',help='apply the protected model even to older captures')
    mode.add_argument('--small',action='store_true',help='protected model with 3/1 long and 2 short MES')
    mode.add_argument('--phase5',action='store_true',help='offline comparison with original uncapped long model')
    parser.add_argument('--core',action='store_true',help='run without shorts or their daily P&L')
    parser.add_argument('--research-partials',action='store_true',help='exploratory only, include flagged short days with complete trade windows')
    args=parser.parse_args()
    try:
        directory=latest(args.path)
        print('Source',directory)
        result=review(directory,args.full,True if args.protected else False if args.phase5 else None,
                      not args.core,args.research_partials,args.small)
        if args.out and result:
            p4.write(args.out,[dict(Date=e.day,Setup=e.setup,Minute=e.minute,Side=e.side,
                                   Pricing='ES proxy',**e.trade._asdict()) for e in result])
    except (ValueError,TypeError,KeyError,csv.Error,IndexError,OSError) as exc:
        sys.exit('REVIEW | '+str(exc))
