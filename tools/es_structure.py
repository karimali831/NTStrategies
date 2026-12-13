"""Causal 5m structure observations. Input slices always end at the decision bar."""
from statistics import mean, median

TICK = .25
LEVELS = 'PMH PML LondonH LondonL PDH PDL'.split()
REFERENCES = LEVELS + 'PDC AsiaH AsiaL OR15H OR15L'.split()


def span(bars):
    return max(b["High"] for b in bars)-min(b["Low"] for b in bars)


def extreme(b, s):
    return b["High" if s > 0 else "Low"]


def efficiency(bars):
    prices = [bars[0]["Open"]] + [b["Close"] for b in bars]
    path = sum(abs(y-x) for x, y in zip(prices, prices[1:]))
    return abs(prices[-1]-prices[0])/path if path else 0.


def update_pivots(rth, pivots):
    if len(rth) < 5:
        return
    for s in (1, -1):
        price = extreme(rth[-3], s)
        if all(s*(price-extreme(rth[j],s)) > 0 for j in (-5,-4,-2,-1)):
            pivots[s].append(price)


def sweeps(b, levels):
    hits = {}
    for name, value in levels.items():
        s = -1 if name.endswith('H') else 1
        if (s*(b["Open"]-value) >= 0 and s*(extreme(b,-s)-value) <= -TICK
                and s*(b["Close"]-value) >= TICK):
            hits.setdefault(s, name)
    return hits


def impulse(rth):
    for size in (1,2,3):
        if len(rth) < size+5:
            continue
        drive, pull = rth[-size-4:-size-1], rth[-size-1:-1]
        atr = rth[-size-5]["ATR14"]
        move = drive[-1]["Close"]-drive[0]["Open"]
        s = 1 if move > 0 else -1
        b = rth[-1]
        if (not move or abs(move) < atr or s*(b["Close"]-b["Open"]) <= 0
                or s*(b["Close"]-extreme(pull[-1],s)) < TICK):
            continue
        if max(s*extreme(x,s) for x in pull) > max(s*extreme(x,s) for x in drive):
            continue
        depth = (s*drive[-1]["Close"]-min(s*extreme(x,-s) for x in pull))/abs(move)
        if not .2 <= depth <= .8:
            continue
        vol = mean(x["Volume"] for x in drive)
        rv = [x["RelativeVolume20"] for x in drive]
        overlap = [max(0,min(x["High"],y["High"])-max(x["Low"],y["Low"]))
                   for x,y in zip(drive,drive[1:])]
        features = dict(ImpulseATR=abs(move)/atr, ImpulseEfficiency=efficiency(drive),
                        ImpulseRV=mean(rv) if None not in rv else None,
                        ImpulseOverlapPts=mean(overlap),
                        Retrace=depth, PullBars=size, DepthPerBar=depth/size,
                        VolumeRatio=mean(x["Volume"] for x in pull)/vol if vol else None,
                        AgainstBars=sum(s*(x["Close"]-x["Open"]) < 0 for x in pull))
        return s, pull+[b], features
    return None


def context(bars, rth, pivots):
    b = bars[-1]
    spread = b["EMA9"]-b["EMA21"]
    slope = b["EMA21_15m"]-bars[-4]["EMA21_15m"]
    alignment = (1 if spread > 0 else -1) if spread*slope > 0 else 0
    ratio = b["Range30"]/b["ATR14"]
    if alignment*(b["Close"]-bars[-7]["Close"]) > 0 and b["Efficiency30"] >= .45:
        regime = "Trend"
    elif ratio <= 3:
        regime = "Compression"
    elif ratio >= 6:
        regime = "Expansion"
    else:
        regime = "Balance"
    levels = {k:b[k] for k in LEVELS if b[k] is not None}
    for s, k in [(1,"SwingH"),(-1,"SwingL")]:
        if pivots[s]:
            levels[k] = pivots[s][-1]
    refs = dict(levels)
    refs.update({k:b[k] for k in REFERENCES if b[k] is not None})
    if len(rth) > 1:
        refs.update(RthH=max(x["High"] for x in rth[:-1]), RthL=min(x["Low"] for x in rth[:-1]))
    return alignment, regime, levels, refs


