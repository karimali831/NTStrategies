"""ATS-01. Reconcile archived ES and NQ inputs without inferring absent market observations."""
from pathlib import Path
from zipfile import ZipFile
import hashlib,json,sys
import numpy as np
import pandas as pd
from es_directional_data import load,FIELDS
from es_asia_high_v1 import HASHES

KEY=['TradingDate','Contract']
ET='America/New_York'


def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def utc(s):
    return pd.to_datetime(s).dt.tz_localize(ET,ambiguous='raise',nonexistent='raise').dt.tz_convert('UTC')


def canonical(study,archive,out):
    for p,h in zip([archive,study/'coverage.csv',study/'five_minute.csv.gz'],HASHES):
        if digest(p)!=h:
            raise ValueError(f'Input hash mismatch for {p}')
    cal,days,tape,qa=load(study,archive)
    report=pd.read_csv(study/'coverage.csv')
    report.to_csv(out/'es_coverage.csv',index=False)
    gates=qa.pivot(index='Date',columns='Session',values='Accepted')
    gates['Contract']=cal
    gates.to_csv(out/'calendar.csv')
    tables=[]
    for d in cal.index:
        if not gates.at[d,'NY']:
            raise ValueError(d)
        bars=tape[d][570:]
        t=pd.date_range(pd.Timestamp(d)+pd.Timedelta(minutes=571),periods=390,freq='min')
        f=pd.DataFrame(bars,columns=FIELDS)
        f.insert(0,'EndET',t)
        f.insert(0,'Contract',cal[d])
        f.insert(0,'TradingDate',d)
        tables.append(f)
    one=pd.concat(tables,ignore_index=True)
    five=pd.read_csv(study/'five_minute.csv.gz',usecols=['Date','Contract','AsOfET','AsOfUTC']+FIELDS)
    five=five.rename(columns={'Date':'TradingDate','AsOfET':'EndET'})
    if not (utc(five.EndET)==pd.to_datetime(five.pop('AsOfUTC'),utc=True)).all():
        raise ValueError('Timezone mismatch')
    for k,a in [('5m',five),('1m_rth',one)]:
        a['EndUTC']=utc(a.EndET)
        if (a.EndUTC.duplicated().any() or not a.EndUTC.is_monotonic_increasing or
            not np.isfinite(a[FIELDS]).all().all() or (a[FIELDS[:4]]%0.25!=0).any().any() or
            (a.Low<=0).any() or (a.Volume<0).any() or (a.High<a[['Open','Close']].max(axis=1)).any()
            or (a.Low>a[['Open','Close']].min(axis=1)).any()):
            raise ValueError(k)
        a.to_csv(out/f'es_{k}.csv.gz',index=False,compression={'method':'gzip','mtime':0})
    print(len(five),len(one),gates.NY.sum(),gates.London.sum())
    return cal,one,tape


def unique_only(x,key,fields):
    """Drop the entire key on a disagreement, never choose the most convenient run."""
    counts=x.groupby(key)[fields].nunique(dropna=False)
    bad=counts.gt(1).any(axis=1)
    clean=x.set_index(key).loc[lambda y:~y.index.isin(counts.index[bad])]
    return clean.reset_index().drop_duplicates(key),counts[bad].reset_index()


