"""Generate an independent chronological minute stream for the C# replay harness."""
from pathlib import Path
import sys
import pandas as pd
from es_directional_data import minute_tape


def run(study,archive,calendar,output):
    dates=pd.read_csv(calendar)
    five=pd.read_csv(study/'five_minute.csv.gz',parse_dates=['AsOfET'])
    asia={d:g for d,g in five.groupby('Date')}
    with output.open('w') as dst:
        for contract,df in minute_tape(study,archive):
            for d in dates.loc[dates.Contract==contract,'Date']:
                midnight=pd.Timestamp(d)
                a=midnight+pd.Timedelta(minutes=int(dates.loc[dates.Date==d,'AsiaEndET'].iloc[0]))
                x=df.loc[(df.index>a)&(df.index<=midnight+pd.Timedelta(hours=16))].sort_index()
                dst.write('#'+contract+'|'+d+'\n')
                first=asia[d]
                first=first.loc[first.AsOfET<=a].set_index('AsOfET')
                first[['Open','High','Low','Close']].set_axis(((first.index-midnight)//pd.Timedelta(minutes=1))).to_csv(dst,header=False)
                # End minute relative to Eastern midnight. Ignore prices outside the day.
                x.iloc[:,:4].set_axis(((x.index-midnight)//pd.Timedelta(minutes=1))).to_csv(dst,header=False)


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
