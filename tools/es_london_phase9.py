"""London activity pilot. See docs/research/es-london-phase9.md."""
from pathlib import Path
import sys
from zipfile import ZipFile
import numpy as np
import pandas as pd
from es_directional_data import load, clocks, FIELDS
from es_context_trials import metrics, race
from es_london import hour

BASE = ['Move','Range','LogVolume','Displacement','VolumeRate']
EXTRA = ['PrintRate','LogPrints','MeanSize','Efficiency','Event']


def features(a):
    if len(a)!=15:
        raise ValueError('Need exactly 15 minutes')
    f=a.iloc[10:]
    change=abs(f.Close.iloc[-1]-f.Open.iloc[0])
    width=a.High.max()-a.Low.min()
    distance=f.AbsolutePathPoints.sum()+abs(f.Open-f.Close.shift()).sum()
    def rate(x):
        return np.log(2*x.iloc[10:].sum()/x.iloc[:10].sum())
    stall=change<=width/4
    rising=rate(a.Prints)>0
    return dict(Move=a.Close.iloc[-1]-a.Open.iloc[0],Range=width,LogVolume=np.log(a.Volume.sum()),
                Displacement=change/max(.25,width),VolumeRate=rate(a.Volume),
                PrintRate=rate(a.Prints),LogPrints=np.log(a.Prints.sum()),MeanSize=f.Volume.sum()/f.Prints.sum(),
                Efficiency=change/max(.25,distance),Stall=int(stall),Rising=int(rising),Event=int(stall and rising))


def predict(train,test,cols):
    x=train[cols].to_numpy(float)
    scale=x.std(0)
    scale[scale==0]=1
    z=(x-x.mean(0))/scale
    y=train.Net.to_numpy()
    coef=np.linalg.solve(z.T@z+len(y)*np.eye(len(cols)),z.T@(y-y.mean()))
    return y.mean()+((test[cols].to_numpy(float)-x.mean(0))/scale)@coef


