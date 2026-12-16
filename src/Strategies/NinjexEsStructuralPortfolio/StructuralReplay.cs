using System;
using System.Globalization;
using System.IO;

namespace NinjaTrader.NinjaScript.Strategies
{
    // End-stamped Eastern bars. Keep account, order, and platform state outside this engine.
    internal sealed class StructuralReplay
    {
        internal const string Version = "1.0.0";
        internal const string Trades = "Date,Contract,Setup,Minute,Entry,ExitMinute,Exit,Reason,Net,High,Low,Within";
        internal const string Days = "Date,Contract,Status,AsiaEnd,AsiaHigh,PriorDate,PriorClose,Overnight,Premarket,Count";
        internal const string Events = "Date,Contract,Minute,Event,Setup,Value";
        private readonly Action<string,string> log;
        private readonly Action<string,DateTime,double> marker;
        private readonly string symbol;
        private readonly TimeZoneInfo east,uk;
        private DateTime day, refDate, priorDate;
        private int todayRef, prior, last, cutoff, onHigh, onLow, pmHigh, pmLow, asia;
        private int previous, blockHigh, pdcNext, free, count;
        private bool asiaTaken, reported;
        private string status;
        private Slot slot;

        // Read-only at the first RTH close for the paired MES experiment.
        internal int OvernightTicks { get { return onHigh-onLow; } }
        internal double FrozenAsiaHigh { get { return asia*.25; } }

        private sealed class Slot
        {
            internal string Setup;
            internal int Time, Fill, Peak, Low, Draw, Stop;
        }

        internal StructuralReplay(string contract, Action<string,string> output, Action<string,DateTime,double> mark)
        {
            symbol = contract;
            log = output;
            marker = mark;
            east = Zone("Eastern Standard Time","America/New_York");
            uk = Zone("GMT Standard Time","Europe/London");
        }

        private static TimeZoneInfo Zone(string windows,string iana)
        {
            try { return TimeZoneInfo.FindSystemTimeZoneById(windows); }
            catch (TimeZoneNotFoundException) { return TimeZoneInfo.FindSystemTimeZoneById(iana); }
        }

        private static string Csv(params object[] a)
        {
            return string.Join(",", Array.ConvertAll(a, v => Convert.ToString(v, CultureInfo.InvariantCulture)));
        }

        private string DateKey { get { return day.ToString("yyyy-MM-dd",CultureInfo.InvariantCulture); } }
        private void Note(int t,string action,string setup,double value)
        {
            log("events", Csv(DateKey,symbol,t,action,setup,value));
            if (marker != null) marker(action,day.AddMinutes(t),value);
        }

        private void Begin(DateTime d)
        {
            Finish();
            day = d;
            cutoff = (int)TimeZoneInfo.ConvertTime(DateTime.SpecifyKind(day.AddHours(8),
                DateTimeKind.Unspecified),uk,east).TimeOfDay.TotalMinutes;
            prior = todayRef;
            priorDate = refDate;
            status = "";
            reported = false;
            last = -360;
            onHigh = pmHigh = asia = previous = blockHigh = pdcNext = free = count = 0;
            onLow = pmLow = int.MaxValue;
            asiaTaken = false;
            slot = null;
        }

        internal void Finish()
        {
            if (day == DateTime.MinValue || reported) return;
            if (status == "") status = last != 960 ? "Partial" : prior == 0 ? "NoPrior" : "Complete";
            log("sessions",Csv(DateKey,symbol,status,cutoff,asia*.25,
                prior == 0 ? "" : priorDate.ToString("yyyy-MM-dd",CultureInfo.InvariantCulture),prior*.25,
                onHigh==0 ? 0 : (onHigh-onLow)*.25,pmHigh==0 ? 0 : (pmHigh-pmLow)*.25,count));
            reported = true;
        }

        private static int Ticks(double p)
        {
            if (!(p>0 && p<1000000) || Math.Abs(p*4-Math.Round(p*4))>1e-6)
                throw new InvalidDataException("Invalid ES tick price.");
            return (int)Math.Round(p*4);
        }

