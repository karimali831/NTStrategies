"""Phase 4, research only. Run with Python 3.10+ and the private frozen v1 files.

    python structural_phase4.py path/to/structural_v1 fresh_output_directory

Outputs CSVs. No orders, platform dependencies, external services or price downloads.
All features are available by signal time. Entry and exit changes never release a slot.
"""
import argparse
import csv
import gzip
import math
from collections import Counter, defaultdict
from dataclasses import dataclass, asdict
from datetime import date, timedelta
from itertools import groupby, product
from pathlib import Path
from statistics import median
from typing import NamedTuple


def read(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def write(path, rows):
    with path.open('x', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


@dataclass(frozen=True)
class Rule:
    size: str  # ES, M<n> fixed micros, V<n> minute, O<n> overnight, R<budget>
    stop: str = ''  # P points or T x mean true range
    exit: str = ''  # B entry, C entry + fees, F flat, S stalled, L trail
    daily: str = ''  # A active, D closed, Loss first losing trade

    @property
    def key(self):
        return '-'.join(x for x in (self.size, self.stop, self.exit, self.daily) if x)


def menu():
    controls = [Rule('ES')] + [Rule(f'M{i}') for i in range(1, 11)]
    items = list(controls)
    for unit in ('ES', 'M5'):
        for pts in (5, 10, 15, 20, 25, 30, 40):
            items.append(Rule(unit, stop=f'P{pts}'))
        for times in (3, 5, 8, 10):
            items.append(Rule(unit, stop=f'T{times}'))
        for code, values in [('B', (10, 20, 40, 60)), ('C', (10, 20, 40, 60)),
                             ('F', (10, 20, 30)), ('S', (10, 20, 30)), ('L', (2, 3))]:
            items.extend(Rule(unit, exit=code+str(n)) for n in values)
        items += [Rule(unit, daily='Loss')]
        items.extend(Rule(unit, daily=c+str(n)) for c in ('A', 'D')
                     for n in (500, 750, 1000, 1500, 2000))
    items.extend(Rule(f'{s}{n}') for s in ('V', 'O') for n in (3, 5, 7, 10))
    items.extend(Rule(f'R{n}', stop=f'T{multiple}') for n in (250, 500, 750, 1000)
                 for multiple in (5, 8))
    items.extend(Rule(s+str(n), h, x, a) for s, n, h, x, a in product(
        ('M', 'V'), (3, 5, 7, 10), ('', 'P15', 'T5', 'T8'),
        ('', 'B40', 'F20', 'L3'), ('', 'A750', 'A1500')))
    return list(dict.fromkeys(items))


def followup():
    """Post-hoc combinations only. Exclude duplicates and keep out of time selection."""
    tried = set(menu())
    rules = []
    for qty, initial, trail, limit in product(range(11), ('', 'P40'),
                                               ('', 'L2', 'L3'), (0, 30, 40)):
        unit = f'M{qty}' if qty else 'ES'
        daily = 'D'+str(limit*5*(qty or 10)) if limit else ''
        v = Rule(unit, initial, trail, daily)
        if v not in tried:
            rules.append(v)
    return rules


class Slot(NamedTuple):
    id: int
    day: date
    contract: str
    setup: str
    minute: int
    entry: float
    tr: int  # sum of 30 completed true ranges in ticks
    overnight: int  # ticks
    bars: list  # OHLC, tick displacements from the original entry


def load(path):
    cal = read(path/'calendar.csv')
    source = read(path/'expected.csv')
    complete = {(r['Date'], r['Contract']) for r in cal if r['Status'] == 'Complete'}
    if (len(cal), len(complete), len(source)) != (766, 761, 388):
        raise ValueError('Expected the 766-session v1 fixture')
    todo = defaultdict(list)
    for i, row in enumerate(source, 1):
        key = row['Date'], row['Contract']
        if key not in complete:
            raise ValueError('Signal in an excluded session')
        todo[key].append((i, row))
    slots = []
    with gzip.open(path/'bars.csv.gz', 'rt', encoding='ascii') as stream:
        for block in stream.read().split('#')[1:]:
            header, *lines = block.strip().splitlines()
            contract, ds, *_ = header.split('|')
            jobs = todo.pop((ds, contract), [])
            if not jobs:
                continue
            b = {}
            for line in lines:
                t, *parts = line.split(',')
                values = [float(p)*4 for p in parts]
                if len(values) != 4 or any(v != int(v) for v in values):
                    raise ValueError('Invalid tick price')
                b[int(t)] = tuple(map(int, values))
            on = [v for k, v in b.items() if k <= 570]
            width = max(x[1] for x in on) - min(x[2] for x in on)
            for i, row in jobs:
                signal = int(row['Minute'])
                tr = sum(max(b[t][1], b[t-1][3]) - min(b[t][2], b[t-1][3])
                         for t in range(signal-29, signal+1))
                e = b[signal+1][0]
                bars = [tuple(p-e for p in b[t]) for t in range(signal+1, signal+61)]
                if min(tr, width) <= 0 or i != len(slots)+1:
                    raise ValueError('Invalid volatility or position ordering')
                slots.append(Slot(i, date.fromisoformat(ds), contract, row['Setup'],
                                  signal, e/4, tr, width, bars))
    if todo or any(a.day > b.day or (a.day == b.day and a.minute+60 > b.minute)
                   for a, b in zip(slots, slots[1:])):
        raise ValueError('Missing or overlapping windows')
    return slots, source, sorted(date.fromisoformat(d) for d, _ in complete)


def parameters(s, rule):
    dist = 0
    if rule.stop:
        n = int(rule.stop[1:])
        dist = n*4 if rule.stop[0] == 'P' else (n*s.tr+29)//30
    if rule.size == 'ES':
        return 1, 12.5, 30, dist
    kind, n = rule.size[0], int(rule.size[1:])
    if kind == 'M':
        q = n
    elif kind == 'V':
        q = math.floor(n*12*30/s.tr + .5)
    elif kind == 'O':
        q = math.floor(n*160/s.overnight + .5)
    elif kind == 'R' and dist:
        q = int(n//(dist*1.25+4))
    else:
        raise ValueError('Unknown sizing rule')
    # Research floor of 1 micro preserves the schedule. R is a target, not a hard cap.
    q = max(1, min(10, q))
    return q, q*1.25, q*4, dist


class Trade(NamedTuple):
    Qty: int
    Entry: float
    End: int
    Exit: float
    Reason: str
    Net: float
    High: float
    Low: float
    Within: float
    StopTicks: int
    Gap: bool


SKIP = Trade(0, 0, 0, 0, 'Skip', 0, 0, 0, 0, 0, False)


def trade(s, rule, day_net=0, adverse=0, low_first=False):
    """The prior bar's stop is active. Positive adverse adds ticks on EACH side."""
    q, tick, cost, dist = parameters(s, rule)
    tag = 'Initial'
    if rule.daily.startswith('A'):
        room = math.floor((int(rule.daily[1:])+day_net-cost)/tick)
        if room <= 0:
            return SKIP
        if not dist or room <= dist:
            dist, tag = room, 'Daily'
    stop = -dist if dist else -10**9
    peak = low = within = 0
    x = rule.exit
    action, n = (x[0], int(x[1:])) if x else ('', 0)
    late = False
    for j, bar in enumerate(s.bars, 1):
        o, h, l, c = bar
        if adverse:
            o -= adverse
            h -= adverse
            l -= adverse
            c -= adverse
        gap = o <= stop
        hit = gap or (not late and l <= stop)
        at_open = gap or late
        mark = o if at_open else stop if hit else c
        if low_first:
            # Open-low-high-close alternative. Never count a high after a stop.
            peak = max(peak, o)
            low_mark = mark if hit or late else l
            within = max(within, peak-low_mark)
            if not hit and not late:
                peak = max(peak, h)
                within = max(within, peak-c)
        else:
            peak = max(peak, o if at_open else h)
            low_mark = mark if hit or late else l
            within = max(within, peak-low_mark)
        low = min(low, low_mark)
        if hit or late or j == 60:
            reason = tag if hit else 'Early' if late else '60m'
            fill = mark-adverse
            entry = s.entry + adverse/4
            return Trade(q, entry, s.minute+j-int(at_open), entry+fill/4,
                         reason, fill*tick-cost, peak*tick, min(low, fill)*tick,
                         max(within, peak-fill)*tick, dist, gap)
        if action in ('B', 'C') and peak >= n:
            line = 0 if action == 'B' else math.ceil(cost/tick)
            if line > stop:
                stop, tag = line, 'BE'
        if peak >= 80:
            line = (peak*n)//(n+1) if action == 'L' else peak//2
            if line > stop:
                stop, tag = line, 'Trail'
        late = j == n and ((action == 'F' and c <= 0) or (action == 'S' and peak < 20))
    raise ValueError('Incomplete position window')


def run(slots, rule, adverse=0, low_first=False):
    result = []
    prev = None
    for s in slots:
        if s.day != prev:
            net, locked, prev = 0, False, s.day
        t = SKIP if locked else trade(s, rule, net, adverse, low_first)
        result.append(t)
        net += t.Net
        if rule.daily == 'Loss':
            locked = locked or t.Net < 0
        elif rule.daily:
            locked = locked or t.Reason == 'Daily' or net <= -int(rule.daily[1:])
    return result


def check_baseline(trades, source):
    if len(trades) != len(source):
        raise ValueError('Trade count discrepancy')
    for t, r in zip(trades, source):
        reason = ('Open through' if t.Gap else 'Stop') if t.Reason == 'Trail' else t.Reason
        fields = {k: getattr(t, k) for k in ('Entry','Exit','Net','High','Low','Within')}
        fields['ExitMinute'] = t.End
        if any(float(r[k]) != v for k, v in fields.items()) or r['Reason'] != reason:
            raise ValueError(f'Inconsistent baseline on {r["Date"]} {r["Minute"]}')


def metrics(trades):
    eq = peak = cp = dd = closed = 0
    trough = start = peak_i = -1
    count = wins = 0
    for i, t in enumerate(trades):
        if not t.Qty:
            continue
        count += 1
        wins += t.Net > 0
        if peak-eq-t.Low > dd:
            dd, start, trough = peak-eq-t.Low, peak_i, i
        if t.Within > dd:
            dd, start, trough = t.Within, i, i
        if eq+t.High > peak:
            peak, peak_i = eq+t.High, i
        eq += t.Net
        if peak-eq > dd:
            dd, start, trough = peak-eq, peak_i, i
        cp = max(cp, eq)
        closed = max(closed, cp-eq)
    return dict(Trades=count, Wins=wins, Net=eq, OpenDD=dd, ClosedDD=closed,
                PeakID=start+1, TroughID=trough+1)


def ledger(slots, trades):
    days = []
    for d, rows in groupby(zip(slots, trades), key=lambda z: z[0].day):
        net = lo = 0
        active = False
        for s, t in rows:
            lo = min(lo, net+t.Low, net+t.Net)
            net += t.Net
            active = active or abs(t.Net) >= 1
        days.append((d, net, lo, active))
    return days


def starts(calendar, horizon):
    firsts = [next(g) for key, g in groupby(calendar, lambda v: (v.year, v.month))]
    return [d for d in firsts[1:] if d+timedelta(days=horizon-1) <= calendar[-1]]


def funded(days, start, horizon=365, plan=150, mode='max'):
    """Scenario only. Relative balance. No evaluation, optional DLL, delays or resets."""
    room, required, cap = {150:(4500,250,3000), 50:(2000,150,2000)}[plan]
    bal = cycle = q = 0
    floor = -room
    last = start
    status = 'open'
    pays = []
    end = start+timedelta(days=horizon-1)
    for d, net, lo, active in days:
        if d < start:
            continue
        if d > end:
            break
        if (d-last).days > 30:
            status = 'inactive'
            break
        if active:
            last = d
        if bal+lo <= floor:
            status = 'breach'
            break
        bal += net
        cycle += net
        q += net >= required
        floor = max(floor, min(100, bal-room))
        if mode == 'hold' or q < 5 or cycle < 1:
            continue
        amount = math.floor(min(cap, bal/2))
        if mode == 'reserve':
            amount = math.floor(min(amount, bal-2100))
        if mode == 'pace':
            if (d-start).days < 60 or (pays and (d-pays[-1][0]).days < 30) or amount < 1112:
                continue
            amount = 1112
        if amount >= 500:
            bal -= amount
            floor = 100
            pays.append((d, amount))
            cycle = q = 0
            if len(pays) == 5:
                status = 'five'
                break
    if status == 'open' and (end-last).days > 30:
        status = 'inactive'
    cash = [0]*5
    for pd, amount in pays:
        j = (pd-start).days//30
        if j < 5:
            cash[j] += amount*9  # tenths of a dollar
    return dict(Start=start, Status=status, FirstLag=(pays[0][0]-start).days if pays else None,
                Requests=len(pays), Cash=sum(a*9 for _, a in pays)/10,
                Paid60=sum(cash[:2])/10, Paid90=cash[2]/10, Paid120=cash[3]/10,
                Paid150=cash[4]/10, Combined=sum(cash[2:])/10, Each=min(cash[2:]) >= 10000,
                Schedule='|'.join(f'{d}={n}' for d, n in pays))


def ceiling(days, start, plan=150):
    """Optimistic post-warmup feasibility with unrestricted balance and no breaches.
    Defer earlier requests. Redeem at the earliest qualifying day in each 30-day bin.
    """
    required = 250 if plan == 150 else 150
    total = q = count = 0
    # Give the upper bound every advantage. A bank of five days may be used
    # just before the first session in the target period, even on a holiday.
    net_by_day = {(d-start).days: net for d, net, *_ in days if 0 <= (d-start).days < 150}
    for j in range(150):
        if j//30 == 2+count and q >= 5:
            count += 1
            q = 0
        if net_by_day.get(j, 0) >= required:
            q += 1
            total += 1
        if j//30 == 2+count and q >= 5:
            count += 1
            q = 0
    return total, count == 3


def payout_summary(results):
    lag = [v['FirstLag'] for v in results if v['FirstLag'] is not None]
    return dict(Starts=len(results), Any60=sum(v['Paid60'] > 0 for v in results),
                K60=sum(v['Paid60'] >= 1000 for v in results),
                ThreeK=sum(v['Combined'] >= 3000 for v in results),
                Each=sum(v['Each'] for v in results),
                Breaches=sum(v['Status'] == 'breach' for v in results),
                Fifth=sum(v['Status'] == 'five' for v in results),
                Ever=len(lag), MedianLag=median(lag) if lag else None,
                MedianCash=median(v['Cash'] for v in results))


def intervals(slots, attr):
    result = {}
    for k, it in groupby(range(len(slots)), lambda i: attr(slots[i])):
        if k in result:
            raise ValueError('Unexpected discontinuous period')
        indices = list(it)
        result[k] = slice(indices[0], indices[-1]+1)
    return result


def min_coverage(trades, by_expiry):
    return min(sum(t.Qty > 0 for t in trades[b])/len(trades[b])
               for b in by_expiry.values() if trades[b])


def forward(slots, data, by_year):
    rows = []
    for cap in (2000, 5000):
        combined = []
        for y in (2025, 2026):
            test = by_year[y]
            groups = intervals(slots[:test.start], lambda s: s.contract)
            scored = {}
            for name, ts in data.items():
                train = ts[:test.start]
                if min_coverage(train, groups) >= .95:
                    m = metrics(train)
                    scored[name] = m
            ok = [name for name, m in scored.items() if m['OpenDD'] <= cap]
            if ok:
                choice = min(ok, key=lambda name: (-scored[name]['Net'], scored[name]['OpenDD'], name))
            else:
                choice = min(scored, key=lambda name: (scored[name]['OpenDD'], -scored[name]['Net'], name))
            tr = scored[choice]
            combined += data[choice][test]
            rows.append(dict(Cap=cap, Year=y, Rule=choice, Eligible=len(ok), TrainNet=tr['Net'],
                             TrainDD=tr['OpenDD'], **metrics(data[choice][test])))
        rows.append(dict(Cap=cap, Year='Both', Rule='Switch', Eligible='', TrainNet='', TrainDD='',
                         **metrics(combined)))
    return rows


def block_test(slots, trades, calendar, repeats=5000, width=20, length=252, seed=20261216):
    """Contiguous resampled sessions, including complete days with no activity."""
    import random
    rng = random.Random(seed)
    by_day = defaultdict(list)
    for s, t in zip(slots, trades):
        by_day[s.day].append(t)
    sessions = [by_day[d] for d in calendar]
    results = []
    for _ in range(repeats):
        track = []
        for index in range(0, length, width):
            i = rng.randrange(len(sessions)-width+1)
            for block in sessions[i:i+min(width, length-index)]:
                track.extend(block)
        results.append(metrics(track))
    def quantile(key, p):
        return sorted(m[key] for m in results)[math.ceil(p*repeats)-1]
    return dict(Trials=repeats, Length=length, Width=width, Seed=seed,
                P10Net=quantile('Net', .1), MedianNet=quantile('Net', .5),
                MedianDD=quantile('OpenDD', .5), P90DD=quantile('OpenDD', .9),
                P95DD=quantile('OpenDD', .95),
                Over2=sum(m['OpenDD'] > 2000 for m in results),
                Over5=sum(m['OpenDD'] > 5000 for m in results),
                Both2=sum(m['Net'] >= 10000 and m['OpenDD'] <= 2000 for m in results),
                Both5=sum(m['Net'] >= 15000 and m['OpenDD'] <= 5000 for m in results))


def details(slots, cal, chosen, output):
    positions, histories, resamples = [], [], []
    for rule in chosen:
        for stress in (0, 1):
            rows = run(slots, rule, adverse=stress)
            for s, t in zip(slots, rows):
                positions.append(dict(Rule=rule.key, Stress=stress, ID=s.id, Day=s.day,
                                      Contract=s.contract, Setup=s.setup, SignalMinute=s.minute,
                                      Reference=s.entry, MeanTR=round(s.tr/120, 6),
                                      Overnight=s.overnight/4, **t._asdict()))
            days = ledger(slots, rows)
            for plan, mode in product((50, 150), ('max', 'reserve', 'pace', 'hold')):
                for start in starts(cal, 365):
                    histories.append(dict(Rule=rule.key, Stress=stress, Plan=plan, Mode=mode,
                                          **funded(days, start, 365, plan, mode)))
            if not stress:
                resamples.append(dict(Rule=rule.key, **block_test(slots, rows, cal)))
    write(output/'positions.csv', positions)
    write(output/'requests.csv', histories)
    write(output/'resamples.csv', resamples)


def study(path, output, detail=()):
    slots, source, cal = load(path)
    check_baseline(run(slots, Rule('ES')), source)
    primary = menu()
    all_rules = primary + followup()
    lookup = {r.key:r for r in all_rules}
    if len(lookup) != len(all_rules):
        raise ValueError('Duplicate rule key')
    if set(detail)-lookup.keys():
        raise ValueError('Unknown detail key')
    output.mkdir(parents=True, exist_ok=False)
    by_expiry = intervals(slots, lambda s: s.contract)
    by_year = intervals(slots, lambda s: s.day.year)
    windows = starts(cal, 365)
    extra = starts(cal, 150)
    full = [slice(next(i for i, s in enumerate(slots) if s.day >= d),
                  next((i for i, s in enumerate(slots) if (s.day-d).days >= 365), len(slots)))
            for d in windows]
    span = ((cal[-1]-cal[0]).days+1)/365.25
    stored = {}
    stats, splits, payout_rows, rolling = [], [], [], []
    for rule in all_rules:
        key = rule.key
        ts = run(slots, rule)
        if rule in primary:
            stored[key] = ts
        m = metrics(ts)
        alt = run(slots, rule, low_first=True)
        if any(x.Net != y.Net or x.End != y.End for x, y in zip(ts, alt)):
            raise ValueError('Inconsistent OHLC ordering')
        stress = run(slots, rule, adverse=1)
        sm = metrics(stress)
        exp = {c: metrics(ts[b]) for c, b in by_expiry.items()}
        splits.extend(dict(Rule=key, Contract=k, **v) for k, v in exp.items())
        years = {f'Y{y}': metrics(ts[b])['Net'] for y, b in by_year.items()}
        trial = metrics(ts[146:155])
        series = [metrics(ts[b]) for b in full]
        rolling.extend(dict(Rule=key, Start=d, **v) for d, v in zip(windows, series))
        stats.append(dict(Rule=key, Set='Primary' if rule in primary else 'Exploratory', **asdict(rule), **m, Pace=round(m['Net']/span, 2),
                          **years, StressNet=sm['Net'], StressPace=round(sm['Net']/span, 2),
                          StressDD=sm['OpenDD'], LowFirstDD=metrics(alt)['OpenDD'],
                          Coverage=round(min_coverage(ts, by_expiry), 6),
                          Green=sum(v['Net'] > 0 for v in exp.values()),
                          MinTrades=min(v['Trades'] for v in exp.values()),
                          MinExpiry=min(v['Net'] for v in exp.values()),
                          Win10=sum(v['Net'] >= 10000 and v['OpenDD'] <= 2000 for v in series),
                          Win15=sum(v['Net'] >= 15000 and v['OpenDD'] <= 5000 for v in series),
                          CNet=trial['Net'], CDD=trial['OpenDD'],
                          WorstTrade=min(t.Net for t in ts), MaxTrade=max(t.Net for t in ts),
                          MeanQty=round(sum(t.Qty for t in ts)/m['Trades'], 3),
                          **{k:sum(t.Reason == k for t in ts)
                             for k in ('Initial', 'BE', 'Early', 'Trail', 'Daily', 'Skip')}))
        ds = ledger(slots, ts)
        for plan in (150, 50):
            possible = [ceiling(ds, d, plan) for d in windows]
            for mode in ('max', 'reserve', 'pace'):
                res = [funded(ds, d, 365, plan, mode) for d in windows]
                later = [funded(ds, d, 150, plan, mode) for d in extra[len(windows):]]
                payout_rows.append(dict(Rule=key, Plan=plan, Mode=mode, **payout_summary(res),
                                        ExtendedEach=sum(r['Each'] for r in res+later),
                                        ExtendedN=len(extra), Fifteen=sum(n >= 15 for n, _ in possible),
                                        Ceiling=sum(ok for n, ok in possible)))
    write(output/'rules.csv', stats)
    write(output/'expiry.csv', splits)
    write(output/'rolling.csv', rolling)
    write(output/'funded.csv', payout_rows)
    write(output/'chronological.csv', forward(slots, stored, by_year))
    if detail:
        details(slots, cal, [lookup[k] for k in dict.fromkeys(detail)], output)
    print(f'Checked {len(slots)} positions and {len(stats)} rules. CSVs written in {output}.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--detail', nargs='+', default=[], help='Rule keys for audit CSVs')
    args = parser.parse_args()
    study(args.reference, args.output, args.detail)
