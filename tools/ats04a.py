"""Offline reconstruction of the NT 1.5.1 prior-close long. See docs/research/ats-04a.md."""
from pathlib import Path
import hashlib,sys,zipfile
import numpy as np
import pandas as pd
from ats02 import load
from ats03 import paths,equity

KEY=['Contract','Date','Minute']
PDC='PDC-RECLAIM-L'


def verify(p,sha):
    with p.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=sha:
            raise ValueError(str(p))


def source(root,archive,cal):
    verify(archive,'a0603cd0a2dd04a2469fa0277426d46b7ddf79a6194a9710271e08b3f723bd2e')
    runs=pd.read_csv(root/'es_coverage.csv').query("Coverage=='COMPLETE'").set_index('TradingDate').RunId
    refs=[]
    telemetry=[]
    with zipfile.ZipFile(archive) as z:
        for contract,g in cal.groupby('Contract'):
            run,=runs.loc[g.Date].unique()
            name,=[p for p in z.namelist() if p.startswith('overnight_edge_bars_') and run in p]
            x=pd.read_csv(z.open(name),usecols=['TradingDate','BarEndET','Close','PriorDayClose','RunId','Instrument',
                'OvernightHigh','OvernightLow','PremarketHigh','PremarketLow','ATR5Ticks','EMA5Fast','EMA5Slow'])
            if not ((x.RunId==run)&(x.Instrument==contract)).all():
                raise ValueError(name)
            t=pd.to_datetime(x.BarEndET)
            x['End']=t.dt.hour*60+t.dt.minute
            x['Date']=t.dt.strftime('%Y-%m-%d')
            r=x[x.End.between(570,959)].sort_values('BarEndET')
            last=r.groupby('Date').tail(1).set_index('Date')[['End','Close']]
            last['PriorDate']=last.index
            prev=last.shift().rename(columns={'Close':'PDC','End':'PriorEnd'})
            logged=r[r.End==575].set_index('Date')
            a=prev.loc[g.Date].copy()
            a['Logged']=logged.PriorDayClose
            a['Run']=run
            a['LoggedON']=logged.OvernightHigh-logged.OvernightLow
            a['LoggedPM']=logged.PremarketHigh-logged.PremarketLow
            a['Indicators']=logged[['ATR5Ticks','EMA5Fast','EMA5Slow']].notna().all(axis=1)
            refs.append(a.reset_index())
        for n in z.namelist():
            if not n.startswith('overnight_edge_research_'):
                continue
            with z.open(n) as f:
                if not f.readline().strip():
                    continue
            x=pd.read_csv(z.open(n),usecols=['RunId','Instrument','TradingDate','SignalBarEndET','Signal','EventType',
                'Qualified','PortfolioEligible','PortfolioBlockReason','PriorDayClose','SelectedByPriority'])
            x=x[(x.EventType=='Candidate')&(x.Signal==PDC)&(x.RunId==x.TradingDate.map(runs))].copy()
            t=pd.to_datetime(x.SignalBarEndET)
            x['Minute']=t.dt.hour*60+t.dt.minute
            telemetry.append(x.rename(columns={'Instrument':'Contract','TradingDate':'Date','Qualified':'LoggedQualified'}))
    dates=cal.reset_index(names='i').merge(pd.concat(refs),on='Date',how='left',validate='one_to_one')
    return dates,pd.concat([t for t in telemetry if len(t)]).query('Date in @cal.Date').copy()


def triggers(d,f,m):
    d=d.copy()
    for k,start in [('ON',0),('PM',108)]:
        d[k]=f[:,start:186,1].max(1)-f[:,start:186,2].min(1)
    p=d.PDC.values[:,None]
    c=m[:,:,3]
    ix,j=np.where((c[:,:-1]<=p)&(c[:,1:]>p))
    t=j+2
    keep=(t>=5)&(t<=389)
    ix,t=ix[keep],t[keep]
    x=d.iloc[ix].reset_index(drop=True)
    x['Minute']=570+t
    x['Previous']=c[ix,t-2]
    x['Close']=c[ix,t-1]
    x['Range']=m[ix,t-1,1]-m[ix,t-1,2]
    x['Small']=x.Range<=7.5
    x['WideON']=x.ON>=50
    x['EarlyOK']=(x.Minute>630)|(x.PM>=35)
    x['Qualified']=x.Small&x.WideON&x.EarlyOK
    return d,x


