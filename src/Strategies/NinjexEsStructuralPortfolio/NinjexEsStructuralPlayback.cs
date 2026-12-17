using System;
using System.Collections.Generic;
using System.ComponentModel.DataAnnotations;
using System.Globalization;
using System.IO;
using System.Text.RegularExpressions;
using NinjaTrader.Cbi;
using NinjaTrader.Data;

namespace NinjaTrader.NinjaScript.Strategies
{
    // One chart expiry per run, isolated on Playback101. The reference engine is frozen.
    public class NinjexEsStructuralPlayback : Strategy
    {
        private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;
        private string contract;
        private readonly Dictionary<string,StreamWriter> files = new Dictionary<string,StreamWriter>();
        private StructuralReplay reference;
        private StructuralPlaybackWindow window;
        private PlaybackSlot slot;
        private readonly StructuralRisk risk = new StructuralRisk();
        private double dayNet;
        private int refused;
        private bool stopped, queuedReduced;
        private DateTime queuedAt, asiaDate, priorDate, tickTime;
        private string queuedSetup, fault;
        private bool armed, stopping, partialSession;
        private int completed, completeSessions, referenceTrades;
        private global::Ninjex.ESResearch.PlaybackPeriod playbackWindow;
        private bool windowSpecified;
        private StructuralSample sample;
        private StructuralPipe publisher;
        private StructuralShorts shorts;
        private DateTime selectedDay, activeDay, gapDay, lastMinute;
        private string gapDetail, runId, minuteCore;
        private int skipped, signalsSent;
        private bool publisherActive, captureOnly;

        [NinjaScriptProperty]
        [Display(Name="Publish signals to MES (no ES orders)", GroupName="Playback test", Order=3)]
        public bool PublishToMes { get; set; }

        [NinjaScriptProperty]
        [Display(Name="Match Phase 5 dates", GroupName="Playback test", Order=4)]
        public bool MatchPhase5Dates { get; set; }


        [NinjaScriptProperty]
        [Display(Name="Enable Playback101 orders", GroupName="Playback test", Order=1)]
        public bool EnablePlaybackOrders { get; set; }

        [NinjaScriptProperty]
        [Display(Name="Playback window", GroupName="Playback test", Order=2)]
        public global::Ninjex.ESResearch.PlaybackPeriod PlaybackWindow
        {
            get { return playbackWindow; }
            set { playbackWindow = value; windowSpecified = true; }
        }

        // Read the old checkbox from saved templates without silently widening their dates.
        // New templates store only PlaybackWindow. An explicit window always takes precedence.
        [System.ComponentModel.Browsable(false)]
        public bool UsePhase3B
        {
            get { return PlaybackWindow == global::Ninjex.ESResearch.PlaybackPeriod.Phase3B; }
            set
            {
                if (!windowSpecified)
                    playbackWindow = value ? global::Ninjex.ESResearch.PlaybackPeriod.Phase3B : global::Ninjex.ESResearch.PlaybackPeriod.Phase3A;
            }
        }
        public bool ShouldSerializeUsePhase3B() { return false; }

        private bool IsPlayback()
        {
            return !PublishToMes && EnablePlaybackOrders && Connected();
        }

        private bool Connected()
        {
            return State == State.Realtime && Account != null &&
                Account.Name == "Playback101" && Account.Connection != null &&
                NinjaTrader.Cbi.Connection.PlaybackConnection != null &&
                (object.ReferenceEquals(Account.Connection,NinjaTrader.Cbi.Connection.PlaybackConnection) ||
                 (Account.Connection.Options != null && (Account.Connection.Options.Name == "Playback Connection" ||
                  Account.Connection.Options.Name == "Playback"))) &&
                Account.Connection.Status == ConnectionStatus.Connected &&
                contract != null && Instrument.FullName == contract && SetOrderQuantity == SetOrderQuantity.Strategy &&
                StartBehavior == StartBehavior.WaitUntilFlat && !IsExitOnSessionCloseStrategy;
        }