def structure(bars, rth, pivots, broken):
    """Emit the highest-priority setup, tracking breaks even when suppressed."""
    b = rth[-1]
    alignment, regime, levels, refs = context(bars, rth, pivots)
    rv = b["RelativeVolume20"] or 0
    body = b["Close"]-b["Open"]
    width = b["High"]-b["Low"]
    hits = sweeps(b, levels)
    setups = []
    if len(hits) == 1:
        s, name = next(iter(hits.items()))
        quality = s*body > 0 and s*(extreme(b,s)-b["Close"]) <= .25*width and rv >= 1
        setups.append(("Rejection",s,[b],quality,dict(Reference=name)))
    pull = impulse(rth)
    if pull:
        s, legs, f = pull
        quality = (alignment == s and f["ImpulseEfficiency"] >= .65
                   and (f["ImpulseRV"] or 0) >= 1 and f["VolumeRatio"] is not None
                   and f["VolumeRatio"] < 1 and f["Retrace"] <= .60)
        setups.append(("Pullback",s,legs,quality,f))
    for s in (1,-1):
        key = (s,len(pivots[s]))
        if not pivots[s] or key in broken:
            continue
        price = pivots[s][-1]
        if s*(rth[-2]["Close"]-price) <= 0 and s*(b["Close"]-price) >= TICK:
            broken.add(key)
            quality = alignment == s and rv >= 1 and s*body > 0 and s*body >= width/2
            setups.append(("Break",s,rth[-2:],quality,{}))
    return setups, regime, refs, alignment, len(hits) == 2


def assess(bars, setup, regime, refs, alignment, pivots, budget):
    family,s,legs,quality,extra = setup
    b = bars[-1]
    close = b["Close"]
    invalidation = s*(min(s*extreme(x,-s) for x in legs)-TICK)
    risk = s*(close-invalidation)
    room, key = min(((s*(v-close),k) for k,v in refs.items() if s*(v-close)>0),
                    default=(None,""))
    def change(side):
        seq = pivots[side]
        return seq[-1]-seq[-2] if len(seq)>=2 else None
    return dict(Family=family,Side=s,Close=close,StopPrice=invalidation,Risk=risk,
                Nearest=key,Room=room, Budget=budget, RiskOK=2 <= risk <= 5,
                RoomOK=room is None or room >= 2*risk+TICK,
                BudgetOK=budget is not None and 2*risk <= budget, Quality=quality,
                Regime=regime,Alignment=alignment, HighChange=change(1),LowChange=change(-1),
                ATR=b["ATR14"],RV=b["RelativeVolume20"],Efficiency=b["Efficiency30"],
                BodyShare=abs(close-b["Open"])/max(TICK,span([b])),
                CloseLocation=s*(close-extreme(b,-s))/max(TICK,span([b])),
                SignedVWAP=s*(close-b["VWAP"]),**extra)


def observe(day, contract, bars, legacy, history):
    pivots, broken = {1:[], -1:[]}, set()
    obs, audit = [], []
    ny = bars[-78:]
    for i in range(65):
        rth = ny[:i+1]
        update_pivots(rth,pivots)
        if i < 2 and not any(j == i and v == "Confirmed" for j, _, _, v in legacy):
            continue
        prefix = bars[:186+i+1]
        setups, regime, refs, align, both = structure(prefix,rth,pivots,broken)
        budget = median(h[i] for h in history[-20:]) if len(history)>=20 else None
        base = dict(Date=day,Contract=contract,Start=5*(i+1),SignalET=rth[-1]["AsOfET"])
        if i < 2:
            setups = []
        else:
            audit.append(dict(**base,Regime=regime,TwoSided=both,
                              Setups="|".join(x[0] for x in setups)))
        for src, items in [("New", setups[:1]), ("Legacy", [
                (f,s,prefix[-2:],True,{}) for j,f,s,v in legacy if i == j and v=="Confirmed"])]:
            for item in items:
                obs.append(dict(**base,Source=src,
                                **assess(prefix,item,regime,refs,align,pivots,budget)))
    # Prior sessions only. Include all feature slots for the next day's clock match.
    history.append([span(ny[i+1:i+13]) for i in range(65)])
    return obs, audit