        internal void Bar(bool five,DateTime end,double open,double high,double low,double close)
        {
            int t=end.Hour*60+end.Minute;
            if (t>960 && t<=1080) return;
            if (t>1080) t-=1440;
            // Disjoint feeds avoid any dependence on tie order at identical end times.
            if ((!five && t<=180) || (five && t>240)) return;
            DateTime date=t<0 ? end.Date.AddDays(1) : end.Date;
            if (date<day) throw new InvalidDataException("Time went backwards. Start a new replay.");
            if (date!=day) Begin(date);
            if (five!=(t<=cutoff)) return;
            int o=Ticks(open),h=Ticks(high),l=Ticks(low),c=Ticks(close);
            if (h<Math.Max(o,c) || l>Math.Min(o,c) || end.Ticks%TimeSpan.TicksPerMinute!=0)
                throw new InvalidDataException("Bad OHLC or time.");
            // Keep the last observed RTH minute ending strictly before 16:00, even on a
            // short day or when the first loaded session lacks its overnight context.
            if (t>=570 && t<960) { refDate=day; todayRef=c; }
            if (reported) throw new InvalidDataException("Duplicate completed session.");
            if (status!="") return;
            if (t!=last+(five?5:1))
            {
                status="Gap_"+last+"_to_"+t;
                Note(t,"Gap","",0);
                slot=null;
                return;
            }
            last=t;
            if (t<=570)
            {
                onHigh=Math.Max(onHigh,h); onLow=Math.Min(onLow,l);
                if (t>180) { pmHigh=Math.Max(pmHigh,h); pmLow=Math.Min(pmLow,l); }
                if (t==cutoff) { asia=onHigh; Note(t,"AsiaHigh","Asia high",asia*.25); }
                if (t==570 && prior!=0) Note(t,"PriorClose","Prior close",prior*.25);
                return;
            }
            if (slot!=null) Manage(t,o,h,l,c);
            if (t==571) asiaTaken=o>asia;
            blockHigh=Math.Max(blockHigh,h);
            if (t<=900 && t%5==0 && !asiaTaken && blockHigh>asia)
            {
                asiaTaken=true;
                Candidate(t,"Asia high",asia);
            }
            if (t%5==0) blockHigh=0;
            if (t>=575 && t<=900 && t>=pdcNext && prior!=0 && previous<=prior && c>prior &&
                h-l<=30 && onHigh-onLow>=200 && (t>630 || pmHigh-pmLow>=140))
            {
                // A standalone reclaim consumes its own hour even if the combined book is busy.
                pdcNext=t+60;
                Candidate(t,"Prior close",prior);
            }
            previous=c;
            if (t==960) Finish();
        }

        private void Candidate(int t,string setup,int level)
        {
            if (t<free) { Note(t,"Overlap",setup,level*.25); return; }
            if (slot!=null) throw new InvalidDataException("Overlapping slot.");
            free=t+60;
            slot=new Slot { Setup=setup, Time=t };
            Note(t,"Signal",setup,level*.25);
        }

        private void Manage(int t,int o,int h,int l,int c)
        {
            var s=slot;
            if (s.Fill==0)
            {
                if (t!=s.Time+1) throw new InvalidDataException("Missing entry minute.");
                s.Fill=o;
                Note(s.Time,"Entry",s.Setup,o*.25);
            }
            bool gap=o<=s.Stop, hit=l<=s.Stop;
            int fill=gap ? o : hit ? s.Stop : c;
            int hi=(gap?o:h)-s.Fill, lo=(hit?fill:l)-s.Fill;
            s.Peak=Math.Max(s.Peak,hi);
            s.Low=Math.Min(s.Low,lo);
            s.Draw=Math.Max(s.Draw,s.Peak-lo);
            if (hit || t==s.Time+60)
            {
                int exit=gap ? t-1 : t;
                string why=gap ? "Open through" : hit ? "Stop" : "60m";
                log("trades",Csv(DateKey,symbol,s.Setup,s.Time,s.Fill*.25,exit,fill*.25,why,
                    (fill-s.Fill)*12.5-30,s.Peak*12.5,s.Low*12.5,s.Draw*12.5));
                Note(exit,"Exit",s.Setup,fill*.25);
                count++;
                slot=null;
                return;
            }
            // 80 ticks = $1,000 gross. Integer division rounds down. No same-bar arming.
            if (s.Peak>=80 && s.Fill+s.Peak/2>s.Stop)
            {
                s.Stop=s.Fill+s.Peak/2;
                Note(t,"Protect",s.Setup,s.Stop*.25);
            }
        }
    }
}