        protected override void OnStateChange()
        {
            if (State == State.SetDefaults)
            {
                Name = "NinjexEsStructuralPlayback";
                Description = "Any quarterly ES chart on Playback101. Use playback dates or a test preset. Mandatory 20-point ES stop.";
                Calculate = Calculate.OnBarClose;
                EnablePlaybackOrders = PublishToMes = MatchPhase5Dates = false;
                playbackWindow = global::Ninjex.ESResearch.PlaybackPeriod.PlaybackDates;
                windowSpecified = false;
                SetOrderQuantity = SetOrderQuantity.Strategy;
                EntriesPerDirection = 1;
                EntryHandling = EntryHandling.AllEntries;
                BarsRequiredToTrade = 0;
                StartBehavior = StartBehavior.WaitUntilFlat;
                IsExitOnSessionCloseStrategy = false;
                RealtimeErrorHandling = RealtimeErrorHandling.StopCancelClose;
                TimeInForce = TimeInForce.Gtc;
                IsInstantiatedOnEachOptimizationIteration = true;
            }
            else if (State == State.Configure)
            {
                AddDataSeries(BarsPeriodType.Minute,1);
                // Never adopt or synchronize an account on activation.
                StartBehavior = StartBehavior.WaitUntilFlat;
                IsExitOnSessionCloseStrategy = false;
                SetOrderQuantity = SetOrderQuantity.Strategy;
                RealtimeErrorHandling = RealtimeErrorHandling.StopCancelClose;
            }
            else if (State == State.DataLoaded)
            {
                window = new StructuralPlaybackWindow(PlaybackWindow);
                try
                {
                    contract = Instrument.FullName;
                    if (!Regex.IsMatch(contract ?? "",@"\AES (03|06|09|12)-[0-9]{2}\z") ||
                        Instrument.MasterInstrument.Name != "ES" || TickSize != .25 || Instrument.MasterInstrument.PointValue != 50)
                        throw new InvalidOperationException("Select a dated quarterly ES contract. Selected instrument is "+contract+".");
                    if (Calculate != Calculate.OnBarClose || BarsPeriod.BarsPeriodType != BarsPeriodType.Minute ||
                        BarsPeriod.Value != 5 || BarsPeriod.MarketDataType != MarketDataType.Last)
                        throw new InvalidOperationException("Use 5 Minute Last and On bar close.");
                    string zone = NinjaTrader.Core.Globals.GeneralOptions.TimeZoneInfo.Id;
                    if (zone != "Eastern Standard Time" && zone != "America/New_York" && zone != "US/Eastern")
                        throw new InvalidOperationException("Use US Eastern platform time.");
                    foreach (var series in BarsArray)
                        if (series.TradingHours.Name != "CME US Index Futures ETH")
                            throw new InvalidOperationException("Use CME US Index Futures ETH.");
                    if (PublishToMes && EnablePlaybackOrders)
                        throw new InvalidOperationException("MES publisher must have Enable Playback101 orders OFF on ES.");
                    if ((PublishToMes || MatchPhase5Dates) && !window.FollowsPlayback)
                        throw new InvalidOperationException("Choose PlaybackDates for MES or Phase 5 date matching.");
                    sample = MatchPhase5Dates ? new StructuralSample(contract) : null;
                    string path = Path.Combine(NinjaTrader.Core.Globals.UserDataDir,"NinjexData",Name,window.Id,contract.Replace(' ','_'),
                        DateTime.UtcNow.ToString("yyyyMMdd_HHmmss",Inv)+"_"+Guid.NewGuid().ToString("N"));
                    runId = Path.GetFileName(path);
                    Directory.CreateDirectory(path);
                    Open(path,"sessions",StructuralReplay.Days);
                    Open(path,"events",StructuralReplay.Events);
                    Open(path,"trades",StructuralReplay.Trades);
                    Open(path,"actions","TimeET,Action,Key,Value,Detail");
                    Open(path,"orders","TimeET,Name,OrderId,State,Qty,Filled,Avg,Stop,Error,Comment,FromEntry");
                    Open(path,"fills","TimeET,Name,ExecutionId,OrderId,Side,Qty,Price,FromEntry");
                    Open(path,"native","Key,Setup,SignalET,EntryET,Entry,ExitET,Exit,Reason,Gross,Net30,High,Low,Within,Marks");
                    if (window.FollowsPlayback)
                    {
                        Open(path,"rth","Date,Contract,Minute,Open,High,Low,Close,Setup");
                        files["rth"].AutoFlush=false;
                    }
                    reference = new StructuralReplay(contract,ReferenceLine,null);
                    ActionLog(DateTime.MinValue,"Window",0,window.Id);
                    ActionLog(DateTime.MinValue,"Contract",0,contract);
                    string range = window.FollowsPlayback ? "Playback dates" :
                        window.First.ToString("yyyy-MM-dd",Inv)+" to "+window.Last.ToString("yyyy-MM-dd",Inv)+" ET";
                    if (sample != null)
                    {
                        range = "Phase 5 dates "+sample.Start.ToString("yyyy-MM-dd",Inv)+" to "+sample.End.ToString("yyyy-MM-dd",Inv);
                        ActionLog(DateTime.MinValue,"Calendar",0,"Phase5");
                    }
                    Print(Name+" | "+window.Id+" | "+contract+" | "+range+" | "+path);
                }
                catch (Exception ex)
                {
                    Print(Name+" | "+window.Id+" | NOT STARTED | "+ex.Message);
                    DisposeLogs();
                    throw;
                }
            }
            else if (State == State.Realtime && reference != null)
            {
                queuedSetup = null;
                ActionLog(DateTime.MinValue,"Risk",StructuralRisk.EsTicks,StructuralRisk.Version);
                armed = IsPlayback();
                if (PublishToMes)
                {
                    if (!Connected()) throw new InvalidOperationException("ES publisher requires connected Playback101.");
                    publisher = StructuralPipe.Publish(contract,runId,sample != null);
                    publisherActive = true;
                    ActionLog(DateTime.MinValue,"Publishing",0,runId);
                    Print(Name+" | Publishing "+contract+" to M"+contract+" | No ES orders | Enable MES now while paused.");
                    return;
                }
                if (window.FollowsPlayback && !EnablePlaybackOrders && Connected())
                {
                    captureOnly=true;
                    ActionLog(DateTime.MinValue,"Capturing",0,runId);
                    Print(Name+" | Capturing ES for protected and Phase 5 comparison | No orders. No MES fills.");
                    return;
                }
                ActionLog(DateTime.MinValue,armed ? "Armed" : "Disabled",0,
                    armed ? "Playback101" : "Check opt-in, account and Playback connection");
                if (!armed && EnablePlaybackOrders && Account != null && Account.Name == "Playback101" &&
                    Account.Connection != null && Account.Connection.Options != null)
                    ActionLog(DateTime.MinValue,"Gate",0,Account.Connection.Options.Name+" "+Account.Connection.Status);
                Print(Name+" | "+window.Id+(armed ? " | Armed only on Playback101. Mandatory 20-point ES stop." :
                    " | Shadow only. Check Enable Playback101 orders, account and Playback connection."));
            }
            else if (State == State.Terminated && files.Count != 0)
            {
                if (publisher != null) publisher.End();
                bool wasArmed = armed;
                armed = false;
                try
                {
                    if (reference != null) reference.Finish();
                    bool ok = wasArmed && slot == null && queuedSetup == null && fault == null && !partialSession &&
                        window.HasCoverage(completeSessions,completed+refused,referenceTrades) && FlatAndClear();
                    if (captureOnly)
                    {
                        bool saved=completeSessions>0 && !partialSession && fault==null;
                        string label=completeSessions+" complete sessions | "+signalsSent+" signals | "+skipped+" skipped dates";
                        if (fault!=null) label+=" | "+fault;
                        ActionLog(lastMinute,saved ? "Captured" : "Incomplete",signalsSent,label);
                        Print(Name+" | "+(saved ? "Captured" : "Incomplete")+" | "+label);
                        return;
                    }
                    if (publisherActive)
                    {
                        ok = completeSessions > 0 && fault == null && !partialSession && publisher.Empty;
                        string result = completeSessions+" complete sessions | "+signalsSent+" ES signals | "+skipped+" skipped";
                        if (fault != null) result += " | "+fault;
                        if (!publisher.Empty) result += " | Undelivered messages";
                        ActionLog(lastMinute,ok ? "Published" : "Incomplete",signalsSent,result);
                        Print(Name+" | "+(ok ? "Published" : "Incomplete")+" | "+result);
                        return;
                    }
                    string status = ok ? "Finished" : "Incomplete";
                    string summary = window.Summary(completeSessions,completed)+" | "+refused+" risk exclusions";
                    if (skipped != 0) summary += " | "+skipped+" skipped (see actions)";
                    if (!wasArmed) summary += " | Orders were not armed";
                    if (partialSession) summary += " | Partial session";
                    if (completed+refused != referenceTrades) summary += " | Completed sessions expected "+referenceTrades+" trades";
                    if (fault != null || slot != null || queuedSetup != null)
                        summary += " | "+(fault ?? (slot == null ? queuedSetup : slot.State.ToString()));
                    ActionLog(tickTime,status,completed,summary);
                    Print(Name+" | "+window.Id+" | "+status+" | "+summary);
                }
                finally { reference = null; DisposeLogs(); }
            }
        }

