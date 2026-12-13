"""Render only audited days. Independent of strategy executions."""
from pathlib import Path
import argparse
from es_behaviour import rows, split, summary
from es_views import render


def views(out, quality, day, bars, levels):
    asia, london, ny = split(bars, day)
    prefix = f"{day}   /   {quality['Contract']}   /   "
    a, b = len(asia), len(asia)+len(london)
    levels = levels.copy()
    for name, stop, focus in [("Asia", a, 0), ("London", b, a), ("NewYork", len(bars), b)]:
        render(out / f"{day}_{name}.png", prefix+name, bars[:stop],
               [bars[a-1][0], bars[b-1][0]], levels, focus)
        if name == "Asia":
            s = summary(asia)
            levels.update(AsiaH=s["High"], AsiaL=s["Low"])
        elif name == "London":
            s = summary(asia+london)
            levels.update(PMH=s["High"], PML=s["Low"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--rolls", type=Path, default=Path(__file__).with_name("es_rolls_v1.csv"))
    parser.add_argument("--date", action="append")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    for _, quality, day, bars, levels in rows(args.archive, args.rolls):
        if quality["Coverage"] == "COMPLETE" and (not args.date or str(day) in args.date):
            views(args.out, quality, day, bars, levels)
