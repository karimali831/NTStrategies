"""Phase 10. See docs/research/es-london-phase10.md."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
from es_directional_data import clocks,load

RULES='Bracket BE Trail Early StopOnly TargetOnly Time30 Time60 Volatility Structure'.split()


def simulate(path,rule,width,structure):
    stop=-4 if rule in ['Bracket','BE','Trail','Early','StopOnly'] else -np.inf
    if rule=='Volatility':
        stop=-max(.25,np.ceil(2*width)/4)
    if rule=='Structure':
        stop=-max(.25,structure)
    target=8 if rule in ['Bracket','BE','Trail','Early','TargetOnly'] else np.inf
    peak=low=dd=0.
    for i,(o,h,l,c) in enumerate(path[:30 if rule=='Time30' else 60]):
        pre=peak
        tie=False
        if i==15 and rule=='Early' and peak<2:
            h=l=value=o
            reason='Early'
        elif o<=stop:
            h=l=value=o
            reason='GapStop'
        elif o>=target+.25:
            h=l=value=target
            reason='GapTarget'
        elif l<=stop:
            tie=h>=target+.25
            h=min(h,target)
            l=value=stop
            reason='Stop'
        elif h>=target+.25:
            h=value=target
            reason='Target'
        else:
            value=c
            reason='Time'
        peak=max(peak,h)
        low=min(low,l)
        dd=max(dd,peak-l)
        if reason!='Time':
            break
        if peak>=4 and rule in ['BE','Trail']:
            stop=0 if rule=='BE' else peak-4
    return dict(Gross=value*50,Peak=peak*50,Low=low*50,WithinDD=dd*50,
                PriorPeak=pre*50,Reason=reason,Minute=i+1,Tie=tie)


def lifecycle(p,r):
    h,l=p[:,1],p[:,2]
    wins=np.flatnonzero(h*50>30)
    k=wins[0] if len(wins) else 60
    future=h[r['Minute']:]
    return dict(MFE=h.max()*50,MAE=-l.min()*50,FirstNetMinute=k+1 if len(wins) else None,
                AdverseBeforeNet=-min(0,*l[:k]) *50 if k else 0,
                LaterNetTouch=bool((future*50>30).any()),HourNet=p[-1,3]*50-30,
                PreStop=r['PriorPeak'],BracketReason=r['Reason'],BracketMinute=r['Minute'],
                BracketNet=r['Gross']-30)


def account(g,mode='ES'):
    peak=equity=dd=0.
    loss=longest=micros=0
    first=''
    years={}
    for t in g.itertuples():
        micro={'MES1':1,'MES5':5,'Switch':int(peak-equity>=1000)}.get(mode,0)
        q=micro/10 if micro else 1
        micros+=int(micro>0)
        cost=4*micro if micro else (55 if mode=='Stress' else 30)
        net=t.Gross*q-cost
        dd=max(dd,peak-equity-t.Low*q,t.WithinDD*q)
        peak=max(peak,equity+t.Peak*q)
        equity+=net
        years[t.Date[:4]]=years.get(t.Date[:4],0)+net
        dd=max(dd,peak-equity)
        loss=loss+1 if net<0 else 0
        longest=max(longest,loss)
        if dd>=2000 and not first:
            first=t.Date
    return dict(N=len(g),Net=equity,DD=dd,FirstTouch=first,LossRun=longest,MicroTrades=micros,
                **{'Y'+y:v for y,v in years.items()})


def reorder(g):
    rng=np.random.default_rng(10)
    n=len(g)
    out=[]
    for _ in range(20):
        ix=rng.permuted(np.tile(np.arange(n),(100,1)),axis=1)
        equity=np.cumsum(g.Gross.to_numpy()[ix]-30,axis=1)
        before=np.column_stack([np.zeros(100),equity[:,:-1]])
        peak=np.maximum.accumulate(before+g.Peak.to_numpy()[ix],axis=1)
        prior=np.column_stack([np.zeros(100),peak[:,:-1]])
        dd=np.maximum(peak-equity,prior-before-g.Low.to_numpy()[ix]).max(1)
        out.extend(np.maximum(dd,g.WithinDD.max()))
    return dict(ShuffleMedian=np.median(out),Shuffle95=np.percentile(out,95),
                ShuffleTouch=np.mean(np.array(out)>=2000))


def run(study,archive,entries,out):
    out.mkdir(exist_ok=True)
    cal,_,tape,audit=load(study,archive)
    src=pd.read_csv(entries)
    ok=audit.groupby('Date').Accepted.all()
    assert src.Date.is_unique and src.Date.is_monotonic_increasing and len(src)==750
    ledger,life=[],[]
    for t in src.itertuples():
        m=clocks(t.Date)[0][0]
        b=tape[t.Date][m:m+75,:4]
        assert ok[t.Date] and cal[t.Date]==t.Contract and b[15,0]==t.Entry
        assert -np.sign(b[14,3]-b[0,0])==t.Side
        width=b[:15,1].max()-b[:15,2].min()
        assert width==t.Range and (abs(b[14,3]-b[10,0])<=width/4)==t.Stall
        p=(b-t.Entry)*t.Side
        if t.Side<0:
            p=p[:,[0,2,1,3]]
        structure=.25-p[:15,2].min()
        key=dict(Date=t.Date,Contract=t.Contract,Side=t.Side,Entry=t.Entry,
                 Stall=t.Stall,Model=t.Later and t.Prediction>0)
        for rule in RULES:
            r=simulate(p[15:],rule,width,structure)
            if rule=='Bracket':
                assert all(r[k]==getattr(t,k) for k in ['Gross','Low','Peak','WithinDD','Reason'])
                life.append(dict(**key,**lifecycle(p[15:],r)))
            ledger.append(dict(**key,Rule=rule,**r,Net=r['Gross']-30))
    df=pd.DataFrame(ledger)
    df.to_csv(out/'trades.csv',index=False)
    pd.DataFrame(life).to_csv(out/'lifecycle.csv',index=False)
    summary,parts,accounts=[],[],[]
    thresholds,impact=[],[]
    for cohort,h in [('Stall',df[df.Stall]),('All',df),('Model',df[df.Model])]:
        fixed=h[h.Rule=='Bracket']
        stops=fixed[fixed.Reason.str.endswith('Stop')]
        for level in range(50,401,50):
            thresholds.append(dict(Cohort=cohort,USD=level,Stops=len(stops),
                                   ConfirmedBeforeStopMinute=(stops.PriorPeak>=level).sum(),
                                   IncludingAmbiguousMinute=(stops.Peak>=level).sum()))
        paired=h.pivot(index='Date',columns='Rule',values='Net')
        for reason,g in fixed.groupby('Reason'):
            a=paired.loc[g.Date]
            impact.append(dict(Cohort=cohort,Reason=reason,N=len(a),Bracket=a.Bracket.sum(),
                               Hour=a.Time60.sum(),Difference=(a.Time60-a.Bracket).sum(),
                               HourProfits=(a.Time60>0).sum()))
        for rule,g in h.groupby('Rule'):
            key=dict(Cohort=cohort,Rule=rule)
            cumulative=g.Net.cumsum()
            delta=paired[rule]-paired.Bracket
            summary.append(dict(**key,**account(g),ClosedDD=(cumulative.cummax().clip(lower=0)-cumulative).max(),
                                Improved=(delta>0).sum(),Harmed=(delta<0).sum(),
                                Gains=delta[delta>0].sum(),Losses=delta[delta<0].sum(),**reorder(g),Ties=g.Tie.sum(),
                                WithoutBest=g.Net.sum()-g.Net.max()))
            for mode in ['ES','Stress','MES1','MES5','Switch']:
                accounts.append(dict(**key,Mode=mode,**account(g,mode)))
            for c,a in g.groupby('Contract'):
                parts.append(dict(**key,Contract=c,**account(a)))
    for name,rows in [('summary',summary),('contracts',parts),('accounts',accounts),('thresholds',thresholds),('impact',impact)]:
        pd.DataFrame(rows).to_csv(out/(name+'.csv'),index=False)


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
