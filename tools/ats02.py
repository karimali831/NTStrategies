"""Offline ES state engine and ATS-02 frozen matched comparison. Python 3.11+."""
import hashlib
from pathlib import Path
import sys
import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view as windows

PIN='ca9bd04a9f32de82f04fbd6901ff41b582ea69340c9ddb61912e03672076f4fa'
F=['Open','High','Low','Close','Volume']
SEED=20261215


def load(root):
    manifest=(root/'SHA256SUMS').read_bytes()
    if hashlib.sha256(manifest).hexdigest()!=PIN:
        raise ValueError('Unexpected ATS-01 manifest')
    for line in manifest.decode().splitlines():
        h,p=line.split('  ')
        if p in ['calendar.csv','es_5m.csv.gz','es_1m_rth.csv.gz']:
            if hashlib.sha256((root/p).read_bytes()).hexdigest()!=h:
                raise ValueError(p)
    cal=pd.read_csv(root/'calendar.csv').query('not Quarantine').reset_index(drop=True)
    def read(name,n,step):
        a=pd.read_csv(root/name)
        a=a[a.TradingDate.isin(cal.Date)]
        t=pd.to_datetime(a.EndET)
        target=np.repeat(pd.to_datetime(cal.Date).values,n)+np.tile(
            np.arange(960-(n-1)*step,961,step),len(cal)).astype('timedelta64[m]')
        if not (np.array_equal(t.values,target) and
                np.array_equal(a.Contract.values,cal.Contract.repeat(n).values) and
                np.array_equal(a.TradingDate.values,cal.Date.repeat(n).values)):
            raise ValueError('Bad dates or contract')
        return a[F].values.reshape(len(cal),n,5)
    five=read('es_5m.csv.gz',264,5)
    minute=read('es_1m_rth.csv.gz',390,1)
    m=minute.reshape(len(cal),78,5,5)
    agg=np.stack([m[:,:,0,0],m[:,:,:,1].max(2),m[:,:,:,2].min(2),m[:,:,-1,3],m[:,:,:,4].sum(2)],2)
    if not np.array_equal(agg,five[:,186:]):
        raise ValueError('RTH bar mismatch')
    return cal,five,minute


