"""Inspect ES Playback101 logs or compare them to a separate reference. Python 3.10+."""
import argparse
import csv
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

# Reference identities only. These are never used by the strategy to place orders.
PILOT=(('2025-04-01',655,'Asia high'),('2025-04-02',632,'Prior close'))
FULL=(('2025-03-19',575,'Asia high'),('2025-03-20',640,'Asia high'),
      ('2025-03-20',759,'Prior close'),('2025-03-27',640,'Asia high'),
      ('2025-03-31',690,'Asia high'),*PILOT,('2025-04-07',600,'Asia high'),
      ('2025-04-09',575,'Asia high'),('2025-04-11',705,'Prior close'),
      ('2025-04-11',770,'Asia high'))
STRESS=(('2025-02-28',605,'Asia high'),('2025-03-03',644,'Prior close'),
        ('2025-03-05',730,'Prior close'),('2025-03-05',845,'Asia high'),
        ('2025-03-07',590,'Asia high'),('2025-03-07',813,'Prior close'),
        ('2025-03-11',584,'Prior close'),('2025-03-11',895,'Asia high'),
        ('2025-03-12',643,'Prior close'))
SCHEDULE={'3A':PILOT,'3B':FULL,'3C':STRESS}
PLAYBACK='PlaybackDates'
WINDOWS=(*SCHEDULE,PLAYBACK)
ES=re.compile(r'ES (?:03|06|09|12)-[0-9]{2}')
# The named comparisons describe specific research data, never an order permission.
BENCHMARK={'3A':'ES 06-25','3B':'ES 06-25','3C':'ES 03-25'}


def dates(phase,actions=()):
    if phase==PLAYBACK:
        days=[stamp(r['TimeET']).date().isoformat() for r in actions if r['Action']=='Session']
        if days!=sorted(set(days)) or any(datetime.fromisoformat(day).weekday()>=5 for day in days):
            raise ValueError('Unexpected, duplicate or out-of-order playback session.')
        return days
    signals=SCHEDULE[phase]
    start=datetime.fromisoformat(signals[0][0])
    end=datetime.fromisoformat(signals[-1][0])
    return [d.date().isoformat() for i in range((end-start).days+1)
            if (d:=start+timedelta(days=i)).weekday()<5]


def read(folder,table):
    with (folder/(table+'.csv')).open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def stamp(s):
    return datetime.fromisoformat(s[:26])


def minute(r):
    return datetime.fromisoformat(r['Date'])+timedelta(minutes=int(r['Minute']))


def phase_of(actions):
    markers=[r['Detail'] for r in actions if r['Action']=='Window']
    if not markers:
        return '3A'  # legacy two-day exports
    if len(markers)!=1 or markers[0] not in WINDOWS or actions[0]['Action']!='Window':
        raise ValueError('Invalid playback window marker in actions.csv.')
    return markers[0]


def run_contract(actions,phase):
    names=[r['Detail'] for r in actions if r['Action']=='Contract']
    if not names and phase in ('3A','3B'):
        return BENCHMARK[phase]  # Both legacy builds only accepted their benchmark.
    if len(names)!=1 or not ES.fullmatch(names[0]):
        raise ValueError('Missing or invalid quarterly ES contract marker in actions.csv.')
    return names[0]


