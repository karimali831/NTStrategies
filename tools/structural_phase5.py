"""ES Structural Portfolio Phase 5. Offline research only. See structural_phase5.md."""
import argparse
import csv
import gzip
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import NamedTuple

import structural_phase4 as p4


class Plan(NamedTuple):
    qty: int
    stop: int      # ticks
    target: int    # zero means no target
    minutes: int


PLANS = {'S4': Plan(7, 12, 16, 10), 'S6': Plan(10, 16, 26, 15),
         'S9': Plan(7, 20, 36, 20), 'B18': Plan(4, 48, 72, 55),
         'T55': Plan(4, 48, 0, 55)}
SETUPS = {
    'LDN_R': 'London rejection of Asia high or low',
    'LDN_B': 'London close beyond Asia high or low',
    'LDN_P': 'London opening pullback',
    'PRE_P': '08:30 ET impulse pullback',
    'AH_H': 'Asia high holds after higher open',
    'AH_F': 'Asia high fails after higher open',
    'OFF_D': 'Both entries unavailable, follow first 15 min',
    'OFF_F': 'Both entries unavailable, fade first 15 min',
    'ONL': 'Overnight low sweep and recovery',
    'OR_R': 'Opening range rejection',
    'OR_P': 'Opening breakout retest',
    'VW_P': 'Trend pullback at VWAP',
    'VW_R': 'Return from VWAP deviation',
    'GAP': 'Opening gap starts to close',
    'NY_D': 'Follow first half hour',
    'NY_F': 'Fade first half hour',
    'WEAK': 'Weak half hour below VWAP',
    'PM_B': 'Morning range breakout',
    'PM_R': 'Morning range rejection',
    'END_D': 'Final hour continuation',
    'END_F': 'Final hour reversal',
    'END_L': 'Final hour long control'}
BASKETS = {'Repeat.S4':'S4', 'Repeat.S6':'S6', 'Sessions.S9':'S9', 'Sessions.T55':'T55'}
EXITS = {**PLANS, 'B3': Plan(3,48,72,55), 'T3': Plan(3,48,0,55)}
GROUPS = ('S','A','W','SA','SW','AW','SAW','N','X','SAN','SAX')
BASE = p4.Rule('M7', exit='L2', daily='D1400')


class Signal(NamedTuple):
    minute: int
    setup: str
    side: int


@dataclass
class Day:
    day: date
    contract: str
    cut: int
    prior: int
    b: dict
    volume: dict
    review: bool
    events: list
    first: int
    off: bool


def sign(diff):
    return int(diff > 0) - int(diff < 0)


def span(b, start, end):
    """High and low of the open-left, close-right interval in end-stamped data."""
    w = [b[i] for i in range(start+1, end+1)]
    return max(r[1] for r in w), min(r[2] for r in w)


