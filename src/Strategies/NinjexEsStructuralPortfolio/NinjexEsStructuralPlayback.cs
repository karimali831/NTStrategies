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
        private Order workingStop;
        private DateTime queuedAt, asiaDate, priorDate, tickTime;
        private string queuedSetup, fault;
        private bool armed, stopping, partialSession;
        private int completed, completeSessions, referenceTrades;
        private global::Ninjex.ESResearch.PlaybackPeriod playbackWindow;
        private bool windowSpecified;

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
            return State == State.Realtime && EnablePlaybackOrders && Account != null &&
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
                Description = "Any quarterly ES chart on Playback101. Use playback dates or a test preset. No initial stop.";
                Calculate = Calculate.OnBarClose;
                EnablePlaybackOrders = false;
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
                    string path = Path.Combine(NinjaTrader.Core.Globals.UserDataDir,"NinjexData",Name,window.Id,contract.Replace(' ','_'),
                        DateTime.UtcNow.ToString("yyyyMMdd_HHmmss",Inv)+"_"+Guid.NewGuid().ToString("N"));
                    Directory.CreateDirectory(path);
                    Open(path,"sessions",StructuralReplay.Days);
                    Open(path,"events",StructuralReplay.Events);
                    Open(path,"trades",StructuralReplay.Trades);
                    Open(path,"actions","TimeET,Action,Key,Value,Detail");
                    Open(path,"orders","TimeET,Name,OrderId,State,Qty,Filled,Avg,Stop,Error,Comment");
                    Open(path,"fills","TimeET,Name,ExecutionId,OrderId,Side,Qty,Price");
                    Open(path,"native","Key,Setup,SignalET,EntryET,Entry,ExitET,Exit,Reason,Gross,Net30,High,Low,Within,Marks");
                    reference = new StructuralReplay(contract,ReferenceLine,null);
                    ActionLog(DateTime.MinValue,"Window",0,window.Id);
                    ActionLog(DateTime.MinValue,"Contract",0,contract);
                    string range = window.FollowsPlayback ? "Playback dates" :
                        window.First.ToString("yyyy-MM-dd",Inv)+" to "+window.Last.ToString("yyyy-MM-dd",Inv)+" ET";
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
                armed = IsPlayback();
                ActionLog(DateTime.MinValue,armed ? "Armed" : "Disabled",0,
                    armed ? "Playback101" : "Check opt-in, account and Playback connection");
                if (!armed && EnablePlaybackOrders && Account != null && Account.Name == "Playback101" &&
                    Account.Connection != null && Account.Connection.Options != null)
                    ActionLog(DateTime.MinValue,"Gate",0,Account.Connection.Options.Name+" "+Account.Connection.Status);
                Print(Name+" | "+window.Id+(armed ? " | Armed only on Playback101. No initial stop." :
                    " | Shadow only. Check Enable Playback101 orders, account and Playback connection."));
            }
            else if (State == State.Terminated && files.Count != 0)
            {
                bool wasArmed = armed;
                armed = false;
                try
                {
                    if (reference != null) reference.Finish();
                    bool ok = wasArmed && slot == null && queuedSetup == null && fault == null && !partialSession &&
                        window.HasCoverage(completeSessions,completed,referenceTrades);
                    string status = ok ? "Finished" : "Incomplete";
                    string summary = window.Summary(completeSessions,completed);
                    if (!wasArmed) summary += " | Orders were not armed";
                    if (partialSession) summary += " | Partial session";
                    if (completed != referenceTrades) summary += " | Completed sessions expected "+referenceTrades+" trades";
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

        // StructuralReplay invokes the output delegate synchronously at the signal close.
        // The later virtual Entry record is intentionally ignored. Never read an expected CSV.
        private void ReferenceLine(string table,string line)
        {
            files[table].WriteLine(line);
            if (table != "events" && table != "sessions") return;
            string[] f = line.Split(',');
            DateTime day = DateTime.ParseExact(f[0],"yyyy-MM-dd",Inv);
            if (table == "sessions")
            {
                // Historical chart preload provides context only. Record the actual playback
                // sessions so the checker can exclude warm-up dates, even on zero-trade days.
                if (!window.Includes(day) || (State != State.Realtime && State != State.Terminated)) return;
                if (f[2] == "Complete")
                {
                    completeSessions++;
                    int count = int.Parse(f[9],Inv);
                    referenceTrades += count;
                    if (window.FollowsPlayback) ActionLog(day,"Session",count,f[2]);
                }
                else if (priorDate == day) partialSession = true;
                return;
            }
            if (f[3] == "AsiaHigh") asiaDate = day;
            if (f[3] == "PriorClose") priorDate = day;
            if (!armed || State != State.Realtime || !window.Includes(day)) return;
            if (f[3] == "Gap") throw new InvalidDataException("Gap in session "+f[0]);
            if (f[3] != "Signal") return;
            if (asiaDate != day || priorDate != day || queuedSetup != null)
                throw new InvalidDataException("Missing warmup or duplicate signal on "+f[0]+
                    ". Load the previous US session and the full overnight session.");
            queuedAt = day.AddMinutes(int.Parse(f[2],Inv));
            queuedSetup = f[4];
            ActionLog(queuedAt,"Queued",double.Parse(f[5],Inv),queuedSetup);
        }

        protected override void OnBarUpdate()
        {
            int i = BarsInProgress;
            if (reference == null || fault != null || i > 1 || CurrentBars[i] < 0) return;
            try
            {
                DateTime end = Times[i][0];
                reference.Bar(i == 0,end,Opens[i][0],Highs[i][0],Lows[i][0],Closes[i][0]);
                if (i == 1 && armed && slot != null) slot.Completed(end,Highs[i][0]);
            }
            catch (Exception ex) { Fail(ex.Message); ShutdownIfNeeded(); }
        }

        private void Fail(string message)
        {
            if (fault != null) return;
            fault = message;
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
            if (Position.MarketPosition != MarketPosition.Flat ||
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
                    // Cancellation may have been acknowledged synchronously. Otherwise
                    // the next Last event handles the exit or a fill wins the race.
                    if (fault == null && slot == active && active.State == PlaybackSlot.Phase.ReadySell)
                        Dispatch(active,active.Next(e.Time,0),e.Time);
                }
                if (slot != null || fault != null || queuedSetup == null || e.Time < queuedAt) return;
                if (!window.Includes(e.Time) || e.Time >= queuedAt.AddMinutes(1) || !FlatAndClear())
                    throw new InvalidOperationException("Stale signal, non-flat account or working order.");
                slot = new PlaybackSlot(queuedAt,queuedSetup);
                queuedSetup = null;
                ActionLog(e.Time,"Buy",e.Price,slot.Setup);
                if (!IsPlayback()) throw new InvalidOperationException("Entry gate lost.");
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
                case PlaybackSlot.Request.Place:
                    ExitLongStopMarket(0,true,1,s.Stop,"NX3S_"+s.Key,entryName);
                    break;
                case PlaybackSlot.Request.Amend:
                    if (workingStop == null) throw new InvalidOperationException("Missing stop to amend.");
                    ChangeOrder(workingStop,1,0,s.Stop);
                    break;
                case PlaybackSlot.Request.Cancel:
                    if (workingStop == null) throw new InvalidOperationException("Missing stop to cancel.");
                    CancelOrder(workingStop);
                    break;
                case PlaybackSlot.Request.Sell:
                    if (workingStop != null) throw new InvalidOperationException("Stop still active.");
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
                Row("orders",Stamp(time),order.Name,order.OrderId,orderState,quantity,filled,averageFillPrice,stopPrice,error,comment);
                // StopCancelClose owns rejection shutdown. Do not issue a competing close.
                if (orderState == OrderState.Rejected) stopping = true;
                if (error != ErrorCode.NoError || orderState == OrderState.Rejected || orderState == OrderState.Unknown)
                { Fail("Order error "+order.Name+" "+orderState+" "+error+" "+comment); return; }
                if (stopping || fault != null) return;
                if (slot == null || quantity != 1 || !order.Name.EndsWith("_"+slot.Key,StringComparison.Ordinal))
                    throw new InvalidOperationException("Unmatched order or quantity.");
                if (order.Name == "NX3S_"+slot.Key)
                {
                    if (orderState == OrderState.Cancelled)
                    {
                        workingStop = null;
                        slot.Cancelled();
                    }
                    else if (orderState == OrderState.Filled) workingStop = null;
                    else if (orderState == OrderState.Working || orderState == OrderState.Accepted)
                    {
                        workingStop = order;
                        slot.Acknowledge(stopPrice);
                    }
                }
                else if (orderState == OrderState.Cancelled) Fail("Market order cancelled.");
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
                Row("fills",Stamp(time),name,executionId,orderId,side,quantity,price);
                if (stopping || fault != null) return;
                var s = slot;
                if (s == null || quantity != 1) throw new InvalidOperationException("Unexpected fill quantity or duplicate.");
                if (side == OrderAction.Buy && name == "NX3B_"+s.Key)
                {
                    s.Buy(time,price);
                    if (completed == 0) Print(Name+" | "+window.Id+" | First Playback101 fill | "+s.Key);
                    return;
                }
                bool stopped = name == "NX3S_"+s.Key;
                if (side != OrderAction.Sell || (!stopped && name != "NX3X_"+s.Key))
                    throw new InvalidOperationException("Unmatched exit.");
                s.Sell(stopped,price);
                double gross = (price-s.Entry)*50;
                Row("native",s.Key,s.Setup,Stamp(s.Signal),Stamp(s.Opened),s.Entry,Stamp(time),price,
                    s.Reason,gross,gross-30,s.High,s.Low,s.Within,s.Marks);
                workingStop = null;
                slot = null;
                completed++;
            }
            catch (Exception ex) { Fail(ex.Message); }
        }
    }
}
