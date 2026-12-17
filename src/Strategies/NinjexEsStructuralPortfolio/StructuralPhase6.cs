using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;

namespace NinjaTrader.NinjaScript.Strategies
{
    // Optional membership of the original 761-session study. Dates only; no prices,
    // expected signals, directions, counts or P&L. An unrestricted run does not use it.
    internal sealed class StructuralSample
    {
        internal readonly DateTime Start, End;
        private readonly HashSet<DateTime> omitted = new HashSet<DateTime>();

        private static readonly string[] Ranges = {
            "12-23 20230918 20231208 20231123 20231124",
            "03-24 20231212 20240308 20231225 20231226 20231227 20240101 20240115 20240219",
            "06-24 20240312 20240614 20240329 20240527",
            "09-24 20240618 20240913 20240619 20240703 20240704 20240711 20240902",
            "12-24 20240917 20241213 20241024 20241128 20241129",
            "03-25 20241216 20250314 20241224 20241225 20250101 20250109 20250120 20250217",
            "06-25 20250318 20250613 20250418 20250526",
            "09-25 20250617 20250912 20250619 20250703 20250704 20250825 20250901",
            "12-25 20250916 20251212 20251127 20251128",
            "03-26 20251216 20260313 20251223 20251224 20251225 20260101 20260119 20260216",
            "06-26 20260316 20260612 20260403 20260407 20260525 20260609 20260610",
            "09-26 20260622 20260911 20260625 20260703 20260907",
            "12-26 20260915 20261113 20261012 20261105 20261106",
        };

        private static DateTime Parse(string text)
        {
            return DateTime.ParseExact(text,"yyyyMMdd",CultureInfo.InvariantCulture);
        }

        internal StructuralSample(string contract)
        {
            foreach (string row in Ranges)
            {
                string[] f = row.Split(' ');
                if (contract != "ES "+f[0]) continue;
                Start = Parse(f[1]);
                End = Parse(f[2]);
                for (int j=3; j<f.Length; j++) omitted.Add(Parse(f[j]));
                return;
            }
            throw new InvalidOperationException("No study calendar for "+contract+". Uncheck Match Phase 5 dates to follow Playback.");
        }

        internal bool Contains(DateTime d)
        {
            return d.Date >= Start && d.Date <= End && d.DayOfWeek != DayOfWeek.Saturday &&
                d.DayOfWeek != DayOfWeek.Sunday && !omitted.Contains(d.Date);
        }
    }

    // Consume each completed RTH minute once. The reference owns core reservations.
    // A core signal takes precedence even if native daily loss protection later skips it.
    internal sealed class StructuralShorts
    {
        private readonly double asia;
        private readonly bool narrow;
        private bool tested, done;
        private double open, blockLow = double.MaxValue;

        internal StructuralShorts(double high, int widthTicks)
        {
            asia = high;
            narrow = widthTicks < 200;
        }

        internal string Minute(int t, double o, double low, double close, string core)
        {
            if (core != null) { done = true; return core; }
            if (done || t > 720) return null;
            if (t == 571) { open = o; done = open <= asia; }
            if (done) return null;
            blockLow = Math.Min(blockLow,low);
            if (t%5 != 0) return null;
            bool touched = blockLow <= asia;
            blockLow = double.MaxValue;
            if (!tested && touched && close != asia)
            {
                tested = true;
                if (close < asia) { done = true; return "AH_F"; }
            }
            if (t == 585 && narrow && close > open) { done = true; return "OFF_F"; }
            return null;
        }
    }

    // Measured on completed ES minutes only, including the signal minute.
    // Keep the raw setup stream intact even when the risk policy refuses an entry.
    internal sealed class StructuralRisk
    {
        internal const string Version = "Protected1", SmallVersion = "ProtectedSmall1";
        internal const int MesTicks=128, EsTicks=80, ShortTicks=48, DailyLimit=1400;
        private readonly double[] highs=new double[5], lows=new double[5];
        private int count;
        private double opening;
        internal bool Reduced { get; private set; }
        internal void Minute(int t,double high,double low)
        {
            if (t==571) { count=0; opening=0; Reduced=false; }
            if (t!=571+count || high<low || low<=0)
                throw new InvalidDataException("Missing risk context, restart before the ES open.");
            highs[count%5]=high;
            lows[count%5]=low;
            if (++count<5) return;
            double hi=highs[0], lo=lows[0];
            for (int i=1;i<5;i++) { hi=Math.Max(hi,highs[i]); lo=Math.Min(lo,lows[i]); }
            if (count==5) opening=hi-lo;
            Reduced=opening>=20 || hi-lo>=15;
        }