def evaluate(df,out):
    summary,delta,decisions=[],[],[]
    for s,g in df.groupby('Session'):
        train=g[(g.Contract=='ES 06-24')&(g.Move!=0)]
        test=g[g.Contract=='ES 06-25'].copy()
        trade=test.Move!=0
        for name,cols in [('Base',BASE),('Ticks',BASE+EXTRA)]:
            test[name]=predict(train,test,cols)
        decisions.append(test)
        masks={'All':trade,'Base':test.Base>0,'Ticks':test.Ticks>0,'Stall':test.Stall==1,
               'ActiveStall':test.Event==1,'QuietStall':(test.Stall==1)&(test.Rising==0)}
        for k,mask in masks.items():
            h=test[trade&mask]
            r=metrics(h.to_dict('records'))
            summary.append(dict(Session=s,Rule=k,**r,PerDay=r['Net']/len(test),PerTrade=h.Net.mean(),
                                Gross=h.Gross.sum(),Light=r['Net']+12.5*len(h),Harsh=r['Net']-25*len(h),
                                WithoutBest=r['Net']-h.Net.max(),HourNet=h.FixedHourGross.sum()-30*len(h)))
        for a,b in [('Ticks','Base'),('ActiveStall','Stall')]:
            diff=(test.Net*(trade&masks[a]).astype(int)-test.Net*(trade&masks[b]).astype(int)).to_numpy()
            n=len(diff)
            start=np.random.default_rng(9).integers(n,size=(10000,(n+4)//5,1))
            ix=((start+np.arange(5))%n).reshape(10000,-1)[:,:n]
            lo,hi=np.percentile(diff[ix].mean(1),[2.5,97.5])
            delta.append(dict(Session=s,Pair=a+' minus '+b,Changed=(trade&(masks[a]!=masks[b])).sum(),
                              Total=diff.sum(),Mean=diff.mean(),Lower=lo,Upper=hi))
    pd.concat(decisions).to_csv(out/'decisions.csv',index=False)
    for name,rows in [('summary',summary),('difference',delta)]:
        result=pd.DataFrame(rows)
        result.to_csv(out/(name+'.csv'),index=False)
        print(result.round(2).to_string(index=False))


def extend(cal,tape,dates,df,out):
    rows=[]
    for d in sorted(dates):
        m=clocks(d)[0][0]
        b=tape[d][m:m+120]
        a=pd.DataFrame(b[:15],columns=FIELDS)
        width=a.High.max()-a.Low.min()
        move=a.Close.iloc[-1]-a.Open.iloc[0]
        disp=abs(a.Close.iloc[-1]-a.Open.iloc[10])/max(.25,width)
        if move:
            rows.append(dict(Date=d,Contract=cal[d],Move=move,Range=width,Displacement=disp,
                             LogVolume=np.log(a.Volume.sum()),Stall=disp<=.25,
                             VolumeRate=np.log(2*a.Volume.iloc[10:].sum()/a.Volume.iloc[:10].sum()),
                             **race(b,15,-int(np.sign(move)),4)))
    h=pd.DataFrame(rows)
    train=df.query("Session=='London' and Contract=='ES 06-24' and Move!=0")
    h['Prediction']=predict(train,h,BASE)
    h['Later']=h.Date>'2024-06-14'
    h.to_csv(out/'extended_entries.csv',index=False)
    summary=[]
    for name,mask in [('StallFull',h.Stall),('StallLater',h.Stall&h.Later),
                      ('BaseLater',(h.Prediction>0)&h.Later)]:
        part=h[mask]
        for group,labels in [('All',['Total']*len(part)),('Contract',part.Contract),('Year',part.Date.str[:4])]:
            for label,g in part.groupby(pd.Series(list(labels),index=part.index)):
                r=metrics(g.to_dict('records'))
                alt=[]
                for t in g.itertuples():
                    path=hour(tape[t.Date][clocks(t.Date)[0][0]:],15,t.Side)
                    alt.append(dict(Date=t.Date,Ambiguous=False,**{k[9:]:v for k,v in path.items()}))
                risk=metrics(alt)
                summary.append(dict(Rule=name,Group=group,Label=label,**r,Light=r['Net']+12.5*len(g),
                                    Harsh=r['Net']-25*len(g),HourNet=risk['Net'],HourDD=risk['DD']))
    pd.DataFrame(summary).to_csv(out/'extended.csv',index=False)


def run(study,archive,pilot,out):
    out.mkdir(exist_ok=True)
    cal,_,tape,audit=load(study,archive)
    with ZipFile(pilot) as z:
        data=pd.read_csv(z.open('tick_minutes.csv'))
        pd.read_csv(z.open('tick_audit.csv')).to_csv(out/'inventory.csv',index=False)
    eligible=audit.groupby('Date').Accepted.all()
    expected=set(cal[cal.isin(['ES 06-24','ES 06-25'])&eligible].index)
    rows,checks=[],[]
    for (d,c,s),g in data.groupby(['Date','Contract','Session']):
        key=dict(Date=d,Contract=c,Session=s)
        if d not in expected or cal[d]!=c:
            checks.append(dict(**key,Status='Outside paired sample'))
            continue
        m={'London':clocks(d)[0][0],'NY':570}[s]
        b=tape[d][m:m+120]
        if not np.array_equal(g.MinuteET,np.arange(m,m+120)) or not np.array_equal(b,g[FIELDS]):
            raise ValueError(key)
        checks.append(dict(**key,Status='Matched',Minutes=len(b)))
        x=features(g.iloc[:15])
        side=-int(np.sign(x['Move']))
        r=race(b,15,side,4) if side else dict(Gross=0)
        rows.append(dict(**key,**x,**r,Net=r['Gross']-30 if side else 0,
                         FixedHourGross=hour(b,15,side)['FixedHourGross']))
    if len(rows)!=2*len(expected):
        raise ValueError('Incomplete paired coverage')
    pd.DataFrame(checks).to_csv(out/'audit.csv',index=False)
    df=pd.DataFrame(rows)
    df.to_csv(out/'opportunities.csv',index=False)
    evaluate(df,out)
    extend(cal,tape,eligible[eligible].index,df,out)


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
