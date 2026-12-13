"""ES Phase 7. Completed-candle features and chronological forecasts."""
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from es_directional_data import WINDOWS, clocks

WIDTHS = (2,4,6,8,10)
STATES = ("Volatility","Participation","Direction","Location","Extension","Efficiency","Relationship")
CONTINUOUS = ("Slot","ATRrank","VolumeRank","Spread","Slope","VWAPdist","Move30",
              "Eff30","PriorMove","PriorRange","NowMove","Position","Relation")


def decisions(cal, by_day, tape):
    rows = []
    for d, contract in cal.items():
        windows = clocks(d)
        anchor = windows[0][0]
        g = by_day[d].to_dict("records")
        for w,(start,end) in enumerate(windows):
            london = w<2
            origin = anchor if london else 570
            cutoff = 570 if london else 960
            if not np.isfinite(tape[d][origin,0]):
                continue
            # Index 0 closes at 18:05 previous day, 71 at midnight.
            before = g[0 if london else 72+anchor//5:72+origin//5]
            prior = before[-1]["Close"]-before[0]["Open"]
            extent = max(x["High"] for x in before)-min(x["Low"] for x in before)
            for minute in range(start,end,15):
                j = 71+minute//5
                b = g[j]
                c, atr = b["Close"], b["ATR14"]
                if not np.isfinite(atr) or atr<=0:
                    raise ValueError(f"Invalid ATR {d} {minute}")
                hi,lo = (b["AsiaH"],b["AsiaL"]) if london else (b["PMH"],b["PML"])
                if not np.isfinite([hi,lo]).all():
                    raise ValueError(f"Missing reference {d} {minute}")
                now = c-g[72+origin//5]["Open"] if minute>origin else 0.
                rows.append(dict(Date=d,Contract=contract,Minute=minute,Window=WINDOWS[w],
                                 Slot=(minute-start)/(end-start),Horizon=min(60,cutoff-minute),
                                 ATR=atr,Volume=b["Volume"],Close=c,VWAP=b["VWAP"],
                                 Spread=(b["EMA9"]-b["EMA21"])/atr,
                                 Slope=(b["EMA21_15m"]-g[j-3]["EMA21_15m"])/atr,
                                 VWAPdist=(c-b["VWAP"])/atr,Move30=(c-g[j-6]["Close"])/atr,
                                 Eff30=b["Efficiency30"],PriorMove=prior/atr,
                                 PriorRange=extent/atr,NowMove=now/atr,
                                 Position=int(c>hi)-int(c<lo),Relation=np.sign(now*prior)))
    x = pd.DataFrame(rows)
    for col in ("ATR","Volume"):
        rank = "ATRrank" if col=="ATR" else "VolumeRank"
        x[rank] = x.groupby(["Window","Slot"])[col].transform(
            lambda a:a.rolling(21).apply(lambda z:np.mean(z[:-1]<=z[-1]),raw=True))
        x["Volatility" if col=="ATR" else "Participation"] = np.select(
            [x[rank].isna(),x[rank]<=.25,x[rank]>=.75],["Unknown","Low","High"],"Normal")
    x["Direction"] = np.select([x.Spread>.25,x.Spread<-.25],["Up","Down"],"Flat")
    x["Location"] = x.Position.map({-1:"Below",0:"Inside",1:"Above"})
    x["Extension"] = np.where(x.VWAPdist.abs()>=2,"Extended","Normal")
    x["Efficiency"] = np.select([x.Eff30<.25,x.Eff30>.6],["Low","High"],"Normal")
    x["Relationship"] = x.Relation.map({-1:"Reversal",0:"Flat",1:"Continuation"})
    x["Quarter"] = pd.to_datetime(x.Date).dt.to_period("Q").astype(str)
    x["ID"] = x.index
    return x


def touch(path, width):
    o,h,l = path[:,:3].T
    top, bottom = o[0]+width, o[0]-width
    idx = np.flatnonzero((h>=top)|(l<=bottom))
    if not idx.size:
        return "Timeout",len(path)
    i = idx[0]
    if o[i]>=top:
        return "Up",i+1
    if o[i]<=bottom:
        return "Down",i+1
    if h[i]>=top and l[i]<=bottom:
        return "Both",i+1
    return ("Up" if h[i]>=top else "Down"),i+1


def outcomes(x,tape):
    rows = []
    for r in x.itertuples():
        p = tape[r.Date][r.Minute:r.Minute+r.Horizon]
        entry = p[0,0]
        if not np.isfinite(p).all() or len(p)!=r.Horizon:
            raise ValueError(r.ID)
        high,low = p[:,1].max(),p[:,2].min()
        row = dict(ID=r.ID,Entry=entry,MaxUp=high-entry,MaxDown=entry-low,
                   Move=p[-1,3]-entry,VWAPInRange=low<=r.VWAP<=high)
        for w in WIDTHS:
            row[f"Touch{w}"],row[f"Delay{w}"] = touch(p,w)
        rows.append(row)
    return pd.DataFrame(rows).set_index("ID",drop=False)


def smoothed(train, test, columns):
    counts = train.groupby(columns).y.agg(["sum","size"])
    probs = (counts["sum"]+10)/(counts["size"]+20)
    return test[columns].join(probs.rename("p"),on=columns).p.fillna(.5).to_numpy()


def folds(x):
    for q in sorted(x.loc[x.Date>="2025","Quarter"].unique()):
        before = x.loc[x.Quarter<q,"Date"]
        if before.nunique()<2:
            raise ValueError("Insufficient training history")
        yield q,x.Date<before.max(),x.Quarter==q


def design(x):
    num = x[list(CONTINUOUS)].clip(-10,10)
    win = pd.get_dummies(x.Window,dtype=float)
    return np.column_stack([num,win]+[win.mul(num[k],axis=0) for k in ("Spread","VWAPdist","Move30")])


def forecasts(x, y):
    X = design(x)
    predictions, audit = [], []
    with threadpool_limits(limits=1):
        for q, earlier, test in folds(x):
            for w in WIDTHS:
                label = y[f"Touch{w}"].map({"Up":1,"Down":0})
                train = earlier & label.notna() & np.isfinite(X).all(axis=1)
                if not np.isfinite(X[test]).all():
                    raise ValueError("Missing test features")
                fit = x.loc[train].assign(y=label[train])
                scaler = StandardScaler().fit(X[train])
                model = LogisticRegression(C=.01,solver="lbfgs",max_iter=500)
                model.fit(scaler.transform(X[train]),fit.y)
                if model.n_iter_[0]>=500:
                    raise ValueError("Convergence failure")
                check = x.loc[test]
                probs = model.predict_proba(scaler.transform(X[test]))[:,1]
                predictions.append(pd.DataFrame(dict(ID=check.ID,Width=w,
                    WindowRate=smoothed(fit,check,["Window"]),
                    State=smoothed(fit,check,["Window","Direction"]),Logit=probs)))
                audit.append(dict(Quarter=q,Width=w,FitN=len(fit),LastFit=fit.Date.max(),
                                  FirstScore=check.Date.min(),LastScore=check.Date.max(),Scored=len(check)))
    return pd.concat(predictions,ignore_index=True),pd.DataFrame(audit)
