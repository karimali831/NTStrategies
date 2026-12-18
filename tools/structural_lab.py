"""Build a private, self-contained research dashboard from ES bars and optional MES Last ticks."""
import argparse
import csv
import gzip
import io
import json
import re
import webbrowser
import zipfile
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone, date
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def ticks(s):
    v = float(s)*4
    if not 0 < v < 4000000 or not v.is_integer():
        raise ValueError('Off-grid price '+s)
    return int(v)


def signals(b, cut, prior):
    """End-stamped ES bars. Integer ticks. Match StructuralReplay and StructuralShorts."""
    ah = max(v[1] for t,v in b.items() if t <= cut)
    def width(start):
        a = [v for t,v in b.items() if start < t <= 570]
        return max(v[1] for v in a)-min(v[2] for v in a)
    wide, pm = width(-360) >= 200, width(180) >= 140
    op = b[571][0]
    taken = op > ah
    done = not taken
    tested = False
    free = reclaim = 0
    for t in range(571,901):
        _,h,l,c = b[t]
        core = None
        if t%5 == 0 and not taken and max(b[j][1] for j in range(t-4,t+1)) > ah:
            taken = True
            if t >= free:
                core = 'Asia high'
        if (t >= max(575,reclaim) and b[t-1][3] <= prior < c and h-l <= 30
                and wide and (t > 630 or pm)):
            reclaim = t+60
            if t >= free and not core:
                core = 'Prior close'
        if core:
            free, done = t+60, True
            yield t, core, 1
        elif not done and t <= 720 and t%5 == 0:
            if not tested and min(b[j][2] for j in range(t-4,t+1)) <= ah and c != ah:
                tested = True
                if c < ah:
                    done = True
                    yield t, 'AH_F', -1
            if not done and t == 585 and not wide and c > op:
                done = True
                yield t, 'OFF_F', -1


def recent_range(b,t):
    # RTH only. The opening bar uses its open as reference, ignoring the overnight gap.
    start=max(571,t-29)
    return sum(max(b[j][1],b[j-1][3] if j>571 else b[j][0])-
               min(b[j][2],b[j-1][3] if j>571 else b[j][0])
               for j in range(start,t+1))/(4*(t-start+1))


def session(d, contract, b, cut, prior):
    if sorted(b) != list(range(-355,cut+1,5))+list(range(cut+1,961)):
        raise ValueError('Missing or unexpected bars on '+d)
    events = list(signals(b,cut,prior))
    return dict(date=d,contract=contract,signals=[
        dict(t=t,setup=k,side=s,atr=recent_range(b,t),bars=[b[j] for j in range(t+1,t+(60 if s>0 else 55)+1)])
        for t,k,s in events])


@contextmanager
def files(path):
    if path.is_dir():
        yield lambda n:(path/n).read_bytes()
    else:
        with zipfile.ZipFile(path) as z:
            def read(n):
                items = [f for f in z.infolist() if f.filename.split('/')[-1] == n]
                if len(items)!=1 or items[0].file_size > 100_000_000:
                    raise ValueError('Need one '+n+' in replay archive')
                return z.read(items[0])
            yield read


def reference(path, skipped):
    result = []
    with files(path) as read:
        cal = list(csv.DictReader(io.StringIO(read('calendar.csv').decode('utf-8-sig'))))
        raw = read('bars.csv.gz')
    blocks = gzip.GzipFile(fileobj=io.BytesIO(raw)).read(150_000_001)
    if len(blocks)>150_000_000:
        raise ValueError('Reference file too large')
    parts = blocks.decode('ascii').split('#')[1:]
    if len(parts)!=len(cal):
        raise ValueError('Calendar mismatch')
    for row,part in zip(cal,parts):
        header,*lines = part.strip().splitlines()
        symbol,d,prev,ref,cut = header.split('|')
        if (row['Date'],row['Contract'])!=(d,symbol) or not re.fullmatch(r'ES (03|06|09|12)-\d\d',symbol):
            raise ValueError('Invalid contract or date in calendar')
        if row['Status']!='Complete':
            skipped.append(d+' incomplete ES')
            continue
        if date.fromisoformat(d).isoformat()!=d or date.fromisoformat(prev[:10])>=date.fromisoformat(d):
            raise ValueError('Invalid previous close '+d)
        b={}
        for line in lines:
            m,o,h,l,c=line.split(',')
            x=tuple(map(ticks,(o,h,l,c)))
            if int(m) in b or min(x)!=x[2] or max(x)!=x[1]:
                raise ValueError('Invalid bar on '+d)
            b[int(m)]=x
        result.append(session(d,symbol,b,int(cut),ticks(ref)))
    return result


