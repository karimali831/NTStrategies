"""Overnight boundary behaviour. Research only. See docs/research/es-overnight-levels-01.md."""
from pathlib import Path
import sys
import pandas as pd
import numpy as np
from es_directional_data import load
from es_context_trials import metrics,race
from es_london import hour
from es_levels_phase11 import weights


def first(mask):
    x=np.flatnonzero(mask)
    return int(x[0]) if len(x) else 999


def describe(b,h,l):
    if len(b)!=390 or not h>l:
        raise ValueError('Invalid session')
    o,hi,lo,c,_=b.T
    mid=(h+l)/2
    z=(h-l)*.05
    row=dict(High=h,Low=l,Width=h-l,Open=o[0],OpenLocation=(o[0]-l)/(h-l),
             HitH=hi.max()>=h,HitL=lo.min()<=l,BrokeH=hi.max()>h,BrokeL=lo.min()<l,
             Close=c[-1],CloseOutside=c[-1]>h or c[-1]<l,
             ExtensionHigh=max(0,hi.max()-h),ExtensionLow=max(0,l-lo.min()))
    signals=[]
    if o[0]>h or o[0]<l:
        return dict(**row,State='OpenOutside'),signals
    for k in range(5,391,5):
        if c[k-1]>h or c[k-1]<l:
            signals.append(('FirstBreak',k,1 if c[k-1]>h else -1))
            break
    a,d=first(hi>=h-z),first(lo<=l+z)
    if min(a,d)==999:
        return dict(**row,State='Neither'),signals
    if a//5==d//5:
        return dict(**row,State='BothZones'),signals
    s=1 if a<d else -1
    edge=h if s==1 else l
    far=l if s==1 else h
    i=min(a,d)
    t=(i//5+1)*5
    near=hi if s==1 else lo
    other=lo if s==1 else hi
    excursion=max(s*(near[i:t]-edge))
    beyond=s*(c[t-1]-edge)
    state='Near' if excursion<0 else 'Outside' if beyond>0 else 'At' if beyond==0 else 'Reject'
    row.update(State=state,First='High' if s==1 else 'Low',ApproachET=i+570,DecisionET=t+570,
               Excursion=excursion,CloseDistance=beyond,DecisionPrice=c[t-1],
               MidAfter=bool((s*(other[i+1:]-mid)<=0).any()),
               FarAfter=bool((s*(other[i+1:]-far)<=0).any()),
               FarAfterDecision=bool((s*(other[t:]-far)<=0).any()),
               MidByDecision=bool((s*(other[i:t]-mid)<=0).any()))
    if state!='At':
        signals.append((state,t,s if state=='Outside' else -s))
    for k in range(t+5,min(t+26,391),5):
        if (s*(other[i:k]-mid)<=0).any():
            break
        if all(l<p<h for p in (c[k-6],c[k-1])):
            signals.append(('Confirmed',k,-s))
            break
    row['FarClose']=False
    for k in range(t+5,391,5):
        if s*(c[k-1]-far)<0:
            row['FarClose']=True
            row['FarCloseET']=570+k
            signals.append(('FarBreak',k,-s))
            break
    return row,signals


def outcome(b,t,s):
    x=hour(b,t,s)
    r={k[9:]:v for k,v in x.items()}
    fixed=race(b,t,s,4)
    return dict(**r,Entry=b[t,0],Exit=b[t+59,3],Net=r['Gross']-30,Ambiguous=False,
                Pts15=(b[t+14,3]-b[t,0])*s,Pts30=(b[t+29,3]-b[t,0])*s,
                Bracket=fixed['Gross']-30,BracketTie=fixed['Ambiguous'])


def run(study,archive,out):
    out.mkdir(exist_ok=True)
    cal,days,tape,audit=load(study,archive)
    if not audit.query("Session=='NY'").Accepted.all():
        raise ValueError('Check US coverage')
    sessions,ledger=[],[]
    for date,contract in cal.items():
        f=days[date]
        b=tape[date][570:960]
        for label,start in [('Overnight',0),('Premarket',108)]:
            ref=f.iloc[start:186]
            if label=='Overnight':
                assert (ref.High.max(),ref.Low.min())==(f.PMH.iloc[185],f.PML.iloc[185])
            key=dict(Date=date,Contract=contract,Window=label)
            row,signals=describe(b,ref.High.max(),ref.Low.min())
            sessions.append(dict(**key,**row))
            for name,t,s in signals:
                if t<=330:
                    ledger.append(dict(**key,Rule=name,MinuteET=570+t,Side=s,
                                       **outcome(b,t,s)))
    data=pd.DataFrame(sessions)
    data.to_csv(out/'sessions.csv',index=False)
    df=pd.DataFrame(ledger)
    df.to_csv(out/'trades.csv',index=False)
    w=weights(len(cal))
    summary,parts=[],[]
    for (label,name),g in df.groupby(['Window','Rule']):
        for side in (0,1,-1):
            a=g if not side else g[g.Side==side]
            if a.empty:
                continue
            key=dict(Window=label,Rule=name,Direction={0:'Both',1:'Long',-1:'Short'}[side])
            daily=a.set_index('Date').Net.reindex(cal.index)
            n=w@daily.notna().to_numpy(float)
            sums=w@daily.fillna(0).to_numpy()
            lower,upper=np.percentile(sums[n>0]/n[n>0],[2.5,97.5])
            by=a.groupby('Contract').Net.sum()
            counts=a.Contract.value_counts().reindex(cal.unique(),fill_value=0)
            summary.append(dict(**key,**metrics(a.to_dict('records')),Stress=a.Net.sum()-25*len(a),
                                Mean=a.Net.mean(),Lower=lower,Upper=upper,Median=a.Net.median(),
                                WinRate=(a.Net>0).mean(),Mean15=a.Pts15.mean(),Mean30=a.Pts30.mean(),
                                MedianMFE=a.Peak.median()/50,MedianMAE=-a.Low.median()/50,
                                Without5=a.Net.sum()-a.Net.nlargest(5).sum(),
                                Bracket=a.Bracket.sum(),Ties=a.BracketTie.sum(),Positive=(by>0).sum(),
                                Fewest=counts.min(),Most=counts.max(),
                                **{'Y'+y:v for y,v in a.groupby(a.Date.str[:4]).Net.sum().items()}))
            for c,k in counts.items():
                parts.append(dict(**key,Contract=c,N=k,Net=by.get(c,0),Per60=k*60/(cal==c).sum()))
    pd.DataFrame(summary).to_csv(out/'summary.csv',index=False)
    pd.DataFrame(parts).to_csv(out/'contracts.csv',index=False)


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
