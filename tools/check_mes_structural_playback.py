"""Audit paired ES/MES Playback101 exports. No NinjaTrader dependency. Python 3.10+."""
import argparse
import csv
import math
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

MES = 'NinjexMesStructuralPlayback'
ES = 'NinjexEsStructuralPlayback'
SHORT = ('AH_F', 'OFF_F')
LONG = ('Asia high', 'Prior close')


def read(folder, table):
    with (folder / (table+'.csv')).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def time(s):
    return datetime.fromisoformat(s[:26])


def check(ok, message):
    if not ok:
        raise ValueError(message)


def lines(rows, action):
    return [a for a in rows if a['Action'] == action]


def marker(rows, action):
    hits = lines(rows, action)
    check(len(hits) == 1, 'Expected one '+action+' marker.')
    return hits[0]['Detail']


def equal(a, b, label):
    check(math.isclose(float(a), float(b), rel_tol=1e-10, abs_tol=1e-6), label)


def calendar(symbol):
    # One canonical list of omitted research dates. No benchmark data is read at runtime.
    source = (Path(__file__).resolve().parents[1] / 'src/Strategies/NinjexEsStructuralPortfolio/StructuralPhase6.cs')
    m = re.search(r'"'+re.escape(symbol[4:])+r' ((?:\d{8} )+\d{8})"', source.read_text(encoding='utf-8'))
    check(m, 'No Phase 5 dates for '+symbol)
    start, end, *omit = (datetime.strptime(v, '%Y%m%d').date() for v in m[1].split())
    return [d.isoformat() for i in range((end-start).days+1)
            if (d := start+timedelta(days=i)).weekday() < 5 and d not in omit]


def latest(path):
    if (path/'actions.csv').is_file():
        return path
    root = path/MES if (path/MES).is_dir() else path
    found = [p.parent for p in root.glob('*/MES_??-??/*/actions.csv')]
    check(found, 'No MES replay found. Use NinjexData or the specific MES run folder.')
    return max(found, key=lambda p: (p.name[:15], (p/'actions.csv').stat().st_mtime_ns))


def publisher(run, actions):
    uid = marker(actions, 'Publisher')
    check(re.fullmatch(r'\d{8}_\d{6}_[a-f0-9]{32}', uid), 'Invalid ES run ID')
    return run.parents[3]/ES/'PlaybackDates'/marker(actions, 'Contract')[1:].replace(' ', '_')/uid


def pair_check(source, actions, days, symbol):
    other = read(source, 'actions')
    check(source.name == marker(actions, 'Publisher') == marker(other, 'Publishing'), 'Different ES run')
    check(marker(other, 'Contract') == symbol[1:] and marker(other, 'Window') == 'PlaybackDates', 'ES expiry or window mismatch')
    check(other[-1]['Action'] == 'Published' and not read(source, 'fills') and not read(source, 'orders'),
          'ES publisher still active, incomplete or sent orders')
    check([a['TimeET'][:10] for a in lines(other, 'Session')] == days, 'ES and MES dates differ')
    check([(a['TimeET'], a['Detail'], float(a['Value'])) for a in lines(other, 'PublishedSignal')] ==
          [(a['TimeET'], a['Detail'], float(a['Value'])) for a in lines(actions, 'Signal')], 'ES/MES signal mismatch')
    check([(a['TimeET'], a['Detail']) for a in lines(other, 'Skipped')] ==
          [(a['TimeET'], a['Detail']) for a in lines(actions, 'Skipped')], 'ES/MES skipped dates differ')


