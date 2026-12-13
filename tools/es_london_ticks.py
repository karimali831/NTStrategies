"""Read-only UTC Last tick pilot. Python 3.10+, pandas, numpy and tzdata."""
import argparse
import warnings
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import numpy as np
import pandas as pd

ET = 'America/New_York'
PILOT = {'06-24': ('20240311','20240617'), '06-25': ('20250317','20250616'),
         '09-26': ('20260615','20260914')}


def windows(d):
    a = pd.Timestamp(d+' 08:00',tz='Europe/London').tz_convert(ET)
    return [('London',a.hour*60+a.minute),('NY',570)]


def parse(x):
    if x.shape[1] not in (3,5) or x.isna().any().any():
        raise ValueError('Expected timestamp, Last, optional bid and ask, size')
    if not x[0].str.fullmatch(r'\d{8} \d{6} \d{7}').all():
        raise ValueError('Expected UTC yyyyMMdd HHmmss fffffff')
    ts = pd.to_datetime(x[0],format='%Y%m%d %H%M%S %f',utc=True)
    price,size = x[1],x.iloc[:,-1]
    if not (np.isfinite(price)&(price>0)&(price*4%1==0)&np.isfinite(size)&(size>0)&(size%1==0)).all():
        raise ValueError('Invalid ES price or quantity')
    if not ts.is_monotonic_increasing:
        raise ValueError('Out of order')
    pattern = ((price==x[2])&(x[3]==price+.25)) if x.shape[1]==5 else False
    return pd.DataFrame(dict(ts=ts,p=price,q=size,pattern=pattern))


def summarize(g,d,c,s,start):
    w = g[(g.m>=start)&(g.m<start+120)]
    key = dict(Date=d,Contract=c,Session=s)
    rows = []
    for m,b in w.groupby('m'):
        p = b.p.to_numpy()
        rows.append(dict(**key,MinuteET=m,Open=p[0],High=p.max(),Low=p.min(),Close=p[-1],
                         Volume=b.q.sum(),Prints=len(b),UniqueTimes=b.ts.nunique(),
                         ActiveSeconds=b.ts.dt.floor('s').nunique(),MaxSize=b.q.max(),
                         P95Size=b.q.quantile(.95,interpolation='higher'),
                         AbsolutePathPoints=np.abs(np.diff(p)).sum()))
    return rows,dict(**key,Minutes=len(rows),Prints=len(w),Volume=w.q.sum(),
                     RepeatedTimes=len(w)-w.ts.nunique(),PrintsPerSecond=len(w)/7200,
                     Complete=len(rows)==120)


def scan(file,c,left,right,chunk=200000):
    minutes,sessions,parts = [],[],[]
    day = last = None
    count = pattern = volume = 0
    with file.open(encoding='utf-8-sig') as f:
        fields = len(f.readline().split(';'))
    def flush():
        if parts:
            g = pd.concat(parts,ignore_index=True)
            for s,start in windows(day):
                rows,stats = summarize(g,day,c,s,start)
                minutes.extend(rows)
                sessions.append(stats)
            parts.clear()
    with warnings.catch_warnings():
        warnings.simplefilter('error',pd.errors.ParserWarning)
        with pd.read_csv(file,sep=';',header=None,chunksize=chunk,engine='c',names=list(range(fields)),
                         dtype={0:str},index_col=False) as reader:
            for x in reader:
                x = x[(x[0].str[:8]>=left)&(x[0].str[:8]<right)]
                if x.empty:
                    continue
                b = parse(x)
                if last is not None and last>b.ts.iloc[0]:
                    raise ValueError('Order across chunks')
                last = b.ts.iloc[-1]
                count += len(b)
                volume += b.q.sum()
                pattern += b.pattern.sum()
                clock = b.ts.dt.tz_convert(ET)
                b['m'] = clock.dt.hour*60+clock.dt.minute
                for stamp,g in b.groupby(clock.dt.normalize(),sort=False):
                    d = stamp.date().isoformat()
                    if d!=day:
                        flush()
                        day=d
                    if stamp.weekday()<5:
                        parts.append(g.loc[g.m.between(180,689),['ts','m','p','q']].copy())
    flush()
    if not minutes:
        raise ValueError('No session data '+c)
    return minutes,sessions,dict(Contract=c,Fields=fields,Rows=count,Volume=volume,
                                 PlaceholderMatches=pattern if fields==5 else 'NoQuotes')


def main():
    args = argparse.ArgumentParser()
    args.add_argument('folder',type=Path)
    args.add_argument('--out',type=Path,default=Path('ES-tick-pilot.zip'))
    args.add_argument('--samples',action='store_true',help='Audit all ES Last text samples')
    a = args.parse_args()
    if a.samples:
        files = [(p,p.name[:8],'00000000','99999999') for p in sorted(a.folder.glob('ES ??-??.Last*.txt'))
                 if ' -Min' not in p.name]
    else:
        files = [(a.folder/('ES '+k+'.Last.txt'),'ES '+k,*v) for k,v in PILOT.items()]
    if not files or len(set(f[1] for f in files))!=len(files):
        raise ValueError('Need one file per contract')
    minutes,sessions,audit = [],[],[]
    for f,c,l,r in files:
        if not f.is_file():
            print('Missing',f)
            audit.append(dict(Contract=c,Fields='Missing'))
            continue
        print('Reading',f,flush=True)
        m,s,b = scan(f,c,l,r)
        minutes.extend(m)
        sessions.extend(s)
        audit.append(b)
        print(b)
    if not minutes:
        raise ValueError('No input found')
    with ZipFile(a.out,'x',ZIP_DEFLATED) as z:
        for name,rows in [('minutes',minutes),('windows',sessions),('audit',audit)]:
            z.writestr('tick_'+name+'.csv',pd.DataFrame(rows).to_csv(index=False))
    print(a.out)


if __name__=='__main__':
    main()