def nq(sources,cal,one,out):
    sessions,events=[],[]
    for p in sorted(sources.glob('premarket*NQ*.zip')):
        with ZipFile(p) as z:
            for n in z.namelist():
                if not n.endswith('_manifest.csv'):
                    continue
                prefix=n.removesuffix("_manifest.csv")
                manifest=pd.read_csv(z.open(n)).iloc[0]
                if (manifest.RangeStartTime,manifest.MarketOpenTime,manifest.EntryTimeframe)!=(30000,93000,'1 Minute'):
                    raise ValueError(n)
                for dst,kind,fields in [(sessions,'sessions',['RecordType','DataQualityStatus','PremarketHigh','PremarketLow',
                            'FirstFiveMinuteBarTime','LastFiveMinuteBarTime','FiveMinuteRangeBarCount','RangeTicks']),
                        (events,'breakouts_final',['Direction','BreakoutTime','RangeLevel','BreakoutClose']+FIELDS)]:
                    x=pd.read_csv(z.open(prefix+'_'+kind+'.csv'),usecols=KEY+fields)
                    x['Source']=p.name
                    x['Run']=prefix
                    dst.append(x)
    s=pd.concat(sessions,ignore_index=True).query("RecordType=='Final'").copy()
    e=pd.concat([e for e in events if len(e)],ignore_index=True)
    s['Aligned']=s.TradingDate.map(cal).str.replace('ES ','NQ ',regex=False).eq(s.Contract)
    s['Complete']=s.DataQualityStatus.eq('Complete')
    s['ValidRange']=(s.FiveMinuteRangeBarCount.eq(78)&
         s.FirstFiveMinuteBarTime.str[:19].eq(s.TradingDate+'T03:05:00')&
         s.LastFiveMinuteBarTime.str[:19].eq(s.TradingDate+'T09:30:00')&
         (s.PremarketHigh>s.PremarketLow)&((s.PremarketHigh-s.PremarketLow)*4==s.RangeTicks))
    s['Eligible']=s.Aligned&s.Complete&s.ValidRange
    s.to_csv(out/'nq_run_audit.csv',index=False)
    keep=s[s.Eligible]
    levels,conflicts=unique_only(keep,KEY,['PremarketHigh','PremarketLow'])
    conflicts.to_csv(out/'nq_level_conflicts.csv',index=False)
    levels=levels[KEY+['PremarketHigh','PremarketLow']].sort_values(KEY)
    levels.to_csv(out/'nq_0300_levels.csv',index=False)
    valid=e.merge(keep[KEY+['Run']].drop_duplicates(),on=KEY+['Run']).merge(levels,on=KEY)
    valid['EndET']=pd.to_datetime(valid.BreakoutTime)
    ok=((valid.EndET.dt.strftime('%Y-%m-%d')==valid.TradingDate)&
        valid.EndET.eq(valid.EndET.dt.floor('min'))&valid.Close.eq(valid.BreakoutClose)&
        valid.High.ge(valid[['Open','Close']].max(axis=1))&valid.Low.le(valid[['Open','Close']].min(axis=1))&
        (valid[FIELDS[:4]]%0.25==0).all(axis=1)&(valid.Volume>0)&
        ((valid.Direction.eq('Long')&valid.RangeLevel.eq(valid.PremarketHigh)&(valid.Close>valid.RangeLevel))|
         (valid.Direction.eq('Short')&valid.RangeLevel.eq(valid.PremarketLow)&(valid.Close<valid.RangeLevel))))
    bars,duplicates=unique_only(valid[ok],KEY+['EndET'],FIELDS+['Direction','RangeLevel'])
    duplicates.to_csv(out/'nq_event_conflicts.csv',index=False)
    bars['ESContract']=bars.Contract.str.replace('NQ ','ES ',regex=False)
    paired=bars[KEY+['EndET','ESContract','Direction','RangeLevel']+FIELDS].merge(
        one.rename(columns={'Contract':'ESContract'}),on=['TradingDate','EndET','ESContract'],
        suffixes=('_NQ','_ES'),validate='one_to_one')
    paired.sort_values('EndET').to_csv(out/'event_overlap_provisional.csv',index=False)
    print('NQ',len(s),s.Complete.sum(),len(keep),len(levels),len(conflicts),len(e),len(valid),ok.sum(),len(bars),len(duplicates),len(paired),paired.TradingDate.nunique())
    counts=pd.DataFrame({'ESDates':cal.str.replace('ES ','NQ ',regex=False).value_counts(),
      'NQLevels':levels.Contract.value_counts(),'NQEventDates':paired.groupby('Contract').TradingDate.nunique(),
      'NQEvents':paired.Contract.value_counts()}).fillna(0).astype(int)
    counts.to_csv(out/'overlap.csv')
    print(counts)


def secondary(sources,one,out):
    rows=[]
    for file in [*sources.glob('es_market*zip'),sources/'research_collector.zip']:
        with ZipFile(file) as z:
            for n in z.namelist():
                if not n.endswith('_observations.csv'):
                    continue
                a=pd.read_csv(z.open(n),usecols=KEY+['Time']+[k+'1m' for k in FIELDS])
                a['EndET']=pd.to_datetime(a.Time)
                b=a.merge(one,on=KEY+['EndET'])
                mismatch=(b[[k+'1m' for k in FIELDS]].values!=b[FIELDS].values)
                rows.append(dict(File=file.name,Member=n,Rows=len(a),Overlap=len(b),
                                 PriceMismatch=mismatch[:,:4].any(axis=1).sum(),VolumeMismatch=mismatch[:,4].sum()))
    pd.DataFrame(rows).to_csv(out/'secondary_es.csv',index=False)


