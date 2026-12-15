"""ATS-04C.1 relaxed PDC reclaim quality study. Offline research only."""
from pathlib import Path
import hashlib
import json
import sys

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from ats02 import load
from ats04a import chronological, nonoverlap


SEED = 20261215
EVENT_SHA = "6bfc555c2a3fd1e0304729563be4173829071b288b4dd5aaeaedd06ac28cbed3"
DATE_SHA = "511060b1e1a4bfd356e4ae40e2759f40b00e6c9a9ea38ad0b2f334f90cfa50ca"
MODEL_FEATURES = [
    "Clock", "RangeATR", "BodyRange", "CloseStrength", "AboveRange",
    "LogBelow", "DepthATR", "DayDepthATR", "Return5", "Return15",
    "PathEfficiency", "ONATR", "Percentile", "Share", "Direction",
    "Efficiency", "OpenDistanceATR", "PriorAttempts",
]
QUALITY_FEATURES = [
    "ShortBelow", "ShallowDepth", "Return5", "Return15",
    "PathEfficiency", "BodyRange", "CloseStrength", "AboveRange",
]


def verify(path, expected):
    with path.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    if actual != expected:
        raise ValueError(f"Input changed: {path}")


def enrich(events, minute):
    rows = []
    for event in events.itertuples():
        bars = minute[event.i]
        k = event.Minute - 570
        if not 5 <= k <= 330:
            raise ValueError("Unexpected decision time")
        signal = bars[k - 1]
        close = signal[3]
        start = max(0, k - 1 - int(event.BelowMinutes))
        path = np.r_[bars[start, 0], bars[start:k, 3]]
        travel = np.abs(np.diff(path)).sum()
        efficiency = (path[-1] - path[0]) / travel if travel else 0.0
        start5 = max(0, k - 5)
        start15 = max(0, k - 15)
        atr = event.ATR20
        range_points = max(event.Range, 0.25)
        rows.append(dict(
            Clock=(event.Minute - 570) / 330,
            RangeATR=event.Range / atr,
            BodyRange=event.Body / range_points,
            AboveRange=event.Above / range_points,
            LogBelow=np.log1p(event.BelowMinutes),
            DepthATR=event.Depth / atr,
            DayDepthATR=event.DayDepth / atr,
            Return5=(close - bars[start5, 0]) / atr,
            Return15=(close - bars[start15, 0]) / atr,
            PathEfficiency=efficiency,
            ONATR=event.ON / atr,
            Percentile=event.Percentile,
            Share=event.Share,
            OpenDistanceATR=event.OpenDistance / atr,
            PriorAttempts=event.Ordinal - 1,
            ShortBelow=-np.log1p(event.BelowMinutes),
            ShallowDepth=-event.Depth / atr,
        ))
        if close != event.Close or bars[k - 2, 3] > event.PDC or close <= event.PDC:
            raise ValueError("Signal reconstruction mismatch")
    features = pd.DataFrame(rows, index=events.index)
    if not np.isfinite(features.to_numpy()).all():
        raise ValueError("Non-finite feature")
    return pd.concat([events, features], axis=1)


def clip(train, test, columns):
    lower = train[columns].quantile(.01)
    upper = train[columns].quantile(.99)
    return train[columns].clip(lower, upper, axis=1), test[columns].clip(lower, upper, axis=1)


def quality(train, test):
    a, b = clip(train, test, QUALITY_FEATURES)
    train_scores = np.zeros(len(a))
    test_scores = np.zeros(len(b))
    for field in QUALITY_FEATURES:
        values = np.sort(a[field].to_numpy())
        train_scores += np.searchsorted(values, a[field], side="right") / len(values)
        test_scores += np.searchsorted(values, b[field], side="right") / len(values)
    return train_scores / len(QUALITY_FEATURES), test_scores / len(QUALITY_FEATURES)


def ridge(train, test):
    a, b = clip(train, test, MODEL_FEATURES)
    scaler = StandardScaler().fit(a)
    model = LogisticRegression(C=.1, solver="lbfgs", max_iter=1000,
                               random_state=SEED).fit(scaler.transform(a), train.P60 > 0)
    return (model.predict_proba(scaler.transform(a))[:, 1],
            model.predict_proba(scaler.transform(b))[:, 1], model, scaler)


def apply_models(train, test):
    q_train, q_test = quality(train, test)
    r_train, r_test, model, scaler = ridge(train, test)
    q_threshold = np.quantile(q_train, .60)
    r_threshold = np.quantile(r_train, .60)
    result = test[["ID"]].copy()
    result["QualityScore"] = q_test
    result["Quality"] = q_test >= q_threshold
    result["RidgeScore"] = r_test
    result["Ridge"] = r_test >= r_threshold
    return result, dict(QualityThreshold=q_threshold, RidgeThreshold=r_threshold,
                        RidgeCoefficients=model.coef_[0], RidgeCentre=scaler.mean_,
                        RidgeScale=scaler.scale_)