        private void Open(string path,string key,string header)
        {
            var w = new StreamWriter(Path.Combine(path,key+".csv"),false);
            files.Add(key,w);
            w.AutoFlush = true;
            w.WriteLine(header);
        }
        private void DisposeLogs()
        {
            foreach (var w in files.Values) w.Dispose();
            files.Clear();
        }
        private static string Stamp(DateTime time)
        {
            return time == DateTime.MinValue ? "" : time.ToString("yyyy-MM-dd HH:mm:ss.fffffff",Inv);
        }
        private void Row(string file,params object[] values)
        {
            files[file].WriteLine(string.Join(",",Array.ConvertAll(values,v =>
                (Convert.ToString(v,Inv) ?? "").Replace(',',' ').Replace('\r',' ').Replace('\n',' '))));
        }
        private void ActionLog(DateTime time,string action,double value,string detail)
        {
            Row("actions",Stamp(time),action,slot == null ? "" : slot.Key,value,detail);
        }

        private bool Includes(DateTime day)
        {
            return window.Includes(day) && (sample == null || sample.Contains(day));
        }

        // A missing prior must not enable the independent Asia trade in the v1
        // reference. Keep feeding it bars so today can seed tomorrow's prior close.
        private void SelectDay(DateTime end)
        {
            selectedDay = end.Date;
            activeDay = DateTime.MinValue;
            shorts = null;
            if (!window.Includes(end)) return;
            string why = !Includes(end) ? "Outside study calendar" :
                end.TimeOfDay != TimeSpan.FromMinutes(571) ? "Started after the RTH open" :
                gapDay == end.Date ? gapDetail :
                asiaDate != end.Date ? "Missing overnight or Asia context" :
                priorDate != end.Date ? "Missing previous US close" : null;
            if (why != null)
            {
                if (!window.FollowsPlayback && armed) throw new InvalidDataException(why+" on "+end.ToString("yyyy-MM-dd",Inv));
                skipped++;
                ActionLog(end,"Skipped",0,why);
                Print(Name+" | Skipped "+end.ToString("yyyy-MM-dd",Inv)+" | "+why+" | Continuing");
                if (publisher != null) publisher.Send(end,"Skipped",why,0);
                if (sample != null && Includes(end)) partialSession=true;
                return;
            }
            activeDay = end.Date;
            if (slot!=null || queuedSetup!=null) throw new InvalidDataException("Unresolved ES exposure at open.");
            dayNet=0;
            stopped=false;
            if (window.FollowsPlayback) shorts = new StructuralShorts(reference.FrozenAsiaHigh,reference.OvernightTicks);
            if (publisher != null) publisher.Send(end,"Begin",contract,reference.FrozenAsiaHigh);
        }

