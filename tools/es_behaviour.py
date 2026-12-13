"""Offline ES structure research. No orders. All timestamps are completed bar ends."""
import argparse
import csv
import hashlib
import json
import math
import statistics
import tempfile
import zipfile
from collections import Counter
from datetime import date, datetime, time, timedelta
from pathlib import Path

from es_session_discovery import (
    COLUMNS, ET, UTC, coverage_row, etnaive, five_minute_indicators, period_ends,
    prior_globex, read_source, stamps
)


def sources(archive, rolls):
    """Only read the named run for each roll window. Keep memory bounded."""
    with rolls.open(encoding="utf-8-sig") as stream:
        plan = list(csv.DictReader(stream))
    starts = [date.fromisoformat(r["start"]) for r in plan]
    if not starts or starts != sorted(set(starts)):
        raise ValueError("Roll dates must be strictly increasing")
    with zipfile.ZipFile(archive) as z:
        members = z.namelist()
        for i, row in enumerate(plan):
            suffix = row["contract"].replace(" ", "_") + "_" + row["run_id"] + ".csv"
            with tempfile.TemporaryDirectory() as tmp:
                for key in ("sessions", "bars", "context"):
                    name = "overnight_edge_" + key + "_" + suffix
                    hits = [n for n in members if Path(n).name == name]
                    if len(hits) != 1:
                        raise ValueError(f"Expected exactly one {name}")
                    (Path(tmp) / name).write_bytes(z.read(hits[0]))
                ds, meta = read_source(Path(tmp))
            if (ds["contract"], ds["run_id"]) != (row["contract"], row["run_id"]):
                raise ValueError(f"Identity mismatch for {suffix}")
            meta["archive"] = archive.name
            end = starts[i+1] if i+1 < len(starts) else max(ds["sessions"]) + timedelta(days=1)
            yield ds, meta, starts[i], end


def values(row):
    o, h, l, c, v = (float(row[k]) for k in COLUMNS)
    if not (0 < l <= min(o, c) <= max(o, c) <= h and v >= 0 and
            all(math.isfinite(x) for x in (o, h, l, c, v))):
        raise ValueError(f"Invalid OHLCV at {row['BarEndET']}")
    return o, h, l, c, v


def audit(ds, day):
    row = coverage_row(ds, day)
    bars = []
    counts = Counter()
    for t in period_ends(prior_globex(day), datetime.combine(day, time(16)), 5):
        if t not in ds["context"]:
            continue
        bar = values(ds["context"][t])
        bars.append((t, bar))
        group = [ds["bars"].get(t-timedelta(minutes=n)) for n in range(4, -1, -1)]
        if None in group:
            continue
        m = [values(r) for r in group]
        counts["Checked"] += 1
        counts["OHLCMismatch"] += bar[:4] != (m[0][0], max(x[1] for x in m),
                                               min(x[2] for x in m), m[-1][3])
        counts["VolumeMismatch"] += sum(x[4] for x in m) != bar[4]
    for k in ("Checked", "OHLCMismatch", "VolumeMismatch"):
        row[k] = counts[k]
    if counts["OHLCMismatch"] or counts["VolumeMismatch"]:
        row["Coverage"] = "MISMATCH"
    return row, bars


def summary(bars):
    prices = [b for t, b in bars]
    o, c = prices[0][0], prices[-1][3]
    hi, lo = max(x[1] for x in prices), min(x[2] for x in prices)
    path = [o] + [x[3] for x in prices]
    distance = sum(abs(b-a) for a, b in zip(path, path[1:]))
    return dict(Open=o, High=hi, Low=lo, Close=c, Range=hi-lo, Move=c-o,
                Efficiency=abs(c-o)/distance if distance else 0,
                Volume=sum(x[4] for x in prices))


def split(bars, day):
    a, n, _ = [etnaive(t) for t in stamps(day).values()]
    return ([x for x in bars if x[0] <= a], [x for x in bars if a < x[0] <= n],
            [x for x in bars if x[0] > n])


def prior_levels(last, day):
    # Avoid stale levels across gaps and contract changes.
    if last is None:
        return {}
    prior, s = last
    if (day-prior).days != (3 if day.weekday() == 0 else 1):
        return {}
    return {"PDH": s["High"], "PDL": s["Low"], "PDC": s["Close"]}


