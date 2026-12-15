"""ATS-04B. Rebuild from extracted ATS-01 and ATS-04A. No order submission."""
from pathlib import Path
import sys,json
import numpy as np
import pandas as pd
from ats02 import load
from ats03 import paths
from ats04a import verify,nonoverlap,chronological

RULES=['Fixed','Rank','Median','ATR','RankFixedPM','ShareOnly']
KEY=['Date','Minute']


def history(d,f,m,strict=False):
    d=d[d.Strict if strict else d.Use].copy()
    i=d.i.to_numpy()
    tr=np.maximum(m[i,:,1].max(1),d.PDC)-np.minimum(m[i,:,2].min(1),d.PDC)
    d['ATR20']=tr.shift(1).rolling(20).mean()
    d['Median20']=d.ON.shift().rolling(20).median()
    d['Percentile']=d.ON.rolling(21).apply(lambda a:np.mean(a[:-1]<=a[-1]),raw=True)
    d['Share']=d.PM/d.ON
    o=f[i,:186]
    change=o[:,-1,3]-o[:,0,0]
    d['MoveON']=change
    d['Efficiency']=abs(change)/d.ON
    d['Direction']=change/d.ON
    d['OpenDistance']=m[i,0,0]-d.PDC
    return d.dropna(subset=['ATR20','Percentile']).reset_index(drop=True)


def gates(x):
    early=(x.Minute>630)|(x.Share>=.70)
    wide=x.ON>=50
    rank=x.Percentile>=.70
    pm=(x.Minute>630)|(x.PM>=35)
    for key,condition in zip(RULES,[wide&pm,rank&early,(x.ON>=1.5*x.Median20)&early,
                    (x.ON>=.8*x.ATR20)&early,rank&pm,wide&early]):
        x[key]=(x.Range<=7.5)&condition
    if not x.Fixed.equals(x.Qualified):
        raise ValueError('Baseline mismatch')
    return x


def features(x,m):
    out=[]
    for a in x.itertuples():
        k=a.Minute-570
        past=m[a.i,:k]
        prev=past[:-1,3]
        last=np.flatnonzero(prev>a.PDC)
        start=last[-1]+1 if len(last) else 0
        op,h,l,c=past[-1,:4]
        later=m[a.i,k:k+60]
        back=np.flatnonzero(later[:,3]<a.PDC)
        r=dict(BelowMinutes=k-1-start,Depth=a.PDC-past[start:,2].min(),
            DayDepth=a.PDC-past[:,2].min(),Body=c-op,CloseStrength=(c-l)/(h-l) if h>l else .5,
            Above=c-a.PDC,ReturnBelow=back[0]+1 if len(back) else 0,
            MAEMinute=1+later[:,2].argmin(),MFEMinute=1+later[:,1].argmax())
        if (op,h,l,c)[3]!=a.Close or abs(h-l-a.Range)>0 or not prev[-1]<=a.PDC<c:
            raise ValueError('Crossing mismatch')
        out.append(r)
    return paths(pd.concat([x.reset_index(drop=True),pd.DataFrame(out)],axis=1),m)


def cohorts(x):
    first={k:x[x[k]].drop_duplicates('Date') for k in RULES}
    result={}
    base=first['Fixed']
    for k,g in first.items():
        result[k]=g
        if k!='Fixed':
            result[k+'Added']=g[~g.Date.isin(base.Date)]
            result[k+'Lost']=base[~base.Date.isin(g.Date)]
            result[k+'Shared']=g[g.Date.isin(base.Date)]
        result[k+'Repeat']=nonoverlap(x[x[k]])
    return result