def walk_forward(first, events):
    blocks = []
    metadata = []
    for start in range(120, len(first), 20):
        train = first.iloc[:start]
        test_first = first.iloc[start:start + 20]
        dates = set(test_first.Date)
        test = events[events.Date.isin(dates)]
        scored, details = apply_models(train, test)
        scored["Block"] = start
        scored["TrainN"] = len(train)
        blocks.append(scored)
        metadata.append(dict(Block=start, TrainLast=train.Date.max(), StartDate=test_first.Date.min(),
                             EndDate=test_first.Date.max(), TrainN=len(train),
                             QualityThreshold=details["QualityThreshold"],
                             RidgeThreshold=details["RidgeThreshold"],
                             RidgeCoefficients=details["RidgeCoefficients"].tolist(),
                             RidgeCentre=details["RidgeCentre"].tolist(),
                             RidgeScale=details["RidgeScale"].tolist()))
    scores = pd.concat(blocks, ignore_index=True)
    return events.merge(scores, on="ID", how="left", validate="one_to_one"), metadata


def cross_expiry(first):
    rows = []
    for contract in first.Contract.unique():
        train = first[first.Contract != contract]
        test = first[first.Contract == contract]
        scored, _ = apply_models(train, test)
        rows.append(test.merge(scored, on="ID", validate="one_to_one"))
    return pd.concat(rows, ignore_index=True).sort_values(["Date", "Minute"])


def build_sets(events):
    scored = events[events.Block.notna()].copy()
    scored_dates = set(scored.Date)
    first = scored.drop_duplicates("Date")
    sets = {
        "Relaxed": first,
        "Fixed": events[events.Fixed & events.Date.isin(scored_dates)].drop_duplicates("Date"),
        "Quality": first[first.Quality],
        "Ridge": first[first.Ridge],
        "RelaxedRepeat": nonoverlap(scored),
        "FixedRepeat": nonoverlap(events[events.Fixed & events.Date.isin(scored_dates)]),
        "QualityRepeat": nonoverlap(scored[scored.Quality]),
        "RidgeRepeat": nonoverlap(scored[scored.Ridge]),
    }
    return sets


def performance(sets, dates):
    rows = []
    for sample, trades in sets.items():
        for scope, labels in [("Total", pd.Series("All", index=dates.index)),
                              ("Year", dates.Date.str[:4]),
                              ("Expiry", dates.Contract)]:
            for label, group in dates.groupby(labels, sort=False):
                part = trades[trades.Date.isin(group.Date)].sort_values(["Date", "Minute"])
                base = dict(Sample=sample, Scope=scope, Label=label, N=len(part),
                            Days=part.Date.nunique(), Correct=(part.P60 > 0).sum(),
                            Flat=(part.P60 == 0).sum(), Active=part.Contract.nunique())
                if len(part):
                    base.update(Right=(part.P60 > 0).mean(), Mean=part.P60.mean(),
                                Median=part.P60.median(), MedianMAE=-part.TimeLow.median(),
                                MedianMFE=part.TimePeak.median())
                for size, value, cost, stress in [("ES", 50, 30, 55),
                                                  ("MES5", 25, 20, 32.5)]:
                    net = part.P60 * value - cost
                    rows.append(dict(**base, Size=size, Wins=(net > 0).sum(),
                                     Stress=(net + cost - stress).sum(),
                                     Without5=net.sort_values().iloc[:-5].sum() if len(net) > 5 else np.nan,
                                     **chronological(part, "Time", value, cost)))
    return pd.DataFrame(rows)


