"""Standalone, offline ES Asia High v1 checker. No connections, orders or broker dependencies."""
from pathlib import Path
import sys
import pandas as pd
import numpy as np


def check(g):
    d=g.Date.iloc[0]
    contract=g.Contract.iloc[0]
    key=dict(Date=d,Contract=contract)
    day=pd.Timestamp(d)
    times=pd.DatetimeIndex(g.AsOfET)
    grid=pd.date_range(day-pd.Timedelta(hours=5,minutes=55),day+pd.Timedelta(hours=16),freq='5min')
    prices=g[['Open','High','Low','Close']].to_numpy(float)
    o,h,l,c=prices.T
    if (g.Contract.nunique()!=1 or not times.equals(grid) or not np.isfinite(prices).all()
            or (prices<=0).any() or (prices*4%1!=0).any()
            or (h<np.maximum(o,c)).any() or (l>np.minimum(o,c)).any()):
        return dict(**key,Status='Invalid')
    cutoff=pd.Timestamp(d+' 08:00',tz='Europe/London').tz_convert('America/New_York').tz_localize(None)
    level=h[times<=cutoff].max()
    key.update(AsiaH=level)
    start=times.get_loc(day+pd.Timedelta(hours=9,minutes=35))
    if o[start]>level:
        return dict(**key,Status='Above')
    for j in range(start,len(g)-12):
        if h[j]>=level+.25:
            return dict(**key,Status='Trade',MinuteET=times[j].hour*60+times[j].minute,
                        Entry=o[j+1],Exit=c[j+12],Net=(c[j+12]-o[j+1])*50-30)
    return dict(**key,Status='NoProbe')


def score(src):
    data=pd.read_csv(src,usecols=['Date','Contract','AsOfET','Open','High','Low','Close'],
                     dtype={'Date':str})
    if data[['Date','Contract']].isna().any().any():
        raise ValueError('Missing date or contract')
    return pd.DataFrame([check(g) for _,g in data.groupby('Date',sort=True)])


if __name__=='__main__':
    result=score(Path(sys.argv[1]))
    result.to_csv(Path(sys.argv[2]),index=False,mode='x')
    print(result.Status.value_counts())
