"""Phase 11. Run with study directory, original minute archive and output directory."""
from pathlib import Path
from collections import defaultdict
import sys
import numpy as np
import pandas as pd
from es_directional_data import clocks,load
from es_london import hour
from es_context_trials import metrics


def signals(b,price,sign):
    # b includes only completed decision bars with room for the full forward hour.
    beyond=(b[:,1 if sign==1 else 2]-price)*sign
    close=(b[:,3]-price)*sign
    back=(b[:,2 if sign==1 else 1]-price)*sign
    hits=np.flatnonzero(beyond>=.25)
    if not len(hits):
        return
    i=hits[0]
    yield 'Probe',i,sign
    first=None
    reclaimed=False
    for j in range(i,min(i+6,len(b))):
        if first is None and close[j]>0:
            first=j
            yield 'Break',j,sign
        if not reclaimed and j>i and close[j]<0 and close[j-1]<0:
            reclaimed=True
            yield 'Reclaim',j,-sign
    if first is not None:
        for j in range(first+1,min(first+7,len(b))):
            if close[j]<0:
                break
            if back[j]<=0 and close[j]>0:
                yield 'Retest',j,sign
                break


def events(cal,days,tape,dates):
    rows,quality=[],[]
    control=defaultdict(list)
    for d in dates:
        a=clocks(d)[0][0]
        for session,m,end,levels in [('London',a,570,['Asia','PD']),
                                     ('NY',570,960,['Asia','PD','London','PM'])]:
            state=days[d].loc[pd.Timestamp(d)+pd.Timedelta(minutes=m)]
            b=tape[d][m:end]
            f=b[:-60].reshape(-1,5,5)
            bars=np.column_stack([f[:,0,0],f[:,:,1].max(1),f[:,:,2].min(1),f[:,-1,3]])
            for t in range(5,len(b)-59,5):
                control[cal[d],session,t].append(b[t+59,3]-b[t,0])
            for family in levels:
                for suffix,s in [('H',1),('L',-1)]:
                    name=family+suffix
                    price=state[name]
                    key=dict(Date=d,Contract=cal[d],Session=session,Level=name,Price=price)
                    if pd.isna(price):
                        status='Unavailable'
                    elif s*(b[0,0]-price)>0:
                        status='Outside'
                    else:
                        status='No probe before cutoff'
                        for pattern,j,side in signals(bars,price,s):
                            status='Observed'
                            t=(j+1)*5
                            path=hour(b,t,side)
                            r={k[9:]:v for k,v in path.items()}
                            rows.append(dict(**key,Pattern=pattern,Elapsed=t,MinuteET=m+t,Side=side,
                                             Entry=b[t,0],**r,Net=r['Gross']-30,Ambiguous=False,
                                             **{'Pts'+str(n):side*(b[t+n-1,3]-b[t,0]) for n in (15,30,60)}))
                    quality.append(dict(**key,Status=status))
    totals={k:(sum(v),len(v)) for k,v in control.items()}
    for row in rows:
        total,n=totals[row['Contract'],row['Session'],row['Elapsed']]
        row['Controls']=n-1
        row['ControlPts']=(row['Side']*total-row['Pts60'])/(n-1)
        row['ExcessPts']=row['Pts60']-row['ControlPts']
    return pd.DataFrame(rows),pd.DataFrame(quality)


def first(df):
    keys=['Session','Pattern','Date']
    a=df[df.Elapsed==df.groupby(keys).Elapsed.transform('min')].copy()
    a['Opposed']=a.groupby(keys).Side.transform('nunique')>1
    a['Levels']=a.groupby(keys).Level.transform(lambda v:'+'.join(sorted(v)))
    return a.drop_duplicates(keys).sort_values('Date')