def signals(day):
    """Build first signals. No use of P&L, today's baseline signal time or trade status."""
    b, cut = day.b, day.cut
    found = {}

    def add(key, t, side):
        if side and key not in found:
            found[key] = Signal(t, key, side)

    def boundaries(start, end, hi, lo, reject, accept=None, retest=None):
        up = down = False
        for t in range(start+5, end+1, 5):
            h, l = span(b, t-5, t)
            c = b[t][3]
            if lo < c < hi:
                add(reject, t, int(l < lo)-int(h > hi))
            if retest:
                if up and l <= hi < c:
                    add(retest, t, 1)
                if down and h >= lo > c:
                    add(retest, t, -1)
            up, down = up or c > hi, down or c < lo
            if accept:
                add(accept, t, int(c > hi)-int(c < lo))

    def pullback(key, start, last):
        op, finish = b[start+1][0], b[start+15][3]
        h, l = span(b, start, start+15)
        direction = sign(finish-op)
        if direction == 0 or abs(finish-op)*2 < h-l:
            return
        for t in range(start+20, last+1, 5):
            high, low = span(b, t-5, t)
            close = b[t][3]
            if direction*(close-op) <= 0:
                break
            if direction > 0 and 2*low <= op+finish < 2*close:
                add(key, t, 1)
            if direction < 0 and 2*high >= op+finish > 2*close:
                add(key, t, -1)

    asian = [v for k, v in b.items() if k <= cut]
    ah = max(x[1] for x in asian)
    al = min(x[2] for x in asian)
    on = [v for k, v in b.items() if k <= 570]
    onl = min(x[2] for x in on)
    width = max(x[1] for x in on)-onl
    boundaries(cut, cut+120, ah, al, 'LDN_R', 'LDN_B')
    pullback('LDN_P', cut, cut+120)
    pullback('PRE_P', 510, 555)

    op = b[571][0]
    if op > ah and width < 200:
        d = sign(b[585][3]-op)
        add('OFF_D', 585, d)
        add('OFF_F', 585, -d)
    if op > ah:
        for t in range(575, 721, 5):
            if span(b, t-5, t)[1] <= ah:
                c = b[t][3]
                if c != ah:
                    add('AH_H' if c > ah else 'AH_F', t, sign(c-ah))
                    break
    if op >= onl:
        for t in range(575, 721, 5):
            if span(b, t-5, t)[1] < onl < b[t][3]:
                add('ONL', t, 1)

    boundaries(585, 720, *span(b, 570, 585), 'OR_R', retest='OR_P')
    boundaries(720, 870, *span(b, 570, 720), 'PM_R', 'PM_B')
    value = vol = 0
    vw = {}
    for t in range(571, 721):
        value += sum(b[t][1:])*day.volume[t]
        vol += day.volume[t]
        vw[t] = value/(3*vol)
    for t in range(600, 721, 5):
        h, l = span(b, t-5, t)
        c, prev = b[t][3], b[t-5][3]
        if prev > vw[t-5] > op and l <= vw[t] < c and vw[t] > vw[t-15]:
            add('VW_P', t, 1)
        if prev < vw[t-5] < op and h >= vw[t] > c and vw[t] < vw[t-15]:
            add('VW_P', t, -1)
        # Return inside an eight-point band, on the original side of VWAP.
        if prev-vw[t-5] >= 32 and 0 <= c-vw[t] < 32:
            add('VW_R', t, -1)
        if prev-vw[t-5] <= -32 and -32 < c-vw[t] <= 0:
            add('VW_R', t, 1)
    if abs(day.prior-op) >= 32 and (b[585][3]-op)*(day.prior-b[585][3]) > 0:
        add('GAP', 585, sign(day.prior-op))
    d = sign(b[600][3]-op)
    add('NY_D', 600, d)
    add('NY_F', 600, -d)
    if b[600][3] < vw[600] < op:
        add('WEAK', 600, -1)
    d = sign(b[900][3]-op)
    add('END_D', 900, d)
    add('END_F', 900, -d)
    add('END_L', 900, 1)
    return sorted(found.values())