def audit(root,archive,ledger,out):
    verify(ledger,'28674833bce12e3bd77ec582ce3b677e1508695fddc48c199d7a7f333c270a14')
    cal,f,m=load(root)
    dates,log=source(root,archive,cal)
    allcal=pd.read_csv(root/'calendar.csv')
    dates['Use']=dates.PDC.notna()&~dates.PriorDate.isin(allcal.loc[allcal.Quarantine,'Date'])
    dates['Strict']=dates.Use&~dates.Review&~dates.PriorDate.isin(allcal.loc[allcal.Review,'Date'])
    d,x=triggers(dates,f,m)
    d.to_csv(out/'calendar.csv',index=False)
    y=x.merge(log,on=KEY,how='outer',indicator='Alignment',validate='one_to_one')
    y=y.sort_values(['Date','Minute']).reset_index(drop=True)
    y.to_csv(out/'audit.csv',index=False)
    a=pd.read_csv(ledger)
    a=a[a['Entry Name']==PDC].copy()
    a['Minute']=a.k+570
    a['Contract']=a.Instrument
    a=a[KEY+['Gate','Entry']].merge(y[KEY+['Qualified','PortfolioEligible','Use']],how='left',on=KEY,validate='many_to_one')
    a.to_csv(out/'fills.csv',index=False)
    print('ref',len(d),d.PDC.isna().sum(),(d.PDC!=d.Logged).sum(),(d.ON!=d.LoggedON).sum(),(d.PM!=d.LoggedPM).sum(),d.Indicators.sum(),d.Use.sum(),d.Strict.sum())
    print(y.Alignment.value_counts(),pd.crosstab(y.Qualified,y.LoggedQualified),pd.crosstab(a.Gate,a.Qualified.fillna('na')))
    print(y[y.Qualified==True].PortfolioBlockReason.value_counts().head(10))
    print(d[d.PDC!=d.Logged][['Date','PriorDate','PDC','Logged']].head(8))
    print(y[y.Alignment!='both'][KEY].head(4))
    y=y.merge(a[KEY+['Gate']].drop_duplicates(KEY),on=KEY,how='left')
    return d,y,m