def inspect_run(folder,requested=None):
    """Print a progress snapshot. This is not a comparison against the independent reference."""
    if not (folder/'actions.csv').exists():
        folders=[p.parent for p in folder.glob('*/ES_??-??/*/actions.csv')
                 if p.parents[2].name in WINDOWS and (not requested or p.parents[2].name==requested)
                 and ES.fullmatch(p.parents[1].name.replace('_',' '))]
        if not folders:
            raise ValueError('No runs found. Check Enabled, the NinjaScript Output path and Control Center Log.')
        folder=max(folders,key=lambda p:p.name)  # run names start with a UTC timestamp
    print('Run |',folder)
    actions=read(folder,'actions')
    if not actions:
        raise ValueError('No actions yet. Check the Playback connection and Enabled.')
    phase=phase_of(actions)
    days=dates(phase,actions)
    sessions=read(folder,'sessions')
    if len(actions)==1 and actions[0]['Action']=='Window':
        print(phase,'| Waiting for instrument and account status.')
        return phase
    symbol=run_contract(actions,phase)
    count=sum(s['Date'] in days and s['Contract']==symbol and s['Status']=='Complete' for s in sessions)
    span=f'{days[0]} to {days[-1]} ET' if days else 'Waiting for the first complete session'
    progress=str(count) if phase==PLAYBACK else f'{count}/{len(days)}'
    print(f'{phase} | {symbol} | {span} | {progress} complete sessions')
    print('State |',' | '.join(r['Action']+' '+r['Detail'] for r in actions
          if r['Action'] in ('Armed','Disabled','Gate','Fault','Incomplete','Finished','Publishing','Published','Capturing','Captured')) or 'Waiting for Realtime')
    print('Queued signals',sum(r['Action']=='Queued' for r in actions),
          '| fills',len(read(folder,'fills')),'| simulated trades',len(read(folder,'native')))
    skipped = [a for a in actions if a['Action']=='Skipped']
    if skipped:
        print('Skipped dates',len(skipped),'| latest',skipped[-1]['TimeET'][:10],skipped[-1]['Detail'])
    if phase!=PLAYBACK:
        print('Fixed date preset. Select PlaybackDates to follow the Playback control.')
    return phase