def symbol_of(path, kind):
    m=re.search(r'(?<![A-Z])'+kind+r'[ _-](03|06|09|12)-(\d\d)\b',path.stem.upper().replace('_',' '))
    if not m or re.search(r'\b(ASK|BID)\b',path.stem.upper()):
        raise ValueError('Use a dated Last file such as '+kind+' 12-26.Last.txt')
    return 'ES '+m[1]+'-'+m[2]


def minutes(path, micro):
    """Stream consecutive UTC ticks, retaining distinct Last prices in original order."""
    zone=ZoneInfo('America/New_York')
    stamp=last=''
    prices=[]
    with path.open(encoding='utf-8-sig') as f:
        for n,line in enumerate(f,1):
            a=line.rstrip().split(';')
            t=a[0]
            if (t<last or len(a) not in (3,5) or len(t) not in (15,23)
                    or not t[13:15].isdigit() or int(t[13:15])>=60
                    or (len(t)==23 and (t[15]!=' ' or not t[16:].isdigit()))):
                raise ValueError(f'{path.name} line {n} needs sorted UTC Last ticks')
            last=t
            if t[:13]!=stamp:
                if prices:
                    yield dt,prices
                stamp=t[:13]
                dt=datetime.strptime(stamp,'%Y%m%d %H%M').replace(tzinfo=timezone.utc).astimezone(zone)
                prices=[]
                active=not micro or 570<=dt.hour*60+dt.minute<960
            if active:
                p=ticks(a[1])
                if not prices or prices[-1]!=p:
                    prices.append(p)
    if prices:
        yield dt,prices


def fresh(path, skipped):
    contract=symbol_of(path,'ES')
    days={}
    for dt,p in minutes(path,False):
        t=dt.hour*60+dt.minute+1
        if 960<t<=1080:
            continue
        if t>1080:
            t-=1440
        d=dt.date()+timedelta(days=t<0)
        days.setdefault(d,{})[t]=(p[0],max(p),min(p),p[-1])
    result=[]
    prev=None
    for d,raw in sorted(days.items()):
        prior=prev
        prev=raw.get(959,(0,0,0,0))[3]
        cut=datetime(d.year,d.month,d.day,8,tzinfo=ZoneInfo('Europe/London')).astimezone(ZoneInfo('America/New_York')).hour*60
        b={t:v for t,v in raw.items() if t>cut}
        for t in range(-355,cut+1,5):
            vals=[raw[j] for j in range(t-4,t+1) if j in raw]
            if vals:
                b[t]=(vals[0][0],max(x[1] for x in vals),min(x[2] for x in vals),vals[-1][3])
        if not prior or len(b)!=(cut+360)//5+960-cut:
            skipped.append(str(d)+' missing prior 15:59 ET close or incomplete ES session')
            continue
        result.append(session(str(d),contract,b,cut,prior))
    return result


def recorded(path,skipped):
    """Complete ES RTH export days only. Retain pre-recorded decisions, including handoffs."""
    groups={}
    with path.open(encoding='utf-8-sig',newline='') as f:
        for row in csv.DictReader(f):
            ds,symbol=row['Date'],row['Contract']
            if date.fromisoformat(ds).isoformat()!=ds or not re.fullmatch(r'ES (03|06|09|12)-\d\d',symbol):
                raise ValueError('Invalid RTH date or contract')
            b,events=groups.setdefault((ds,symbol),({},[]))
            m=int(row['Minute'])
            x=tuple(ticks(row[k]) for k in ('Open','High','Low','Close'))
            if m in b or min(x)!=x[2] or max(x)!=x[1]:
                raise ValueError('Duplicate minute or invalid RTH bar '+ds)
            b[m]=x
            k=row['Setup']
            if k:
                side={'Asia high':1,'Prior close':1,'OFF_F':-1,'AH_F':-1}[k]
                if not 575<=m<=(900 if side>0 else 720) or (side<0 and (events or m%5)):
                    raise ValueError('Invalid signal '+ds)
                if events and events[-1][2]>0 and m<events[-1][0]+60:
                    raise ValueError('Overlapping signals '+ds)
                events.append((m,k,side))
    result=[]
    for (d,contract),(b,events) in groups.items():
        if list(b)!=list(range(571,961)):
            skipped.append(d+' incomplete ES RTH')
            continue
        result.append(dict(date=d,contract=contract,recorded=True,signals=[
            dict(t=t,setup=k,side=s,atr=recent_range(b,t),bars=[b[j] for j in range(t+1,t+(60 if s>0 else 55)+1)])
            for t,k,s in events]))
    return result