def load(reference, ats):
    """Require matching OHLC before using the alternate volume feed."""
    slots, source, cal = p4.load(reference)
    p4.check_baseline(p4.run(slots, p4.Rule('ES')), source)
    active = set(cal)
    first = {}
    for s in slots:
        first.setdefault(s.day, s.minute)
    strict = {(r['Date'],r['Contract']) for r in p4.read(ats/'calendar.csv')
              if r['Review'] == 'False' and r['Quarantine'] == 'False'}
    days = []
    with gzip.open(reference/'bars.csv.gz', 'rt', encoding='ascii') as file:
        for block in file.read().split('#')[1:]:
            header, *lines = block.strip().splitlines()
            contract, ds, _, ref, hour = header.split('|')
            d = date.fromisoformat(ds)
            if d not in active:
                continue
            b = {}
            for line in lines:
                m,*v = line.split(',')
                prices = tuple(float(x)*4 for x in v)
                if len(v) != 4 or any(p != int(p) for p in prices):
                    raise ValueError('Invalid tick price')
                b[int(m)] = tuple(map(int,prices))
            cut = int(hour)
            if sorted(b) != list(range(-355,cut+1,5))+list(range(cut+1,961)):
                raise ValueError('Unexpected grid')
            ah = max(row[1] for t,row in b.items() if t <= cut)
            on = [v for k,v in b.items() if k <= 570]
            off = b[571][0] > ah and max(x[1] for x in on)-min(x[2] for x in on) < 200
            if off and d in first:
                raise ValueError('Eligibility error')
            days.append(Day(d,contract,cut,int(float(ref)*4),b,{},(ds,contract) not in strict,
                            [],first.get(d,999),off))
    if [a.day for a in days] != cal:
        raise ValueError('Calendar mismatch')
    index = {(str(d.day),d.contract):d for d in days}
    with gzip.open(ats/'es_1m_rth.csv.gz','rt',encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            d = index.get((r['TradingDate'],r['Contract']))
            if not d:
                continue
            stamp = r['EndET']
            t = 60*int(stamp[11:13])+int(stamp[14:16])
            x = tuple(float(r[k])*4 for k in ('Open','High','Low','Close'))
            volume = float(r['Volume'])
            if (stamp[:10] != str(d.day) or t in d.volume or d.b[t]!=x
                    or volume <= 0 or volume != int(volume)):
                raise ValueError('Volume validation failed on '+stamp)
            d.volume[t] = int(volume)
    for d in days:
        if sorted(d.volume) != list(range(571,961)):
            raise ValueError('Incomplete volume grid')
        d.events = signals(d)
    return days, slots


def universe():
    return ['Base']+[s+'.'+p for s in SETUPS for p in PLANS]+list(BASKETS)


def exploratory():
    return ['Short'+g+'.'+p for g in GROUPS for p in ('B18','T55','B3','T3')
            if not (g in ('A','W') and p in ('B18','T55'))]


def queue(day, group):
    """Choose online. At a simultaneous opposite tie cancel both in the basket."""
    if group.startswith('Short'):
        letters = group[5:]
        on = [v for t,v in day.b.items() if t<=570]
        narrow = max(x[1] for x in on)-min(x[2] for x in on) < 200
        use_weak = 'W' in letters or ('N' in letters and narrow) or ('X' in letters and day.off)
        for sig in day.events:
            if sig.side < 0 and (('S' in letters and sig.setup == 'OFF_F') or
                                ('A' in letters and sig.setup == 'AH_F') or
                                (use_weak and sig.setup == 'WEAK')):
                return [sig]
        return []
    if group not in ('Repeat','Sessions'):
        return [s for s in day.events if s.setup == group]
    # At most one per session in this basket, with a fixed choice in each window.
    if group == 'Sessions':
        return [s for s in day.events if s.setup in ('LDN_R','VW_P','END_D')]
    selected = []
    # Avoid artificial ties from paired sign controls. Use the structural entries.
    for event in day.events:
        if event.setup not in ('OFF_D','OFF_F','NY_D','NY_F','END_L','END_F'):
            selected.append(event)
    by_minute = defaultdict(list)
    for s in selected:
        by_minute[s.minute].append(s)
    return [v[0] for v in by_minute.values() if len({s.side for s in v}) == 1]


class Fill(NamedTuple):
    day: date
    setup: str
    minute: int
    side: int
    trade: p4.Trade
    tie: bool


def execute(d, sig, plan, stress=0, target_first=False):
    """Process one additional order. Only use the baseline on its arrival minute."""
    start, setup, side = sig
    if start >= d.first:
        raise ValueError('Baseline already active')
    q, stop, target, minutes = plan
    unit = 1.25*q
    cost = (4+2.5*stress)*q
    entry = d.b[start+1][0]
    last = min(start+minutes, 565 if start<570 else 955)
    peak = low = within = 0
    tie = gap = False
    if last <= start:
        raise ValueError('No holding time')
    for t in range(start+1, last+1):
        b = d.b[t]
        op = side*(b[0]-entry)
        hi = side*(b[1 if side>0 else 2]-entry)
        lo = side*(b[2 if side>0 else 1]-entry)
        close = side*(b[3]-entry)
        gap = op <= -stop
        end = t
        if gap or (target and op > target):
            price, why = (op,'Stop') if gap else (target,'Target')
            path = (price,)
            end -= 1
        elif d.first == t-1:
            price, why = op, 'Yield'
            path = (op,)
            end -= 1
        else:
            stopped = lo <= -stop
            reached = bool(target and hi > target)
            tie = stopped and reached
            if stopped and not (tie and target_first):
                # Up to a mere touch of the target is possible before stopping.
                price, why = -stop, 'Stop'
                path = (op, min(hi,target) if target else hi,price)
            elif reached:
                price, why = target, 'Target'
                path = (op,target) if tie else (op,lo,target)
            else:
                price, why = close, 'Time' if t == last else ''
                path = (op,hi,lo,close)
        for px in path:
            peak = max(peak,px)
            low = min(low,px)
            within = max(within,peak-px)
        if why:
            result = p4.Trade(q,entry/4,end,(entry+side*price)/4,why,
                              price*unit-cost,peak*unit,low*unit,within*unit,stop,gap)
            return Fill(d.day,setup,start,side,result,tie)
    raise ValueError('Missing exit')


def extra(d, name, stress=0, target_first=False, delay=0):
    if name == 'Base':
        return []
    group, plan = name.split('.')
    wait = net = losses = 0
    fills = []
    for sig in queue(d,group):
        if sig.minute >= d.first or len(fills) >= 3 or net >= 250 or losses >= 2:
            break
        if sig.minute < wait:
            continue
        if sig.minute+delay >= d.first:
            break
        late = sig._replace(minute=sig.minute+delay)
        fill = execute(d,late,EXITS[plan],stress,target_first)
        fills.append(fill)
        wait = fill.trade.End+5
        net += fill.trade.Net
        losses += fill.trade.Net < 0
    return fills


def baseline(slots, stress=0):
    rows = p4.run(slots,BASE,adverse=stress)
    out = defaultdict(list)
    for s,t in zip(slots,rows):
        if t.Qty:
            out[s.day].append(Fill(s.day,s.setup,s.minute,1,t,False))
    m = p4.metrics(rows)
    if (m['Trades'],m['Net'],m['OpenDD']) != [(384,46429.25,4387.25),(384,40671.75,4569.25)][stress]:
        raise ValueError('Incorrect baseline')
    return out


class Journal:
    def __init__(self, days, base, name, stress=0, target_first=False, delay=0):
        self.base = base
        self.adds = {d.day:extra(d,name,stress,target_first,delay) for d in days}
        self.book = {d.day:self.adds[d.day]+base.get(d.day,[]) for d in days}
        for batch in self.book.values():
            if any(i.trade.End > j.minute for i,j in zip(batch,batch[1:])):
                raise ValueError('Overlapping positions')

    def path(self, days):
        fills = [t for d in days for t in self.book[d.day]]
        ts = [f.trade for f in fills]
        return ts, p4.ledger(fills,ts)

    def compare(self, days):
        import numpy as np
        f = [t for d in days for t in self.adds[d.day]]
        adds = [t.trade for t in f]
        ts, ds = self.path(days)
        b = [t.trade for d in days for t in self.base.get(d.day,[])]
        info = p4.metrics(ts)
        if info['Net'] != sum(t.Net for t in b)+sum(t.Net for t in adds):
            raise ValueError('Incorrect attribution')
        before = np.array([sum(t.trade.Net for t in self.base.get(d.day,[])) for d in days])
        inc = np.array([sum(t.trade.Net for t in self.adds[d.day]) for d in days])
        by_expiry = Counter()
        years = Counter()
        for i,d in enumerate(days):
            by_expiry[d.contract] += inc[i]
            years[d.day.year] += inc[i]
        qual = before+inc >= 250
        gained = qual & (before < 250)
        lost = ~qual & (before >= 250)
        empty = np.array([not self.base.get(d.day) for d in days])
        all_net = [t.Net for t in adds]
        complete_months = Counter()
        for i,d in enumerate(days):
            ym = str(d.day)[:7]
            if '2023-09' < ym < '2026-11':
                complete_months[ym] += int(qual[i])
        plus = Counter(d.contract for d in days if self.adds[d.day])
        gross = sum((t.Exit-t.Entry)*s.side*t.Qty*5 for s,t in zip(f,adds))
        return dict(Trades=info['Trades'], Net=info['Net'], OpenDD=info['OpenDD'],
                    ClosedDD=info['ClosedDD'], Entries=len(f), Days=len(ds),
                    NewDays=len(ds)-sum(~empty), Added=sum(all_net), Gross=gross,
                    Cost=gross-sum(all_net), IdleNet=inc[empty].sum(), SharedNet=inc[~empty].sum(),
                    AddDD=p4.metrics(adds)['OpenDD'], Wins=sum(v>0 for v in all_net),
                    Qual=int(qual.sum()), NewQual=int(gained.sum()), Lost=int(lost.sum()),
                    IdleQual=int((gained & empty).sum()), Lift=int(gained.sum()-lost.sum()),
                    Months5=sum(q>=5 for q in complete_months.values()),
                    MedianQ=np.median(list(complete_months.values())),
                    ExpPos=sum(v>0 for v in by_expiry.values()),
                    ExpActive=len(plus), MinAddedDays=min(plus[k] for k in by_expiry),
                    ExpGreen=sum(sum(t.trade.Net for d in days if d.contract==k for t in self.book[d.day])>0
                                 for k in by_expiry),
                    Minus5=sum(sorted(all_net,reverse=True)[5:]), Ties=sum(t.tie for t in f),
                    Yields=sum(t.Reason=='Yield' for t in adds), FirstBarWins=sum(
                        t.Net>0 and t.End<=e.minute+1 for e,t in zip(f,adds)),
                    Targets=sum(t.Reason=='Target' for t in adds),
                    Stops=sum(t.Reason=='Stop' for t in adds),
                    **{f'Inc{y}':years[y] for y in range(2023,2027)})

    def funded(self, days, stress, name):
        daily = self.path(days)[1]
        calendar = [d.day for d in days]
        starts = p4.starts(calendar,365)
        extend = p4.starts(calendar,150)[len(starts):]
        assert len(starts)==26 and len(extend)==7
        ceiling = sum(p4.ceiling(daily,d)[1] for d in starts)
        totals, history = [], []
        for mode in ('pace','max','reserve','hold'):
            rows = [p4.funded(daily,s,365,150,mode) for s in starts]
            short = [p4.funded(daily,s,150,150,mode) for s in extend]
            metrics = p4.payout_summary(rows)
            if metrics['Each'] > ceiling:
                raise ValueError('Inconsistent qualifying-day upper bound')
            totals.append(dict(Case=name,Stress=stress,Mode=mode,Ceiling=ceiling,**metrics,
                               Each33=sum(t['Each'] for t in rows+short)))
            for r in rows:
                history.append(dict(Case=name,Stress=stress,Mode=mode,**r))
        return totals, history


def records(journal, days, name, stress):
    rows = []
    for d in days:
        for f in journal.adds[d.day]:
            rows.append(dict(Case=name,Stress=stress,Date=d.day,Contract=d.contract,
                             Setup=f.setup,Side=f.side,Signal=f.minute,Idle=d.first==999,
                             Tie=f.tie,**f.trade._asdict()))
    return rows


def nominate(days, fixed):
    """Only score dates before 2025. Ranking does not use subsequent P&L."""
    train = [d for d in days if d.day.year < 2025]
    score = []
    for name in universe()[1:]:
        normal = Journal(train,fixed[0],name).compare(train)
        stress = Journal(train,fixed[1],name,stress=1).compare(train)
        passes = (normal['NewDays'] >= 30 and stress['Added'] > 0 and
                  normal['Inc2024'] > 0 and normal['ExpPos'] > len({d.contract for d in train})/2
                  and normal['Lift'] > 0)
        score.append(dict(Case=name,Pass=passes,StressAdded=stress['Added'],**normal))
    ok = [r for r in score if r['Pass']]
    choice = min(ok,key=lambda r:(-r['Lift'],-r['StressAdded'],r['Case']))['Case'] if ok else 'Base'
    return choice,score


def uncertainty(increments, repeats=5000, width=20, seed=51216):
    """Simultaneous, centered moving-block bounds for total incremental net."""
    import numpy as np
    matrix = np.asarray(increments,dtype=float).T
    n = matrix.shape[0]
    rng = np.random.default_rng(seed)
    running = np.vstack([np.zeros(matrix.shape[1]),np.cumsum(np.vstack([matrix,matrix[:width]]),axis=0)])
    sample = np.zeros((repeats,matrix.shape[1]))
    for i in range(0,n,width):
        ix = rng.integers(0,n,size=repeats)
        sample += running[ix+min(width,n-i)]-running[ix]
    actual = matrix.sum(axis=0)
    se = sample.std(axis=0,ddof=1)
    standardized = (sample-actual)/np.where(se==0,1,se)
    multiplier = np.quantile(abs(standardized).max(axis=1),.95)
    low,high = np.quantile(sample,[.025,.975],axis=0)
    return [dict(BlockLow=round(a,2),BlockHigh=round(b,2),
                 FamilyLow=round(val-multiplier*sd,2),FamilyHigh=round(val+multiplier*sd,2))
            for a,b,val,sd in zip(low,high,actual,se)]


def monthly(calendar, daily, start, reserve):
    """Optional fixed 30-day bins. Permit one request per bin on any complete date."""
    from datetime import timedelta
    import bisect
    floor = -4500
    equity = count = profit = 0
    last = start
    paid = []
    bins = set()
    status = 'open'
    end = start+timedelta(days=364)
    for d in calendar[bisect.bisect_left(calendar,start):bisect.bisect_right(calendar,end)]:
        net, low, activity = daily.get(d,(0,0,False))
        if (d-last).days > 30:
            status = 'inactive'
            break
        if activity:
            last = d
        if equity+low <= floor:
            status = 'breach'
            break
        equity += net
        profit += net
        count += net >= 250
        floor = max(floor,min(100,equity-4500))
        period = (d-start).days//30
        if (period < 2 or period in bins or count < 5 or profit < 1 or
                equity/2 < 1112 or equity-1112 < 100+reserve):
            continue
        equity -= 1112
        floor = 100
        count = profit = 0
        bins.add(period)
        paid.append(d)
        if len(paid)==5:
            status = 'five'
            break
    return dict(Start=start,Reserve=reserve,Each={2,3,4} <= bins,
                Status=status,Requests=len(paid),Cash=len(paid)*10008/10,
                Dates='|'.join(map(str,paid)))


def benchmark(days, output):
    """Context check. Randomly retain the same number of 09:45 shorts per expiry.
    This is a retrospective comparator. No matching on subsequent trading activity.
    """
    import numpy as np
    pool = defaultdict(list)
    trial = defaultdict(list)
    for d in days:
        if d.b[571][0] <= max(v[1] for t,v in d.b.items() if t<=d.cut):
            continue
        x = extra(d,'ShortSA.B18')
        if x:
            trial[d.contract].append(x[0].trade.Net)
        if d.first > 585:
            t = execute(d,Signal(585,'Control',-1),PLANS['B18'])
            pool[d.contract].append(t.trade.Net)
    rng = np.random.default_rng(5112)
    sums = np.zeros(5000)
    for contract,raw in pool.items():
        count = len(trial[contract])
        if len(raw)<count:
            raise ValueError('Insufficient control opportunities')
        chosen = rng.random((len(sums),len(raw))).argsort(axis=1)[:,:count]
        sums += np.asarray(raw)[chosen].sum(axis=1)
    observed = sum(map(sum,trial.values()))
    diag = dict(Signals=sum(map(len,trial.values())),Net=observed,Pool=sum(map(len,pool.values())),
                PoolNet=sum(map(sum,pool.values())),Median=np.median(sums),
                Low=np.quantile(sums,.025),High=np.quantile(sums,.975),
                AsHigh=int(sum(sums>=observed)),Draws=len(sums))
    p4.write(output/'context.csv',[diag])


def diagnostics(days,fixed,output):
    """Report a few follow-up risks without choosing new signal thresholds."""
    calendar = [d.day for d in days]
    starts = p4.starts(calendar,365)
    comparison,details,monthly_rows,windows,bootstrap = [],[],[],[],[]
    for case in ('Base','ShortS.B18','ShortSA.B18','ShortSA.B3','ShortSAW.B18'):
        for stress in (0,1):
            j = Journal(days,fixed[stress],case,stress)
            lookup = {d:(n,l,a) for d,n,l,a in j.path(days)[1]}
            for start in starts:
                for reserve in (0,2000):
                    monthly_rows.append(dict(Case=case,Stress=stress,
                                             **monthly(calendar,lookup,start,reserve)))
                group = [d for d in days if 0 <= (d.day-start).days < 365]
                trade_set,_ = j.path(group)
                windows.append(dict(Case=case,Stress=stress,Start=start,**p4.metrics(trade_set)))
            if stress:
                continue
            records = [f for d in days for f in j.book[d.day]]
            bootstrap.append(dict(Case=case,**p4.block_test(records,[f.trade for f in records],calendar)))
            for d in days:
                rows = j.book[d.day]
                before = sum(x.trade.Net for x in fixed[0].get(d.day,[]))
                inc = sum(x.trade.Net for x in j.adds[d.day])
                details.append(dict(Case=case,Date=d.day,Contract=d.contract,Trades=len(rows),
                                    CoreNet=before,Added=inc,Total=before+inc,
                                    Qualify=before+inc>=250))
                for t in rows:
                    comparison.append(dict(Case=case,Date=d.day,Contract=d.contract,
                                           Signal=t.minute,Setup=t.setup,Side=t.side,**t.trade._asdict()))
    for key,rows in [('calendar_requests',monthly_rows),('rolling',windows),('combined',comparison),
                     ('daily',details),('resamples',bootstrap)]:
        p4.write(output/(key+'.csv'),rows)


def run(reference, ats, output):
    days,slots = load(reference,ats)
    fixed = [baseline(slots,i) for i in range(2)]
    choice,train = nominate(days,fixed)
    output.mkdir(parents=True,exist_ok=False)
    p4.write(output/'development.csv',train)
    print(f'Prior to 2025 nominated {choice}',flush=True)
    by_contract = defaultdict(list)
    for d in days:
        by_contract[d.contract].append(d)
    clean = [d for d in days if not d.review]
    phases = {'Development':[d for d in days if d.day.year<2025],
              '2025':[d for d in days if d.day.year==2025],
              '2026 part':[d for d in days if d.day.year==2026],
              'Later':[d for d in days if d.day.year>=2025],
              'Clean':clean}
    results,contracts,parts,pay,hist,added,changes = [],[],[],[],[],[],[]
    span = ((days[-1].day-days[0].day).days+1)/365.25
    for name in universe()+exploratory():
        primary = Journal(days,fixed[0],name)
        stress = Journal(days,fixed[1],name,stress=1)
        other = Journal(days,fixed[0],name,target_first=True)
        delayed = Journal(days,fixed[0],name,delay=1).compare(days)
        n = primary.compare(days)
        s = stress.compare(days)
        sensitivity = other.compare(days)
        changes.append([sum(v.trade.Net for v in primary.adds[d.day]) for d in days])
        if name not in BASKETS:
            if n['Added']-s['Added'] != sum(2.5*t.trade.Qty for d in days for t in primary.adds[d.day]):
                raise ValueError('Incorrect stress cost')
        pf = {}
        for i,book in enumerate((primary,stress)):
            totals,h = book.funded(days,i,name)
            pay += totals
            hist += h
            added += records(book,days,name,i)
            pref = 'Stress' if i else ''
            p = totals[0]
            pf.update({pref+'Pace'+field:p[field] for field in ('Each','Breaches','Fifth','Each33')})
            pf[pref+'Ceiling'] = p['Ceiling']
        for k,subset in list(by_contract.items())+list(phases.items()):
            a = primary.compare(subset)
            b = stress.compare(subset)
            row = dict(Case=name,Period=k,Sessions=len(subset),**a,StressAdded=b['Added'],
                       StressDD=b['OpenDD'],StressNet=b['Net'],StressQual=b['Qual'])
            (contracts if k in by_contract else parts).append(row)
        pre,after = parts[-5],parts[-2]
        row = dict(Case=name,Study='Follow-up' if name in exploratory() else 'Primary',
                   Nominated=name==choice,Delayed=delayed['Added'],DelayedDD=delayed['OpenDD'],
                   **n,Annual=round(n['Net']/span,2),
                   StressAdded=s['Added'],StressNet=s['Net'],StressDD=s['OpenDD'],
                   StressAnnual=round(s['Net']/span,2), StressLift=s['Lift'],
                   TargetFirst=sensitivity['Added'],TargetFirstDD=sensitivity['OpenDD'],
                   CleanAdded=parts[-1]['Added'],LaterAdded=after['Added'],
                   LaterStress=after['StressAdded'],DevAdded=pre['Added'],**pf)
        row['Advance'] = (s['Added']>0 and min(n['Inc2024'],n['Inc2025'],n['Inc2026'])>0 and
                          n['ExpPos']>=8 and n['Minus5']>0 and n['Lift']>0 and
                          row['PaceEach']>3 and row['PaceBreaches']<=11 and
                          max(n['OpenDD'],s['OpenDD'])<=5000)
        results.append(row)
    for row,ci in zip(results,uncertainty(changes)):
        row.update(ci)
    p4.write(output/'comparison.csv',results)
    p4.write(output/'contracts.csv',contracts)
    p4.write(output/'periods.csv',parts)
    p4.write(output/'funded.csv',pay)
    p4.write(output/'histories.csv',hist)
    p4.write(output/'extras.csv',added)
    diagnostics(days,fixed,output)
    benchmark(days,output)
    print(f'Compared {len(results)-1} add-ons over {len(days)} complete sessions')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference',type=Path)
    parser.add_argument('ats',type=Path)
    parser.add_argument('output',type=Path)
    args = parser.parse_args()
    run(args.reference,args.ats,args.output)
