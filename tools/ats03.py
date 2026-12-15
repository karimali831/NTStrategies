"""ATS-03. Offline ES paths only. Run with extracted ATS-01 directory and output directory."""
from pathlib import Path
import sys
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd
from ats02 import load,states,labels
from numpy.lib.stride_tricks import sliding_window_view as window

NAMES=['Drive','Fade','Coil','Inventory','Failure','Pullback']
SEED=20261215


def rules(cal,f):
    j=np.arange(186,252)
    def span(size,offset=0):
        t=j-size+1-offset
        h=window(f[:,:,1],size,axis=1)[:,t].max(2)
        l=window(f[:,:,2],size,axis=1)[:,t].min(2)
        change=f[:,j-offset,3]-f[:,t,0]
        return h,l,change,change/np.where(h>l,h-l,np.nan)
    _,_,_,d=span(6)
    c=f[:,j,3]
    on=f[:,:186]
    h=on[:,:,1].max(1)[:,None]
    l=on[:,:,2].min(1)[:,None]
    drive=np.where(abs(d)>=.75,np.sign(d),0)
    fade=-drive*(((drive>0)&(c>h))|((drive<0)&(c<l)))
    a,b,*_=span(3,1)
    u,v,*_=span(3,4)
    coil=((a>b)&(u>v)&(2*(a-b)<=u-v))*np.where(c>a,1,np.where(c<b,-1,0))
    inv=(on[:,-1,3,None]-on[:,0,0,None])/(h-l)
    inventory=np.where(abs(inv)>=.5,np.sign(inv),0)*(j==186)
    a,b,*_=span(6,1)
    up=f[:,j,1]>a
    down=f[:,j,2]<b
    fail=(up^down)*(c<a)*(c>b)*np.where(up,-1,1)
    _,_,net,imp=span(6,3)
    a,b,retrace,_=span(2,1)
    pct=-retrace/np.where(net!=0,net,np.nan)
    pull=np.where((abs(imp)>=.75)&(pct>=.2)&(pct<=.5)&(a>b)&
        (((net>0)&(c>a))|((net<0)&(c<b))),np.sign(net),0)
    signals=dict(zip(NAMES,[drive,fade,coil,inventory,fail,pull]))
    # Frozen reference rules, reconstructed without prior trade labels.
    cutoff=pd.to_datetime(cal.Date+' 08:00').dt.tz_localize(ZoneInfo('Europe/London')).dt.tz_convert('America/New_York')
    ah=np.where(np.arange(186)<(cutoff.dt.hour.values[:,None]+6)*12,on[:,:,1],-np.inf).max(1)
    signals['AsiaHigh']=(f[:,186,0,None]<=ah[:,None])&(f[:,j,1]>ah[:,None])&cal.London.values[:,None]
    return signals


def entries(cal,f,m):
    sig=rules(cal,f)
    s=states(cal,f,m)
    sig['ONShort']=-((s.FirstDown&s.Inside&(s.First=='High')).values.reshape(-1,66).astype(int))
    rows=[]
    for name,x in sig.items():
        i=np.flatnonzero((x!=0).any(1))
        k=(x[i]!=0).argmax(1)
        rows.append(pd.DataFrame(dict(Rule=name,i=i,k=k,Side=x[i,k].astype(int))))
    e=pd.concat(rows,ignore_index=True)
    e['Date']=cal.Date.values[e.i]
    e['Contract']=cal.Contract.values[e.i]
    e['Minute']=575+5*e.k
    y=labels(m)
    for t in [15,30,60]:
        e[f'P{t}']=-e.Side*y[f'Short{t}'].values[e.i*66+e.k]
    return e,-y.Short30.values.reshape(-1,66)