def pair(days,path):
    symbol=symbol_of(path,'MES')
    wanted={d['date']:d for d in days if d['contract']==symbol}
    active=None
    minutes_seen={}
    def finish():
        if active not in wanted or len(minutes_seen)!=390:
            return
        day=wanted[active]
        if day.get('mes'):
            raise ValueError('Duplicate MES coverage '+active)
        for s in day['signals']:
            s['ticks']=[minutes_seen[s['t']+j] for j in range(len(s['bars']))]
        day['mes']=True
    for dt,prices in minutes(path,True):
        ds=dt.date().isoformat()
        if active!=ds:
            finish()
            active,minutes_seen=ds,{}
        if ds in wanted:
            minutes_seen[dt.hour*60+dt.minute]=prices
    finish()


def build(sources,micros,after=None):
    skipped=[]
    days=[]
    for p in sources:
        loader={'.txt':fresh,'.csv':recorded}.get(p.suffix.lower(),reference)
        omitted=[]
        chunk=loader(p,omitted)
        if loader is recorded and after:
            chunk=[d for d in chunk if d['date']>after]
            omitted=[x for x in omitted if x[:10]>after]
        skipped.extend(omitted)
        days.extend(chunk)
    days.sort(key=lambda r:r['date'])
    if not days or len({r['date'] for r in days})!=len(days):
        raise ValueError('Need complete, non-overlapping ES sessions. Trim contracts at rollover.')
    for p in micros:
        pair(days,p)
    if micros:
        skipped.extend(d['date']+' no complete MES session' for d in days if not d.get('mes'))
        days=[d for d in days if d.get('mes')]
        if not days:
            raise ValueError('No complete paired days. Check expiry, UTC stamps and dates.')
    return dict(days=days,skipped=skipped,micro=bool(micros))


def render(data):
    template=Path(__file__).with_name('structural_lab.html').read_text(encoding='utf-8')
    engine=Path(__file__).with_name('structural_lab.js').read_text(encoding='utf-8')
    payload=json.dumps(data,separators=(',',':')).replace('<','\\u003c')
    return template.replace('/*ENGINE*/',engine).replace('/*DATA*/null',payload)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('sources',nargs='*',type=Path)
    cli.add_argument('--mes',nargs='+',type=Path,default=[])
    cli.add_argument('--rth-after',type=lambda x:date.fromisoformat(x).isoformat())
    cli.add_argument('--out',type=Path)
    args=cli.parse_args()
    if not args.sources:
        from tkinter import Tk, filedialog
        root=Tk()
        root.withdraw()
        items=filedialog.askopenfilenames(title='Choose ES replay ZIP or dated ES and MES Last tick files')
        root.destroy()
        if not items:
            return
        for name in items:
            p=Path(name)
            (args.mes if p.name.upper().startswith('MES') else args.sources).append(p)
    if not args.sources:
        raise ValueError('Select ES data for signals alongside the optional MES ticks.')
    data=build(args.sources,args.mes,args.rth_after)
    dest=args.out or args.sources[0].parent/('Structural-Lab-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'.html')
    with dest.open('x',encoding='utf-8') as out:
        out.write(render(data))
    print(len(data['days']),'sessions |',len(data['skipped']),'excluded |',dest)
    if not args.out:
        webbrowser.open(dest.resolve().as_uri())


if __name__=='__main__':
    try:
        main()
    except ZoneInfoNotFoundError:
        raise SystemExit('UTC tick conversion requires tzdata. Run python -m pip install tzdata')
    except (ValueError,OSError,zipfile.BadZipFile,KeyError) as e:
        raise SystemExit('Check input: '+str(e))