        private void ReferenceLine(string table,string line)
        {
            files[table].WriteLine(line);
            if (table != "events" && table != "sessions") return;
            string[] f = line.Split(',');
            DateTime day = DateTime.ParseExact(f[0],"yyyy-MM-dd",Inv);
            if (table == "sessions")
            {
                if (activeDay != day) return;
                if (f[2] == "Complete")
                {
                    completeSessions++;
                    int count = int.Parse(f[9],Inv);
                    referenceTrades += count;
                    if (window.FollowsPlayback) ActionLog(day,"Session",count,f[2]);
                    if (publisher != null) publisher.Send(day.AddHours(16),"Session",f[2],count);
                    if (window.FollowsPlayback && (completeSessions==1 || completeSessions%10==0))
                        Print(Name+" | "+f[0]+" | "+completeSessions+" complete | "+skipped+" skipped");
                }
                else
                {
                    partialSession = true;
                    ActionLog(day,"Partial",0,f[2]);
                    if (publisher != null && State==State.Realtime) publisher.Send(day.AddHours(16),"Partial",f[2],0);
                }
                activeDay = DateTime.MinValue;
                return;
            }
            if (f[3] == "AsiaHigh") asiaDate = day;
            if (f[3] == "PriorClose") priorDate = day;
            if (f[3] == "Gap")
            {
                gapDay = day;
                gapDetail = "Incomplete data at ET minute "+f[2];
                if (activeDay == day || (armed && !window.FollowsPlayback && window.Includes(day) && State==State.Realtime))
                    throw new InvalidDataException("Gap in session "+f[0]+" at ET minute "+f[2]);
                return;
            }
            if ((!armed && !captureOnly && publisher == null) || State != State.Realtime || activeDay != day || f[3]!="Signal") return;
            if (queuedSetup != null || minuteCore != null)
                throw new InvalidDataException("Duplicate or undelivered core signal on "+f[0]+" at ET minute "+f[2]);
            minuteCore = f[4];
            if (!armed) return;
            queuedAt = day.AddMinutes(int.Parse(f[2],Inv));
            queuedSetup = f[4];
            queuedReduced = risk.Reduced;
            ActionLog(queuedAt,"Queued",double.Parse(f[5],Inv),queuedSetup);
        }