def compare_proxy(events, native, mode, native_dd):
    """Use the union of accepted trades so a different daily lock cannot improve agreement."""
    from structural_phase4 import metrics

    included = [e for e in events if mode == 'Expanded' or e.side == 1]
    expected = {(f'{e.day:%Y%m%d}_{e.minute//60:02d}{e.minute%60:02d}', e.setup, e.trade.Qty): e.trade
                for e in included}
    actual = {(r['Key'], r['Setup'], int(r['Qty'])): r for r in native}
    check(len(expected) == len(included) and len(actual) == len(native), 'Duplicate comparison key')
    proxy = metrics([e.trade for e in included])
    daily = defaultdict(lambda: [0.0, 0.0])
    detail = []
    for key, setup, qty in sorted(expected.keys() | actual.keys()):
        item = (key, setup, qty)
        model, fill = expected.get(item), actual.get(item)
        paired = model is not None and fill is not None
        model_net = model.Net if model else 0
        native_net = float(fill['Net']) if fill else 0
        day = daily[key[:8]]
        day[0] += model_net
        day[1] += native_net
        entry_ticks = (float(fill['Entry']) - model.Entry) * 4 if paired else None
        exit_ticks = (float(fill['Exit']) - model.Exit) * 4 if paired else None
        reason = 'Time' if model and model.Reason == '60m' else model.Reason if model else ''
        detail.append(dict(
            Key=key, Setup=setup, Qty=qty, Status='Matched' if paired else 'ES only' if model else 'MES only',
            ESEntry=model.Entry if model else None, MESEntry=fill['Entry'] if fill else None,
            ESExit=model.Exit if model else None, MESExit=fill['Exit'] if fill else None,
            EntryTicks=entry_ticks, ExitTicks=exit_ticks,
            BothWithinOneTick=paired and max(abs(entry_ticks), abs(exit_ticks)) <= 1 + 1e-7,
            ESReason=reason, MESReason=fill['Reason'] if fill else '',
            ChangedExit=paired and reason != fill['Reason'],
            ESNet=model_net, MESNet=native_net, NetDelta=round(native_net-model_net, 2),
            ChangedWin=paired and (model_net > 0) != (native_net > 0)))
    matched = [r for r in detail if r['Status']=='Matched']
    return dict(
        rows=detail, matched=len(matched), within=sum(r['BothWithinOneTick'] for r in detail),
        exits=sum(r['ChangedExit'] for r in matched), wins=sum(r['ChangedWin'] for r in matched),
        days=[d for d, (a,b) in daily.items() if (a >= 250) != (b >= 250)],
        net_delta=round(sum(float(r['Net']) for r in native)-proxy['Net'], 2),
        dd_delta=round(native_dd-proxy['OpenDD'], 2),
        gross_error=sum(abs(r['NetDelta']) for r in detail))


def report_proxy(comparison, output=None):
    rows = comparison['rows']
    n = len(rows)
    rate = f"{comparison['within']}/{n} ({comparison['within']/n:.1%})" if n else 'no trades'
    print(f"ES proxy vs MES Playback101 | paired {comparison['matched']}/{n} | both prices within one tick {rate}")
    print(f"MES minus proxy | net {comparison['net_delta']:+,.2f} | open DD {comparison['dd_delta']:+,.2f} | "
          f"sum of absolute net differences {comparison['gross_error']:,.2f}")
    print(f"Changed exit reasons {comparison['exits']} | changed win status {comparison['wins']} | "
          f"changed $250 days {len(comparison['days'])}", *comparison['days'])
    for r in rows:
        if r['Status']!='Matched' or not r['BothWithinOneTick'] or r['ChangedExit'] or r['ChangedWin']:
            print('DIFFERENCE', r['Key'], r['Setup'], r['Status'], r['ESReason'], '->', r['MESReason'],
                  '| entry/exit ticks', r['EntryTicks'], r['ExitTicks'], '| net change', r['NetDelta'])
    if output and rows:
        from structural_phase4 import write
        write(output, rows)
        print('Trade comparison', output)
    print('Agreement covers this sample only. A log check can pass even when the price model differs.')