def reference(d,m,x):
    # Clock controls include all valid dates in the same contract, including signal days.
    days=d[d.Use].reset_index(drop=True)
    rng=np.random.default_rng(20261215)
    n=len(days)
    freq=np.zeros((10001,n),dtype=np.int16)
    freq[0]=1
    for part in np.array_split(freq[1:],40):
        blocks=(rng.integers(n,size=(len(part),(n+19)//20,1))+np.arange(20))%n
        np.add.at(part,(np.arange(len(part))[:,None],blocks.reshape(len(part),-1)[:,:n]),1)
    res=np.zeros((len(freq),5))
    for contract,g in days.groupby('Contract'):
        sub=x[x.Contract==contract]
        if sub.empty:
            continue
        select=days.set_index('Date').index.get_indexer(sub.Date)
        if min(select)<0:
            raise ValueError('bad date')
        w=freq[:,g.index].astype(float)
        size=freq[:,select]
        k=sub.Minute.values-570
        r=m[g.i.values[:,None],k+59,3]-m[g.i.values[:,None],k,0]
        p=sub.P60.values
        norm=np.maximum(w.sum(1,keepdims=True),1)
        res[:,0]+=size.sum(1)
        res[:,1]+=(size*(p>0)).sum(1)
        res[:,2]+=(size*((w@(r>0))/norm)).sum(1)
        res[:,3]+=(size*p).sum(1)
        res[:,4]+=(size*((w@r)/norm)).sum(1)
    frame=pd.DataFrame(res[:,1:]/res[:,0,None],columns=['Right','ClockRight','MeanPoints','ClockPoints'])
    frame['Lift']=frame.Right-frame.ClockRight
    frame['ExcessPoints']=frame.MeanPoints-frame.ClockPoints
    return frame


def nonoverlap(g):
    keep=[]
    last={}
    for t in g.itertuples():
        if t.Minute>=last.get(t.Date,0):
            keep.append(t.Index)
            last[t.Date]=t.Minute+60
    return g.loc[keep]


def controls(d,m,first,out):
    # Post-hoc attribution only. Remove the case from each reference.
    rows=[]
    for x in first.itertuples():
        k=x.Minute-570
        for mode in ['Other','OtherWide']:
            g=d[d.Use&(d.Contract==x.Contract)&(d.Date!=x.Date)]
            if mode=='OtherWide':
                g=g[g.ON>=50]
            z=m[g.i,k+59,3]-m[g.i,k,0]
            rows.append(dict(Date=x.Date,Contract=x.Contract,Minute=x.Minute,Points=x.P60,
                Control=mode,Available=len(g),Right=np.mean(z>0) if len(z) else np.nan,
                Mean=np.mean(z) if len(z) else np.nan))
    pd.DataFrame(rows).to_csv(out/'controls.csv',index=False)


def chronological(g,mode,pv,cost):
    return equity(g.sort_values(['Date','Minute']),mode,pv,cost)


def analyse(d,y,m,out):
    if not ((d.PDC==d.Logged)&(d.ON==d.LoggedON)&(d.PM==d.LoggedPM)&d.Indicators).all():
        raise ValueError('reference mismatch')
    if not ((y.Alignment=='both')&(y.Qualified==y.LoggedQualified)&(y.PDC==y.PriorDayClose)).all():
        raise ValueError('candidate mismatch')
    y=y[y.Use].sort_values(['Date','Minute']).copy()
    y['Side']=1
    for h in [15,30,60]:
        x=y[y.Minute<=960-h]
        y.loc[x.index,'P'+str(h)]=m[x.i,x.Minute-570+h-1,3]-m[x.i,x.Minute-570,0]
    y['Ordinal']=y.groupby('Date').cumcount()+1
    y.to_csv(out/'crosses.csv',index=False)
    x=y[y.P60.notna()]
    q=x[x.Qualified]
    first=q.drop_duplicates('Date')
    controls(d,m,first,out)
    ref=reference(d,m,first)
    ref.to_csv(out/'replicates.csv.gz',index=False,compression={'method':'gzip','mtime':0})
    pd.concat([ref.iloc[0].rename('Observed'),ref.iloc[1:].quantile(.025).rename('Lower'),
        ref.iloc[1:].quantile(.975).rename('Upper')],axis=1).to_csv(out/'reference.csv')
    delay=first[first.Minute<900].copy()
    delay['Minute']+=1
    for h in [15,30,60]:
        delay['P'+str(h)]=m[delay.i,delay.Minute-570+h-1,3]-m[delay.i,delay.Minute-570,0]
    sets={'FirstQualified':first,'FirstCross':x.drop_duplicates('Date'),
        'FirstEligible':first[first.PortfolioEligible==1],'FirstBlocked':first[first.PortfolioEligible==0],
        'FirstRecorded':q[q.Gate.notna()].drop_duplicates('Date'),
        'Reentry':nonoverlap(q),'Delayed':delay,'Strict':first[first.Strict],
        'NormalPrior':first[first.PriorEnd==959]}
    diagnostic={'AllQualified':q,'AllCross':x,'AllEligible':q[q.PortfolioEligible==1],
        'AllBlocked':q[q.PortfolioEligible==0],'AllRepeated':q[~q.index.isin(first.index)]}
    def summary(g):
        r=dict(N=len(g),Days=g.Date.nunique())
        for h in [15,30,60]:
            p=g['P'+str(h)]
            r.update({f'Wins{h}':(p>0).sum(),f'Flat{h}':(p==0).sum(),f'Right{h}':(p>0).mean(),
                      f'Points{h}':p.mean()})
        return r
    pd.DataFrame([dict(Sample=name,**summary(g)) for name,g in {**sets,**diagnostic}.items()]).to_csv(out/'direction.csv',index=False)
    cohort=[]
    risk=[]
    gates=[]
    for field,z in [('Total',pd.Series('All',index=d.index)),('Year',d.Date.str[:4]),('Expiry',d.Contract)]:
        for k,group in d[d.Use].groupby(z,sort=False):
            a=y[y.Date.isin(group.Date)]
            b=a[a.Small]
            c=b[b.WideON]
            qualified=c[c.EarlyOK]
            gates.append(dict(Group=field,Label=k,Sessions=len(group),WideDays=(group.ON>=50).sum(),
                Crosses=len(a),CrossDays=a.Date.nunique(),Small=len(b),SmallWide=len(c),
                Qualified=len(qualified),Days=qualified.Date.nunique(),HourDays=qualified[qualified.Minute<=900].Date.nunique(),
                Eligible=(qualified.PortfolioEligible==1).sum()))
    pd.DataFrame(gates).to_csv(out/'funnel.csv',index=False)
    for name,s in sets.items():
        t=paths(s.reset_index(drop=True),m)
        t['Sample']=name
        cohort.append(t)
        for field,z in [('Total',pd.Series('All',index=d.index)),('Year',d.Date.str[:4]),('Expiry',d.Contract)]:
            for k,group in d[d.Use].groupby(z,sort=False):
                g=t[t.Date.isin(group.Date)]
                base=dict(Sample=name,Group=field,Label=k,**summary(g))
                for mode in ['Time','Tight','Wide']:
                    for sz,pv,cost,stress in [('ES1',50,30,55),('MES5',25,20,32.5)]:
                        net=g[mode+'Pts']*pv-cost
                        risk.append(dict(**base,Size=sz,Exit=mode,Wins=(net>0).sum(),Stress=(net+cost-stress).sum(),
                            Without5=net.sort_values().iloc[:-5].sum() if len(g)>5 else np.nan,
                            Ties=g[mode+'Tie'].sum(),BestNet=(g[mode+'Best']*pv-cost).sum(),
                            **chronological(g,mode,pv,cost)))
    pd.concat(cohort).to_csv(out/'paths.csv',index=False)
    pd.DataFrame(risk).to_csv(out/'risk.csv',index=False)


if __name__=='__main__':
    r,z,l,o=map(Path,sys.argv[1:])
    o.mkdir(exist_ok=True)
    d,y,m=audit(r,z,l,o)
    analyse(d,y,m,o)