        protected override void OnBarUpdate()
        {
            int i = BarsInProgress;
            if (reference == null || fault != null || i > 1 || CurrentBars[i] < 0) return;
            try
            {
                DateTime end = Times[i][0];
                int t = end.Hour*60+end.Minute;
                bool liveMinute = State==State.Realtime && i==1;
                if (liveMinute)
                {
                    if (end <= lastMinute) throw new InvalidDataException("Repeated or reversed playback minute "+Stamp(end));
                    lastMinute=end;
                    if ((publisher != null || captureOnly) && !Connected())
                        throw new InvalidOperationException("ES capture lost Playback101.");
                    if (publisher != null) publisher.Beat(end);
                    if (t>=571 && t<=960 && selectedDay!=end.Date) SelectDay(end);
                }
                if (liveMinute && activeDay==end.Date && t>=571 && t<=960)
                    risk.Minute(t,Highs[i][0],Lows[i][0]);
                minuteCore = null;
                // Finish() reports the session inside the 16:00 reference call.
                bool record=liveMinute && window.FollowsPlayback && (armed || captureOnly || publisher!=null)
                    && activeDay==end.Date && t>=571 && t<=960;
                reference.Bar(i == 0,end,Opens[i][0],Highs[i][0],Lows[i][0],Closes[i][0]);
                if (record)
                {
                    string setup = shorts.Minute(t,Opens[i][0],Lows[i][0],Closes[i][0],minuteCore);
                    Row("rth",end.ToString("yyyy-MM-dd",Inv),contract,t,Opens[i][0],Highs[i][0],Lows[i][0],Closes[i][0],setup);
                    if (t==960) files["rth"].Flush();
                    if (setup!=null)
                    {
                        if (publisher!=null)
                        {
                            publisher.Send(end,"Signal",setup,Closes[i][0],risk.Reduced);
                            ActionLog(end,"PublishedSignal",Closes[i][0],setup);
                        }
                        signalsSent++;
                    }
                }
                if (liveMinute && armed && slot != null) slot.Completed(end,Highs[i][0]);
            }
            catch (Exception ex) { Fail(ex.Message); ShutdownIfNeeded(); }
        }