def weights(n):
    start=np.random.default_rng(11).integers(n,size=(2000,(n+19)//20,1))
    ix=((start+np.arange(20))%n).reshape(2000,-1)[:,:n]
    return np.array([np.bincount(x,minlength=n) for x in ix],float)


def distribution(g,w,dates):
    a=g.set_index('Date').reindex(dates)
    counts=w@a.Net.notna().to_numpy(float)
    vals=w@a[['Net','ExcessPts']].fillna(0).to_numpy()
    lo,hi=np.percentile(vals[counts>0]/counts[counts>0,None],[2.5,97.5],axis=0)
    return dict(N=len(g),Mean15=g.Pts15.mean(),Mean30=g.Pts30.mean(),Mean60=g.Pts60.mean(),
                P10=g.Pts60.quantile(.1),Median=g.Pts60.median(),P90=g.Pts60.quantile(.9),
                MedianMFE=g.Peak.median()/50,MedianMAE=-g.Low.median()/50,
                WinRate=(g.Net>0).mean(),NetMean=g.Net.mean(),NetLower=lo[0],NetUpper=hi[0],
                Excess=g.ExcessPts.mean(),ExcessLower=lo[1],ExcessUpper=hi[1],
                Net=g.Net.sum(),WithoutBest=g.Net.sum()-g.Net.max(),
                PositiveContracts=(g.groupby('Contract').Net.sum()>0).sum())


def sensitivity(df,days,tape,dates,w,out):
    rows,draws=[],[]
    for labels,g in df.groupby(['Session','Pattern','Level']):
        a=g.set_index('Date').Net.reindex(dates)
        counts=w@a.notna().to_numpy(float)
        draws.append((w@a.fillna(0).to_numpy())/np.where(counts>0,counts,np.nan))
        eq=g.Net.cumsum()
        rows.append(dict(Session=labels[0],Pattern=labels[1],Level=labels[2],
                         **metrics(g.to_dict('records')),NetMean=g.Net.mean(),
                         ClosedDD=(eq.cummax().clip(lower=0)-eq).max(),
                         Stress=g.Net.sum()-25*len(g),WithoutTop5=g.Net.sum()-g.Net.nlargest(5).sum(),
                         **{'Y'+y:v for y,v in g.groupby(g.Date.str[:4]).Net.sum().items()}))
    result=pd.DataFrame(rows)
    x=np.array(draws)

    x=x[:,np.isfinite(x).all(axis=0)]
    assert x.shape[1]>=1900
    se=x.std(axis=1)
    radius=np.percentile(np.abs((x-result.NetMean.values[:,None])/se[:,None]).max(0),95)*se
    result['SimLower']=result.NetMean-radius
    result['SimUpper']=result.NetMean+radius
    result.to_csv(out/'risk.csv',index=False)

    from es_london_phase10 import simulate,account
    sample=df.query("Session=='NY' and Pattern=='Probe' and Level=='AsiaH'")
    trades=[]
    for t in sample.itertuples():
        b=tape[t.Date]
        m=t.MinuteET
        p=b[m:m+60,:4]
        a=clocks(t.Date)[0][0]
        five=days[t.Date]
        assert t.Price==five.iloc[:(a+360)//5].High.max()
        assert b[570,0]<=t.Price and b[m-5:m,1].max()>t.Price
        assert m==575 or b[570:m-5,1].max()<=t.Price
        for name,sub in [('Original',p),('Delay',p[1:]),('Stop',p)]:
            r=simulate(sub-sub[0,0],'StopOnly' if name=='Stop' else 'Time60',0,0)
            if name=='Original':
                assert r['Gross']==t.Gross and r['WithinDD']==t.WithinDD
            # Peak from earlier minutes and current open must precede the low.
            prior=np.maximum.accumulate(np.r_[sub[0,0],sub[:-1,1]])
            floor=max((np.maximum(prior,sub[:,0])-sub[:,2]).max(),
                      (sub[:,1]-sub[:,3]).max())*50 if name!='Stop' else np.nan
            trades.append(dict(MinWithinDD=floor,Date=t.Date,Contract=t.Contract,Variant=name,MinuteET=m,
                               AsiaH=t.Price,Entry=sub[0,0],LondonAbove=b[a:570,1].max()>t.Price,
                               ClosedAbove=b[m-1,3]>t.Price,Net=r['Gross']-30,Ambiguous=False,**r))
    tr=pd.DataFrame(trades)
    tr.to_csv(out/'asia_high.csv',index=False)
    sizing=[]
    for name,g in tr.groupby('Variant'):
        for mode in ['ES','Stress','MES1','MES5','Switch']:
            sizing.append(dict(Variant=name,Mode=mode,**account(g,mode)))
    pd.DataFrame(sizing).to_csv(out/'sizing.csv',index=False)
    checks=[]
    for name,g in tr.groupby('Variant'):
        for label,h in [('Total',g),('Fresh',g[~g.LondonAbove]),('Already traded above',g[g.LondonAbove]),
                        ('Closed above',g[g.ClosedAbove]),('Closed at or below',g[~g.ClosedAbove])]:
            checks.append(dict(Variant=name,Group=label,**metrics(h.to_dict('records'))))
    pd.DataFrame(checks).to_csv(out/'checks.csv',index=False)


def run(study,archive,out):
    out.mkdir(exist_ok=True)
    cal,days,tape,audit=load(study,archive)
    ok=audit.groupby('Date').Accepted.all()
    dates=ok[ok].index
    df,qa=events(cal,days,tape,dates)
    df.to_csv(out/'observations.csv',index=False)
    qa.to_csv(out/'availability.csv',index=False)
    a=first(df)
    a.to_csv(out/'first.csv',index=False)
    clean=a[~a.Opposed]
    w=weights(len(dates))
    sensitivity(df,days,tape,dates,w,out)
    dist,screens,parts=[],[],[]
    for dataset,keys in [(df,['Session','Pattern','Level']),(clean,['Session','Pattern'])]:
        for labels,g in dataset.groupby(keys):
            key=dict(zip(keys,labels))
            r=distribution(g,w,dates)
            if 'Level' in key:
                dist.append(dict(**key,**r))
            else:
                result=metrics(g.to_dict('records'))
                screens.append(dict(**key,**r,DD=result['DD'],FirstTouch=result['FirstTouch'],
                                    Stress=r['Net']-25*len(g),
                                    **{'Y'+y:v for y,v in g.groupby(g.Date.str[:4]).Net.sum().items()}))
            for group,labels in [('Contract',cal.loc[dates].values),('Year',dates.str[:4])]:
                for label in pd.unique(labels):
                    sub=dates[labels==label]
                    b=g[g.Date.isin(sub)]
                    parts.append(dict(**key,Group=group,Label=label,Days=len(sub),N=len(b),
                                      Per60=len(b)*60/len(sub),Net=b.Net.sum()))
    for name,rows in [('levels',dist),('screens',screens),('segments',parts)]:
        pd.DataFrame(rows).to_csv(out/(name+'.csv'),index=False)


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