def validate(run, source=None, full=False, ledger=None, comparison=None):
    actions = read(run, 'actions')
    symbol = marker(actions, 'Contract')
    mode = marker(actions, 'Mode')
    check(re.fullmatch(r'MES (03|06|09|12)-\d\d', symbol) and mode in ('Expanded', 'Baseline'), 'Unknown contract or mode')
    check(marker(actions, 'Armed') == 'Playback101' and actions[-1]['Action']=='Finished' and
          not any(a['Action'] in ('Disabled', 'Fault', 'Partial', 'Incomplete') for a in actions),
          'Need one completed Playback101 run. Pause flat and disable MES first, then ES.')
    daily, native = read(run, 'sessions'), read(run, 'native')
    days = [d['Date'] for d in daily]
    check(days and days == sorted(set(days)) and [a['TimeET'][:10] for a in lines(actions, 'Session')] == days,
          'Missing, duplicated or unordered sessions')
    for d in daily:
        check(d['Contract']==symbol and d['Status']=='Complete' and int(d['MesMinutes'])==390, 'Incomplete MES day '+d['Date'])
    if full:
        check(marker(actions,'Calendar')=='Phase5', '--full requires Match Phase 5 dates')
        wanted = calendar(symbol)
        check(wanted == days, 'Study dates differ. Missing '+str(sorted(set(wanted)-set(days)))+
              ', extra '+str(sorted(set(days)-set(wanted))))
    source = source or publisher(run, actions)
    pair_check(source, actions, days, symbol)
    protected=bool(lines(actions,'Risk'))
    small=protected and marker(actions,'Risk')=='ProtectedSmall1'
    check(protected==bool(lines(read(source,'actions'),'Risk')), 'ES/MES risk versions differ')
    if protected:
        from review_structural_playback import reduced, size
        check(marker(actions,'Risk') in ('Protected1','ProtectedSmall1') and marker(read(source,'actions'),'Risk')=='Protected1',
              'Risk model mismatch')
        check(not ledger, 'The original Phase 5 ledger is not a protected execution benchmark')
        risk_bars=defaultdict(dict)
        for b in read(source,'rth'):
            risk_bars[b['Date']][int(b['Minute'])]=tuple(float(b[k])*4 for k in ('Open','High','Low','Close'))
        check([r['Key'] for r in native]==[a['Key'] for a in lines(actions,'InitialStop')],
              'Missing or duplicate protective instruction')
    fills, orders = read(run, 'fills'), read(run, 'orders')
    keys = [r['Key'] for r in native]
    check(keys == sorted(set(keys)) == [a['Key'] for a in lines(actions,'Submit')] and
          int(actions[-1]['Value']) == len(keys), 'Duplicate or unmatched entry request')
    check(len({f['ExecutionId'] for f in fills if f['ExecutionId']}) == len(fills), 'Missing or repeated execution ID')
    check({r['Key'] for r in fills} == set(keys), 'Unexpected or missing fills')
    records = defaultdict(list)
    terminals = {}
    for o in orders:
        check(o['State'] not in ('Unknown', 'Rejected') and o['Error']=='NoError', 'Order error '+o['Name'])
        parent = o['FromEntry'] or o['Name']
        records[parent].append(o)
        terminals[o['OrderId'], parent, o['Name']] = o
    check(all(o['State'] in ('Cancelled','Filled') for o in terminals.values()), 'Unresolved orders')
    executed=Counter()
    for f in fills:
        executed[f['OrderId'],f['Name']]+=int(f['Qty'])
    booked=Counter()
    for o in terminals.values():
        booked[o['OrderId'],o['Name']]+=int(o['Filled'])
    check(booked == executed, 'Order/fill size mismatch')
    check(set(records)=={('NX6S_' if r['Side']=='Short' else 'NX6L_')+r['Key'] for r in native}, 'Unexpected order owner')
    byday=defaultdict(list)
    net=dd=0.0
    for r in native:
        k=r['Key']
        t=time(r['SignalET'])
        short = r['Setup'] in SHORT
        qty=(2 if small else 4) if short else int(r['Qty']) if protected else 7
        if protected:
            check(1<=qty<=7,k+' unsafe quantity')
        check(r['Setup'] in LONG+SHORT and r['Side']==('Short' if short else 'Long') and int(r['Qty'])==qty,
              k+' side or size')
        check(t.strftime('%Y%m%d_%H%M')==k and t.date().isoformat() in days, k+' signal date')
        tag=('NX6S_' if short else 'NX6L_')+k
        if short:
            check(mode=='Expanded' and {o['Name'] for o in records[tag]} >= {'Stop loss','Profit target'}, k+' missing short bracket')
        if protected:
            ticks=48 if short else 128
            action=next(a for a in lines(actions,'InitialStop') if a['Key']==k)
            equal(action['Value'],ticks,k+' wrong initial distance')
            initial=float(r['Entry'])+ticks*(.25 if short else -.25)
            check(any(o['Name']=='Stop loss' and o['State'] in ('Accepted','Working','Filled')
                      and int(o['Qty'])==qty and abs(float(o['Stop'])-initial)<.25
                      for o in records[tag]), k+' missing initial protection at fill price and quantity')
            if short:
                check(any(o['Name']=='Profit target' and o['State'] in ('Accepted','Working','Filled')
                          and int(o['Qty'])==qty and abs(float(o['Limit'])-(float(r['Entry'])-18))<.25
                          for o in records[tag]), k+' wrong short target or quantity')
            check(r['Reason'] in (('Time','Stop','Target','Yield') if short else ('Initial','Trail','Through','Time')),
                  k+' unexpected exit reason')
        if r['Reason']=='Trail':
            check(any(o['Name']=='Stop loss' for o in records[tag]) and
                  any(a['Key']==k for a in lines(actions,'Protect')), k+' missing long trail')
        group=[f for f in fills if f['Key']==k]
        buys=[f for f in group if f['Name']==tag]
        sells=[f for f in group if f['Name']!=tag]
        check(buys and sells and buys+sells==group, k+' fill sequence')
        if protected:
            owner={'Initial':'Stop loss','Trail':'Stop loss','Stop':'Stop loss','Target':'Profit target'}.get(r['Reason'],'NX6X_'+k)
            check(all(f['Name']==owner for f in sells),k+' exit fill differs from risk reason')
            levels=[float(a['Value']) for a in lines(actions,'Protect') if a['Key']==k]
            ack={float(o['Stop']) for o in records[tag] if o['Name']=='Stop loss'
                 and o['State'] in ('Accepted','Working','Filled') and int(o['Qty'])==qty}
            check(levels==sorted(set(levels)) and all(v>float(r['Entry']) and v in ack for v in levels)
                  and not (levels and (short or r['Reason']=='Initial')),k+' invalid stop progression')
        for items, side, price in [(buys,'SellShort' if short else 'Buy','Entry'),(sells,'BuyToCover' if short else 'Sell','Exit')]:
            check(all(f['Side']==side and int(f['Qty'])>0 and float(f['Price'])>0 and
                      (f['OrderId'],tag,f['Name']) in terminals for f in items) and
                  sum(int(f['Qty']) for f in items)==qty, k+' unmatched '+price)
            equal(sum(int(f['Qty'])*float(f['Price']) for f in items)/qty,r[price],k+' average '+price)
        check(t <= time(buys[0]['TimeET'])==time(r['EntryET']) <= time(buys[-1]['TimeET']) < t+timedelta(minutes=1)
              and time(buys[-1]['TimeET'])<=time(sells[0]['TimeET'])<=time(sells[-1]['TimeET'])==time(r['ExitET'])
              < t+timedelta(minutes=56 if short else 61),k+' fill timing')
        gross=(float(r['Exit'])-float(r['Entry']))*qty*(-5 if short else 5)
        net+=gross-4*qty
        for key, n in [('Gross',gross),('Fees',4*qty),('Net',gross-4*qty),('CumulativeNet',net)]:
            equal(r[key],n,k+' '+key)
        check(float(r['MaxOpenDD'])>=dd and int(r['Marks'])>0,k+' missing Last marks or drawdown')
        dd=float(r['MaxOpenDD'])
        byday[t.date().isoformat()].append(r)
    check(all(time(a['ExitET'])<=time(b['EntryET']) for a,b in zip(native,native[1:])), 'Overlapping trades')
    check([a['Key'] for a in lines(actions,'Exit')]==[r['Key'] for r in native
          if r['Reason'] in ('Through','Time','Yield')], 'Missing or unexpected market exit request')
    signals=lines(actions,'Signal')
    check([s['Key'] for s in signals]==sorted({s['Key'] for s in signals}) and
          all(time(s['TimeET']).strftime('%Y%m%d_%H%M')==s['Key'] and s['TimeET'][:10] in days for s in signals),
          'Signals repeated, mistimed or outside sessions')
    expected, locks, omitted = [], [], []
    total=worst=0.0
    for d in daily:
        ds=d['Date']
        rows=byday[ds]
        actual={r['Key']:r for r in rows}
        core=budget=0.0
        seen=stopped=False
        for signal in (s for s in signals if s['TimeET'][:10]==ds):
            k, setup=signal['Key'],signal['Detail']
            if setup in SHORT:
                check(not seen, k+' priority violation')
                if mode=='Baseline':
                    omitted.append(k)
                    seen=True
                    continue
            else:
                if protected:
                    at=time(signal['TimeET'])
                    qty=size(reduced(risk_bars[ds],at.hour*60+at.minute),budget,stopped,small=small)
                else:
                    qty=0 if core<=-1400 else 7
                if not qty:
                    locks.append(k)
                    continue
                check(k in actual and int(actual[k]['Qty'])==qty,k+' missing or incorrectly sized core')
                core+=float(actual[k]['Net'])
                stopped=stopped or actual[k]['Reason']=='Initial'
            check(k in actual,k+' missing fill')
            budget+=float(actual[k]['Net'])
            seen=True
            expected.append((k,setup))
        pnl=sum(float(r['Net']) for r in rows)
        total+=pnl
        if rows:
            worst=float(rows[-1]['MaxOpenDD'])
        for field,n in [('DailyNet',pnl),('CoreNet',core),('CumulativeNet',total),('MaxOpenDD',worst),
                        ('Longs',sum(r['Side']=='Long' for r in rows)),('Shorts',sum(r['Side']=='Short' for r in rows))]:
            equal(d[field],n,ds+' '+field)
    check(expected==[(r['Key'],r['Setup']) for r in native] and locks==[a['Key'] for a in lines(actions,'DailyLock')] and
          omitted==[a['Key'] for a in lines(actions,'BaselineOnly')], 'Signals, daily lock or baseline exclusions differ')
    print(f'{symbol} | {mode} | {days[0]} to {days[-1]} | {len(days)} sessions | {len(native)} trades | '
          f'net after $4/micro {net:,.2f} | max open drawdown {dd:,.2f}')
    if ledger:
        with ledger.open(encoding='utf-8-sig',newline='') as f:
            reference={(r['Date'].replace('-','')+'_'+r['EntryET'].replace(':',''),r['Setup']):r for r in csv.DictReader(f)
                       if r['Date'] in days and r['ES_Signal_Contract']==symbol[1:] and (mode=='Expanded' or r['Direction']=='Long')}
        check(set(reference)==set(expected), 'Phase 5 identifiers differ. Missing '+str(sorted(set(reference)-set(expected)))+
              ', additional '+str(sorted(set(expected)-set(reference))))
        print('Phase 5 matching keys',len(reference),'| native minus modeled net',round(net-sum(float(r['Net']) for r in reference.values()),2))
    if (source / 'rth.csv').is_file():
        # Import here because the ES review also uses this module's log helpers.
        from review_structural_playback import review
        events = review(source, full, protected, mode=='Expanded',small=small)
        report_proxy(compare_proxy(events, native, mode, dd), comparison)
    else:
        check(not comparison, 'The paired ES run needs rth.csv for --comparison.')
        print('No paired ES rth.csv. Proxy agreement was not measured.')
    return len(native), net, dd


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('path',type=Path,help='NinjexData, MES parent or exact MES run directory')
    p.add_argument('--es',type=Path,help='ES publisher run directory if folders were moved')
    p.add_argument('--comparison',type=Path,help='new trade-by-trade ES vs MES CSV, no overwrite')
    p.add_argument('--ledger',type=Path,help='optional Phase 5 Trades CSV, used offline only')
    p.add_argument('--full',action='store_true',help='require every Phase 5 study day for this expiry')
    p.add_argument('--inspect',action='store_true',help='show progress without certifying a run')
    args=p.parse_args()
    try:
        run=latest(args.path)
        print('Run',run)
        if args.inspect:
            events=read(run,'actions')
            print('States',dict(Counter(a['Action'] for a in events)))
            if events:
                print('Last',events[-1])
            return
        validate(run,args.es,args.full,args.ledger,args.comparison)
        print('PASS | paired log reconciliation. Actual market fills and future risk are outside this check.')
    except (OSError,ValueError,KeyError,TypeError,IndexError,csv.Error) as exc:
        sys.exit('REVIEW | '+str(exc))


if __name__=='__main__':
    main()
