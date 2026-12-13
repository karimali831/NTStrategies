"""Exploratory marginal state economics at eight points. No portfolio selection."""
from pathlib import Path
import argparse

import pandas as pd
from es_directional import STATES
from es_directional_data import load
from es_directional_execution import barrier


def screen(study,archive,out):
    _,_,tape,_ = load(study,archive)
    x = pd.read_csv(out/"features.csv.gz")
    x["Year"] = x.Date.str[:4]
    parts = []
    for side in (1,-1):
        x["Net"] = [barrier(tape[r.Date][r.Minute:r.Minute+r.Horizon],side,8)["Gross"]-30
                    for r in x.itertuples()]
        for state in STATES:
            a = x.loc[x[state]!="Unknown"]
            keys = ["Window",state]
            g = a.groupby(keys).Net.agg(["size","mean"])
            years = a.groupby(keys+["Year"]).Net.agg(["size","mean"]).unstack()
            years.columns = [f"{stat}{year}" for stat,year in years.columns]
            temp = g.join(years).reset_index().rename(columns={state:"Value"})
            temp["Side"], temp["Feature"] = side,state
            parts.append(temp)
    result = pd.concat(parts,ignore_index=True)
    result.to_csv(out/"state_economics.csv",index=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for a in ("study","archive","out"):
        parser.add_argument(a,type=Path)
    args = parser.parse_args()
    screen(args.study,args.archive,args.out)