        private void Fail(string message)
        {
            if (fault != null) return;
            fault = message;
            if (publisher != null) publisher.End();
            Print(Name+" | INVALID RUN | "+message);
            try { ActionLog(tickTime,"Fault",0,message); } catch (IOException) { }
        }

        private void ShutdownIfNeeded()
        {
            // No account-wide liquidation. Limit exceptional closure to this simulated strategy.
            if (fault == null || stopping || !armed || !IsPlayback()) return;
            stopping = true;
            CloseStrategy("NX3Fault");
        }

        private bool FlatAndClear()
        {
            if (Account == null || Position == null || Position.MarketPosition != MarketPosition.Flat ||
                PositionAccount == null || PositionAccount.MarketPosition != MarketPosition.Flat) return false;
            lock (Account.Orders)
                foreach (var order in Account.Orders)
                    if (order.Instrument != null && order.Instrument.FullName == contract &&
                        order.OrderState != OrderState.Cancelled && order.OrderState != OrderState.Filled &&
                        order.OrderState != OrderState.Rejected) return false;
            return true;
        }

        protected override void OnMarketData(MarketDataEventArgs e)
        {
            if (!armed || State != State.Realtime || e == null || e.MarketDataType != MarketDataType.Last) return;
            if (fault != null) { ShutdownIfNeeded(); return; }
            if (slot == null && queuedSetup == null) return;
            try
            {
                tickTime = e.Time;
                if (!IsPlayback()) throw new InvalidOperationException("Playback gate lost.");
                var active = slot;
                if (active != null)
                {
                    active.Last(e.Time,e.Price);
                    var request = active.Next(e.Time,GetCurrentBid(0));
                    if (request != PlaybackSlot.Request.None) Dispatch(active,request,e.Time);
                }
                if (slot != null || fault != null || queuedSetup == null || e.Time < queuedAt) return;
                if (!window.Includes(e.Time) || e.Time >= queuedAt.AddMinutes(1))
                    throw new InvalidOperationException("Expired ES signal or unresolved previous exit.");
                // A timed exit can fill before its managed stop cancellation is visible.
                if (!FlatAndClear()) return;
                if (StructuralRisk.LongSize(true,queuedReduced,dayNet,stopped)==0)
                {
                    Row("actions",Stamp(queuedAt),"RiskSkip",queuedAt.ToString("yyyyMMdd_HHmm",Inv),dayNet,
                        stopped ? "Initial stop" : queuedReduced ? "Volatility" : "Daily budget");
                    refused++;
                    queuedSetup=null;
                    return;
                }
                slot = new PlaybackSlot(queuedAt,queuedSetup);
                queuedSetup = null;
                ActionLog(e.Time,"Buy",e.Price,slot.Setup);
                if (!IsPlayback()) throw new InvalidOperationException("Entry gate lost.");
                ActionLog(e.Time,"InitialStop",StructuralRisk.EsTicks,"Ticks");
                SetStopLoss("NX3B_"+slot.Key,CalculationMode.Ticks,StructuralRisk.EsTicks,false);
                EnterLong(0,1,"NX3B_"+slot.Key);
            }
            catch (Exception ex) { Fail(ex.Message); }
            ShutdownIfNeeded();
        }

        private void Dispatch(PlaybackSlot s,PlaybackSlot.Request request,DateTime time)
        {
            if (!IsPlayback() || slot != s || fault != null || Position.MarketPosition != MarketPosition.Long ||
                Position.Quantity != 1 || PositionAccount.MarketPosition != MarketPosition.Long || PositionAccount.Quantity != 1)
                throw new InvalidOperationException("Unexpected playback position.");
            string entryName = "NX3B_"+s.Key;
            ActionLog(time,request.ToString(),s.Stop,s.Reason ?? "");
            switch (request)
            {
                case PlaybackSlot.Request.Amend:
                    SetStopLoss(entryName,CalculationMode.Price,s.Stop,false);
                    break;
                case PlaybackSlot.Request.Sell:
                    ExitLong(0,1,"NX3X_"+s.Key,entryName);
                    break;
                default: throw new InvalidOperationException("Unexpected request.");
            }
        }

