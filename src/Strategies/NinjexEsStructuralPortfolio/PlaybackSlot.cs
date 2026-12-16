using System;

namespace Ninjex.ESResearch
{
    public enum PlaybackPeriod { PlaybackDates, Phase3A, Phase3B, Phase3C }
}

namespace NinjaTrader.NinjaScript.Strategies
{
    // Date presets are optional. No expiry, expected trade count or reference file
    // is used to generate signals. PlaybackDates follows the Playback connection.
    internal sealed class StructuralPlaybackWindow
    {
        internal readonly string Id;
        internal readonly DateTime First, Last;
        internal readonly int Sessions, Trades;

        internal StructuralPlaybackWindow(global::Ninjex.ESResearch.PlaybackPeriod period)
        {
            switch (period)
            {
                case global::Ninjex.ESResearch.PlaybackPeriod.PlaybackDates:
                    Id = "PlaybackDates";
                    First = DateTime.MinValue;
                    Last = DateTime.MaxValue;
                    break;
                case global::Ninjex.ESResearch.PlaybackPeriod.Phase3A:
                    Id = "3A";
                    First = new DateTime(2025,4,1);
                    Last = new DateTime(2025,4,2);
                    Sessions = 2;
                    Trades = 2;
                    break;
                case global::Ninjex.ESResearch.PlaybackPeriod.Phase3B:
                    Id = "3B";
                    First = new DateTime(2025,3,19);
                    Last = new DateTime(2025,4,11);
                    Sessions = 18;
                    Trades = 11;
                    break;
                case global::Ninjex.ESResearch.PlaybackPeriod.Phase3C:
                    Id = "3C";
                    First = new DateTime(2025,2,28);
                    Last = new DateTime(2025,3,12);
                    Sessions = 9;
                    Trades = 9;
                    break;
                default: throw new ArgumentOutOfRangeException("period");
            }
        }

        internal bool FollowsPlayback { get { return Sessions == 0; } }

        internal bool Includes(DateTime time)
        {
            return time.Date >= First && time.Date <= Last &&
                time.DayOfWeek != DayOfWeek.Saturday && time.DayOfWeek != DayOfWeek.Sunday;
        }

        internal bool HasCoverage(int sessions, int fillsClosed, int referenceTrades)
        {
            if (sessions == 0 || fillsClosed != referenceTrades) return false;
            return FollowsPlayback || (sessions == Sessions && fillsClosed == Trades);
        }

        internal string Summary(int sessions, int fillsClosed)
        {
            if (FollowsPlayback)
                return sessions+(sessions==1 ? " complete session | " : " complete sessions | ")+
                    fillsClosed+(fillsClosed==1 ? " simulated trade" : " simulated trades");
            return sessions+"/"+Sessions+" complete sessions | "+fillsClosed+"/"+Trades+" simulated trades";
        }
    }

    // One indivisible simulated ES. The reference engine owns signal timing and overlap.
    // This object never receives a virtual entry, exit, high-water mark or stop instruction.
    internal sealed class PlaybackSlot
    {
        internal enum Phase { AwaitBuy, Long, AwaitStop, AwaitCancel, ReadySell, AwaitSell, Closed }
        internal enum Request { None, Place, Amend, Cancel, Sell }

        internal readonly DateTime Signal;
        internal readonly string Setup, Key;
        internal Phase State { get; private set; }
        internal DateTime Opened { get; private set; }
        internal double Entry { get; private set; }
        internal double Stop { get; private set; }
        internal string Reason { get; private set; }
        internal int Marks { get; private set; }
        internal double High { get; private set; }
        internal double Low { get; private set; }
        internal double Within { get; private set; }
        private DateTime lastEnd, pendingSince;
        private double firstHigh, completedHigh, desired;

        internal PlaybackSlot(DateTime signal, string setup)
        {
            Signal = lastEnd = pendingSince = signal;
            Setup = setup;
            Key = signal.ToString("yyyyMMdd_HHmm",System.Globalization.CultureInfo.InvariantCulture);
            State = Phase.AwaitBuy;
        }

