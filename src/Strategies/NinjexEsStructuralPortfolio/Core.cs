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
    public class NinjexEsStructuralPortfolio : Strategy
    {
        private StructuralReplay replay;
        private Dictionary<string,StreamWriter> logs;
        private bool failed;

        [NinjaScriptProperty]
        [Display(Name="Show reference and trade markers",GroupName="Replay",Order=1)]
        public bool ShowMarkers { get; set; }

        protected override void OnStateChange()
        {
            if (State==State.SetDefaults)
            {
                Name="NinjexEsStructuralPortfolio";
                Description="Structural portfolio 1.0.0 | One virtual ES. Completed bars only. Never sends an order.";
                Calculate=Calculate.OnBarClose;
                IsOverlay=true;
                BarsRequiredToTrade=0;
                IsExitOnSessionCloseStrategy=false;
                IsInstantiatedOnEachOptimizationIteration=true;
                ShowMarkers=true;
            }
            else if (State==State.Configure)
                AddDataSeries(BarsPeriodType.Minute,1);
            else if (State==State.DataLoaded)
            {
                if (Calculate!=Calculate.OnBarClose || BarsPeriod.BarsPeriodType!=BarsPeriodType.Minute ||
                    BarsPeriod.Value!=5 || !Regex.IsMatch(Instrument.FullName,@"^ES (03|06|09|12)-[0-9]{2}$") ||
                    TickSize!=.25 || Instrument.MasterInstrument.PointValue!=50)
                    throw new InvalidOperationException("Select ES quarterly expiry, 5 Minute, On bar close.");
                string zone=NinjaTrader.Core.Globals.GeneralOptions.TimeZoneInfo.Id;
                if (zone!="Eastern Standard Time" && zone!="America/New_York" && zone!="US/Eastern")
                    throw new InvalidOperationException("Use the US Eastern platform time zone.");
                foreach (var series in BarsArray)
                    if (series.TradingHours.Name!="CME US Index Futures ETH")
                        throw new InvalidOperationException("Use CME US Index Futures ETH.");
                string path=Path.Combine(NinjaTrader.Core.Globals.UserDataDir,"NinjexData",Name,StructuralReplay.Version,
                    Instrument.FullName.Replace(' ','_'),DateTime.UtcNow.ToString("yyyyMMdd_HHmmss",CultureInfo.InvariantCulture)
                    +"_"+Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(path);
                logs=new Dictionary<string,StreamWriter>();
                failed=false;
                try
                {
                    OpenLog(path,"trades",StructuralReplay.Trades);
                    OpenLog(path,"events",StructuralReplay.Events);
                    OpenLog(path,"sessions",StructuralReplay.Days);
                    replay=new StructuralReplay(Instrument.FullName,(k,v)=>logs[k].WriteLine(v),DrawMark);
                    Print(Name+" | Virtual replay only | "+path);
                }
                catch { CloseLogs(); throw; }
            }
            else if (State==State.Terminated && logs!=null)
            {
                try { if (replay!=null && !failed) replay.Finish(); }
                finally { replay=null; CloseLogs(); }
            }
        }

        private void OpenLog(string path,string key,string header)
        {
            var w=new StreamWriter(Path.Combine(path,key+".csv"),false);
            logs.Add(key,w);
            w.AutoFlush=true;
            w.WriteLine(header);
        }
        private void CloseLogs()
        {
            foreach (var w in logs.Values) w.Dispose();
            logs=null;
        }
        protected override void OnBarUpdate()
        {
            int i=BarsInProgress;
            if (replay==null || failed || i>1 || CurrentBars[i]<0) return;
            try { replay.Bar(i==0,Times[i][0],Opens[i][0],Highs[i][0],Lows[i][0],Closes[i][0]); }
            catch (Exception ex) { failed=true; Print(Name+" | Invalid run | "+ex.Message); throw; }
        }
        private void DrawMark(string action,DateTime at,double price)
        {
            if (!ShowMarkers || ChartControl==null) return;
            string tag="NinjexSP_"+at.ToString("yyyyMMdd_HHmm",CultureInfo.InvariantCulture)+"_"+action;
            if (action=="AsiaHigh" || action=="PriorClose")
                Draw.Line(this,tag,false,at,price,at.Date.AddHours(16),price,
                    action=="AsiaHigh"?Brushes.SteelBlue:Brushes.Goldenrod,DashStyleHelper.Dash,2);
            if (action=="Entry") Draw.ArrowUp(this,tag,false,at,price,Brushes.LimeGreen);
            if (action=="Exit") Draw.ArrowDown(this,tag,false,at,price,Brushes.OrangeRed);
            if (action=="Protect") Draw.Dot(this,tag,false,at,price,Brushes.Gold);
        }
    }
}
