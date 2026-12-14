"""Pack local NinjaTrader NQ minute Last exports. Python 3.11+ with tzdata on Windows."""
import csv
import hashlib
import io
import re
import sys
import zipfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from decimal import Decimal

ET=ZoneInfo('America/New_York')


def read(path):
    coverage=defaultdict(set)
    previous=None
    data=io.StringIO()
    w=csv.writer(data)
    w.writerow(['EndUTC','Open','High','Low','Close','Volume'])
    with path.open(encoding='utf-8-sig') as stream:
        for i,line in enumerate(stream,1):
            try:
                stamp,*values=line.strip().split(';')
                if not re.fullmatch(r'\d{8} \d{4}00',stamp) or len(values)!=5:
                    raise ValueError('Expected UTC minute OHLCV export')
                end=datetime.strptime(stamp,'%Y%m%d %H%M%S').replace(tzinfo=timezone.utc)
                if previous and end<=previous:
                    raise ValueError('Duplicate or unordered minute')
                previous=end
                o,h,l,c=prices=list(map(Decimal,values[:4]))
                if (not all(x.is_finite() and x>0 and x*4==int(x*4) for x in prices)
                        or not l<=min(o,c)<=max(o,c)<=h or int(values[-1])<0):
                    raise ValueError('Invalid OHLCV')
                local=end.astimezone(ET)
                coverage[local.date()].add(local.hour*60+local.minute)
                w.writerow([end.isoformat(),*values])
            except Exception as exc:
                raise ValueError(f'{path.name} line {i} - {exc}') from exc
    if previous is None:
        raise ValueError(f'Empty export {path.name}')
    return data.getvalue(),coverage


def pack(folder):
    files=sorted(p for p in folder.iterdir() if p.is_file() and
                 re.fullmatch(r'NQ (03|06|09|12)-\d\d\.Last(?: -Min)?\.txt',p.name,re.I))
    if not files:
        raise ValueError('No NQ MM-YY.Last.txt minute exports found')
    target=folder/'ATS-NQ-minutes.zip'
    report=io.StringIO()
    w=csv.writer(report)
    w.writerow(['Contract','DateET','Minutes0300_0930','Minutes0930_1600','InputSHA256'])
    seen=set()
    total=0
    with target.open('xb') as dest:
        try:
            with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED) as z:
                for p in files:
                    contract=p.name[:8].upper()
                    if contract in seen:
                        raise ValueError(f'Duplicate export for {contract}')
                    seen.add(contract)
                    data,dates=read(p)
                    with p.open('rb') as f:
                        sha=hashlib.file_digest(f,'sha256').hexdigest()
                    z.writestr(contract+'.csv',data)
                    for d,bars in sorted(dates.items()):
                        pre=len(bars.intersection(range(181,571)))
                        rth=len(bars.intersection(range(571,961)))
                        w.writerow([contract,d,pre,rth,sha])
                        total+=rth==390
                z.writestr('coverage.csv',report.getvalue())
        except BaseException:
            dest.close()
            target.unlink()
            raise
    print(target, 'Complete regular contract-days',total)


if __name__=='__main__':
    pack(Path(sys.argv[1]))