        internal void Buy(DateTime time, double price)
        {
            if (State != Phase.AwaitBuy || price <= 0 || time < Signal || time >= Signal.AddMinutes(1))
                throw new InvalidOperationException("Unexpected or late entry fill.");
            Entry = firstHigh = completedHigh = price;
            Opened = time;
            State = Phase.Long;
        }

        private void Mark(double price)
        {
            double value = (price-Entry)*50;
            High = Math.Max(High,value);
            Low = Math.Min(Low,value);
            Within = Math.Max(Within,High-value);
        }

        internal void Last(DateTime time, double price)
        {
            if (State == Phase.AwaitBuy || State == Phase.Closed || time < Opened) return;
            Mark(price);
            Marks++;
            // A market order may fill after the high of the entry minute.
            if (time < Signal.AddMinutes(1)) firstHigh = Math.Max(firstHigh,price);
        }

        internal void Completed(DateTime end, double high)
        {
            if (end <= Signal || State == Phase.Closed) return;
            if (end != lastEnd.AddMinutes(1)) throw new InvalidOperationException("Missing or repeated execution minute.");
            lastEnd = end;
            if (State == Phase.AwaitBuy) throw new InvalidOperationException("Entry was not filled in the signal minute.");
            if (end >= Signal.AddMinutes(60)) return;
            completedHigh = Math.Max(completedHigh,end == Signal.AddMinutes(1) ? firstHigh : high);
            int gain = (int)Math.Round((completedHigh-Entry)*4);
            if (gain >= 80) desired = Entry + (gain/2)*.25;
        }

        // Set the state BEFORE handing a request to NinjaTrader. Playback callbacks can
        // run inside order methods. Only a confirmed cancellation permits a market exit.
        internal Request Next(DateTime time, double bid)
        {
            if (State == Phase.Closed) return Request.None;
            if (State == Phase.AwaitBuy || State == Phase.AwaitStop ||
                State == Phase.AwaitCancel || State == Phase.AwaitSell)
            {
                if (time >= pendingSince.AddSeconds(10))
                    throw new InvalidOperationException("Playback order acknowledgement timeout "+State);
                return Request.None;
            }
            if (State == Phase.ReadySell)
            {
                pendingSince = time;
                State = Phase.AwaitSell;
                return Request.Sell;
            }
            bool expired = time >= Signal.AddMinutes(60);
            if (expired || (time >= lastEnd && desired > Stop && !(bid > desired)))
            {
                Reason = expired ? "Time" : (bid > 0 ? "Through" : "NoBid");
                pendingSince = time;
                if (Stop > 0)
                {
                    State = Phase.AwaitCancel;
                    return Request.Cancel;
                }
                State = Phase.AwaitSell;
                return Request.Sell;
            }
            if (time < lastEnd || desired <= Stop) return Request.None;
            bool amend = Stop > 0;
            Stop = desired;
            pendingSince = time;
            State = Phase.AwaitStop;
            return amend ? Request.Amend : Request.Place;
        }

        internal void Acknowledge(double price)
        {
            if (State == Phase.AwaitStop && price == Stop) State = Phase.Long;
        }

        internal void Cancelled()
        {
            if (State != Phase.AwaitCancel) throw new InvalidOperationException("Unexpected stop cancellation.");
            State = Phase.ReadySell;
        }

        internal void Sell(bool stopped, double price)
        {
            // A fill during cancellation wins. Never send a second sell.
            if (stopped)
            {
                if (Stop <= 0 || (State != Phase.AwaitCancel && State != Phase.AwaitStop && State != Phase.Long))
                    throw new InvalidOperationException("Unexpected stop fill.");
                Reason = "Stop";
            }
            else if (State != Phase.AwaitSell) throw new InvalidOperationException("Unexpected market exit.");
            Mark(price);
            State = Phase.Closed;
        }
    }
}