def rows(archive, rolls):
    for ds, meta, start, end in sources(archive, rolls):
        previous = None
        for day in sorted(ds["sessions"]):
            if not start <= day < end:
                continue
            quality, bars = audit(ds, day)
            levels = prior_levels(previous, day)
            previous = None
            if quality["Coverage"] == "COMPLETE":
                previous = day, summary(bars[-78:])
            yield meta, quality, day, bars, levels


def describe(prefix, candles):
    return {prefix + key: value for key, value in summary(candles).items()}


def rank(value, past):
    if len(past) < 20:
        return None
    return sum(x <= value for x in past[-20:])/20


def first_return(candles, level, sign):
    """First excursion at least one tick through level, close back inside within 3 bars."""
    for i, (_, bar) in enumerate(candles):
        if sign * (bar[0]-level) > 0:
            continue
        extreme = bar[1 if sign == 1 else 2]
        if sign * (extreme-level) >= 0.25:
            for j in range(i, min(i+3, len(candles))):
                if sign * (candles[j][1][3]-level) <= -0.25:
                    return j
            return None
    return None


def decision_points(ny, levels):
    """Yield first observations only. Index is the last completed 5m candle."""
    opening = summary(ny[:3])
    if opening["Range"] and abs(opening["Move"]) >= 0.6 * opening["Range"]:
        yield 2, "Drive", 1 if opening["Move"] > 0 else -1
    for name, price in levels.items():
        if name == "PDC":
            continue
        sign = 1 if name.endswith("H") else -1
        idx = first_return(ny[:36], price, sign)
        if idx is not None:
            yield idx, "Failed"+name, -sign
    for i in range(3, 36):
        close = ny[i][1][3]
        if close > opening["High"] or close < opening["Low"]:
            yield i, "OR15Break", 1 if close > opening["High"] else -1
            break


