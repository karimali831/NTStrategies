"""Independent comparisons against frozen Asia High v1."""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from es_asia_high_v1 import baseline,path,trigger
from es_context_trials import metrics


def span(b):
    return b[:,1].max()-b[:,2].min()


def variants(b,t,h):
    yield 'Baseline',t
    yield 'Delay5',t+5
    above=b[t-1,3]>h
    if not above:
        yield 'ClosedInside',t
    reset=pulled=False
    for u in range(t+5,t+16,5):
        if not pulled and b[u-6,3]>h and b[u-5:u,2].min()<=h:
            yield 'Pullback',u
            pulled=True
        if b[u-1,3]<=h:
            reset=True
        elif not above or reset:
            yield 'Second' if above else 'Reclaim',u
            break


def micro_size(r):
    return min(10,int(250//(5*r+4)))


def trade(row,b,t,end,name,style='Time',risk=4,micros=None):
    r=path(b,t,end,style,risk)
    q=1 if micros is None else micros/10
    cost=30 if micros is None else micros*4
    for field in ['Peak','Low','Gross','WithinDD']:
        r[field]=round(r[field]*q,2)
    return dict(Date=row.Date,Contract=row.Contract,Rule=name,MinuteET=t,
                MicroQty=micros,Cost=cost,Net=r['Gross']-cost,**r)


def summarize(g):
    a=g.to_dict('records')
    # Metrics debits cost at exit. Replace only gross settlement with net.
    for r in a:
        r['Gross']=r['Net']
    result=metrics(a,0)
    eq=g.Net.cumsum()
    return dict(**result,ClosedDD=(eq.cummax().clip(lower=0)-eq).max(),
                Stress=g.Net.sum()-g.MicroQty.fillna(10).sum()*2.5,
                WithoutTop5=g.Net.sum()-g.Net.nlargest(5).sum(),
                **{'Y'+y:v for y,v in g.groupby(g.Date.str[:4]).Net.sum().items()})


def run(study,archive,prior,out):
    base,cal,tape,days=baseline(study,archive,prior,out)
    trades,context,controls=[],[],[]
    for row in cal.itertuples():
        b=tape[row.Date]
        for shift in [-2,2]:
            u=trigger(b,row.AsiaH+shift)
            if u:
                trades.append(trade(row,b,u,u+60,'Offset%+d'%shift))
    for row in base.itertuples():
        d,t,h=row.Date,row.MinuteET,row.AsiaH
        b=tape[d]
        r=max(4,span(b[t-15:t]))
        for name,u in variants(b,t,h):
            trades.append(trade(row,b,u,t+60,name))
        if r<=20:
            trades.append(trade(row,b,t,t+60,'SkipExtreme'))
        for style in ['Time','Stop','Trail','Protect']:
            if style!='Time':
                trades.append(trade(row,b,t,t+60,'ES'+style,style,r))
            n=micro_size(r)
            if n:
                trades.append(trade(row,b,t,t+60,'MES'+style,style,r,n))
        asia=days[d].iloc[:(int(cal.loc[cal.Date==d,'AsiaEndET'].iloc[0])+360)//5]
        context.append(dict(Date=d,Net=row.Net,AsiaRange=h-asia.Low.min(),LondonAbove=row.LondonAbove,
                            Distance=h-b[570,0],ClosedAbove=row.ClosedAbove,
                            Strength=(b[t-1,3]-b[t-5,0])/max(.25,span(b[t-5:t])),
                            MinuteET=t,Up15=b[t-1,3]>b[t-15,0],Up60=b[t-1,3]>b[t-60,0],Risk=r))
        matches=[]
        for e in cal.loc[(cal.Contract==row.Contract)&(cal.Date!=d),'Date']:
            other=tape[e]
            threshold=other[t-10:t-5,1].max()
            if other[t-5,0]<=threshold and other[t-5:t,1].max()>threshold:
                gap=abs(span(other[t-20:t-5])-span(b[t-20:t-5]))
                matches.append((gap,e))
        if matches:
            gap,e=min(matches)
            c=path(tape[e],t,t+60)['Gross']-30
            controls.append(dict(Date=d,Control=e,MinuteET=t,RangeGap=gap,Net=row.Net,
                                 ControlNet=c,Difference=row.Net-c))
    df=pd.DataFrame(trades).sort_values('Date')
    df.to_csv(out/'trades.csv',index=False)
    pd.DataFrame(controls).to_csv(out/'controls.csv',index=False)
    x=pd.DataFrame(context)
    x.to_csv(out/'context.csv',index=False)
    # Post hoc context audit, not a deployable trading threshold.
    ranges=[]
    for high,z in x.groupby(x.Risk>x.Risk.median()):
        block=base[base.Date.isin(z.Date)]
        for kind,labels in [('Total',['All']*len(block)),('Year',block.Date.str[:4]),('Contract',block.Contract)]:
            for label,g in block.groupby(pd.Series(list(labels),index=block.index)):
                ranges.append(dict(UpperHalf=high,Group=kind,Label=label,
                                   **metrics(g.to_dict('records')),WithoutTop5=g.Net.sum()-g.Net.nlargest(5).sum()))
    pd.DataFrame(ranges).to_csv(out/'range_audit.csv',index=False)
    splits=[]
    for col in x.columns[2:]:
        boolean=x[col].dtype==bool
        cut=None if boolean else x[col].median()
        for flag,g in x.groupby(x[col] if boolean else x[col]>cut):
            splits.append(dict(Feature=col,Cut=cut,TrueOrAbove=flag,N=len(g),Net=g.Net.sum(),
                               Mean=g.Net.mean(),Median=g.Net.median(),WithoutTop5=g.Net.sum()-g.Net.nlargest(5).sum()))
    pd.DataFrame(splits).to_csv(out/'splits.csv',index=False)
    summary,parts=[],[]
    for name,g in df.groupby('Rule'):
        net=g.groupby('Contract').Net.sum()
        counts=g.Contract.value_counts().reindex(cal.Contract.unique(),fill_value=0)
        summary.append(dict(Rule=name,**summarize(g),Profitable=(net>0).sum(),MinCount=counts.min(),
                            MaxCount=counts.max()))
        for c,n in counts.items():
            parts.append(dict(Rule=name,Contract=c,N=n,Net=net.get(c,0),
                              Per60=n*60/(cal.Contract==c).sum()))
    pd.DataFrame(summary).to_csv(out/'summary.csv',index=False)
    pd.DataFrame(parts).to_csv(out/'contracts.csv',index=False)


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