def prior(sources,out):
    with ZipFile(sources/'Derived.zip') as z:
        old=pd.read_csv(z.open('Derived/es-2023-2026-ml-features-v1.csv'),
                        usecols=['contract','decisionUtc','researchSplit','close'])
    old['EndUTC']=pd.to_datetime(old.decisionUtc,utc=True)
    old['Contract']=old.contract
    master=pd.read_csv(out/'es_5m.csv.gz',usecols=['EndUTC','TradingDate','Contract','Close'])
    master['EndUTC']=pd.to_datetime(master.EndUTC,utc=True)
    audit=old.merge(master,on=['Contract','EndUTC'],how='left',validate='many_to_one')
    audit.groupby('TradingDate').size().rename('Matched').to_csv(out/'prior_matches.csv')
    audit['Mismatch']=audit.Close.notna()&audit.Close.ne(audit.close)
    audit[audit.Mismatch].to_csv(out/'prior_close_conflicts.csv',index=False)
    audit.groupby('researchSplit').agg(Rows=('close','size'),Matched=('Close','count'),
        Dates=('TradingDate','nunique'),CloseMismatch=('Mismatch','sum'),
        FirstUTC=('EndUTC','min'),LastUTC=('EndUTC','max')).to_csv(out/'previous_splits.csv')


def sensitivity(sources,out):
    from es_context_trials import metrics
    diff=pd.read_csv(out/'prior_close_conflicts.csv')
    diff['Distance']=(diff.close-diff.Close).abs()
    five=pd.read_csv(out/'es_5m.csv.gz')
    five['Gap']=(five.Open-five.groupby('TradingDate').Close.shift()).abs()
    calendar=pd.read_csv(out/'calendar.csv')
    calendar['MaxAbsGap']=calendar.Date.map(five.groupby('TradingDate').Gap.max())
    calendar['MaxAbsCloseDiff']=calendar.Date.map(diff.groupby('TradingDate').Distance.max())
    calendar['OldBarsMatched']=calendar.Date.map(pd.read_csv(out/'prior_matches.csv',index_col=0).Matched).fillna(0).astype(int)
    calendar['Quarantine']=(calendar.MaxAbsGap.gt(20)|calendar.MaxAbsCloseDiff.gt(20))
    calendar['Review']=calendar.MaxAbsGap.gt(5)|calendar.MaxAbsCloseDiff.gt(5)
    calendar.to_csv(out/'calendar.csv',index=False)
    rows=[]
    asia=pd.read_csv(sources/'baseline_v1.csv')
    far=pd.read_csv(sources/'trades.csv').query("Window=='Overnight' and Rule=='FarBreak' and Side==-1")
    for name,sample in [('AsiaHigh',asia),('OvernightShort',far)]:
        for mode in ['Original','Quarantine','Review']:
            omit=[] if mode=='Original' else calendar.loc[calendar[mode],'Date']
            trades=sample[~sample.Date.isin(omit)].sort_values('Date')
            m=metrics(trades.to_dict('records'))
            if m['Net']!=trades.Net.sum():
                raise ValueError(name)
            rows.append(dict(Study=name,Exclude=mode,DatesExcluded=len(omit),**m,
                Y2024=trades[trades.Date.str.startswith('2024')].Net.sum(),
                Y2025=trades[trades.Date.str.startswith('2025')].Net.sum()))
    pd.DataFrame(rows).to_csv(out/'sensitivity.csv',index=False)
    for f in ['reconciliation.csv','tick_audit.csv']:
        (out/f).write_bytes((sources/f).read_bytes())


def run(study,archive,sources,out):
    out.mkdir(exist_ok=True)
    cal,one,tape=canonical(study,archive,out)
    prior(sources,out)
    sensitivity(sources,out)
    nq(sources,cal,one,out)
    secondary(sources,one,out)
    files=[archive,study/'coverage.csv',study/'five_minute.csv.gz',*sorted(sources.iterdir())]
    (out/'inputs.json').write_text(json.dumps({p.name:digest(p) for p in files},indent=2))


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