def day_data(day, instrument, bars, previous, history):
    asia, london, ny = split(bars, day)
    pm = asia + london
    base = dict(Date=str(day), Contract=instrument)
    state = dict(**base, **previous, **describe("Asia", asia), **describe("London", london),
                 **describe("PM", pm))
    for key in ("AsiaRange", "LondonRange", "PMRange", "PMVolume"):
        state[key+"Rank20"] = rank(state[key], [h[key] for h in history[-20:]])
    state["LondonFailedAsiaH"] = first_return(london, state["AsiaHigh"], 1) is not None
    state["LondonFailedAsiaL"] = first_return(london, state["AsiaLow"], -1) is not None
    levels = dict(previous, PMH=state["PMHigh"], PML=state["PMLow"],
                  LondonH=state["LondonHigh"], LondonL=state["LondonLow"])
    indicators = five_minute_indicators(bars)
    # Trailing 15-minute features only update at completed group boundaries.
    quarters = []
    for i in range(0, len(bars), 3):
        s = summary(bars[i:i+3])
        quarters.append((bars[i+2][0], tuple(s[k] for k in ("Open","High","Low","Close","Volume"))))
    ema15 = five_minute_indicators(quarters)["EMA21"]
    features, outcomes = [], []
    for i, (stamp, candle) in enumerate(bars):
        start = max(0, i-5)
        recent = summary(bars[start:i+1])
        pos = (i+1)//3-1
        trailing_volume = [h["volumes"][i] for h in history[-20:]]
        median = statistics.median(trailing_volume) if len(trailing_volume) == 20 else None
        row = dict(**base, AsOfET=stamp.isoformat(" "),
                   AsOfUTC=stamp.replace(tzinfo=ET).astimezone(UTC).isoformat(),
                   **dict(zip(COLUMNS, candle)),
                   **{k: v[i][1] for k, v in indicators.items()},
                   EMA21_15m=ema15[pos][1] if pos >= 0 else None,
                   RelativeVolume20=candle[4]/median if median else None,
                   Range30=recent["Range"] if i >= 5 else None,
                   Efficiency30=recent["Efficiency"] if i >= 5 else None,
                   PDH=previous.get("PDH"), PDL=previous.get("PDL"), PDC=previous.get("PDC"))
        if i >= len(asia)-1:
            row.update(AsiaH=state["AsiaHigh"], AsiaL=state["AsiaLow"])
        if i >= len(pm)-1:
            row.update(levels)
        for n in (5, 15, 30):
            if i >= len(pm)+n//5-1:
                s = summary(ny[:n//5])
                row[f"OR{n}H"], row[f"OR{n}L"] = s["High"], s["Low"]
        features.append(row)
    events = []
    for i, name, direction in sorted(decision_points(ny, levels)):
        key = dict(**base, Event=name, AsOfET=ny[i][0].isoformat(" "))
        events.append(dict(**key, Direction=direction))
        entry = ny[i+1][1][0]
        outcome = dict(**key, NextOpen=entry)
        for minutes in (15, 30, 60):
            f = summary(ny[i+1:i+1+minutes//5])
            up, down = f["High"]-entry, entry-f["Low"]
            outcome[f"SignedPoints{minutes}"] = direction*(f["Close"]-entry)
            outcome[f"MFE{minutes}"] = up if direction == 1 else down
            outcome[f"MAE{minutes}"] = down if direction == 1 else up
        outcomes.append(outcome)
    rth = summary(ny)
    opening = summary(ny[:3])
    move = opening["Move"]
    drive = any(e["Event"] == "Drive" for e in events)
    labels = dict(**base, **describe("NY", ny), **describe("First2h", ny[:24]),
                  LondonNYOpposite=state["LondonMove"]*rth["Move"] < 0,
                  DriveFailure=drive and move*rth["Move"] < 0,
                  DriveContinuation=drive and move*(rth["Close"]-opening["Close"]) > 0,
                  LowEfficiency=rth["Efficiency"] <= .10, Observations=len(events))
    # Update baseline only after all current features are frozen.
    history.append(dict(state, volumes=[x[1][4] for x in bars]))
    return state, features, events, outcomes, labels


def save_rectangular(path, data):
    if not data:
        return
    keys = list(dict.fromkeys(k for row in data for k in row))
    with path.open("w", newline="", encoding="utf8") as stream:
        writer = csv.DictWriter(stream, fieldnames=keys)
        writer.writeheader()
        writer.writerows(data)


def build(archive, rolls, out):
    import gzip
    out.mkdir(parents=True, exist_ok=False)
    history, states, events, labels, results, checks = [], [], [], [], [], []
    inputs = {}
    with gzip.open(out/"five_minute.csv.gz", "wt", newline="", encoding="utf8") as stream:
        writer = None
        for meta, q, day, bars, prior in rows(archive, rolls):
            inputs[q["Contract"]] = meta
            checks.append(q)
            if q["Coverage"] != "COMPLETE":
                continue
            state, features, obs, outcomes, label = day_data(day, q["Contract"], bars, prior, history)
            if writer is None:
                fields = list(dict.fromkeys(k for r in features for k in r))
                writer = csv.DictWriter(stream, fieldnames=fields)
                writer.writeheader()
            writer.writerows(features)
            states.append(state)
            events.extend(obs)
            labels.append(label)
            results.extend(outcomes)
    for name, data in [("coverage", checks), ("at_ny_open", states), ("events", events),
                       ("outcomes", results), ("day_labels", labels)]:
        save_rectangular(out/(name+".csv"), data)
    seen = {date.fromisoformat(q["TradingDate"]) for q in checks}
    if not seen or not states:
        raise ValueError("No usable dates")
    dates = [min(seen)+timedelta(days=i) for i in range((max(seen)-min(seen)).days+1)]
    missing = [str(day) for day in dates if day.weekday() < 5 and day not in seen]
    report = []
    for contract in inputs:
        days = [r for r in labels if r["Contract"] == contract]
        counts = Counter(e["Event"] for e in events if e["Contract"] == contract)
        report.append(dict(Contract=contract, Complete=len(days),
                           ZeroEvents=sum(r["Observations"] == 0 for r in days),
                           **{k:counts[k] for k in sorted({e["Event"] for e in events})}))
    save_rectangular(out/"frequency.csv", report)
    manifest = dict(archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
                    roll_sha256=hashlib.sha256(rolls.read_bytes()).hexdigest(),
                    inputs=inputs, absent_weekdays_verify_calendar=missing,
                    complete=len(states), recorded=len(checks), observations=len(events))
    (out/"manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")
    print(len(states), "complete dates,", len(events), "observations")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--rolls", type=Path, default=Path(__file__).with_name("es_rolls_v1.csv"))
    args = parser.parse_args()
    build(args.archive, args.rolls, args.out)
