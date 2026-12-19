using System;
using System.ComponentModel.DataAnnotations;
using System.Globalization;
using System.IO;
using System.Text;
using NinjaTrader.Data;

namespace NinjaTrader.NinjaScript.Strategies
{
    // Single instrument. No orders, callbacks to the web service or historical backfill.
    public sealed class NinjexEdgeLabCapture : Strategy
    {
        private readonly object sync = new object();
        private StreamWriter writer;
        private string path;
        private long rows;
        private DateTime previous;
        private bool failed;

        [NinjaScriptProperty]
        [Display(Name = "I selected Market Replay (not Historical)", GroupName = "Source", Order = 1)]
        public bool ConfirmMarketReplay { get; set; }

        [NinjaScriptProperty]
        [Display(Name = "Historical with provider-confirmed bid/ask stamps", GroupName = "Source", Order = 2)]
        public bool ConfirmStampedHistorical { get; set; }

        protected override void OnStateChange()
        {
            if (State == State.SetDefaults)
            {
                Name = "NinjexEdgeLabCapture";
                Description = "EdgeLab NQ or MNQ Playback101 local trade and quote recorder only.";
                Calculate = Calculate.OnBarClose;
                IsExitOnSessionCloseStrategy = false;
                ConfirmMarketReplay = false;
                ConfirmStampedHistorical = false;
            }
            else if (State == State.Realtime)
            {
                lock (sync)
                {
                    if (writer != null || path != null) return;
                    try
                    {
                        if (Account == null || Account.Name != "Playback101" ||
                            NinjaTrader.Cbi.Connection.PlaybackConnection == null ||
                            NinjaTrader.Core.Globals.GeneralOptions.TimeZoneInfo.Id != "Eastern Standard Time" ||
                            (Instrument.MasterInstrument.Name != "NQ" && Instrument.MasterInstrument.Name != "MNQ"))
                        {
                            Print(Name + " | No capture. Requires Playback101, ET and NQ or MNQ.");
                            return;
                        }
                        if (ConfirmMarketReplay && ConfirmStampedHistorical)
                        {
                            Print(Name + " | No capture. Select only one source.");
                            return;
                        }
                        string source = ConfirmMarketReplay ? "declared_market_replay" :
                            ConfirmStampedHistorical ? "declared_stamped_history" : "unknown";
                        string label = Instrument.FullName.Replace(' ', '_') + "_" + source + "_";
                        string folder = Path.Combine(NinjaTrader.Core.Globals.UserDataDir,
                            "NinjexData", Name, label + Guid.NewGuid().ToString("N"));
                        Directory.CreateDirectory(folder);
                        path = Path.Combine(folder, label + "ticks.csv");
                        writer = new StreamWriter(path + ".partial", false, new UTF8Encoding(false), 65536);
                        writer.WriteLine("EL1," + Instrument.FullName + "," +
                            source + ",ET");
                        writer.WriteLine("seq,time_et,last,bid,ask,volume");
                        Print(Name + " | " + Instrument.FullName + " | " + path);
                    }
                    catch (Exception ex) { Fail(ex.Message); }
                }
            }
            else if (State == State.Terminated)
            {
                lock (sync)
                {
                    if (writer == null) return;
                    try
                    {
                        writer.Dispose();
                        if (!failed && rows > 0)
                        {
                            File.Move(path + ".partial", path);
                            Print(Name + " | Closed " + rows + " Last events | " + path);
                        }
                        else Print(Name + " | Incomplete capture, discard partial file.");
                    }
                    catch (Exception ex) { Fail(ex.Message); }
                    finally { writer = null; }
                }
            }
        }

        private void Fail(string message)
        {
            failed = true;
            Print(Name + " | INVALID | " + message);
        }

        protected override void OnBarUpdate() { }

        protected override void OnMarketData(MarketDataEventArgs e)
        {
            if (State != State.Realtime || e.MarketDataType != MarketDataType.Last) return;
            lock (sync)
            {
                if (failed || writer == null) return;
                if (e.Time < previous)
                {
                    Fail("Playback time moved backwards. Start a new capture.");
                    return;
                }
                previous = e.Time;
                try
                {
                    writer.WriteLine(string.Format(CultureInfo.InvariantCulture,
                        "{0},{1:yyyyMMdd HHmmss.fffffff},{2:R},{3:R},{4:R},{5}",
                        ++rows, e.Time, e.Price, e.Bid, e.Ask, e.Volume));
                }
                catch (Exception ex) { Fail(ex.Message); }
            }
        }
    }
}
