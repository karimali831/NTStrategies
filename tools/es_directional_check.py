"""Post hoc check of direct dollar regression, retaining timeouts."""
from pathlib import Path
import argparse
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits
from es_context_trials import metrics
from es_directional import decisions, design, folds
from es_directional_data import load
from es_directional_execution import schedule, barrier


def fit_net(x, target):
    X = design(x)
    forecast = np.full((len(x),2),np.nan)
    with threadpool_limits(limits=1):
        for _, before, test in folds(x):
            train = before & np.isfinite(X).all(axis=1)
            scaler = StandardScaler().fit(X[train])
            model = Ridge(alpha=400).fit(scaler.transform(X[train]),target[train])
            forecast[test] = model.predict(scaler.transform(X[test]))
    return forecast


def check(study,archive,out):
    cal,days,tape,_ = load(study,archive)
    x = decisions(cal,days,tape)
    target = np.array([[barrier(tape[r.Date][r.Minute:r.Minute+r.Horizon],s,8)["Gross"]-30
                        for s in (1,-1)] for r in x.itertuples()])
    x[["Buy","Sell"]] = fit_net(x,target)
    x["RidgeSide"] = np.where(x[["Buy","Sell"]].max(axis=1)<40,0,np.where(x.Buy>x.Sell,1,-1))
    pred = pd.read_csv(out/"predictions.csv.gz")
    z = pred[pred.Width==8].merge(x[["ID","Contract","Horizon","RidgeSide","Buy","Sell"]],on="ID",validate="1:1")
    z.to_csv(out/"dollar_predictions.csv.gz",index=False,float_format="%.9g")
    summary, ledger = [], []
    for region,mask in [("Both",z.Width==8),("London",z.Window.str.startswith("London")),
                        ("NY",~z.Window.str.startswith("London"))]:
        rows = list(z[mask].sort_values(["Date","Minute"]).itertuples())
        for policy in ("Logit","Ridge"):
            t = schedule(rows,tape,policy)
            ledger.extend(dict(Region=region,**r) for r in t)
            summary.append(dict(Region=region,Model=policy,**metrics(t),
                                Gross=metrics(t,0)["Net"],Stress=metrics(t,55)["Net"],
                                Timeouts=sum(r["Reason"]=="Time" for r in t)))
    pd.DataFrame(ledger).to_csv(out/"followup_trades.csv",index=False)
    pd.DataFrame(summary).to_csv(out/"followup.csv",index=False)
    if not (z.RidgeSide.isin([-1,0,1]).all() and z.Buy.notna().all()):
        raise ValueError("Missing model estimates")
    old = pd.read_csv(out/"trades.csv").query('Policy=="Logit" and Width==8')
    replay = pd.DataFrame(ledger).query('Region=="Both" and Policy=="Logit"')
    if not old.ID.tolist()==replay.ID.tolist():
        raise ValueError("Primary reproduction failed")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for a in ("study","archive","out"):
        p.add_argument(a,type=Path)
    args = p.parse_args()
    check(args.study,args.archive,args.out)