        protected override void OnOrderUpdate(Order order,double limitPrice,double stopPrice,int quantity,
            int filled,double averageFillPrice,OrderState orderState,DateTime time,ErrorCode error,string comment)
        {
            if (order == null || files.Count == 0) return;
            try
            {
                Row("orders",Stamp(time),order.Name,order.OrderId,orderState,quantity,filled,averageFillPrice,stopPrice,error,comment,order.FromEntrySignal);
                // StopCancelClose owns rejection shutdown. Do not issue a competing close.
                if (orderState == OrderState.Rejected) stopping = true;
                if (error != ErrorCode.NoError || orderState == OrderState.Rejected || orderState == OrderState.Unknown)
                { Fail("Order error "+order.Name+" "+orderState+" "+error+" "+comment); return; }
                if (stopping || fault != null) return;
                if (order.Name=="Stop loss")
                {
                    // Late automatic cancellations can follow an already booked timed exit.
                    if (orderState==OrderState.Cancelled &&
                        (slot==null || order.FromEntrySignal!="NX3B_"+slot.Key)) return;
                    if (slot==null || order.FromEntrySignal!="NX3B_"+slot.Key || quantity!=1)
                        throw new InvalidOperationException("Unmatched ES protection.");
                    if (orderState==OrderState.Cancelled) slot.Cancelled();
                    if (orderState==OrderState.Working || orderState==OrderState.Accepted)
                        slot.Acknowledge(stopPrice);
                    return;
                }
                if (slot == null || quantity != 1 || !order.Name.EndsWith("_"+slot.Key,StringComparison.Ordinal))
                    throw new InvalidOperationException("Unmatched order or quantity.");
                if (orderState == OrderState.Cancelled) Fail("Market order cancelled.");
            }
            catch (Exception ex) { Fail(ex.Message); }
        }

        protected override void OnExecutionUpdate(Execution execution,string executionId,double price,
            int quantity,MarketPosition marketPosition,string orderId,DateTime time)
        {
            if (files.Count == 0) return;
            try
            {
                if (execution == null || execution.Order == null) throw new InvalidOperationException("Unnamed execution.");
                string name = execution.Order.Name;
                var side = execution.Order.OrderAction;
                Row("fills",Stamp(time),name,executionId,orderId,side,quantity,price,execution.Order.FromEntrySignal);
                if (stopping || fault != null) return;
                var s = slot;
                if (s == null || quantity != 1) throw new InvalidOperationException("Unexpected fill quantity or duplicate.");
                if (side == OrderAction.Buy && name == "NX3B_"+s.Key)
                {
                    s.Buy(time,price);
                    if (completed == 0) Print(Name+" | "+window.Id+" | First Playback101 fill | "+s.Key);
                    return;
                }
                bool stopFill = name=="Stop loss" && execution.Order.FromEntrySignal=="NX3B_"+s.Key;
                if (side != OrderAction.Sell || (!stopFill && name != "NX3X_"+s.Key))
                    throw new InvalidOperationException("Unmatched exit.");
                s.Sell(stopFill,price);
                double gross = (price-s.Entry)*50;
                Row("native",s.Key,s.Setup,Stamp(s.Signal),Stamp(s.Opened),s.Entry,Stamp(time),price,
                    s.Reason,gross,gross-30,s.High,s.Low,s.Within,s.Marks);
                dayNet+=gross-30;
                stopped=stopped || s.Reason=="Initial" || dayNet<=-StructuralRisk.DailyLimit;
                slot = null;
                completed++;
            }
            catch (Exception ex) { Fail(ex.Message); }
        }
    }
}