        internal static int Budget(bool small) { return small ? 600 : DailyLimit; }
        internal static int ShortSize(bool small) { return small ? 2 : 4; }
        internal static int LongSize(bool es,bool reduced,double dayNet,bool stopped,bool small=false)
        {
            if (stopped || dayNet<=-Budget(small)) return 0;
            if (es) return !reduced && dayNet+DailyLimit>=EsTicks*12.5+30 ? 1 : 0;
            int affordable=(int)Math.Floor((Budget(small)+dayNet)/(MesTicks*1.25+4));
            int maximum=small ? (reduced ? 1 : 3) : (reduced ? 2 : 7);
            return Math.Min(maximum,affordable);
        }
    }

    // One paired ES publisher and one MES consumer in the same NinjaTrader process.
    // No order calls cross chart threads. Only the MES chart consumes messages, on
    // its own Last events. Neither chart reads recorded signals or a results file.
    internal sealed class StructuralPipe
    {
        internal sealed class Message
        {
            internal readonly DateTime At;
            internal readonly string Kind, Detail;
            internal readonly double Price;
            internal readonly bool Reduced;
            internal Message(DateTime at, string kind, string detail, double price,bool reduced=false)
            { At=at; Kind=kind; Detail=detail; Price=price; Reduced=reduced; }
            internal bool Short { get { return Detail=="AH_F" || Detail=="OFF_F"; } }
            internal string Key { get { return At.ToString("yyyyMMdd_HHmm",CultureInfo.InvariantCulture); } }
        }

        private static readonly object Registry = new object();
        private static readonly Dictionary<string,StructuralPipe> Sources = new Dictionary<string,StructuralPipe>();
        internal readonly string Symbol, Id;
        internal readonly bool Study;
        private readonly Queue<Message> queue = new Queue<Message>();
        private bool joined, started;
        private volatile bool closed, available;
        private long heartbeat;

        private StructuralPipe(string symbol,string id,bool study) { Symbol=symbol; Id=id; Study=study; }
        internal static StructuralPipe Publish(string es, string id, bool study)
        {
            lock (Registry)
            {
                if (Sources.ContainsKey(es)) throw new InvalidOperationException("Duplicate ES publisher for "+es);
                StructuralPipe pipe = new StructuralPipe(es,id,study);
                Sources.Add(es,pipe);
                return pipe;
            }
        }

        internal static StructuralPipe Join(string mes)
        {
            lock (Registry)
            {
                StructuralPipe p;
                if (!Sources.TryGetValue(mes.Substring(1),out p) || p.closed)
                    throw new InvalidOperationException("Enable the matching ES signal publisher first, with Playback paused.");
                lock (p.queue)
                {
                    if (p.joined || p.started)
                        throw new InvalidOperationException("Source already paired or in progress. Restart both charts paused.");
                    p.joined = true;
                    return p;
                }
            }
        }

        internal void End()
        {
            lock (Registry)
            {
                closed = true;
                StructuralPipe current;
                if (Sources.TryGetValue(Symbol,out current) && current==this) Sources.Remove(Symbol);
            }
        }
        internal bool Closed { get { return closed; } }
        internal bool Empty { get { return !available; } }
        internal DateTime LastMinute { get { return new DateTime(System.Threading.Interlocked.Read(ref heartbeat)); } }
        internal void Beat(DateTime end)
        {
            System.Threading.Interlocked.Exchange(ref heartbeat,end.Ticks);
            if (!available) return;
            lock (queue)
            {
                // An excluded warm-up day need not have MES ticks.
                foreach (Message message in queue)
                {
                    if (message.Kind=="Skipped") continue;
                    if (end>=message.At.AddMinutes(2))
                        throw new InvalidDataException("MES has not received "+message.Key+
                            ". Check matching MES Last ticks and restart the pair.");
                    break;
                }
            }
        }
        internal void Send(DateTime at,string kind,string detail,double price,bool reduced=false)
        {
            lock (queue)
            {
                if (closed) throw new InvalidOperationException("Playback pair is closed.");
                if (!joined) throw new InvalidOperationException("MES is not paired. Pause and enable both before starting playback.");
                started = true;
                queue.Enqueue(new Message(at,kind,detail,price,reduced));
                available=true;
            }
        }
        internal Message Read(DateTime now)
        {
            lock (queue)
            {
                if (queue.Count==0 || queue.Peek().At>now) return null;
                Message m=queue.Dequeue();
                available=queue.Count>0;
                return m;
            }
        }
    }
}
