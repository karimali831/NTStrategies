using System;
using System.Collections.Generic;
using System.ComponentModel.DataAnnotations;
using System.Globalization;
using System.IO;
using System.Text.RegularExpressions;
using System.Windows.Media;
using NinjaTrader.Data;
using NinjaTrader.Gui;
using NinjaTrader.NinjaScript.DrawingTools;

namespace NinjaTrader.NinjaScript.Strategies
{
    public class NinjexEsAsiaHigh : Strategy
    {
        private AsiaHighEngine engine;
        private Dictionary<string,StreamWriter> writers;
        private string directory;
        private bool failed;

        [NinjaScriptProperty]
        [Display(Name="Include virtual simulation", GroupName="Research", Order=1)]
        public bool SimulateFills { get; set; }

        [NinjaScriptProperty]
        [Display(Name="Show chart markers", GroupName="Research", Order=2)]
        public bool ShowMarkers { get; set; }

        protected override void OnStateChange()
        {
            if (State == State.SetDefaults)
            {
                Name = "NinjexEsAsiaHigh";
                Description = "ES Asia High 1.0.0 | Research and virtual fills only. No orders.";
                Calculate = Calculate.OnBarClose;
                IsOverlay = true;
                IsExitOnSessionCloseStrategy = false;
                BarsRequiredToTrade = 0;
                IsInstantiatedOnEachOptimizationIteration = true;
                ShowMarkers = true;
                SimulateFills = false;
            }
            else if (State == State.Configure)
            {
                AddDataSeries(BarsPeriodType.Minute,1);
            }
            else if (State == State.DataLoaded)
            {
                if (Calculate != Calculate.OnBarClose || BarsPeriod.BarsPeriodType != BarsPeriodType.Minute
                    || BarsPeriod.Value != 5 || !Regex.IsMatch(Instrument.FullName, @"^ES (03|06|09|12)-[0-9]{2}$")
                    || TickSize != .25 || Instrument.MasterInstrument.PointValue != 50)
                    throw new InvalidOperationException("Select an individual ES quarterly expiry, 5 Minute, On bar close.");
                string zone = NinjaTrader.Core.Globals.GeneralOptions.TimeZoneInfo.Id;
                if (zone != "Eastern Standard Time" && zone != "America/New_York" && zone != "US/Eastern")
                    throw new InvalidOperationException("Set NinjaTrader platform time zone to US Eastern.");
                foreach (var series in BarsArray)
                    if (series.TradingHours.Name != "CME US Index Futures ETH")
                        throw new InvalidOperationException("Use CME US Index Futures ETH on both series.");
                failed = false;
                directory = Path.Combine(NinjaTrader.Core.Globals.UserDataDir,"NinjexData",Name,AsiaHighEngine.Version,
                    Instrument.FullName.Replace(' ','_'),DateTime.UtcNow.ToString("yyyyMMdd_HHmmss",CultureInfo.InvariantCulture)
                    + "_" + Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(directory);
                writers = new Dictionary<string,StreamWriter>();
                try
                {
                    OpenLog("sessions",AsiaHighEngine.Header);
                    OpenLog("events","Date,Contract,Event,MinuteET,Price");
                    OpenLog("path","Date,Contract,EndMinuteET,Open,High,Low,Close,OpenPnL,MFE,MAE,WithinDD");
                    if (SimulateFills) OpenLog("simulation","Date,Contract,EntryMinuteET,Entry,ExitMinuteET,Exit,Fees,Net");
                    engine = new AsiaHighEngine(Instrument.FullName,SimulateFills,LogRow,Mark);
                    Print(Name+" v"+AsiaHighEngine.Version+" | No orders | "+directory);
                }
                catch { DisposeLogs(); throw; }
            }
            else if (State == State.Terminated && writers != null)
            {
                try { if (engine != null && !failed) engine.Close(); }
                finally { engine = null; DisposeLogs(); }
            }
        }

        private void OpenLog(string key,string header)
        {
            var writer = new StreamWriter(Path.Combine(directory,key+".csv"),false);
            writers.Add(key,writer);
            writer.WriteLine(header);
            writer.Flush();
        }

        private void LogRow(string key,string row)
        {
            writers[key].WriteLine(row);
            if (key != "path")
            {
                writers[key].Flush();
                writers["path"].Flush();
            }
        }

        private void DisposeLogs()
        {
            foreach (var stream in writers.Values) stream.Dispose();
            writers = null;
        }

        protected override void OnBarUpdate()
        {
            int i = BarsInProgress;
            if (engine == null || failed || i > 1 || CurrentBars[i] < 0) return;
            try
            {
                engine.Bar(i==0,Times[i][0],Opens[i][0],Highs[i][0],Lows[i][0],Closes[i][0]);
            }
            catch (Exception e)
            {
                failed = true;
                Print(Name+" | Run invalid | "+e.Message);
                throw;
            }
        }

        private void Mark(string kind,DateTime time,double price)
        {
            if (!ShowMarkers || ChartControl == null) return;
            string tag = "NinjexAH_"+time.ToString("yyyyMMdd",CultureInfo.InvariantCulture)+"_"+kind;
            if (kind=="AsiaHigh")
                Draw.Line(this,tag,false,time,price,time.Date.AddHours(16),price,Brushes.SteelBlue,DashStyleHelper.Dash,2);
            else if (kind=="Probe")
                Draw.Dot(this,tag,false,time,price,Brushes.DarkOrange);
            else if (kind=="Entry")
                Draw.ArrowUp(this,tag,false,time.AddMinutes(5),price,Brushes.LimeGreen);
            else if (kind=="Exit")
                Draw.ArrowDown(this,tag,false,time,price,Brushes.OrangeRed);
        }
    }
}
