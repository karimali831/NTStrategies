"""Run Phase 7 from the original mixed archive and the extracted study directory."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from es_context_trials import digest
from es_directional_data import load
from es_directional import decisions, outcomes, forecasts, STATES, WIDTHS
from es_directional_execution import barrier, portfolios, hurdle


def descriptive(x,y,tape,out):
    tables, controls = [], []
    for w in WIDTHS:
        z = x[["Window","Date",*STATES]].copy()
        z["Year"] = z.Date.str[:4]
        for k in ("Up","Down","Both","Timeout"):
            z[k] = (y[f"Touch{w}"]==k).astype(int).to_numpy()
        for group in ("All","Year",*STATES):
            temp = z.assign(Value=z[group] if group!="All" else "All")
            agg = temp.groupby(["Window","Value"])[["Up","Down","Both","Timeout"]].sum().reset_index()
            agg["Resolved"] = agg.Up+agg.Down
            agg["N"] = agg.Resolved+agg.Both+agg.Timeout
            agg["UpRate"] = agg.Up/agg.Resolved
            agg["Width"],agg["Group"] = w,group
            tables.append(agg)
        rows = []
        for r in x.itertuples():
            path = tape[r.Date][r.Minute:r.Minute+r.Horizon]
            for side in (1,-1):
                t = barrier(path,side,w)
                rows.append((r.Window,side,t["Gross"]-30,t["Ambiguous"],t["Reason"]=="Time"))
        a = pd.DataFrame(rows,columns=["Window","Side","Net","Both","Time"])
        a["Win"] = a.Net>0
        s = a.groupby(["Window","Side"]).agg(N=("Net","size"),NetPerSignal=("Net","mean"),
                                                NetWinRate=("Win","mean"),Ambiguous=("Both","sum"),
                                                Timeouts=("Time","sum")).reset_index()
        s["Width"] = w
        controls.append(s)
    pd.concat(tables).to_csv(out/"states.csv",index=False)
    pd.concat(controls).to_csv(out/"controls.csv",index=False)


def evaluate(x,y,pred,out):
    z = pred.merge(x,on="ID",how="left",validate="many_to_one")
    z["Label"] = np.nan
    for w in WIDTHS:
        mask = z.Width==w
        z.loc[mask,"Label"] = z.loc[mask,"ID"].map(y[f"Touch{w}"]).map({"Up":1,"Down":0})
    scores, calibration = [], []
    for name in ("WindowRate","State","Logit"):
        p = z[name]
        conf = np.maximum(p,1-p)
        frame = z[["Quarter","Window","Width"]].copy()
        frame["Eligible"] = (conf+1e-12>=z.Width.map(hurdle)).astype(int)
        frame["Correct"] = ((p>=.5)==(z.Label==1)).astype(float).where(z.Label.notna())
        frame["Brier"] = (p-z.Label)**2
        frame["HighCorrect"] = frame.Correct.where(frame.Eligible==1)
        frame["Confidence"] = conf.where(z.Label.notna())
        frame["Long"] = (p>=.5).astype(int)
        frame["Up"] = z.Label
        frame["Bin"] = pd.cut(conf,bins=[.5,.52,.54,.56,.58,.60,.65,1.001],right=False)
        for by in (["Width"],["Width","Quarter"],["Width","Window"],["Width","Bin"]):
            g = frame.groupby(by,observed=True).agg(N=("Eligible","size"),Resolved=("Up","count"),
                   UpRate=("Up","mean"),Brier=("Brier","mean"),Accuracy=("Correct","mean"),
                   Confidence=("Confidence","mean"),AboveHurdle=("Eligible","sum"),
                   HighResolved=("HighCorrect","count"),HighAccuracy=("HighCorrect","mean")).reset_index()
            g["Model"] = name
            (calibration if "Bin" in by else scores).append(g)
    pd.concat(scores,ignore_index=True).to_csv(out/"scores.csv",index=False)
    pd.concat(calibration,ignore_index=True).to_csv(out/"calibration.csv",index=False)
    z[["ID","Date","Minute","Window","Quarter","Width","WindowRate","State","Logit","Label"]].to_csv(
        out/"predictions.csv.gz",index=False,float_format="%.9g")
    return z


def run(study,archive,out):
    out.mkdir(parents=True,exist_ok=False)
    cal,by_day,tape,audit = load(study,archive)
    audit.to_csv(out/"audit.csv",index=False)
    x = decisions(cal,by_day,tape)
    if x.duplicated(["Date","Minute"]).any():
        raise ValueError("Duplicate decision")
    y = outcomes(x,tape)
    x.to_csv(out/"features.csv.gz",index=False,float_format="%.9g")
    y.to_csv(out/"outcomes.csv.gz",index=False)
    pred,folds = forecasts(x,y)
    folds.to_csv(out/"folds.csv",index=False)
    z = evaluate(x,y,pred,out)
    portfolios(z,tape,out)
    descriptive(x,y,tape,out)
    files = [archive,study/"manifest.json",study/"coverage.csv",study/"five_minute.csv.gz",
             *sorted(Path(__file__).parent.glob("es_directional*.py"))]
    (out/"sha256.json").write_text(json.dumps({p.name:digest(p) for p in files},indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for a in ("study","archive","out"):
        p.add_argument(a,type=Path)
    args = p.parse_args()
    run(args.study,args.archive,args.out)
