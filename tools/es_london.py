"""Paired, unoptimised ES opening trials. See docs/research/es-london-phase8.md."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
from es_directional_data import clocks, load
from es_context_trials import race, metrics


def signals(b):
    bias = int(np.sign(b[14,3]-b[0,0]))
    if bias:
        yield 'Drive',15,bias
    hi,lo = b[:15,1].max(),b[:15,2].min()
    for t in range(20,61,5):
        c = b[t-1,3]
        if c>hi or c<lo:
            yield 'Break',t,1 if c>hi else -1
            break


def hour(b,t,side):
    path = b[t:t+60]
    moves = (path[:,1:3]-path[0,0])*side*50
    high = np.maximum.accumulate(np.maximum(0,moves.max(axis=1)))
    low = moves.min(axis=1)
    return dict(FixedHourGross=50*side*(path[-1,3]-path[0,0]),FixedHourPeak=high[-1],
                FixedHourLow=low.min(),FixedHourWithinDD=(high-low).max())


def intervals(values):
    n = len(values)
    rng = np.random.default_rng(8)
    means = []
    for _ in range(100):
        starts = rng.integers(n,size=(100,(n+19)//20,1))
        idx = (starts+np.arange(20)).reshape(100,-1)[:,:n]%n
        means.extend(values[idx].mean(axis=1))
    return np.percentile(means,[2.5,97.5],axis=0)


def run(study,archive,out):
    out.mkdir(exist_ok=True)
    cal,_,tape,audit = load(study,archive)
    audit.to_csv(out/'coverage.csv',index=False)
    days = audit.groupby('Date').Accepted.all()
    dates = days[days].index
    windows,trades = [],[]
    for d in dates:
        for session,m in [('London',clocks(d)[0][0]),('NY',570)]:
            b = tape[d][m:m+120]
            base = dict(Date=d,Contract=cal[d],Session=session,OpenMinuteET=m)
            windows.append(dict(**base,Range=b[:,1].max()-b[:,2].min(),Volume=b[:,4].sum()))
            for event,t,sign in signals(b):
                for action,side in [('Follow',sign),('Fade',-sign)]:
                    r = race(tape[d],m+t,side,4)
                    best = race(tape[d],m+t,side,4,True)
                    trades.append(dict(**base,Policy=event+action,**r,BestGross=best['Gross'],
                                        **hour(b,t,side)))
    w = pd.DataFrame(windows)
    w.to_csv(out/'windows.csv',index=False)
    print(w.groupby('Session')[['Range','Volume']].median())
    df = pd.DataFrame(trades)
    df['Net'] = df.Gross-30
    df.to_csv(out/'trades.csv',index=False)
    summary,groups,paired = [],[],[]
    for p,g in df.groupby('Policy'):
        daily = g.pivot(index='Date',columns='Session',values='Net').reindex(dates).fillna(0)
        daily['Difference'] = daily.London-daily.NY
        ci = intervals(daily.to_numpy())
        for i,k in enumerate(daily.columns):
            paired.append(dict(Policy=p,Series=k,Mean=daily[k].mean(),Lower=ci[0,i],Upper=ci[1,i]))
        for s,h in g.groupby('Session'):
            key = dict(Policy=p,Session=s)
            r = h.to_dict('records')
            summary.append(dict(**key,**metrics(r),Gross=h.Gross.sum(),NetPerTrade=h.Net.mean(),
                                Light=metrics(r,17.5)['Net'],Harsh=metrics(r,55)['Net'],
                                TargetFirst=h.BestGross.sum()-30*len(h)))
            for kind,labels in [('Year',dates.str[:4]),('Contract',cal.loc[dates].values)]:
                for label in pd.unique(labels):
                    subset = dates[labels==label]
                    a = h[h.Date.isin(subset)]
                    groups.append(dict(**key,Group=kind,Label=label,Days=len(subset),
                                       TradesPer60=60*len(a)/len(subset),**metrics(a.to_dict('records'))))
    for name,rows in [('summary',summary),('segments',groups),('paired',paired)]:
        result = pd.DataFrame(rows)
        result.to_csv(out/(name+'.csv'),index=False)
        if name!='segments':
            print(result.round(2).to_string(index=False))
    # Post hoc decomposition. The same entries, held for a full hour without barriers.
    diagnostics,details = [],[]
    for (p,s),h in df.groupby(['Policy','Session']):
        signed = h.FixedHourGross
        alt = h.copy()
        for k in ('Gross','Peak','Low','WithinDD'):
            alt[k] = h['FixedHour'+k]
        alt['Ambiguous'] = False
        for group,labels in [('Year',alt.Date.str[:4]),('Contract',alt.Contract)]:
            for label,part in alt.groupby(labels):
                details.append(dict(Policy=p,Session=s,Group=group,Label=label,
                                    **metrics(part.to_dict('records'))))
        risk = metrics(alt.to_dict('records'))

        diagnostics.append(dict(Policy=p,Session=s,N=len(h),TimeExits=(h.Reason=='Time').sum(),
                                HourDD=risk['DD'],FirstTouch=risk['FirstTouch'],
                                ExBestTrade=risk['Net']-signed.max()+30,
                                HourGross=signed.sum(),HourNet=signed.sum()-30*len(h),
                                HourGrossPerTrade=signed.mean(),MedianAbsolutePoints=signed.abs().median()/50,
                                PositiveShare=(signed>0).mean(),FlatShare=(signed==0).mean()))
    pd.DataFrame(details).to_csv(out/'hour_segments.csv',index=False)
    pd.DataFrame(diagnostics).to_csv(out/'diagnostics.csv',index=False)
    if (out/'tick_minutes.csv').exists():
        crosscheck(tape,cal,out)


def crosscheck(tape,cal,out):
    df = pd.read_csv(out/'tick_minutes.csv')
    rows = []
    for (d,c,s),g in df.groupby(['Date','Contract','Session']):
        if cal.get(d)!=c:
            continue
        raw = tape[d][g.MinuteET.values]
        valid = np.isfinite(raw).all(axis=1)
        diff = raw[valid]-g[['Open','High','Low','Close','Volume']].values[valid]
        rows.append(dict(Date=d,Contract=c,Session=s,Compared=len(diff),
                         OHLCMismatch=(diff[:,:4]!=0).any(axis=1).sum(),
                         VolumeMismatch=(diff[:,4]!=0).sum(),ArchiveMinusTicks=diff[:,4].sum()))
    pd.DataFrame(rows).to_csv(out/'reconciliation.csv',index=False)


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
