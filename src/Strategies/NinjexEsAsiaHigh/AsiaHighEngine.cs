using System;
using System.Globalization;
using System.IO;

namespace NinjaTrader.NinjaScript.Strategies
{
    // No dependency on account, order APIs, wall clock or NT callback ordering at equal timestamps.
    internal sealed class AsiaHighEngine
    {
        internal const string Version = "1.0.0";
        internal const string Header = "Date,Contract,AsiaEndET,AsiaH,Open,Status,MinuteET,Entry,EndET,Exit,Gross,Net,Peak,Low,WithinDD,LondonAbove,ClosedAbove,RunNet,RunDD,Reason";
        private readonly TimeZoneInfo eastern, london;
        private readonly string contract;
        private readonly Action<string,string> write;
        private readonly bool simulation;
        private readonly Action<string,DateTime,double> marker;
        private DateTime day;
        private int cutoff, last, signal;
        private double high, nyOpen, blockHigh, entry, exit, peak, low, within, balance, watermark, maxDD;
        private bool finished, londonAbove, closedAbove, pendingSim;
        private string error;
        private static TimeZoneInfo Zone(string windows, string unix)
        {
            try { return TimeZoneInfo.FindSystemTimeZoneById(windows); }
            catch (TimeZoneNotFoundException) { return TimeZoneInfo.FindSystemTimeZoneById(unix); }
        }

        internal AsiaHighEngine(string instrument, bool simulate, Action<string,string> log,
                                Action<string,DateTime,double> draw)
        {
            eastern = Zone("Eastern Standard Time", "America/New_York");
            london = Zone("GMT Standard Time", "Europe/London");
            contract = instrument;
            simulation = simulate;
            write = log;
            marker = draw;
        }

        internal int Cutoff(DateTime date)
        {
            DateTime start = DateTime.SpecifyKind(date.Date.AddHours(8), DateTimeKind.Unspecified);
            return (int)TimeZoneInfo.ConvertTime(start, london, eastern).TimeOfDay.TotalMinutes;
        }

        private static string Csv(params object[] values)
        {
            return string.Join(",", Array.ConvertAll(values, x => Convert.ToString(x, CultureInfo.InvariantCulture)));
        }

        private string DateKey { get { return day.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture); } }

        private void Begin(DateTime date)
        {
            Close();
            day = date;
            cutoff = Cutoff(day);
            last = -360;
            signal = 0;
            high = nyOpen = blockHigh = entry = exit = peak = low = within = 0;
            error = "";
            finished = londonAbove = closedAbove = pendingSim = false;
        }

        private void Event(string kind, int m, double price)
        {
            write("events", Csv(DateKey, contract, kind, m, price));
            if (marker != null) marker(kind, day.AddMinutes(m), price);
        }

        private static bool Valid(double price)
        {
            return price > 0 && price % .25 == 0;
        }

        // ET end stamps. Primary five-minute bars through London open, one-minute bars thereafter.
        internal void Bar(bool primary, DateTime end, double o, double h, double l, double c)
        {
            int clock = end.Hour * 60 + end.Minute;
            if (pendingSim && !primary && end.Date == day && clock == 961 && Valid(o))
                SimExit(clock,o);
            if (clock > 960 && clock <= 1080) return;
            int m = clock > 1080 ? clock - 1440 : clock;
            DateTime date = m < 0 ? end.Date.AddDays(1) : end.Date;
            int split = date == day ? cutoff : Cutoff(date);
            if (primary != (m <= split)) return;
            if (date < day) throw new InvalidDataException("Data moved backwards. Restart with a new run.");
            if (date != day) Begin(date);
            if (finished || error.Length != 0) return;
            if (m != last + (primary ? 5 : 1) || end.Ticks % TimeSpan.TicksPerMinute != 0)
                error = "UnexpectedEnd_" + m + "_after_" + last;
            else if (!Valid(o) || !Valid(h) || !Valid(l) || !Valid(c) || h < Math.Max(o,c) || l > Math.Min(o,c))
                error = "InvalidOHLC_" + m;
            if (error.Length != 0)
            {
                write("events", Csv(DateKey,contract,error,m,""));
                Finish();
                return;
            }
            last = m;
            if (primary)
            {
                high = Math.Max(high,h);
                if (m == cutoff) Event("AsiaHigh",m,high);
                return;
            }
            if (m <= 570)
            {
                londonAbove |= h > high;
                return;
            }
            if (m == 571) nyOpen = o;
            if (pendingSim) SimExit(m,o);
            if (signal == 0 && nyOpen <= high && m <= 900)
            {
                blockHigh = Math.Max(blockHigh,h);
                if (m % 5 == 0)
                {
                    if (blockHigh >= high + .25)
                    {
                        signal = m;
                        closedAbove = c > high;
                        Event("Probe",m,blockHigh);
                    }
                    blockHigh = 0;
                }
            }
            if (signal != 0 && m > signal && m <= signal+60)
            {
                if (m == signal+1)
                {
                    entry = o;
                    Event("Entry",signal,entry);
                }
                peak = Math.Max(peak,(h-entry)*50);
                low = Math.Min(low,(l-entry)*50);
                within = Math.Max(within,peak-(l-entry)*50);
                write("path",Csv(DateKey,contract,m,o,h,l,c,(c-entry)*50,peak,-low,within));
                if (m == signal+60)
                {
                    exit = c;
                    Event("Exit",m,c);
                    pendingSim = simulation;
                }
            }
            if (m == 960) Finish();
        }

        private void SimExit(int m, double o)
        {
            write("simulation",Csv(DateKey,contract,signal,entry+.25,m-1,o-.25,5,(o-entry-.50)*50-5));
            pendingSim = false;
        }

        internal void Close()
        {
            Finish();
            if (pendingSim) write("events",Csv(DateKey,contract,"SimExitUnavailable",last,""));
            pendingSim = false;
        }

        internal void Finish()
        {
            if (day == default(DateTime) || finished) return;
            finished = true;
            if (last != 960 && error.Length == 0) error = "IncompleteAfter_" + last;
            string status = error.Length > 0 ? "Invalid" : signal > 0 ? "Trade" : nyOpen > high ? "Above" : "NoProbe";
            bool trade = status == "Trade";
            double gross = (exit-entry)*50;
            if (trade)
            {
                maxDD = Math.Max(maxDD,Math.Max(within,watermark-balance-low));
                watermark = Math.Max(watermark,balance+peak);
                balance += gross-30;
                maxDD = Math.Max(maxDD,watermark-balance);
            }
            write("sessions",Csv(DateKey,contract,cutoff,high,nyOpen,status,
                trade ? (object)signal : null,trade ? (object)entry : null,trade ? (object)(signal+60) : null,
                trade ? (object)exit : null,trade ? (object)gross : null,trade ? (object)(gross-30) : null,
                trade ? (object)peak : null,trade ? (object)low : null,trade ? (object)within : null,
                londonAbove,trade ? (object)closedAbove : null,balance,maxDD,trade ? "Time" : error));
        }
    }
}
