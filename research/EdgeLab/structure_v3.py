"""Causal structural features from the immutable Last-tick store."""
from datetime import date, timedelta
import numpy as np
from outcome_batch import BAR, MINUTE, session_bounds

EXTRA=["return_1h_scaled","return_4h_scaled","efficiency_1h",
       "efficiency_4h","range_4h_scaled","distance_1h_high_scaled",
       "distance_1h_low_scaled","distance_session_high_scaled",
       "distance_session_low_scaled","distance_session_open_scaled",
       "distance_session_vwap_scaled","distance_overnight_high_scaled",
       "distance_overnight_low_scaled","distance_prior_cash_high_scaled",
       "distance_prior_cash_low_scaled","distance_prior_cash_close_scaled",
       "distance_opening_range_high_scaled","distance_opening_range_low_scaled",
       "cash_open_gap_scaled","range_expansion_1h"]


def previous_weekday(day):
    d=date.fromisoformat(day)-timedelta(days=1)
    while d.weekday()>=5:
        d-=timedelta(days=1)
    return d.isoformat()


def structural_rows(ts,px,vol,day,decisions,prior_cash=None):
    """Return exactly one extra-feature row per requested decision.
    No future bar used; missing context is NaN, not a fabricated level.
    prior_cash is (day, high, low, close), from the immediately prior weekday.
    """
    start,end=session_bounds(day)
    if not len(ts) or ts[0]<start or ts[-1]>=end or np.any(np.diff(ts)<0):
        raise ValueError("invalid session input")
    if prior_cash and prior_cash[0]!=previous_weekday(day):
        prior_cash=None
    grid=np.arange(start,end+1,BAR,dtype=np.int64)
    offsets=np.searchsorted(ts,grid,side="left")
    minute_counts=np.bincount(((ts-start)//MINUTE).astype(np.int64),minlength=(end-start)//MINUTE)
    requested=set(map(int,decisions))
    if len(requested)!=len(decisions):
        raise ValueError("duplicate decision")
    rows={}
    history=[]
    session_complete=True
    overnight=None
    cash_complete=True
    cash_high=cash_low=cash_close=cash_open=None
    or_complete=True
    opening_high=opening_low=None
    cash_start=186  # 09:30 ET, 15.5 hours after 18:00 ET
    cash_end=264    # 16:00 ET
    or_end=192      # 10:00 ET
    shi=slo=sopen=None
    pv_sum=v_sum=0
    for b in range(len(grid)-1):
        lo,hi=int(offsets[b]),int(offsets[b+1])
        valid=hi>lo and np.all(minute_counts[b*5:b*5+5]>0)
        if b==cash_start and session_complete and shi is not None:
            overnight=(shi,slo)
        if not valid:
            history.clear()
            session_complete=False
            if cash_start<=b<cash_end:
                cash_complete=False
            if cash_start<=b<or_end:
                or_complete=False
            if int(grid[b+1]) in requested:
                raise ValueError("decision after invalid bar")
            continue
        p=px[lo:hi].astype(np.int64)
        v=vol[lo:hi].astype(np.int64)
        o,h,l,c=int(p[0]),int(p.max()),int(p.min()),int(p[-1])
        if b==0:
            sopen=o
        shi=h if shi is None else max(shi,h)
        slo=l if slo is None else min(slo,l)
        pv_sum+=int(np.dot(p,v))
        v_sum+=int(v.sum())
        if cash_start<=b<cash_end:
            cash_high=h if cash_high is None else max(cash_high,h)
            cash_low=l if cash_low is None else min(cash_low,l)
            cash_close=c
            if b==cash_start:
                cash_open=o
            if b<or_end:
                opening_high=h if opening_high is None else max(opening_high,h)
                opening_low=l if opening_low is None else min(opening_low,l)
        history.append((o,h,l,c))
        history=history[-49:]
        decision=int(grid[b+1])
        if decision not in requested:
            continue
        if len(history)<13:
            raise ValueError("decision lacks causal warmup")
        a=np.asarray(history,dtype=float)
        scale=max(1.0,float(np.mean(a[-12:,1]-a[-12:,2])))
        def distance(level):
            return (c-level)/scale if level is not None else np.nan
        def efficiency(n):
            z=a[-(n+1):,3]
            path=np.abs(np.diff(z)).sum()
            return float(abs(z[-1]-z[0])/path) if path else 0.0
        prev=a[-13:-1]
        long_ready=len(a)>=49
        vals=[
            (c-a[-13,3])/scale,
            (c-a[-49,3])/scale if long_ready else np.nan,
            efficiency(12),efficiency(48) if long_ready else np.nan,
            (a[-48:,1].max()-a[-48:,2].min())/scale if long_ready else np.nan,
            distance(prev[:,1].max()),distance(prev[:,2].min()),
            distance(shi) if session_complete else np.nan,
            distance(slo) if session_complete else np.nan,
            distance(sopen),
            distance(pv_sum/v_sum) if session_complete and v_sum else np.nan,
            distance(overnight[0]) if overnight else np.nan,
            distance(overnight[1]) if overnight else np.nan,
            distance(prior_cash[1]) if prior_cash else np.nan,
            distance(prior_cash[2]) if prior_cash else np.nan,
            distance(prior_cash[3]) if prior_cash else np.nan,
            distance(opening_high) if b>=or_end-1 and or_complete else np.nan,
            distance(opening_low) if b>=or_end-1 and or_complete else np.nan,
            (cash_open-prior_cash[3])/scale if cash_open is not None and prior_cash else np.nan,
            (h-l)/scale,
        ]
        rows[decision]=vals
    if set(rows)!=requested:
        raise ValueError("structural decision alignment mismatch")
    cash=(day,cash_high,cash_low,cash_close) if cash_complete and cash_close is not None else None
    return np.asarray([rows[int(t)] for t in decisions],dtype=float).reshape(-1,len(EXTRA)),cash
