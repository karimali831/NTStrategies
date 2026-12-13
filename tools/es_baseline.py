"""Descriptive reference checks only. Keep later outcomes out of development summaries."""
import argparse
import csv
from collections import defaultdict
from pathlib import Path
from statistics import mean, median
from es_behaviour import save_rectangular


def describe(study):
    def development(name):
        with (study/name).open(encoding="utf8") as stream:
            for r in csv.DictReader(stream):
                if r["Date"] < "2026-01-01":
                    yield r

    groups = defaultdict(list)
    for r in development("outcomes.csv"):
        for contract in ("All", r["Contract"]):
            groups[(r["Event"], contract)].append(r)
    results = []
    for (event, contract), rows in sorted(groups.items()):
        x = [float(r["SignedPoints30"]) for r in rows]
        i = max(range(len(x)), key=lambda j: abs(x[j]))
        trimmed = x[:i]+x[i+1:]
        results.append(dict(Event=event, Contract=contract, N=len(rows),
                            MeanPoints30=mean(x), MedianPoints30=median(x),
                            BiggestAbsoluteDay=rows[i]["Date"], BiggestMove=x[i],
                            MeanExLargest=mean(trimmed) if trimmed else None,
                            MeanAfter30USD=50*mean(x)-30))
    save_rectangular(study/"development_events.csv", results)
    states = {r["Date"]: r for r in development("at_ny_open.csv")}
    bins = defaultdict(list)
    for r in development("day_labels.csv"):
        s = states[r["Date"]]
        if not s["AsiaRangeRank20"]:
            continue
        p = float(s["AsiaRangeRank20"])
        band = "Small" if p <= .25 else "Large" if p >= .75 else "Middle"
        for year in ("All", r["Date"][:4]):
            bins[(year, band)].append((float(s["LondonRange"]), float(r["First2hRange"]),
                                      float(s["LondonMove"])*float(r["First2hMove"])))
    summary = []
    for (year, band), observations in sorted(bins.items()):
        london, ny, product = zip(*observations)
        summary.append(dict(Year=year, AsiaBand=band, N=len(ny),
                            MedianLondonRange=median(london), MedianNY2hRange=median(ny),
                            Opposite=sum(x < 0 for x in product), Flat=sum(x == 0 for x in product)))
    save_rectangular(study/"development_sessions.csv", summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("study", type=Path)
    describe(parser.parse_args().study)