def states(cal,five,m):
    # Each output is as of a completed five-minute bar, including that bar.
    h=five[:,:186,1].max(1)[:,None]
    l=five[:,:186,2].min(1)[:,None]
    w=h-l
    if (w<=0).any():
        raise ValueError('Invalid overnight width')
    k=np.arange(5,331,5)
    def visit(mask):
        return np.minimum.accumulate(np.where(mask,np.arange(1,391),999),axis=1)[:,k-1]
    a=visit(m[:,:,1]>=h-w*.05)
    b=visit(m[:,:,2]<=l+w*.05)
    first=np.select([a<b,b<a,a==999],['High','Low','Neither'],'Tie')
    op=m[:,0,0,None]
    ix=185+k//5
    c=five[:,ix,3]
    r=windows(five[:,:,1],6,axis=1)[:,ix-5].max(2)-windows(five[:,:,2],6,axis=1)[:,ix-5].min(2)
    drift=c-five[:,ix-5,0]
    def initial(mask):
        return mask & (mask.cumsum(1)==1)
    fields=dict(Minute=570+k,ONH=h,ONL=l,Width=w,OpenRTH=op,Inside=(op>=l)&(op<=h),
        First=first,HighVisit=np.where(a==999,-1,570+a),LowVisit=np.where(b==999,-1,570+b),
        SameBar=(a<999)&(b<999)&((a-1)//5==(b-1)//5),
        Close=c,Location=(c-l)/w,Range30=r,Change30=drift,
        Momentum=drift/np.where(r>0,r,np.nan),FirstDown=initial(c<l),FirstUp=initial(c>h),
        Volume30=windows(five[:,:,4],6,axis=1)[:,ix-5].sum(2))
    s=pd.DataFrame({name:np.broadcast_to(v,c.shape).ravel() for name,v in fields.items()})
    s.insert(0,'Contract',cal.Contract.repeat(len(k)).values)
    s.insert(0,'Date',cal.Date.repeat(len(k)).values)
    return s


def labels(m):
    k=np.arange(5,331,5)
    entry=m[:,k,0]
    result={'Entry':entry}
    for n in [15,30,60]:
        up=entry[:,:,None]-windows(m[:,:,2],n,axis=1)[:,k]
        down=entry[:,:,None]-windows(m[:,:,1],n,axis=1)[:,k]
        result[f'Short{n}']=entry-m[:,k+n-1,3]
        result[f'MFE{n}']=up.max(2)
        result[f'MAE{n}']=-down.min(2)
    result['WithinDD']=(np.maximum.accumulate(up,axis=2)-down).max(2)*50
    result['Gross']=result['Short60']*50
    return pd.DataFrame({name:v.ravel() for name,v in result.items()})


def candidates(a,b):
    # Stable sorting retains earlier control dates on exact ties.
    def col(t,f):
        return t[f].to_numpy()
    dt=np.abs(col(a,'Minute')[:,None]-col(b,'Minute'))
    cost=dt/30+np.abs(np.log(col(a,'Range30')[:,None]/col(b,'Range30')))+abs(
        col(a,'Momentum')[:,None]-col(b,'Momentum'))
    good=(dt<=30)&(col(a,'Contract')[:,None]==col(b,'Contract'))
    return [np.flatnonzero(g)[np.argsort(d[g],kind='stable')] for g,d in zip(good,cost)]


def bootstrap(cal,a,b,options,reps=10000):
    # Circular moving blocks of eligible trading dates, including no-signal days.
    rng=np.random.default_rng(SEED)
    n=len(cal)
    ai=pd.Index(cal.Date).get_indexer(a.Date)
    bi=pd.Index(cal.Date).get_indexer(b.Date)
    if min(ai.min(),bi.min())<0:
        raise ValueError('Bad event date')
    out=[]
    for start in range(0,reps,250):
        size=min(250,reps-start)
        picks=(rng.integers(n,size=(size,(n+19)//20,1))+np.arange(20))%n
        freq=np.zeros((size,n),int)
        np.add.at(freq,(np.arange(size)[:,None],picks.reshape(size,-1)[:,:n]),1)
        numer=np.zeros(size)
        denom=np.zeros(size)
        for i,opts in enumerate(options):
            if not len(opts):
                continue
            present=freq[:,bi[opts]]>0
            weight=freq[:,ai[i]]*present.any(1)
            control=opts[present.argmax(1)]
            numer+=weight*(a.Gross.values[i]-b.Gross.values[control])
            denom+=weight
        out.extend(numer/np.where(denom,denom,np.nan))
    return np.array(out)


def risk(t,cost):
    eq=peak=dd=closed=closed_peak=0.
    touch=''
    for x in t.sort_values('Date').itertuples():
        dd=max(dd,peak-eq+50*x.MAE60,x.WithinDD)
        peak=max(peak,eq+50*x.MFE60)
        eq+=x.Gross-cost
        dd=max(dd,peak-eq)
        closed_peak=max(closed_peak,eq)
        closed=max(closed,closed_peak-eq)
        if dd>=2000 and not touch:
            touch=x.Date
    return dict(N=len(t),Net=eq,OpenDD=dd,ClosedDD=closed,FirstTouch=touch)


def compare(cal,t,name,out):
    a=t[t.First=='High'].reset_index(drop=True)
    b=t[t.First=='Low'].reset_index(drop=True)
    opts=candidates(a,b)
    idx=[i for i,x in enumerate(opts) if len(x)]
    j=[opts[i][0] for i in idx]
    high=a.iloc[idx].reset_index(drop=True)
    low=b.iloc[j].reset_index(drop=True)
    pairs=pd.concat([high.add_prefix('High_'),low.add_prefix('Low_')],axis=1)
    delta=high.Gross-low.Gross
    pairs['Difference']=delta
    pairs['Options']=[len(opts[i]) for i in idx]
    pairs['Reuse']=low.groupby('Date').Date.transform('size')
    pairs['Distance']=abs(high.Minute-low.Minute)/30+abs(np.log(high.Range30/low.Range30))+abs(high.Momentum-low.Momentum)
    pairs.to_csv(out/f'{name}_pairs.csv',index=False)
    a.drop(index=idx).to_csv(out/f'{name}_unmatched.csv',index=False)
    boot=bootstrap(cal,a,b,opts)
    lower,upper=np.nanpercentile(boot,[2.5,97.5])
    result=dict(Sample=name,Sessions=len(cal),High=len(a),Low=len(b),Matched=len(idx),
                Unique=low.Date.nunique(),MaxReuse=pairs.Reuse.max(),Mean=delta.mean(),Median=delta.median(),
                Without5=delta.sort_values().iloc[:-5].mean(),Lower=lower,Upper=upper,Replicates=np.isfinite(boot).sum())
    for y in ['2024','2025']:
        result['Y'+y]=delta[high.Date.str.startswith(y)].mean()
    if name!='primary':
        return result
    pd.DataFrame({'MeanDifference':boot}).to_csv(out/'bootstrap.csv.gz',index=False,compression={'method':'gzip','mtime':0})
    def summary(d):
        v=high.Date.isin(d)
        z=delta[v]
        return dict(Sessions=len(d),High=a.Date.isin(d).sum(),Low=b.Date.isin(d).sum(),Pairs=len(z),
                    Mean=z.mean(),High30=(high.Gross[v]-30).sum(),Low30=(low.Gross[v]-30).sum(),
                    High55=(high.Gross[v]-55).sum(),Low55=(low.Gross[v]-55).sum())
    for key,g in [('expiry',cal.Contract),('year',cal.Date.str[:4])]:
        pd.DataFrame([dict(Group=k,**summary(group.Date)) for k,group in cal.groupby(g,sort=False)]).to_csv(out/f'{key}.csv',index=False)
    balance=[]
    for f in ['Minute','Range30','Momentum','Width','Location']:
        diff=high[f]-low[f]
        balance.append(dict(Field=f,High=high[f].mean(),Low=low[f].mean(),MeanAbs=diff.abs().mean(),
                MedianAbs=diff.abs().median(),MaxAbs=diff.abs().max(),StdDiff=diff.mean()/np.sqrt((high[f].var()+low[f].var())/2)))
    pd.DataFrame(balance).to_csv(out/'balance.csv',index=False)
    legs={'AllHigh':a,'AllLow':b,'MatchedHigh':high,'MatchedLow':low,'UniqueLow':low.drop_duplicates('Date')}
    pd.DataFrame([dict(Contract=k,Role=role,Cost=cost,**risk(x[x.Contract==k],cost))
                  for k in cal.Contract.unique() for role,x in legs.items() for cost in [30,55]
                 ]).to_csv(out/'expiry_risk.csv',index=False)
    pairs.groupby('Low_Date').Difference.agg(['size','sum']).sort_values('sum',ascending=False).to_csv(out/'reuse.csv')
    stats=[]
    dist=[]
    for role,x in legs.items():
        for cost in [30,55]:
            for y in ['Total',*cal.Date.str[:4].unique()]:
                sub=x if y=='Total' else x[x.Date.str.startswith(y)]
                stats.append(dict(Role=role,Cost=cost,Year=y,**risk(sub,cost)))
        for f in ['Short15','Short30','Short60','MFE60','MAE60']:
            dist.append(dict(Role=role,Field=f,Mean=x[f].mean(),**{'P'+str(p):x[f].quantile(p/100) for p in [10,25,50,75,90]}))
    pd.DataFrame(stats).to_csv(out/'risk.csv',index=False)
    pd.DataFrame(dist).to_csv(out/'distributions.csv',index=False)
    return result


def run(root,out):
    out.mkdir(exist_ok=True)
    cal,five,m=load(root)
    s=states(cal,five,m)
    y=labels(m)
    compression={'method':'gzip','mtime':0}
    s.to_csv(out/'states.csv.gz',index=False,compression=compression)
    pd.concat([s[['Date','Minute']],y],axis=1).to_csv(out/'outcomes.csv.gz',index=False,compression=compression)
    t=pd.concat([s,y],axis=1).query('FirstDown').copy()
    t['Reason']=np.select([~t.Inside,t.First=='Tie',t.Range30==0],['Outside','Tie','ZeroRange'],'Eligible')
    t.to_csv(out/'breaks.csv',index=False)
    t=t[t.Reason=='Eligible']
    if t.Date.duplicated().any() or not t.First.isin(['High','Low']).all():
        raise ValueError('Broken first visit')
    strict=cal[~cal.Review]
    rows=[compare(cal,t,'primary',out),compare(strict,t[t.Date.isin(strict.Date)],'strict',out),
          compare(cal,t[~t.SameBar],'old_bar_order',out)]
    pd.DataFrame(rows).to_csv(out/'results.csv',index=False)


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
