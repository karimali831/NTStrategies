#!/usr/bin/env python3
"""Offline ES session data audit and three as-of chart snapshots (research only).

Reads zipped per-run Overnight Edge trade-review research archives, or raw CSV
folders. It never submits orders or modifies NinjaTrader data.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import io
import json
import math
import sys
import zipfile
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ET = ZoneInfo('America/New_York')
LONDON = ZoneInfo('Europe/London')
UTC = timezone.utc
COLUMNS = ('Open', 'High', 'Low', 'Close', 'Volume')
REQUIRED = {'bars': {'RunId', 'Instrument', 'BarEndET', *COLUMNS},
            'context': {'RunId', 'Instrument', 'BarEndET', *COLUMNS},
            'sessions': {'RunId', 'Instrument', 'TradingDate'}}
SNAPS = ('Asia', 'London', 'NewYork')


def parse_time(raw: str) -> datetime:
    return datetime.fromisoformat(raw.strip())


def stamps(day: date) -> dict[str, datetime]:
    """Checkpoint times in UTC, with source-side local clock conversions."""
    ny = datetime.combine(day, time(), ET)
    london_day = ny.astimezone(LONDON).date()
    asia = datetime.combine(london_day, time(8), LONDON).astimezone(UTC)
    ny_open = datetime.combine(day, time(9, 30), ET).astimezone(UTC)
    ny_close = datetime.combine(day, time(16), ET).astimezone(UTC)
    # Fail closed if timezone definitions do not form a sensible order.
    assert asia < ny_open < ny_close, (day, asia, ny_open, ny_close)
    return {'Asia': asia, 'London': ny_open, 'NewYork': ny_close}


def etnaive(aware: datetime) -> datetime:
    return aware.astimezone(ET).replace(tzinfo=None)


def prior_globex(day: date) -> datetime:
    """Start of the evening ETH session before trading day at 18:00 ET."""
    previous = day - timedelta(days=1)
    return datetime.combine(previous, time(18))


def period_ends(start: datetime, end: datetime, minutes: int) -> list[datetime]:
    result = []
    start += timedelta(minutes=minutes)
    while start <= end:
        result.append(start)
        start += timedelta(minutes=minutes)
    return result


def fval(x: str) -> float | None:
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except (ValueError, TypeError):
        return None


def read_source(path: Path) -> tuple[dict, dict]:
    """Immutable archive scan. Reject mixed RunId/instrument and duplicate times."""
    if not path.exists():
        raise FileNotFoundError(path)
    raw: dict[str, list[dict]] = {}
    hashes: dict[str, str] = {}
    if path.is_file() and path.suffix.lower() == '.zip':
        with zipfile.ZipFile(path) as z:
            for kind in REQUIRED:
                names = [n for n in z.namelist()
                         if n.startswith('raw/') and n.endswith('.csv')
                         and f'overnight_edge_{kind}_' in Path(n).name]
                if len(names) != 1:
                    raise ValueError(f'{path.name}: expected one {kind} CSV, got {len(names)}')
                name = names[0]
                payload = z.read(name)
                hashes[name] = hashlib.sha256(payload).hexdigest()
                raw[kind] = list(csv.DictReader(io.StringIO(payload.decode('utf-8-sig'))))
    elif path.is_dir():
        for kind in REQUIRED:
            names = sorted(path.glob(f'overnight_edge_{kind}_*.csv'))
            if len(names) != 1:
                raise ValueError(f'{path}: expected exactly one {kind} CSV, got {len(names)}')
            payload = names[0].read_bytes()
            hashes[names[0].name] = hashlib.sha256(payload).hexdigest()
            raw[kind] = list(csv.DictReader(io.StringIO(payload.decode('utf-8-sig'))))
    else:
        raise ValueError(f'Pass a trade-review ZIP or one raw CSV directory: {path}')

    keys = set()
    for kind, rows in raw.items():
        if not rows or not REQUIRED[kind].issubset(rows[0]):
            raise ValueError(f'{path}: {kind} missing columns or empty')
        keys.update((r['RunId'], r['Instrument']) for r in rows)
        if kind != 'sessions':
            seen = {}
            for r in rows:
                stamp = parse_time(r['BarEndET'])
                identity = (r['RunId'], r['Instrument'], stamp)
                if identity in seen:
                    if seen[identity] != tuple(r[c] for c in COLUMNS):
                        raise ValueError(f'Conflicting {kind} candle: {identity}')
                seen[identity] = tuple(r[c] for c in COLUMNS)
    if len(keys) != 1:
        raise ValueError(f'{path}: archive contains mixed RunId/contract: {keys}')
    runid, contract = next(iter(keys))
    dayrows = {}
    for r in raw['sessions']:
        day = date.fromisoformat(r['TradingDate'])
        if day in dayrows:
            raise ValueError(f'{path}: duplicate session date {day}')
        dayrows[day] = r
    series = {}
    for kind in ('bars', 'context'):
        series[kind] = {parse_time(r['BarEndET']): r for r in raw[kind]}
    manifest = {'archive': path.name, 'run_id': runid, 'instrument': contract,
                'sources_sha256': hashes, 'days': len(dayrows),
                'one_minute_bars': len(series['bars']),
                'five_minute_bars': len(series['context']),
                'first_session': str(min(dayrows)), 'last_session': str(max(dayrows)),
                'time_zone': 'America/New_York naive completed-bar end stamps',
                'one_minute_coverage': 'approximately 03:00–16:05 ET; Asia uses 5-minute context'}
    return {'run_id': runid, 'contract': contract, 'sessions': dayrows,
            'bars': series['bars'], 'context': series['context']}, manifest


def compare_ohlc(dataset: dict) -> dict[str, int]:
    """Cross-check every complete five-minute 1m group without inventing ticks."""
    bars, context = dataset['bars'], dataset['context']
    out = Counter()
    for t, c in context.items():
        minute_rows = [bars.get(t - timedelta(minutes=i)) for i in (4, 3, 2, 1, 0)]
        if any(v is None for v in minute_rows):
            continue
        out['complete_five_minute_groups'] += 1
        expected = {'Open': fval(minute_rows[0]['Open']),
                    'High': max(fval(v['High']) for v in minute_rows),
                    'Low': min(fval(v['Low']) for v in minute_rows),
                    'Close': fval(minute_rows[-1]['Close']),
                    'Volume': sum(fval(v['Volume']) for v in minute_rows)}
        for field, expected_value in expected.items():
            if abs(expected_value - fval(c[field])) > (0.01 if field == 'Volume' else 1e-6):
                out[f'{field}_mismatches'] += 1
    return dict(out)


def coverage_row(ds: dict, day: date) -> dict:
    c = ds['context']
    b = ds['bars']
    start = prior_globex(day)
    end = datetime.combine(day, time(16))
    expected = period_ends(start, end, 5)
    missing = [t for t in expected if t not in c]
    rth = period_ends(datetime.combine(day, time(9, 30)), end, 1)
    missing_rth = [t for t in rth if t not in b]
    observed = ds['sessions'][day]
    if not missing and not missing_rth:
        coverage = 'COMPLETE'
    elif len(missing_rth) >= 120 and not any(t.hour < 13 for t in missing_rth):
        coverage = 'SHORT_SESSION_VERIFY_CALENDAR'
    elif day == min(ds['sessions']) and not missing_rth:
        coverage = 'INITIAL_WARMUP_TRUNCATED'
    else:
        coverage = 'INCOMPLETE_INVESTIGATE'
    # Short sessions can be legitimate holidays, but we do not infer a calendar
    # event from missing bars. An external official session schedule is required.
    return {'TradingDate': day.isoformat(), 'Contract': ds['contract'],
            'RunId': ds['run_id'], 'Expected5m': len(expected),
            'Present5m': len(expected)-len(missing), 'Missing5m': len(missing),
            'ExpectedRth1m': len(rth), 'MissingRth1m': len(missing_rth),
            'ReportedRth1m': observed.get('RthMinuteBars', ''),
            'Coverage': coverage,
            'FirstMissing5m': missing[0].isoformat(' ') if missing else '',
            'FirstMissingRth1m': missing_rth[0].isoformat(' ') if missing_rth else ''}


def aggregates(candles: dict[datetime, dict], minutes: int,
               start: datetime, end: datetime) -> list[tuple[datetime, tuple[float, float, float, float, float]]]:
    """End-stamped, complete 5m groups to 15m/60m; no partial future candles."""
    step = timedelta(minutes=minutes)
    result = []
    # UTC-aligned minute boundaries coincide with ET hour/quarter boundaries.
    t = start.replace(minute=0, second=0, microsecond=0)
    while t <= end:
        if t > start and t <= end:
            times = period_ends(t-step, t, 5)
            if len(times) == minutes//5 and all(x in candles for x in times):
                r = [candles[x] for x in times]
                result.append((t, (fval(r[0]['Open']),
                                   max(fval(v['High']) for v in r),
                                   min(fval(v['Low']) for v in r),
                                   fval(r[-1]['Close']),
                                   sum(fval(v['Volume']) for v in r))))
        t += step
    return result


def five_minute_indicators(items: list) -> dict[str, list]:
    """Causal 5m EMA9/EMA21, Wilder ATR14 and Globex-anchored VWAP."""
    ema9 = ema21 = atr = prev_close = pv = vol = None
    outputs = {'EMA9': [], 'EMA21': [], 'ATR14': [], 'VWAP': []}
    tr_list = []
    cumulative_pv = cumulative_vol = 0.0
    for t, (o,h,l,c,v) in items:
        if not all(x is not None for x in (o,h,l,c,v)):
            raise ValueError(f'Invalid numeric OHLCV at {t}')
        ema9 = c if ema9 is None else (2/10)*c + (8/10)*ema9
        ema21 = c if ema21 is None else (2/22)*c + (20/22)*ema21
        tr = max(h-l, abs(h-prev_close), abs(l-prev_close)) if prev_close is not None else h-l
        tr_list.append(tr)
        if len(tr_list) == 14:
            atr = sum(tr_list)/14
        elif len(tr_list) > 14:
            atr = (13*atr + tr)/14
        prev_close = c
        cumulative_vol += v
        cumulative_pv += ((h+l+c)/3)*v
        outputs['EMA9'].append((t,ema9 if len(tr_list)>=9 else None))
        outputs['EMA21'].append((t,ema21 if len(tr_list)>=21 else None))
        outputs['ATR14'].append((t,atr))
        outputs['VWAP'].append((t,cumulative_pv/cumulative_vol if cumulative_vol>0 else None))
    return outputs


def candles_to_tuple(candles: dict, start: datetime, end: datetime) -> list:
    return [(t, tuple(fval(v[c]) for c in COLUMNS)) for t,v in sorted(candles.items())
            if start < t <= end]


def snap_row(ds: dict, day: date, kind: str) -> tuple[dict, list, list, list]:
    anchor_utc = stamps(day)[kind]
    end = etnaive(anchor_utc)
    start = prior_globex(day)
    if end <= start:
        raise ValueError(f'Bad market clock: {day} {kind}')
    five = candles_to_tuple(ds['context'], start, end)
    fifteen = aggregates(ds['context'], 15, start, end)
    sixty = aggregates(ds['context'], 60, start, end)
    asia_et = etnaive(stamps(day)['Asia'])
    ny_open = datetime.combine(day, time(9,30))
    def levels(a, b):
        vals = [v for t,v in five if a < t <= b]
        return (max(v[1] for v in vals), min(v[2] for v in vals)) if vals else (None,None)
    asia_h, asia_l = levels(start, min(end,asia_et))
    london_h, london_l = (None,None)
    if end >= ny_open:
        london_h, london_l = levels(asia_et, ny_open)
    last = five[-1][1][3] if five else None
    first = five[0][1][0] if five else None
    volumes = sum(v[4] for t,v in five)
    indicators = five_minute_indicators(five)
    ema9 = indicators['EMA9'][-1][1] if five else None
    ema21 = indicators['EMA21'][-1][1] if five else None
    vwap = indicators['VWAP'][-1][1] if five else None
    atr = indicators['ATR14'][-1][1] if five else None
    slopes = indicators['EMA21']
    ema21_slope_ticks = ((slopes[-1][1] - slopes[-2][1]) / 0.25
                         if len(slopes)>1 and slopes[-1][1] is not None
                         and slopes[-2][1] is not None else None)
    expected5m = period_ends(start, end, 5)
    missing_asof = sum(t not in ds['context'] for t in expected5m)
    report = {'TradingDate': day.isoformat(), 'Contract': ds['contract'],
              'RunId': ds['run_id'], 'Snapshot': kind,
              'AsOfUTC': anchor_utc.isoformat(), 'AsOfET': end.isoformat(' '),
              'AsiaPrecision': '5m', 'OneMinuteBefore03ET': 'not available',
              'FiveMinuteBars': len(five), 'FifteenMinuteBars': len(fifteen),
              'HourlyBars': len(sixty), 'LatestCompleted5m': five[-1][0].isoformat(' ') if five else '',
              'LastPrice': last, 'GlobexOpen': first, 'VolumeBeforeSnapshot': volumes,
              'Ema9FiveMin': ema9, 'Ema21FiveMin': ema21,
              'Ema21SlopeTicks': ema21_slope_ticks, 'Atr14FiveMinTicks': atr/0.25 if atr is not None else None,
              'GlobexVWAP': vwap, 'RangeToAtr14':
                  ((max(p[1] for _,p in five)-min(p[2] for _,p in five))/atr
                   if five and atr and atr>0 else None),
              'AsiaHigh': asia_h, 'AsiaLow': asia_l,
              'LondonHigh': london_h, 'LondonLow': london_l,
              'Missing5mBeforeAsOf': missing_asof,
              'AsOfDataQuality': 'COMPLETE' if missing_asof==0 else 'INCOMPLETE',
              'FutureRowsUsed': 0}
    return report, five, fifteen, sixty


def render_snapshot(path: Path, day: date, kind: str, ds: dict,
                    feature: dict, five: list, fifteen: list, hourly: list) -> None:
    """Static, deterministic chart from completed bars only (no trade outcome)."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.dates as mdates
    from matplotlib.patches import Rectangle
    cutoff = etnaive(stamps(day)[kind])
    fig, axes = plt.subplots(3,1, figsize=(14,10), dpi=100, sharex=False)
    fig.subplots_adjust(left=.065, right=.945, top=.88, bottom=.085, hspace=.36)
    fig.suptitle(f"{ds['contract']}   |   {day}   |   {kind.upper()}  |  AS OF {feature['AsOfET']} ET\n"
                 'Research snapshot — no future bars / no trade outcome', fontsize=14)
    for ax, items, tf, title in zip(axes, (hourly, fifteen, five), (60, 15, 5),
                                    ('60-minute context','15-minute structure','5-minute detail')):
        recent = items[-(44 if tf == 5 else 30):]
        for t, (o,h,l,c,v) in recent:
            x=mdates.date2num(t)
            color='#287f70' if c>=o else '#bc4654'
            ax.vlines(x,l,h,color=color,linewidth=0.8)
            ax.add_patch(Rectangle((x-tf*0.38/1440,min(o,c)), tf*0.76/1440,
                                   max(abs(c-o),0.025),facecolor=color,edgecolor=color))
        if recent:
            prices = [p for _,b in recent for p in (b[1],b[2])]
            pad=max(2.0,(max(prices)-min(prices))*0.07)
            ax.set_ylim(min(prices)-pad,max(prices)+pad)
            ax.set_xlim(mdates.date2num(recent[0][0]-timedelta(minutes=tf)),
                        mdates.date2num(cutoff+timedelta(minutes=5)))
        else:
            ax.text(.5,.5,'No complete candles available',ha='center',va='center',transform=ax.transAxes)
        for level,name in (('AsiaHigh','Asia H'),('AsiaLow','Asia L'),
                           ('LondonHigh','London H'),('LondonLow','London L')):
            v=feature[level]
            if v is not None and recent:
                ax.axhline(v,linewidth=.8,ls=':',color='#7a6a91',alpha=.8)
                ax.text(.98,v,name,transform=ax.get_yaxis_transform(),ha='right',fontsize=7)
        if tf == 5 and recent:
            indicator_lines = five_minute_indicators(five)
            for name, color, style in (('EMA9','#2673b8','-'),
                                       ('EMA21','#d28c24','-'),
                                       ('VWAP','#8063a8','--')):
                series = [(t,v) for t,v in indicator_lines[name]
                          if v is not None and t>=recent[0][0]]
                if series:
                    ax.plot([mdates.date2num(t) for t,_ in series],
                            [v for _,v in series],color=color,ls=style,
                            linewidth=1.15,label=name)
            ax.legend(loc='upper left',ncol=3,fontsize=7,frameon=False)
        ax.set_title(title+' (completed bars only)',loc='left',fontsize=10)
        ax.grid(alpha=.17,ls=':')
        ax.xaxis.set_major_locator(mdates.AutoDateLocator(minticks=3, maxticks=5))
        ax.xaxis.set_major_formatter(mdates.DateFormatter('%H:%M ET'))
        ax.tick_params(axis='x', labelsize=8)
        ax.yaxis.tick_right()
    fig.text(.01,.006, 'Sources: NinjaTrader research 5m context; derived 15m/60m only from complete groups. '
             'Minute export starts ~03:00 ET; Asia is 5m-precision.',fontsize=8)
    fig.savefig(path,facecolor='white')
    plt.close(fig)


