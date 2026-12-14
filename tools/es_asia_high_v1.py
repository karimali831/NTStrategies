"""ES Asia High v1.0.0. Historical research only."""
from pathlib import Path
import sys
import hashlib
import numpy as np
import pandas as pd
from es_directional_data import load,clocks
from es_context_trials import metrics

HASHES=['a0603cd0a2dd04a2469fa0277426d46b7ddf79a6194a9710271e08b3f723bd2e',
        '0ecaec2e3e56a2c2cf6e14048556ec856b7c1c43d191686511d74058a01321b8',
        'efd2dc90f91577eb9dd4ec6c2ee8b11feff26256677cb0ab14576c338d3fcd9f',
        'fa49e0bc62187819e2a540f670bf2fee01742df9a20a55a3b11ab7f51348235c']


def trigger(b,h):
    if b[570,0]>h:
        return None
    hit=np.flatnonzero(b[570:900,1]>=h+.25)
    return 575+5*(int(hit[0])//5) if len(hit) else None


def path(b,t,end,style='Time',risk=4):
    entry=b[t,0]
    stop=-np.inf if style=='Time' else -risk
    peak=low=dd=0.
    for i in range(t,end):
        o,hi,lo,v=b[i,:4]-entry
        if o<=stop:
            hi=lo=v=o
            reason='Gap'
        elif lo<=stop:
            lo=v=stop
            reason='Stop'
        else:
            reason='Time'
        peak=max(peak,hi)
        dd=max(dd,peak-lo)
        low=min(low,lo)
        if reason!='Time':
            break
        if style=='Trail':
            stop=peak-risk
        if style=='Protect' and peak>=risk:
            stop=np.floor(peak*2)/4
    return dict(Entry=entry,Exit=entry+v,EndET=i+1,Reason=reason,Gross=50*v,
                Low=50*low,Peak=50*peak,WithinDD=50*dd,Ambiguous=False)


def baseline(study,archive,prior,out):
    out.mkdir(exist_ok=True)
    files=[archive,study/'coverage.csv',study/'five_minute.csv.gz',prior]
    for p,digest in zip(files,HASHES):
        if hashlib.sha256(p.read_bytes()).hexdigest()!=digest:
            raise ValueError('Frozen input changed '+str(p))
    cal,days,tape,audit=load(study,archive)
    good=audit.groupby('Date').Accepted.all()
    dates=good[good].index
    rows,calendar=[],[]
    for d in dates:
        a=clocks(d)[0][0]
        b=tape[d]
        f=days[d].loc[:pd.Timestamp(d)+pd.Timedelta(minutes=a)]
        h=f.High.max()
        t=trigger(b,h)
        key=dict(Date=d,Contract=cal[d],AsiaH=h)
        calendar.append(dict(**key,AsiaEndET=a,Open=b[570,0],MinuteET=t,
                             Status='Trade' if t else ('Above' if b[570,0]>h else 'NoProbe')))
        if t:
            r=path(b,t,t+60)
            rows.append(dict(**key,MinuteET=t,LondonAbove=b[a:570,1].max()>h,
                             ClosedAbove=b[t-1,3]>h,Net=r['Gross']-30,**r))
    x=pd.DataFrame(rows)
    ref=pd.read_csv(prior).query("Variant=='Original'").reset_index(drop=True)
    pd.testing.assert_frame_equal(x[ref.columns.intersection(x.columns)],
                                  ref[ref.columns.intersection(x.columns)],check_exact=True,check_dtype=False)
    result=metrics(rows)
    if (len(dates),result['N'],result['Net'],result['DD'])!=(765,302,34540,14962.5):
        raise ValueError('v1 fingerprint mismatch')
    x['Equity']=x.Net.cumsum()
    x.to_csv(out/'baseline_v1.csv',index=False)
    pd.DataFrame(calendar).to_csv(out/'calendar.csv',index=False)
    return x,pd.DataFrame(calendar),tape,days


if __name__=='__main__':
    baseline(*map(Path,sys.argv[1:]))