def compare(reference,run,phase=None):
    if reference.samefile(run) or any((reference/(name+'.csv')).samefile(run/(name+'.csv'))
                                      for name in ('sessions','trades','events')):
        raise ValueError('Use a separate order-free reference run for the comparison.')
    actions=read(run,'actions')
    recorded=phase_of(actions)
    if phase is not None and phase!=recorded:
        raise ValueError(f'Requested {phase}, but the export is {recorded}. Check Playback window.')
    symbol=run_contract(actions,recorded)
    days=dates(recorded,actions)
    if not days:
        raise ValueError('No completed playback sessions to compare.')
    problems=[];review=[];results=[]
    def expect(condition,message):
        if not condition:problems.append(message)
    def canonical(row):
        nums=('Minute','Entry','ExitMinute','Exit','Net','High','Low','Within','AsiaEnd','AsiaHigh',
              'PriorClose','Overnight','Premarket','Count','Value')
        return {k:float(v) if k in nums else v for k,v in row.items()}
    def selected(folder,table):
        return [r for r in read(folder,table) if r['Date'] in days]
    if recorded in BENCHMARK:
        expect(symbol==BENCHMARK[recorded],f'{recorded} benchmark is for {BENCHMARK[recorded]}, got {symbol}')
    else:
        reference_days=[r['Date'] for r in read(reference,'sessions')
                        if days[0]<=r['Date']<=days[-1] and r['Status']=='Complete']
        if any(a['Action']=='Calendar' and a['Detail']=='Phase5' for a in actions):
            from check_mes_structural_playback import calendar
            eligible=set(calendar('M'+symbol))
            reference_days=[d for d in reference_days if d in eligible]
            expect(days==sorted(d for d in eligible if days[0]<=d<=days[-1]),'missing Phase 5 date in playback span')
        expect(reference_days==days,'missing or unexpected playback session inside reference range')
    ref={}
    for table in ('sessions','events','trades'):
        ref[table]=selected(reference,table)
        wanted=[canonical(x) for x in ref[table]]
        got=[canonical(x) for x in selected(run,table)]
        expect(all(x['Contract']==symbol for x in wanted+got),table+' incorrect contract for '+symbol)
        expect(len(got)==len(wanted),f'{table} count {len(got)} expected {len(wanted)}')
        for j,(a,b) in enumerate(zip(wanted,got),1):
            if a!=b:problems.append(f'{table} row {j} expected {a} got {b}')
    orders=read(run,'orders'); fills=read(run,'fills'); native=read(run,'native')
    expected=ref['trades'];events=ref['events'];sessions=ref['sessions']
    expect([(s['Date'],s['Status']) for s in sessions]==[(day,'Complete') for day in days],
           f'need {len(days)} complete {recorded} reference sessions')
    count=len(expected)
    if recorded in SCHEDULE:
        expect([(x['Date'],int(x['Minute']),x['Setup']) for x in expected]==list(SCHEDULE[recorded]),
               f'incorrect {recorded} reference trades')
        overlap=('2025-03-07',617,'Prior close') if recorded=='3C' else ('2025-04-02',690,'Asia high')
        expect([(x['Date'],int(x['Minute']),x['Setup']) for x in events if x['Event']=='Overlap']==[overlap],
               'missing or unexpected reference overlap')
    else:
        for r in actions:
            if r['Action']=='Session':
                day=stamp(r['TimeET']).date().isoformat()
                expect(r['Detail']=='Complete' and int(r['Value'])==sum(t['Date']==day for t in expected),
                       day+' wrong session trade count')
    expect([(minute(x),x['Setup']) for x in events if x['Event']=='Signal']==
           [(minute(x),x['Setup']) for x in expected],'incorrect reference signals')
    expect(all((float(x['Exit'])-float(x['Entry']))*50-30==float(x['Net']) for x in expected),
           'incorrect reference arithmetic')
    expect([x['Action'] for x in actions if x['Action'] in ('Armed','Fault','Disabled','Finished','Incomplete')]==
           ['Armed','Finished'],'need one armed, completed run with no faults')
    protected=any(a['Action']=='Risk' for a in actions)
    original=expected
    if protected:
        expect([(a['Value'],a['Detail']) for a in actions if a['Action']=='Risk']==[('80','Protected1')],
               'incorrect ES risk version')
        skips=[a['Key'] for a in actions if a['Action']=='RiskSkip']
        keys=[minute(x).strftime('%Y%m%d_%H%M') for x in original]
        expect(skips==[k for k in keys if k in skips], 'unknown or duplicate ES risk exclusion')
        expected=[x for k,x in zip(keys,original) if k not in skips]
        count=len(expected)
        if recorded==PLAYBACK:
            from review_structural_playback import reduced, size
            from collections import defaultdict
            bars=defaultdict(dict)
            for b in read(run,'rth'):
                bars[b['Date']][int(b['Minute'])]=tuple(float(b[col])*4 for col in ('Open','High','Low','Close'))
            actual={r['Key']:r for r in native}
            pnl=defaultdict(float)
            stopped=set()
            for k,x in zip(keys,original):
                d=x['Date']
                hot=reduced(bars[d],int(x['Minute']))
                allowed=size(hot,pnl[d],d in stopped,es=True)
                expect(bool(allowed)==(k in actual),k+' ES entry violates risk policy')
                if k in actual:
                    pnl[d]+=float(actual[k]['Net30'])
                    if actual[k]['Reason']=='Initial': stopped.add(d)
        for row in orders+fills:
            if row['Name']=='Stop loss':
                owner=row.get('FromEntry','')
                expect(owner.startswith('NX3B_'),'unmatched ES stop')
                row['Name']='NX3S_'+owner[5:]
    gates=[a for a in actions if a['Action'] not in ('Window','Contract','Risk')]
    # Phase 5 selection is startup metadata. It precedes the Playback101 gate.
    calendars=[i for i,a in enumerate(actions) if a['Action']=='Calendar']
    if calendars:
        expect(recorded==PLAYBACK and calendars==[2] and actions[1]['Action']=='Contract'
               and actions[2]['Detail']=='Phase5', 'unexpected study calendar marker')
        if gates[0]['Action']=='Calendar':
            gates=gates[1:]
    expect(gates and gates[0]['Action']=='Armed' and gates[0]['Detail']=='Playback101' and
           gates[-1]['Action']=='Finished' and float(gates[-1]['Value'])==count,
           f'need Playback101 and a completed {count}-trade {recorded} run')
    wanted_keys=[minute(x).strftime('%Y%m%d_%H%M') for x in expected]
    expect([x['Key'] for x in native]==wanted_keys,'native trade keys differ from the accepted signals')
    expect([x['Key'] for x in actions if x['Action']=='Buy']==wanted_keys,'entry requests differ')
    expect([(stamp(x['TimeET']),x['Detail']) for x in actions if x['Action']=='Queued']==
           [(minute(row),row['Setup']) for row in original],'wrong signal queue')
    if protected:
        expect([(x['Key'],float(x['Value'])) for x in actions if x['Action']=='InitialStop']==
               [(k,80) for k in wanted_keys],'missing or duplicated ES initial stop')
    expect(len(fills)==2*count,f'need {2*count} executions')
    expect([x['Side'] for x in fills]==['Buy','Sell']*count,'unexpected fill sequence')
    expect(all(int(x['Qty'])==1 and float(x['Price'])>0 for x in fills),'invalid fill price or size')
    expect(all(r['Error']=='NoError' and r['State'] not in ('Rejected','Unknown','PartFilled') and
               int(r['Qty'])==1 for r in orders),'order error, unknown state, partial fill or incorrect size')
    expected_orders=set()
    expect(all(a['Key'] in wanted_keys for a in actions if a['Action'] in ('Place','Amend','Cancel','Sell')),
           'order action for unexpected trade')
    native_net=0
    for v,n in zip(expected,native):
        start=minute(v)
        k=start.strftime('%Y%m%d_%H%M')
        expect(n['Setup']==v['Setup'] and stamp(n['SignalET'])==start,k+' wrong setup or signal time')
        et=stamp(n['EntryET']);xt=stamp(n['ExitET'])
        expect(start<=et<start+timedelta(minutes=1) and et<=xt<=start+timedelta(minutes=61),k+' fill timing')
        expect(int(n['Marks'])>0,k+' missing Last marks')
        entry=float(n['Entry']);exit_=float(n['Exit'])
        pnl=(exit_-entry)*50-30
        native_net+=pnl
        expect(pnl==float(n['Net30'])==float(n['Gross'])-30,k+' native arithmetic')
        buy='NX3B_'+k;stop='NX3S_'+k;sell='NX3X_'+k
        reasons=('Initial','Trail','Time','Through','NoBid') if protected else ('Stop','Time','Through','NoBid')
        expect(n['Reason'] in reasons,k+' unknown exit reason')
        final=stop if n['Reason'] in ('Stop','Initial','Trail') else sell
        if final==sell:
            expect([a['Action'] for a in actions if a['Key']==k and a['Action']=='Sell']==['Sell'],
                   k+' missing or duplicate market exit')
        else:
            expect(not any(a['Action']=='Sell' and a['Key']==k for a in actions),
                   k+' extra market exit after stop')
        for name,price,time in [(buy,entry,et),(final,exit_,xt)]:
            expected_orders.add(name)
            matches=[r for r in fills if r['Name']==name]
            expect(len(matches)==1 and float(matches[0]['Price'])==price and
                   stamp(matches[0]['TimeET'])==time,k+' missing or conflicting fill '+name)
            terminal=[r for r in orders if r['Name']==name]
            expect(terminal and terminal[-1]['State']=='Filled' and int(terminal[-1]['Filled'])==1,
                   k+' no filled terminal order '+name)
        requests=[r for r in actions if r['Key']==k and r['Action'] in ('Place','Amend')]
        if protected:
            expected_orders.add(stop)
            levels=[float(r['Value']) for r in requests]
            expect(all(r['Action']=='Amend' for r in requests) and levels==sorted(set(levels))
                   and all(x>entry for x in levels),k+' invalid long trail')
            history=[o for o in orders if o['Name']==stop]
            ack={float(o['Stop']) for o in history if o['State'] in ('Accepted','Working','Filled')}
            expect({entry-20,*levels}<=ack,k+' missing ES initial or trailing stop')
            expect(history and history[-1]['State']==('Filled' if final==stop else 'Cancelled'),
                   k+' unresolved protective order')
        elif requests:
            expected_orders.add(stop)
            expect([r['Action'] for r in requests]==['Place']+['Amend']*(len(requests)-1),k+' stop instructions')
            levels=[float(r['Value']) for r in requests]
            expect(levels==sorted(set(levels)) and levels[0]>=entry+10,k+' invalid stop progression')
            ack={float(r['Stop']) for r in orders if r['Name']==stop and r['State'] in ('Accepted','Working')}
            expect(set(levels)<=ack,k+' unacknowledged stop')
            if final==sell:
                status=[r['State'] for r in orders if r['Name']==stop]
                expect(status and status[-1]=='Cancelled',k+' no confirmed stop cancellation')
                sequence=[r['Action'] for r in actions if r['Key']==k and r['Action'] in ('Cancel','Sell')]
                expect(sequence==['Cancel','Sell'],k+' cancel/sell order')
                end_states=[r['Name'] for r in orders if r['Name'] in (stop,sell) and
                            (r['State']=='Cancelled' or r['Name']==sell)]
                expect(end_states and end_states[0]==stop,k+' sell submitted before stop was cancelled')
        elif final==stop:
            problems.append(k+' no stop placement')
        # Multiple signals can share a date. Match by setup and reservation interval.
        v_levels=[(minute(r),float(r['Value'])) for r in events
                  if r['Event']=='Protect' and r['Setup']==v['Setup'] and
                  start<minute(r)<start+timedelta(minutes=60)]
        levels=[(stamp(r['TimeET']).replace(second=0,microsecond=0),float(r['Value'])) for r in requests]
        if v_levels!=levels:review.append(k+' stop times or prices changed')
        reason='Time' if v['Reason']=='60m' else v['Reason']
        if n['Reason']!=reason:review.append(k+' exit method changed to '+n['Reason'])
        v_end=start.replace(hour=0,minute=0)+timedelta(minutes=int(v['ExitMinute']))
        if not ((reason=='Stop' and v_end-timedelta(minutes=1)<=xt<=v_end) or
                (reason=='Time' and v_end<=xt<v_end+timedelta(minutes=1))):
            review.append(k+' exit outside reference minute')
        delta=pnl-float(v['Net'])
        if delta or entry!=float(v['Entry']):review.append(k+' execution price difference')
        results.append(f"{k}  entry {(entry-float(v['Entry']))*4:+g} ticks  exit {(exit_-float(v['Exit']))*4:+g} ticks  "
                       f"{n['Reason']}  net30 {pnl:,.2f}  delta {delta:+,.2f}")
    expect({r['Name'] for r in orders}==expected_orders,'unexpected or missing orders')
    return problems,review,results,native_net


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('run',type=Path)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--reference',type=Path,help='separate v1 run folder with the three reference CSVs')
    mode.add_argument('--inspect',action='store_true',help='show progress for a run or the latest run under NinjexEsStructuralPlayback')
    p.add_argument('--phase',choices=WINDOWS,help='require this window instead of detecting it')
    args=p.parse_args()
    try:
        if args.inspect:
            found=inspect_run(args.run,args.phase)
            if args.phase and args.phase!=found:sys.exit('WRONG WINDOW | expected '+args.phase)
            sys.exit(0)
        phase=args.phase or phase_of(read(args.run,'actions'))
        errors,notes,rows,total=compare(args.reference,args.run,phase)
        days=dates(phase,read(args.run,'actions'))
        reference_net=sum(float(x['Net']) for x in read(args.reference,'trades') if x['Date'] in days)
    except (OSError,ValueError,TypeError,KeyError,csv.Error) as exc:sys.exit('INCOMPLETE | '+str(exc))
    for line in rows:print(line)
    for line in errors:print('CHECK | '+str(line))
    for line in notes:print('REVIEW | '+line)
    if errors:sys.exit('INCOMPLETE OR MISMATCHED | preserve this run')
    print(f'Virtual ${reference_net:,.2f} | playback fills less $30 per trade  ${total:,.2f}')
    if notes:sys.exit('REVIEW FILL DIFFERENCES')
    print('EXACT MATCH within the reference exit minutes')
    print('Order logs complete. This does not validate live fills or an account drawdown limit.')