def inference(cal,e,ret,reps=10000):
    # Resample whole calendar days. A signal always supplies at least itself to its reference.
    n=len(cal)
    rng=np.random.default_rng(SEED)
    freq=np.zeros((reps+1,n),np.int16)
    freq[0]=1
    for j in range(1,reps+1,250):
        a=freq[j:j+250]
        picks=(rng.integers(n,size=(len(a),(n+19)//20,1))+np.arange(20))%n
        np.add.at(a,(np.arange(len(a))[:,None],picks.reshape(len(a),-1)[:,:n]),1)
    e=e[e.Rule.isin(NAMES)]
    num=np.zeros((len(freq),len(NAMES)))
    den=np.zeros_like(num)
    for contract,g in cal.groupby('Contract'):
        w=freq[:,g.index].astype(float)
        total=w.sum(1,keepdims=True)
        base=(w@np.hstack([ret[g.index]>0,ret[g.index]<0]))/np.maximum(total,1)
        for name,a in e[e.Contract==contract].groupby('Rule'):
            k=NAMES.index(name)
            count=freq[:,a.i]
            correct=(a.P30.values>0)
            num[:,k]+=((correct-base[:,a.k.values+66*(a.Side.values<0)])*count).sum(1)
            den[:,k]+=count.sum(1)
    diff=num/np.where(den>0,den,np.nan)
    se=np.nanstd(diff[1:],axis=0,ddof=1)
    valid=np.isfinite(diff[1:]).all(1)
    z=np.quantile(abs((diff[1:][valid]-diff[0])/se).max(1),.95)
    return pd.DataFrame(dict(Rule=NAMES,Lift=diff[0],Lower=diff[0]-z*se,Upper=diff[0]+z*se,Reps=valid.sum()))


def simulate(b,side,stop,target_first=False):
    # Output is in signed points. For a timed exit use infinite barriers.
    entry=b[0,0]
    top=0.
    trough=0.
    dd=0.
    reason='Time'
    tie=False
    target=stop*2
    for t,(op,h,l,c) in enumerate((b[:,:4]-entry)*side,1):
        hi,lo=max(h,l),min(h,l)
        if op<=-stop:
            reason='Gap'
            c=hi=lo=op
        elif op>=target:
            reason='Target'
            c=hi=lo=target
        else:
            tie=lo<=-stop and hi>=target
            if lo<=-stop and not (tie and target_first):
                c=lo=-stop
                hi=min(hi,target-.25)
                reason='Stop'
            elif hi>=target:
                # Adverse excursion before filling the target, not after exit.
                lo=max(lo,-stop+.25)
                dd=max(dd,max(top,op,target-.25)-lo)
                trough=min(trough,lo)
                top=max(top,target)
                c=target
                reason='Target'
                break
        top=max(top,hi)
        trough=min(trough,lo)
        dd=max(dd,top-lo)
        if reason!='Time':
            break
    return c,reason,t,tie,top,trough,dd


def paths(e,m):
    data=[]
    for a in e.itertuples():
        ix=a.Minute-570
        b=m[a.i,ix:ix+60]
        r={'Entry':b[0,0]}
        for name,stop in [('Time',np.inf),('Tight',4),('Wide',8)]:
            v=simulate(b,a.Side,stop)
            for key,val in zip(['Pts','Why','Minutes','Tie','Peak','Low','DD'],v):
                r[name+key]=val
            r[name+'Best']=simulate(b,a.Side,stop,True)[0] if v[3] else v[0]
        if r['TimePts']!=a.P60:
            raise ValueError('Timed exit mismatch')
        data.append(r)
    return pd.concat([e,pd.DataFrame(data)],axis=1)


def equity(x,mode,value,cost):
    eq=peak=dd=closedpeak=closeddd=0
    touch=''
    for date,p,hi,lo,within in x[['Date']+[mode+k for k in ['Pts','Peak','Low','DD']]].itertuples(index=False,name=None):
        dd=max(dd,peak-eq-lo*value,within*value)
        peak=max(peak,eq+hi*value)
        eq+=p*value-cost
        dd=max(dd,peak-eq)
        closedpeak=max(closedpeak,eq)
        closeddd=max(closeddd,closedpeak-eq)
        if dd>=2000 and not touch:
            touch=date
    return dict(Net=eq,DD=dd,ClosedDD=closeddd,Touch=touch)


def direction(a):
    r=dict(N=len(a))
    if len(a):
        for t in [15,30,60]:
            x=a[f'P{t}']
            r.update({f'Right{t}':(x>0).mean(),f'Flat{t}':(x==0).sum(),f'Pts{t}':x.mean(),
                      f'ESNet{t}':(50*x-30).sum(),f'MESNet{t}':(25*x-20).sum()})
        r['Without5ES30']=(a.P30*50-30).sort_values().iloc[:-5].sum()
        r['Without5MES30']=(a.P30*25-20).sort_values().iloc[:-5].sum()
    return r


def report(cal,e,ret,out,prefix=''):
    groups=list(e.groupby('Rule',sort=False))
    rows=[]
    risk=[]
    paired=[]
    for name,a in groups:
        for field,vals,series in [('All',['All'],pd.Series('All',index=a.index)),('Side',[1,-1],a.Side),
            ('Year',cal.Date.str[:4].unique(),a.Date.str[:4]),('Expiry',cal.Contract.unique(),a.Contract),
            ('Calendar',['Strict'],a.Date.isin(cal.Date[~cal.Review]).map({True:'Strict',False:'Other'}))]:
            for v in vals:
                g=a[series==v]
                key=dict(Rule=name,Group=field,Label=v)
                rows.append(dict(**key,**direction(g)))
                for mode in ['Time','Tight','Wide']:
                    for size,pv,cost,stress in [('ES1',50,30,55),('MES5',25,20,32.5)]:
                        points=g[mode+'Pts']
                        net=points*pv-cost
                        tie=g[mode+'Tie']
                        risk.append(dict(**key,Size=size,Exit=mode,N=len(g),Wins=(net>0).sum(),
                            GrossWins=(points>0).sum(),Gross=points.sum()*pv,EqualCost=(points*pv-30).sum(),
                            Stress=(points*pv-stress).sum(),Ties=tie.sum(),BestNet=(g[mode+'Best']*pv-cost).sum(),
                            Targets=(g[mode+'Why']=='Target').sum(),Stops=g[mode+'Why'].isin(['Stop','Gap']).sum(),
                            Without5=net.sort_values().iloc[:-5].sum(),**equity(g,mode,pv,cost)))
        stop=a.TightWhy.isin(['Stop','Gap'])
        wide=a.WidePts*25-20
        tight=a.TightPts*50-30
        paired.append(dict(Rule=name,N=len(a),Stops=stop.sum(),Recovered=(stop&(wide>0)).sum(),
            StoppedAgain=(stop&a.WideWhy.isin(['Stop','Gap'])).sum(),LostWins=((tight>0)&(wide<=0)).sum(),
            NewWins=((tight<=0)&(wide>0)).sum(),Direction60AfterStop=(stop&(a.P60>0)).sum(),
            WideWorse=(wide<tight).sum(),WideLargerLoss=((wide<tight)&(tight<0)).sum(),
            StopDelta=(wide-tight)[stop].sum(),OtherDelta=(wide-tight)[~stop].sum()))
    direct=pd.DataFrame(rows)
    direct.to_csv(out/(prefix+'direction.csv'),index=False)
    pd.DataFrame(risk).to_csv(out/(prefix+'risk.csv'),index=False)
    pd.DataFrame(paired).to_csv(out/(prefix+'changes.csv'),index=False)
    if ret is None:
        e.to_csv(out/(prefix+'trades.csv'),index=False)
        return
    primary=direct[direct.Group=='All'].merge(inference(cal,e,ret),on='Rule')
    primary['Reference']=primary.Right30-primary.Lift
    primary.to_csv(out/'primary.csv',index=False)
    e.to_csv(out/'trades.csv',index=False)


def replay(cal,m,path,out):
    """Descriptive direction from recorded fill, ignoring actual exits. Minute precision."""
    import hashlib
    if hashlib.sha256(path.read_bytes()).hexdigest()!='6929113db54f8c367c116208e269fcafaed85dd8c96a3efb50e0349eb106de84':
        raise ValueError('Replay export changed')
    a=pd.read_csv(path,usecols=['Entry Time','Entry Name','Side','Instrument','Entry','Exit'])
    ts=pd.to_datetime(a['Entry Time'].str.replace('Sept','Sep'),format='%d %b %y, %H:%M')
    a['Date']=ts.dt.strftime('%Y-%m-%d')
    a['k']=ts.dt.hour*60+ts.dt.minute-570
    a=a.merge(cal.reset_index(),left_on=['Date','Instrument'],right_on=['Date','Contract'],how='left',validate='many_to_one')
    rows=[]
    side=a.Side.map({'Long':1,'Short':-1})
    for i,x in a.iterrows():
        if pd.isna(x['index']):
            a.loc[i,'Gate']='Outside calendar or expiry'
            continue
        bars=m[int(x['index'])]
        k=x.k
        if not (0<=k<390 and bars[k,2]<=x.Entry<=bars[k,1]):
            a.loc[i,'Gate']='Price mismatch'
            continue
        a.loc[i,'Gate']='Matched'
        for n in [15,30,60]:
            if k+n<=390:
                a.loc[i,f'P{n}']=side[i]*(bars[k+n-1,3]-x.Entry)
    for name,g in [('All',a),*a.groupby('Entry Name'),*a.groupby('Side')]:
        for n in [15,30,60]:
            v=g[f'P{n}'].dropna()
            rows.append(dict(Group=name,Minutes=n,N=len(v),Correct=(v>0).sum(),Flat=(v==0).sum(),
                Right=(v>0).mean(),Mean=v.mean()))
    a.to_csv(out/'replay_alignment.csv',index=False)
    pd.DataFrame(rows).to_csv(out/'replay_direction.csv',index=False)


    # Exploratory only. Original fills are selected by the old engine and its exits.
    # One first recorded signal per day and side. Never substitute the second if first fails.
    z=a.sort_values(['Date','k']).drop_duplicates(['Date','Side'])
    z=z[(z.Gate=='Matched')&(z.k<330)].copy()
    z['Rule']='Replay'+z.Side
    z['Side']=z.Side.map({'Long':1,'Short':-1})
    z['i']=z['index'].astype(int)
    z['Minute']=571+z.k
    z['Recorded60']=z.P60
    for n in [15,30,60]:
        z[f'P{n}']=z.Side*(m[z.i,z.k+n,3]-m[z.i,z.k+1,0])
    z['Reference60']=[np.mean((m[(cal.Contract==r.Contract).values,r.k+60,3]-
        m[(cal.Contract==r.Contract).values,r.k+1,0])*r.Side>0) for r in z.itertuples()]
    z=paths(z[['Rule','Side','Date','Contract','i','Minute','P15','P30','P60','Recorded60','Reference60']].reset_index(drop=True),m)
    report(cal,z,None,out,'delayed_')


def run(root,out,history=None):
    cal,f,m=load(root)
    e,ret=entries(cal,f,m)
    e=paths(e,m)
    out.mkdir(exist_ok=True)
    report(cal,e,ret,out)
    if history is not None:
        replay(cal,m,history,out)


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