def write_csv(path: Path, rows: list[dict]):
    if not rows: return
    with path.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)


def run(archive_paths: list[Path], output: Path, day_filter: set[date] | None,
        limit_days: int) -> dict:
    if output.exists() and any(output.iterdir()):
        raise ValueError(f'Output folder must be new or empty: {output}')
    datasets, manifests, coverage, feature_rows = [], [], [], []
    for path in archive_paths:
        ds, manifest = read_source(path)
        if any(d['run_id'] == ds['run_id'] for d in datasets):
            raise ValueError(f'Duplicate RunId in inputs: {ds["run_id"]}')
        datasets.append(ds);manifests.append(manifest)
        for day in sorted(ds['sessions']):coverage.append(coverage_row(ds,day))
        manifest['internal_bar_comparison'] = compare_ohlc(ds)
    # Explicit date/contract selection prevents silent overlap/continuous-contract fabrication.
    candidates = [(day,ds) for ds in datasets for day in ds['sessions']
                  if day_filter is None or day in day_filter]
    candidates.sort(key=lambda x:(x[0], x[1]['contract']))
    if day_filter is not None and set(d for d,_ in candidates) != day_filter:
        raise ValueError(f'Missing requested days: {sorted(day_filter-set(d for d,_ in candidates))}')
    overlapping=Counter(day for day,_ in candidates)
    if any(n>1 for n in overlapping.values()):
        raise ValueError('Overlapping contract dates: choose an explicit non-overlapping roll window; '
                         +str([str(d) for d,n in overlapping.items() if n>1][:12]))
    if limit_days: candidates=candidates[:limit_days]
    output.mkdir(parents=True,exist_ok=True)
    (output/'charts').mkdir(exist_ok=True)
    for day,ds in candidates:
        for kind in SNAPS:
            row,five,fifteen,sixty=snap_row(ds,day,kind)
            feature_rows.append(row)
            fname=f'{day.isoformat()}_{ds["contract"].replace(" ","_")}_{kind}.png'
            render_snapshot(output/'charts'/fname,day,kind,ds,row,five,fifteen,sixty)
    write_csv(output/'coverage.csv',coverage)
    write_csv(output/'snapshot_features.csv',feature_rows)
    audit = {'schema':'es-session-discovery-prototype-v1',
             'files':manifests,'requested_snapshots':len(candidates)*3,
             'generated_snapshots':len(feature_rows),
             'incomplete_sessions':sum(x['Coverage']!='COMPLETE' for x in coverage),
             'overlapping_trading_dates':0,
             'caution':'Internal bar consistency is not independent market-price verification. '
                       'No signals, fills, strategy profitability or tick-excursion results are tested.'}
    (output/'dataset_manifest.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
    htmlbody = '<html><head><meta charset="utf-8"><title>ES data integrity</title></head><body>'
    htmlbody += '<h1>ES session data integrity — research prototype</h1>'
    htmlbody += '<p>Never assume all historical futures hours are complete, especially exchange holidays.</p>'
    for m in manifests:
        htmlbody += f'<h2>{html.escape(m["instrument"])} | {html.escape(m["run_id"])}</h2>'
        htmlbody += f'<pre>{html.escape(json.dumps(m["internal_bar_comparison"],indent=2))}</pre>'
    htmlbody += '<h2>Missing or shortened sessions</h2><ul>'
    for r in coverage:
        if r['Coverage']!='COMPLETE':
            htmlbody += f'<li>{html.escape(str(r))}</li>'
    htmlbody += '</ul></body></html>'
    (output/'integrity_report.html').write_text(htmlbody,encoding='utf-8')
    return audit


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive',action='append',required=True,type=Path,
                   help='One ES trade-review ZIP or raw CSV folder; repeat for separate contracts')
    p.add_argument('--output',required=True,type=Path,help='New/empty destination folder')
    p.add_argument('--date',action='append',help='Specific ES trading date YYYY-MM-DD, repeatable')
    p.add_argument('--limit-days',type=int,default=0,
                   help='Optional earliest N non-overlapping dates; 0 means all')
    a=p.parse_args(argv)
    if a.limit_days<0:p.error('--limit-days must be nonnegative')
    try:
        audit=run(a.archive,a.output,
                  {date.fromisoformat(s) for s in a.date} if a.date else None,
                  a.limit_days)
        print(json.dumps({'output':str(a.output),'images':audit['generated_snapshots'],
                          'archives':len(audit['files']),
                          'incomplete_sessions':audit['incomplete_sessions']},indent=2))
    except (ValueError, FileNotFoundError, KeyError) as ex:
        p.error(str(ex))

if __name__=='__main__': main()