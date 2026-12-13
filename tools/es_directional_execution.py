"""Phase 7 symmetrical bracket screen, with open-equity and slippage stress."""
from datetime import date
import numpy as np
import pandas as pd
from es_context_trials import metrics


def barrier(path,side,w,optimistic=False):
    entry = path[0,0]
    high = worst = low = 0.
    for i,bar in enumerate(path):
        o,h,l,c = (bar[:4]-entry)*side
        if side<0:
            h,l = l,h
        both = l<=-w and h>=w+.25 and -w<o<w+.25
        if o<=-w:
            value = h = l = o
            reason = "GapStop"
        elif o>=w+.25:
            value = h = l = w
            reason = "GapTarget"
        elif l<=-w and not (optimistic and both):
            value = l = -w
            h = min(w,h)
            reason = "Stop"
        elif h>=w+.25:
            value = h = w
            l = max(-w,l)
            reason = "Target"
        else:
            value,reason = c,"Time"
        high,low = max(high,h),min(low,l)
        worst = max(worst,high-l)
        if reason!="Time" or i==len(path)-1:
            return dict(Entry=entry,Exit=entry+value*side,Bars=i+1,Reason=reason,
                        Gross=50*value,Peak=50*high,Low=50*low,WithinDD=50*worst,
                        Ambiguous=bool(both))


def hurdle(w):
    return .5+70/(100*w)


def direction(r,policy):
    if policy=="Ridge":
        return int(r.RidgeSide)
    if policy=="Long":
        return 1
    if policy=="Momentum":
        return int(np.sign(r.Move30))
    p = r.State if policy=="State" else r.Logit
    if policy!="LogitAll" and max(p,1-p)+1e-12<hurdle(r.Width):
        return 0
    return 1 if p>=.5 else -1


def schedule(records,tape,policy,optimistic=False):
    day = None
    trades = []
    for r in records:
        if r.Date!=day:
            day = r.Date
            count = wins = losses = busy = 0
        if r.Minute<busy or count>=3 or wins>=2 or losses>=2:
            continue
        side = direction(r,policy)
        if side==0:
            continue
        path = tape[day][r.Minute:r.Minute+r.Horizon]
        t = barrier(path,side,r.Width,optimistic)
        busy = r.Minute+t["Bars"]
        wins += t["Gross"]>0
        losses += t["Gross"]<0
        count += 1
        trades.append(dict(Policy=policy,Width=r.Width,ID=r.ID,Date=day,Contract=r.Contract,
                           Window=r.Window,Start=r.Minute,End=busy,Side=side,**t))
    return trades


def interval(dates,trades):
    first = date.fromisoformat(min(dates))
    week = lambda d:(date.fromisoformat(d)-first).days//7
    n = week(max(dates))+1
    pnl = np.zeros(n)
    for t in trades:
        pnl[week(t["Date"])] += t["Gross"]-30
    starts = np.random.default_rng(710).integers(n,size=(10000,(n+3)//4))
    blocks = (starts[:,:,None]+np.arange(4))%n
    return np.percentile(pnl[blocks.reshape(10000,-1)[:,:n]].sum(axis=1),[1.25,98.75])


def portfolios(scored,tape,out):
    tests,ledger,periods,rates,rolling = [],[],[],[],[]
    calendar = scored.drop_duplicates("Date").set_index("Date").Contract
    months = sorted({d[:7] for d in calendar.index})
    for w,frame in scored.groupby("Width"):
        records = list(frame.sort_values(["Date","Minute"]).itertuples())
        for policy in ("Logit","State","LogitAll","Long","Momentum","Cash"):
            if policy=="Cash" and w!=8:
                continue
            key = dict(Policy=policy,Width=w)
            trades = [] if policy=="Cash" else schedule(records,tape,policy)
            ledger.extend(trades)
            optimistic = schedule(records,tape,policy,True) if any(t["Ambiguous"] for t in trades) else trades
            for year in sorted({d[:4] for d in calendar.index}):
                subset = [t for t in trades if t["Date"].startswith(year)]
                periods.append(dict(**key,Year=year,**metrics(subset),Stress=metrics(subset,55)["Net"]))
            freq = []
            for c in calendar.unique():
                subset = [t for t in trades if t["Contract"]==c]
                days = int((calendar==c).sum())
                freq.append(20*len(subset)/days)
                rates.append(dict(**key,Contract=c,Days=days,Per20=freq[-1],**metrics(subset)))
            windows = []
            for i in range(len(months)-12):
                first,last = months[i],months[i+11]
                sub = metrics([t for t in trades if first<=t["Date"][:7]<=last])
                rolling.append(dict(**key,From=first,Through=last,**sub))
                windows.append(sub["Net"])
            stress = metrics(trades,55)
            active = {t["Date"] for t in trades}
            primary = w==8 and policy in ("State","Logit")
            lo,hi = interval(calendar.index,trades) if primary else (None,None)
            tests.append(dict(**key,Primary=primary,**metrics(trades),Gross=metrics(trades,0)["Net"],
                              Light=metrics(trades,17.5)["Net"],Stress=stress["Net"],StressDD=stress["DD"],
                              TargetFirst=metrics(optimistic)["Net"],MinRolling=min(windows),
                              MaxRolling=max(windows),MinPer20=min(freq),MedianPer20=np.median(freq),
                              MaxPer20=max(freq),Consistent=min(freq)>=np.median(freq)/2>0,
                              ActiveDays=len(active),IdleMonths=len(set(months[:-1])-{d[:7] for d in active}),
                              Low975=lo,High975=hi))
    for name,data in [("portfolios",tests),("trades",ledger),("years",periods),
                      ("contracts",rates),("rolling",rolling)]:
        pd.DataFrame(data).to_csv(out/(name+".csv"),index=False)
