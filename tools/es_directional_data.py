"""Build strictly time-indexed session inputs from the pinned Phase 4 archive."""
import hashlib
import json
import zipfile
from datetime import date
import numpy as np
import pandas as pd
from es_session_discovery import etnaive, stamps
from es_context_trials import digest

FIELDS = ["Open","High","Low","Close","Volume"]
WINDOWS = ("LondonOpen","LondonLater","NYOpen","NYLater","Midday","Afternoon")


def clocks(day):
    a = etnaive(stamps(date.fromisoformat(day))["Asia"])
    start = a.hour*60+a.minute
    return [(start,start+120),(start+120,start+300),(570,630),(630,720),
            (720,840),(840,960)]


def minute_tape(study, archive):
    manifest = json.loads((study/"manifest.json").read_text(encoding="utf8"))
    if digest(archive) != manifest["archive_sha256"]:
        raise ValueError("Unexpected archive")
    with zipfile.ZipFile(archive) as z:
        for contract, meta in manifest["inputs"].items():
            name, = [k for k in meta["sources_sha256"] if k.startswith("overnight_edge_bars_")]
            data = z.read(name)
            if hashlib.sha256(data).hexdigest() != meta["sources_sha256"][name]:
                raise ValueError(name)
            import io
            raw = pd.read_csv(io.BytesIO(data),usecols=["Instrument","RunId","BarEndET"]+FIELDS)
            if not (raw.Instrument.eq(contract) & raw.RunId.eq(meta["run_id"])).all():
                raise ValueError("Mixed runs")
            idx = pd.DatetimeIndex(raw.BarEndET)
            if idx.has_duplicates or not idx.equals(idx.floor("min")):
                raise ValueError("Duplicate or off-minute stamp")
            yield contract,raw[FIELDS].set_axis(idx)


def load(study, archive):
    qa = pd.read_csv(study/"coverage.csv")
    cal = qa.loc[qa.Coverage=="COMPLETE"].set_index("TradingDate").Contract
    if not cal.index.is_unique or not cal.index.is_monotonic_increasing:
        raise ValueError("Session date conflict")
    five = pd.read_csv(study/"five_minute.csv.gz",parse_dates=["AsOfET"])
    if not five.groupby("Date").size().eq(264).all() or set(cal.index)!=set(five.Date):
        raise ValueError("Unexpected 5m coverage")
    if not five.Contract.eq(five.Date.map(cal)).all():
        raise ValueError("Contract mismatch")
    by_day = {d:g.set_index("AsOfET") for d,g in five.groupby("Date")}
    tape, audit = {}, []
    for contract,raw in minute_tape(study,archive):
        for d in cal[cal==contract].index:
            midnight = pd.Timestamp(d)
            a = clocks(d)[0][0]
            grid = pd.date_range(midnight+pd.Timedelta(minutes=a+1),midnight+pd.Timedelta(hours=16),freq="min")
            block = raw.reindex(grid).to_numpy()
            context = by_day[d]
            if not context.index.equals(pd.date_range(end=grid[-1],periods=264,freq="5min")):
                raise ValueError(d)
            # Index m gives the bar opening at m and ending at m+1.
            arr = np.full((960,5),np.nan)
            arr[a:] = block
            for session,left,right in [("London",a,570),("NY",570,960)]:
                sub = arr[left:right]
                o,h,l,c,v = sub.T
                valid = (np.isfinite(sub).all(axis=1)&(l>0)&(l<=np.minimum(o,c))
                         &(h>=np.maximum(o,c))&(v>=0))
                batches = sub.reshape(-1,5,5)
                agg = np.column_stack([batches[:,0,0],batches[:,:,1].max(1),
                                       batches[:,:,2].min(1),batches[:,-1,3],batches[:,:,4].sum(1)])
                expected = context.loc[grid[left-a+4:right-a:5],FIELDS].to_numpy()
                mismatch = (agg!=expected).any(axis=1)&valid.reshape(-1,5).all(1)
                ok = valid.all() and not mismatch.any()
                audit.append(dict(Date=d,Contract=contract,Session=session,StartET=left,
                                  Minutes=right-left,MissingOrInvalid=int((~valid).sum()),
                                  Mismatch5=int(mismatch.sum()),Accepted=bool(ok)))
                if not ok:
                    arr[left:right] = np.nan
            tape[d] = arr
    if set(tape)!=set(cal.index):
        raise ValueError("Missing tape")
    return cal,by_day,tape,pd.DataFrame(audit)
