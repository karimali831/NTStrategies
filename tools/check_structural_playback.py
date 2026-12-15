"""Read-only reconciliation of a single 3A Playback101 run. Python 3.10+, standard library."""
import argparse
import csv
import sys
from datetime import datetime, timedelta
from pathlib import Path

DAYS={'2025-04-01','2025-04-02'}


def read(folder,table):
    with (folder/(table+'.csv')).open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def stamp(s):
    return datetime.fromisoformat(s[:26])


def minute(r):
    return datetime.fromisoformat(r['Date'])+timedelta(minutes=int(r['Minute']))


def pilot(folder,table):
    return [x for x in read(folder,table) if x['Date'] in DAYS]


def compare(reference,run):
    if reference.samefile(run) or any((reference/(name+'.csv')).samefile(run/(name+'.csv'))
                                      for name in ('sessions','trades','events')):
        raise ValueError('Use a separate order-free reference run for the comparison.')
    problems=[];review=[];results=[]
    def expect(condition,message):
        if not condition:problems.append(message)
    def canonical(row):
        nums=('Minute','Entry','ExitMinute','Exit','Net','High','Low','Within','AsiaEnd','AsiaHigh',
              'PriorClose','Overnight','Premarket','Count','Value')
        return {k:float(v) if k in nums else v for k,v in row.items()}
    for table in ('sessions','events','trades'):
        wanted=[canonical(x) for x in pilot(reference,table)]
        got=[canonical(x) for x in pilot(run,table)]
        expect(all(x['Contract']=='ES 06-25' for x in wanted),table+' incorrect reference contract')
        expect(len(got)==len(wanted),f'{table} count {len(got)} expected {len(wanted)}')
        for j,(a,b) in enumerate(zip(wanted,got),1):
            if a!=b:problems.append(f'{table} row {j} expected {a} got {b}')
    actions=read(run,'actions'); orders=read(run,'orders'); fills=read(run,'fills'); native=read(run,'native')
    expected=pilot(reference,'trades')
    events=pilot(reference,'events')
    sessions=pilot(reference,'sessions')
    expect([(s['Date'],s['Status']) for s in sessions]==[(day,'Complete') for day in sorted(DAYS)],
           'need two complete reference sessions')
    expect([(x['Date'],x['Setup']) for x in expected]==
           [('2025-04-01','Asia high'),('2025-04-02','Prior close')],'incorrect pilot trades')
    expect([(x['Date'],x['Setup']) for x in events if x['Event']=='Overlap']==
           [('2025-04-02','Asia high')],'missing or unexpected reference overlap')
    expect([(minute(x),x['Setup']) for x in events if x['Event']=='Signal']==
           [(minute(x),x['Setup']) for x in expected],'incorrect reference signals')
    expect(all((float(x['Exit'])-float(x['Entry']))*50-30==float(x['Net']) for x in expected),
           'incorrect reference arithmetic')
    expect([x['Action'] for x in actions if x['Action'] in ('Armed','Fault','Disabled','Finished','Incomplete')]==
           ['Armed','Finished'],'need one armed, completed run with no faults')
    if actions:
        expect(actions[0]['Detail']=='Playback101' and actions[-1]['Action']=='Finished' and
               int(float(actions[-1]['Value']))==2,'wrong account, incomplete run or trade count')
    wanted_keys=[minute(x).strftime('%Y%m%d_%H%M') for x in expected]
    expect([x['Key'] for x in native]==wanted_keys,'native trade keys differ from the two accepted signals')
    expect([x['Key'] for x in actions if x['Action']=='Buy']==wanted_keys,'entry requests differ')
    expect([(stamp(x['TimeET']),x['Detail']) for x in actions if x['Action']=='Queued']==
           [(minute(row),row['Setup']) for row in expected],'wrong signal queue')
    expect(len(fills)==4,'need four executions')
    expect([x['Side'] for x in fills]==['Buy','Sell','Buy','Sell'],'unexpected fill sequence')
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
        expect(n['Reason'] in ('Stop','Time','Through','NoBid'),k+' unknown exit reason')
        final=stop if n['Reason']=='Stop' else sell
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
        if requests:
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
        v_levels=[(minute(r),float(r['Value'])) for r in events if r['Date']==v['Date'] and r['Event']=='Protect']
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
    p.add_argument('--reference',type=Path,required=True,help='separate v1 run folder with the three reference CSVs')
    args=p.parse_args()
    try:
        errors,notes,rows,total=compare(args.reference,args.run)
        reference_net=sum(float(x['Net']) for x in pilot(args.reference,'trades'))
    except (OSError,ValueError,TypeError,KeyError,csv.Error) as exc:sys.exit('INCOMPLETE | '+str(exc))
    for line in rows:print(line)
    for line in errors:print('CHECK | '+str(line))
    for line in notes:print('REVIEW | '+line)
    if errors:sys.exit('INCOMPLETE OR MISMATCHED | preserve this run')
    print(f'Virtual ${reference_net:,.2f} | playback fills less $30 per trade  ${total:,.2f}')
    if notes:sys.exit('REVIEW FILL DIFFERENCES')
    print('EXACT MATCH within the reference exit minutes')
    print('Order logs complete. This does not validate live fills or an account drawdown limit.')