def infer(d,m,sets,out):
    keys=['Fixed']+[k+s for k in RULES[1:] for s in ('','Added')]
    n=len(d)
    rng=np.random.default_rng(20261215)
    freq=np.zeros((10001,n),np.int16)
    freq[0]=1
    for w in np.array_split(freq[1:],40):
        pick=(rng.integers(n,size=(len(w),(n+19)//20,1))+np.arange(20))%n
        np.add.at(w,(np.arange(len(w))[:,None],pick.reshape(len(w),-1)[:,:n]),1)
    rows=[]
    diffs=[]
    for name in keys:
        g=sets[name]
        r=np.zeros((len(freq),3))
        for contract,case in g.groupby('Contract'):
            group=d[d.Contract==contract]
            j=pd.Index(d.Date).get_indexer(case.Date)
            if j.min()<0:
                raise ValueError('missing date')
            k=case.Minute.values-570
            hits=m[group.i.values[:,None],k+59,3]>m[group.i.values[:,None],k,0]
            w=freq[:,group.index].astype(float)
            ref=(w@hits)/np.maximum(w.sum(1,keepdims=True),1)
            counts=freq[:,j]
            r[:,0]+=counts.sum(1)
            r[:,1]+=(counts*(case.P60.values>0)).sum(1)
            r[:,2]+=(counts*ref).sum(1)
        rates=r[:,1:]/np.where(r[:,0:1]>0,r[:,0:1],np.nan)
        lift=rates[:,0]-rates[:,1]
        diffs.append(lift)
        rows.append(dict(Sample=name,N=len(g),Right=rates[0,0],Clock=rates[0,1],Lift=lift[0],
                         Valid=np.isfinite(lift[1:]).sum()))
    mat=np.array(diffs).T
    supported=np.isfinite(mat[0])
    supported[0]=False
    boot=mat[1:,supported]
    valid=np.isfinite(boot).all(1)
    se=boot[valid].std(0,ddof=1)
    if not valid.any() or np.any(se==0):
        raise ValueError('insufficient joint support')
    critical=np.quantile(np.max(abs((boot[valid]-mat[0,supported])/se),axis=1),.95)
    summary=pd.DataFrame(rows)
    summary['JointN']=valid.sum()
    summary.loc[supported,'Lower']=summary.Lift[supported]-se*critical
    summary.loc[supported,'Upper']=summary.Lift[supported]+se*critical
    summary.to_csv(out/'inference.csv',index=False)
    pd.DataFrame(mat[1:],columns=keys).to_csv(out/'bootstrap.csv.gz',index=False,compression={'method':'gzip','mtime':0})


def score(d,sets):
    rows=[]
    for name,g in sets.items():
        for scope,v in [('Total',pd.Series('All',index=d.index)),('Year',d.Date.str[:4]),('Expiry',d.Contract)]:
            for label,group in d.groupby(v,sort=False):
                a=g[g.Date.isin(group.Date)].sort_values(KEY)
                r=dict(Sample=name,Scope=scope,Label=label,N=len(a),Days=a.Date.nunique(),
                    Correct=(a.P60>0).sum(),Active=a.Contract.nunique(),Flat=(a.P60==0).sum())
                if len(a):
                    r.update(Right=(a.P60>0).mean(),Mean=a.P60.mean(),Median=a.P60.median(),
                             MAE=-a.TimeLow.median(),MFE=a.TimePeak.median())
                for size,pv,cost,stress in [('ES',50,30,55),('MES5',25,20,32.5)]:
                    net=a.P60*pv-cost
                    rows.append(dict(**r,Size=size,Stress=(net+cost-stress).sum(),Wins=(net>0).sum(),
                        Without5=net.sort_values().iloc[:-5].sum() if len(net)>5 else np.nan,
                        **chronological(a,'Time',pv,cost)))
    return pd.DataFrame(rows)


def review(x,sets,out):
    fixed=sets['Fixed']
    denied=x[~x.Date.isin(fixed.Date)]
    pairs={}
    for a in fixed.itertuples():
        b=denied[(denied.Contract==a.Contract)&((denied.Minute-a.Minute).abs()<=30)].copy()
        if len(b):
            b['dt']=abs(b.Minute-a.Minute)
            b['dw']=abs(b.ON/a.ON-1)
            pairs[a.ID]=b.sort_values(['dt','dw','Date','Minute']).ID.iloc[0]
    ix=x.set_index('ID',drop=False)
    matches=pd.DataFrame([dict(Case=k,Control=v,CaseDate=ix.at[k,'Date'],ControlDate=ix.at[v,'Date'],
        ClockGap=abs(ix.at[k,'Minute']-ix.at[v,'Minute']),CaseON=ix.at[k,'ON'],ControlON=ix.at[v,'ON'],
        CasePoints=ix.at[k,'P60'],ControlPoints=ix.at[v,'P60']) for k,v in pairs.items()])
    matches.to_csv(out/'pairs.csv',index=False)
    x['Pool']='Other'
    x.loc[x.ID.isin(pairs.values()),'Pool']='Control'
    x.loc[x.ID.isin(sets['RankAdded'].ID),'Pool']='Added'
    x.loc[x.ID.isin(sets['FixedRepeat'].ID),'Pool']='Repeat'
    x.loc[x.ID.isin(fixed.ID),'Pool']='Fixed'
    x['Pair']=x.ID.map(pairs).fillna('')
    x['Control']=x.ID.isin(pairs.values())
    groups={'Fixed':fixed,'MatchedFixed':ix.loc[list(pairs)],'Control':ix.loc[list(pairs.values())],
            'RankAdded':sets['RankAdded'],'RepeatOnly':x[x.Pool=='Repeat'],
            'WorstMAE':fixed.nsmallest(10,'TimeLow')}
    rows=[]
    for name,g in groups.items():
        for label,a in [('All',g),('Ahead',g[g.P60>0]),('Other',g[g.P60<=0])]:
            row=dict(Group=name,Outcome=label,N=len(a),Days=a.Date.nunique(),MeanPts=a.P60.mean(),
                Ahead=(a.P60>0).mean(),Back5=a.ReturnBelow.between(1,5).mean(),
                Back60=(a.ReturnBelow>0).mean(),MedianMAE=-a.TimeLow.median(),MedianMFE=a.TimePeak.median())
            for field in ['BelowMinutes','Depth','DayDepth','Body','Above','CloseStrength','Efficiency','Direction',
                          'OpenDistance','ON','Share','Range','Ordinal','MAEMinute','MFEMinute']:
                row[field]=a[field].median()
            rows.append(row)
    pd.DataFrame(rows).to_csv(out/'structure.csv',index=False)
    x.to_csv(out/'events.csv',index=False)


def make_view(x,sets,f,m,out):
    x=x.copy()
    x['rankFirst']=x.ID.isin(sets['Rank'].ID)
    cols='ID Pair Date Contract Minute Pool Control rankFirst Fixed Rank PDC ON Percentile BelowMinutes Depth Above Ordinal Share Entry P60 TimePeak TimeLow ReturnBelow'.split()
    tape={a.Date:[f[a.i,:186,:4].tolist(),m[a.i,:,:4].tolist()] for a in x.drop_duplicates('Date').itertuples()}
    template=Path(__file__).with_name('ats04b_view.html').read_text(encoding='utf8')
    payload=dict(rows=json.loads(x[cols].to_json(orient='records')),tape=tape)
    (out/'review.html').write_text(template.replace('PAYLOAD',json.dumps(payload,separators=(',',':'))),encoding='utf8')


def attribution(sets,out):
    rows=[]
    fixed=sets['Fixed']
    for name in RULES[1:]:
        j=fixed.merge(sets[name],on='Date',suffixes=('Fixed','Adaptive'))
        for a in j.itertuples():
            rows.append(dict(Rule=name,Date=a.Date,Contract=a.ContractFixed,OldMinute=a.MinuteFixed,
                NewMinute=a.MinuteAdaptive,ChangeES=50*(a.P60Adaptive-a.P60Fixed)))
    pd.DataFrame(rows).to_csv(out/'shared.csv',index=False)


def run(base,prior,out):
    out.mkdir(exist_ok=True)
    verify(prior/'calendar.csv','9a3a2a50a03e20dfbe5ebb34635934e1af360defef3cfcede1e531990c039aa3')
    verify(prior/'crosses.csv','96497cd67d3eb7d032962c91092be272da89abee2d0376064cd9d844bab69b94')
    cal,f,m=load(base)
    days=pd.read_csv(prior/'calendar.csv')
    if not days.Date.equals(cal.Date) or not days.Contract.equals(cal.Contract):
        raise ValueError('Calendar mismatch')
    raw=pd.read_csv(prior/'crosses.csv',usecols=['Date','Minute','Range','Close','Qualified','Ordinal','Side','P15','P30','P60'])
    for strict in [False,True]:
        d=history(days,f,m,strict)
        a=gates(raw[raw.Minute<=900].merge(d,on='Date').sort_values(KEY).reset_index(drop=True))
        a['ID']=a.Date+'_'+a.Minute.astype(str)
        x=features(a,m)
        sets=cohorts(x)
        score(d,sets).to_csv(out/('strict.csv' if strict else 'score.csv'),index=False)
        if not strict:
            d.to_csv(out/'dates.csv',index=False)
            infer(d,m,sets,out)
            attribution(sets,out)
            review(x,sets,out)
            make_view(x,sets,f,m,out)


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
