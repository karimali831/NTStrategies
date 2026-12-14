"""Post hoc diagnostics and chart inputs for overnight boundary research."""
from pathlib import Path
import sys,json
import numpy as np
import pandas as pd
from es_directional_data import load


def audit(study,archive,out):
    cal,days,tape,qa=load(study,archive)
    d=pd.read_csv(out/'sessions.csv').query("Window=='Overnight'").set_index('Date')
    trades=pd.read_csv(out/'trades.csv').query("Window=='Overnight' and Rule=='FarBreak' and Side==-1")
    d['PriorWidth']=d.Width.rolling(20).median().shift()
    d['WidthRatio']=d.Width/d.PriorWidth
    d['Relative']=pd.cut(d.WidthRatio,[0,.75,1.25,np.inf],labels=['Narrow','Typical','Wide'])
    d['Both']=d.HitH&d.HitL
    d['Neither']=~d.HitH&~d.HitL
    d['FarClose']=d.FarClose.eq(True)
    d['FarShortNet']=trades.set_index('Date').Net
    d.to_csv(out/'overnight.csv')
    d.groupby('Relative',observed=True).agg(Days=('Width','size'),Both=('Both','sum'),
        Neither=('Neither','sum'),FarClose=('FarClose','sum'),ShortN=('FarShortNet','count'),
        ShortNet=('FarShortNet','sum')).to_csv(out/'relative.csv')
    pool=[]
    def features(b,m):
        x=b[m-30:m]
        w=max(.25,x[:,1].max()-x[:,2].min())
        return np.log(w),(x[-1,3]-x[0,0])/w
    for date,r in d.iterrows():
        b=tape[date]
        for m in range(575,901,5):
            if (b[m-1,3]<b[m-35:m-5,2].min() and abs(b[m-1,3]-r.Low)>r.Width*.05):
                a,z=features(b,m)
                pool.append(dict(Date=date,Contract=r.Contract,Minute=m,LogRange=a,Move=z,
                                 Net=50*(b[m,0]-b[m+59,3])-30))
    p=pd.DataFrame(pool)
    matches=[]
    for t in trades.itertuples():
        m=t.MinuteET
        a,z=features(tape[t.Date],m)
        g=p[(p.Contract==t.Contract)&(p.Date!=t.Date)&((p.Minute-m).abs()<=30)].copy()
        g['Distance']=(g.Minute-m).abs()/30+(g.LogRange-a).abs()+(g.Move-z).abs()
        g=g.sort_values(['Distance','Date','Minute']).drop_duplicates('Date').head(3)
        for c in g.itertuples():
            matches.append(dict(Date=t.Date,Contract=t.Contract,Minute=m,Net=t.Net,ControlDate=c.Date,
                                ControlMinute=c.Minute,Distance=c.Distance,ControlNet=c.Net))
    table=pd.DataFrame(matches)
    table.to_csv(out/'matches.csv',index=False)
    pairs=table.groupby('Date').agg(Net=('Net','first'),Control=('ControlNet','mean'),N=('ControlDate','size'))
    pairs['Difference']=pairs.Net-pairs.Control
    pairs.to_csv(out/'pairs.csv')
    print(pairs.describe(),pairs.Difference.sum()-pairs.Difference.nlargest(5).sum())
    # Post hoc. Does the breakout extend before a completed minute returns inside?
    obs=[]
    for date,r in d.iterrows():
        b=tape[date]
        for s,level in [(1,r.High),(-1,r.Low)]:
            m=next((k for k in range(575,901,5) if s*(b[k-1,3]-level)>0),None)
            if m is None:
                continue
            x=b[m:m+60]
            signed=(x[:,3]-level)*s
            returned=np.flatnonzero(signed<=0)
            j=returned[0] if len(returned) else 60
            fav=(x[:,1 if s==1 else 2]-x[0,0])*s
            obs.append(dict(Date=date,Contract=r.Contract,Side=s,MinuteET=m,
                             Opposite=(r.First==('Low' if s==1 else 'High')),
                             FirstInsideMinute=j+1 if j<60 else None,
                             FourBeforeReturn=bool((fav[:j]>=4).any()),
                             EightBeforeReturn=bool((fav[:j]>=8).any()),
                             StillOutside=signed[-1]>0,Net=(x[-1,3]-x[0,0])*s*50-30))
    pd.DataFrame(obs).to_csv(out/'continuation.csv',index=False)
    rows=[]
    for date,r in d.iterrows():
        bars=days[date][['Open','High','Low','Close']].to_numpy()
        rows.append([date,r.Contract,r.High,r.Low,r.First if pd.notna(r.First) else '',r.State,
                     int(r.DecisionET) if pd.notna(r.DecisionET) else 0,
                     int(r.FarCloseET) if pd.notna(r.FarCloseET) else 0,
                     (bars*4).astype(int).tolist()])
    html=Path(__file__).with_name('es_overnight_view.html').read_text(encoding='utf8')
    (out/'review.html').write_text(html.replace('/*DATA*/',json.dumps(rows,separators=(',',':'))),encoding='utf8')


if __name__=='__main__':
    audit(*map(Path,sys.argv[1:]))