def bootstrap(dates, minute, sets, out):
    selectors = ["Quality", "Ridge"]
    first = sets["Relaxed"]
    start = first.Date.min()
    calendar = dates[dates.Date >= start].reset_index(drop=True)
    n = len(calendar)
    rng = np.random.default_rng(SEED)
    freq = np.zeros((10001, n), dtype=np.int16)
    freq[0] = 1
    for section in np.array_split(freq[1:], 40):
        picks = (rng.integers(n, size=(len(section), (n + 19) // 20, 1)) + np.arange(20)) % n
        np.add.at(section, (np.arange(len(section))[:, None], picks.reshape(len(section), -1)[:, :n]), 1)
    date_index = pd.Index(calendar.Date)
    relaxed_index = date_index.get_indexer(first.Date)
    relaxed_weight = freq[:, relaxed_index]
    relaxed_rate = (relaxed_weight * (first.P60.to_numpy() > 0)).sum(1) / np.maximum(relaxed_weight.sum(1), 1)
    columns = {}
    for name in selectors:
        cases = sets[name]
        index = date_index.get_indexer(cases.Date)
        weights = freq[:, index]
        rate = (weights * (cases.P60.to_numpy() > 0)).sum(1) / np.maximum(weights.sum(1), 1)
        columns[name + "MinusRelaxed"] = rate - relaxed_rate
        control_num = np.zeros(len(freq))
        control_den = np.zeros(len(freq))
        for contract, group in cases.groupby("Contract"):
            days = calendar[calendar.Contract == contract]
            w = freq[:, days.index].astype(float)
            clocks = group.Minute.to_numpy() - 570
            hit = minute[days.i.to_numpy()[:, None], clocks + 59, 3] > minute[days.i.to_numpy()[:, None], clocks, 0]
            reference = (w @ hit) / np.maximum(w.sum(1, keepdims=True), 1)
            case_weights = freq[:, date_index.get_indexer(group.Date)]
            control_num += (case_weights * reference).sum(1)
            control_den += case_weights.sum(1)
        columns[name + "MinusClock"] = rate - control_num / np.maximum(control_den, 1)
    frame = pd.DataFrame(columns)
    boot = frame.iloc[1:].to_numpy()
    observed = frame.iloc[0].to_numpy()
    valid = np.isfinite(boot).all(1)
    se = boot[valid].std(0, ddof=1)
    critical = np.quantile(np.max(np.abs((boot[valid] - observed) / se), axis=1), .95)
    result = pd.DataFrame(dict(Comparison=frame.columns, Difference=observed,
                               Lower=observed - critical * se,
                               Upper=observed + critical * se,
                               Reps=valid.sum()))
    frame.to_csv(out / "bootstrap.csv.gz", index=False,
                 compression={"method": "gzip", "mtime": 0})
    result.to_csv(out / "inference.csv", index=False)


def diagnostics(events, sets, out):
    rows = []
    for sample in ["Relaxed", "Fixed", "Quality", "Ridge"]:
        group = sets[sample]
        for outcome, part in [("All", group), ("Ahead", group[group.P60 > 0]),
                              ("Other", group[group.P60 <= 0])]:
            row = dict(Sample=sample, Outcome=outcome, N=len(part), Days=part.Date.nunique(),
                       Right=(part.P60 > 0).mean(), Mean=part.P60.mean(),
                       MedianMAE=-part.TimeLow.median(), MedianMFE=part.TimePeak.median())
            for field in MODEL_FEATURES + QUALITY_FEATURES:
                row[field] = part[field].median()
            rows.append(row)
    pd.DataFrame(rows).to_csv(out / "structure.csv", index=False)
    first = sets["Relaxed"]
    review = first.copy()
    review["Review"] = np.select([
        review.Quality & review.Ridge & (review.P60 <= 0),
        ~review.Quality & ~review.Ridge & (review.P60 > 0),
        review.Quality != review.Ridge,
    ], ["FalsePositive", "FalseNegative", "Disagreement"], "Other")
    review["ModelGap"] = (review.QualityScore - review.QualityScore.median()).abs() + \
                         (review.RidgeScore - review.RidgeScore.median()).abs()
    review.sort_values(["Review", "ModelGap"], ascending=[True, False]).to_csv(out / "review.csv", index=False)
    first_all = events.drop_duplicates("Date").copy()
    first_all["OvernightBand"] = pd.cut(first_all.ON,
        [-np.inf, 20, 30, 40, 50, 60, 80, np.inf], right=False)
    first_all["Regime"] = np.where(first_all.Fixed, "RawFirstPassesFixed", "RawFirstRelaxedOnly")
    rows = []
    for field in ["OvernightBand", "Regime"]:
        for label, part in first_all.groupby(field, observed=True, sort=False):
            rows.append(dict(Field=field, Label=str(label), N=len(part),
                             Contracts=part.Contract.nunique(), Right=(part.P60 > 0).mean(),
                             Mean=part.P60.mean(), ESNet=(part.P60 * 50 - 30).sum()))
    pd.DataFrame(rows).to_csv(out / "descriptive.csv", index=False)
    events.to_csv(out / "events.csv.gz", index=False,
                  compression={"method": "gzip", "mtime": 0})


def run(base, prior, out):
    out.mkdir(exist_ok=True)
    verify(prior / "events.csv", EVENT_SHA)
    verify(prior / "dates.csv", DATE_SHA)
    calendar, _, minute = load(base)
    dates = pd.read_csv(prior / "dates.csv")
    events = pd.read_csv(prior / "events.csv")
    if not dates.Date.equals(calendar[calendar.Date.isin(dates.Date)].Date.reset_index(drop=True)):
        raise ValueError("Date mismatch")
    events = enrich(events.sort_values(["Date", "Minute"]).reset_index(drop=True), minute)
    first = events.drop_duplicates("Date").reset_index(drop=True)
    scored, metadata = walk_forward(first, events)
    sets = build_sets(scored)
    scored_dates = dates[dates.Date >= sets["Relaxed"].Date.min()].copy()
    performance(sets, scored_dates).to_csv(out / "performance.csv", index=False)
    cross = cross_expiry(first)
    cross.to_csv(out / "cross_expiry.csv", index=False)
    bootstrap(scored_dates, minute, sets, out)
    diagnostics(scored, sets, out)
    pd.DataFrame(metadata).to_json(out / "walk_forward.json", orient="records", indent=2)
    pd.DataFrame([dict(Sample=name, N=len(group), Days=group.Date.nunique(),
                            First=group.Date.min(), Last=group.Date.max())
                  for name, group in sets.items()]).to_csv(out / "cohorts.csv", index=False)


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
