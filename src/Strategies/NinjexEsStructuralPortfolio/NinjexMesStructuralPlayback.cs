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
    // Native MES Playback101 executions. The order-free ES chart provides only
    // completed-bar instructions. No ES fills, virtual stop prices or P&L enter here.
    public class NinjexMesStructuralPlayback : Strategy
    {
        private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;
        private readonly Dictionary<string,StreamWriter> files = new Dictionary<string,StreamWriter>();
        private readonly HashSet<string> executionIds = new HashSet<string>();
        private readonly Dictionary<DateTime,int> coverage = new Dictionary<DateTime,int>();
        private readonly HashSet<DateTime> sessions = new HashSet<DateTime>();
        private string contract, fault;
        private bool armed, stopping, partial, locked, hadCore, hadShort;
        private DateTime day, lastBar, now, endExpected, lastSignal;
        private int longs, shorts, booked, skipped, coreCount;
        private double daily, net, equityPeak, openDraw;
        private StructuralPipe pipe;
        private StructuralPipe.Message pending;
        private StructuralMesTrade trade;

        [NinjaScriptProperty]
        [Display(Name="Enable Playback101 orders", GroupName="MES replay", Order=1)]
        public bool EnablePlaybackOrders { get; set; }

        [NinjaScriptProperty]
        [Display(Name="Include MES shorts", GroupName="MES replay", Order=2)]
        public bool IncludeShorts { get; set; }

        [NinjaScriptProperty]
        [Display(Name="Smaller sizes (3 long, 1 reduced, 2 short)", GroupName="MES replay", Order=3)]
        public bool SmallSize { get; set; }

        private bool Gate()
        {
            return State==State.Realtime && EnablePlaybackOrders && Account!=null &&
                Account.Name=="Playback101" && Account.Connection!=null &&
                NinjaTrader.Cbi.Connection.PlaybackConnection!=null &&
                (object.ReferenceEquals(Account.Connection,NinjaTrader.Cbi.Connection.PlaybackConnection) ||
                 (Account.Connection.Options!=null && (Account.Connection.Options.Name=="Playback Connection" ||
                  Account.Connection.Options.Name=="Playback"))) && Account.Connection.Status==ConnectionStatus.Connected &&
                contract!=null && Instrument.FullName==contract && SetOrderQuantity==SetOrderQuantity.Strategy &&
                StartBehavior==StartBehavior.WaitUntilFlat && !IsExitOnSessionCloseStrategy;
        }

        private bool Clear()
        {
            if (Account==null || Position==null || Position.MarketPosition!=MarketPosition.Flat || PositionAccount==null ||
                PositionAccount.MarketPosition!=MarketPosition.Flat) return false;
            lock (Account.Orders)
                foreach (Order o in Account.Orders)
                    if (o.Instrument!=null && o.Instrument.FullName==contract &&
                        o.OrderState!=OrderState.Cancelled && o.OrderState!=OrderState.Filled &&
                        o.OrderState!=OrderState.Rejected) return false;
            return true;
        }

        protected override void OnStateChange()
        {
            if (State==State.SetDefaults)
            {
                Name="NinjexMesStructuralPlayback";
                Description="Paired ES signals on Playback101 only. Protected longs of 1-7 MES with mandatory 32-point stops. Optional shorts. Smaller sizes use 3/1/2 MES.";
                Calculate=Calculate.OnBarClose;
                EnablePlaybackOrders=false;
                IncludeShorts=true;
                SmallSize=false;
                EntriesPerDirection=1;
                EntryHandling=EntryHandling.AllEntries;
                BarsRequiredToTrade=0;
                StartBehavior=StartBehavior.WaitUntilFlat;
                SetOrderQuantity=SetOrderQuantity.Strategy;
                IsExitOnSessionCloseStrategy=false;
                RealtimeErrorHandling=RealtimeErrorHandling.StopCancelClose;
                TimeInForce=TimeInForce.Gtc;
                IsInstantiatedOnEachOptimizationIteration=true;
            }
            else if (State==State.Configure)
            {
                AddDataSeries(BarsPeriodType.Minute,1);
                StopTargetHandling=StopTargetHandling.ByStrategyPosition;
                StartBehavior=StartBehavior.WaitUntilFlat;
                SetOrderQuantity=SetOrderQuantity.Strategy;
                IsExitOnSessionCloseStrategy=false;
                RealtimeErrorHandling=RealtimeErrorHandling.StopCancelClose;
                TimeInForce=TimeInForce.Gtc;
            }
            else if (State==State.DataLoaded)
            {
                contract=Instrument.FullName;
                if (!Regex.IsMatch(contract ?? "",@"\AMES (03|06|09|12)-[0-9]{2}\z") ||
                    Instrument.MasterInstrument.Name!="MES" || TickSize!=.25 || Instrument.MasterInstrument.PointValue!=5 ||
                    Calculate!=Calculate.OnBarClose || BarsPeriod.BarsPeriodType!=BarsPeriodType.Minute ||
                    BarsPeriod.Value!=5 || BarsPeriod.MarketDataType!=MarketDataType.Last)
                    throw new InvalidOperationException("Use a dated quarterly MES chart, 5 Minute Last, On bar close.");
                string zone=NinjaTrader.Core.Globals.GeneralOptions.TimeZoneInfo.Id;
                if (zone!="Eastern Standard Time" && zone!="America/New_York" && zone!="US/Eastern")
                    throw new InvalidOperationException("Use US Eastern platform time.");
                foreach (var series in BarsArray)
                    if (series.TradingHours.Name!="CME US Index Futures ETH")
                        throw new InvalidOperationException("Use CME US Index Futures ETH.");
                string path=Path.Combine(NinjaTrader.Core.Globals.UserDataDir,"NinjexData",Name,
                    IncludeShorts ? "Expanded" : "Baseline",contract.Replace(' ','_'),
                    DateTime.UtcNow.ToString("yyyyMMdd_HHmmss",Inv)+"_"+Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(path);
                try
                {
                    Open(path,"actions","TimeET,Action,Key,Value,Detail");
                    Open(path,"orders","TimeET,Name,FromEntry,OrderId,State,Qty,Filled,Avg,Stop,Limit,Error,Comment");
                    Open(path,"fills","TimeET,Key,Name,ExecutionId,OrderId,Side,Qty,Price");
                    Open(path,"native","Key,Setup,SignalET,EntryET,Entry,ExitET,Exit,Reason,Qty,Side,Gross,Fees,Net,High,Low,Within,Marks,CumulativeNet,MaxOpenDD");
                    Open(path,"sessions","Date,Contract,Status,MesMinutes,Longs,Shorts,CoreNet,DailyNet,CumulativeNet,MaxOpenDD");
                    Log(now,"Contract","",0,contract);
                    Log(now,"Risk","",StructuralRisk.MesTicks,SmallSize ? StructuralRisk.SmallVersion : StructuralRisk.Version);
                    Log(now,"Mode","",0,IncludeShorts ? "Expanded" : "Baseline");
                    Print(Name+" | "+contract+" | "+path);
                }
                catch { DisposeLogs(); throw; }
            }
            else if (State==State.Realtime && files.Count>0)
            {
                if (!Gate())
                {
                    Log(now,"Disabled","",0,"Enable Playback101 orders and verify account and connection");
                    Print(Name+" | DISARMED | Requires opt-in on Playback101. No MES listener.");
                    return;
                }
                try
                {
                    if (!Clear()) throw new InvalidOperationException("Use flat Playback101 with no MES working orders.");
                    pipe=StructuralPipe.Join(contract);
                    Log(now,"Publisher","",0,pipe.Id);
                    Log(now,"Calendar","",0,pipe.Study ? "Phase5" : "PlaybackDates");
                    Log(now,"Armed","",0,"Playback101");
                    Print(Name+" | Paired "+pipe.Symbol+" -> "+contract+" | Playback101 only | "+
                        (SmallSize ? "1-3 long" : "1-7 long")+
                        (IncludeShorts ? " / "+StructuralRisk.ShortSize(SmallSize)+" short" : " only")+
                        " | Mandatory 32-point long stop.");
                    armed=true;
                }
                catch (Exception ex) { Fault(ex.Message); throw; }
            }
            else if (State==State.Terminated && files.Count>0)
            {
                try
                {
                    bool ok=armed && fault==null && !partial && trade==null && pending==null &&
                        day==DateTime.MinValue && sessions.Count>0 && booked==longs+shorts &&
                        pipe!=null && !pipe.Closed && pipe.Empty && Clear();
                    string summary=sessions.Count+" complete sessions | "+longs+" long | "+shorts+" short | "+
                        skipped+" skipped dates | "+(fault ?? (ok ? "flat" : "check data, pairing, orders and dates"));
                    Log(now,ok ? "Finished" : "Incomplete","",booked,summary);
                    Print(Name+" | "+(ok ? "Finished" : "Incomplete")+" | "+summary);
                }
                finally
                {
                    armed=false;
                    if (pipe!=null) pipe.End();
                    DisposeLogs();
                }
            }
        }

        private void Open(string path,string key,string header)
        {
            var w=new StreamWriter(Path.Combine(path,key+".csv"),false);
            files.Add(key,w);
            w.AutoFlush=true;
            w.WriteLine(header);
        }
        private void DisposeLogs()
        {
            foreach (var w in files.Values) w.Dispose();
            files.Clear();
        }
        private static string Stamp(DateTime time)
        {
            return time==DateTime.MinValue ? "" : time.ToString("yyyy-MM-dd HH:mm:ss.fffffff",Inv);
        }
        private void Row(string file,params object[] values)
        {
            files[file].WriteLine(string.Join(",",Array.ConvertAll(values,v =>
                (Convert.ToString(v,Inv) ?? "").Replace(',',' ').Replace('\r',' ').Replace('\n',' '))));
        }
        private void Log(DateTime time,string action,string key,double value,string detail)
        { Row("actions",Stamp(time),action,key,value,detail); }

        private void Fault(string message)
        {
            if (fault!=null) return;
            fault=message;
            Print(Name+" | INVALID RUN | "+message);
            try { Log(now,"Fault","",0,message); } catch (IOException) { }
        }
        private void StopIfNeeded()
        {
            if (fault==null || stopping || !armed || !Gate()) return;
            stopping=true;
            CloseStrategy("NX6Fault");
        }

        protected override void OnBarUpdate()
        {
            if (!armed || State!=State.Realtime || BarsInProgress!=1 || CurrentBars[1]<0) return;
            if (fault!=null) { StopIfNeeded(); return; }
            try
            {
                DateTime end=Times[1][0];
                if (end<=lastBar) throw new InvalidDataException("MES clock repeated or reversed at "+Stamp(end));
                lastBar=end;
                int t=end.Hour*60+end.Minute;
                if (t>570 && t<=960)
                {
                    int n;
                    coverage.TryGetValue(end.Date,out n);
                    coverage[end.Date]=n+1;
                }
                if (pipe.Closed || !Gate()) throw new InvalidOperationException("Pair or Playback101 connection lost.");
                if (trade!=null) trade.Complete(end,Highs[1][0]);
                if (t>=575 && t<=960 && day==end.Date && end>=pipe.LastMinute.AddMinutes(3))
                    throw new InvalidDataException("Missing ES minutes during the MES session.");
            }
            catch (Exception ex) { Fault(ex.Message); }
            StopIfNeeded();
        }

        private int dayLongs, dayShorts;
        private double startNet;

        private void Receive(StructuralPipe.Message m)
        {
            if (m.Kind=="Skipped")
            {
                skipped++;
                Log(m.At,"Skipped","",0,m.Detail);
                if (pipe.Study && m.Detail!="Outside study calendar") partial=true;
                return;
            }
            if (m.Kind=="Begin")
            {
                if (day!=DateTime.MinValue || trade!=null || pending!=null || sessions.Contains(m.At.Date))
                    throw new InvalidDataException("Previous session unresolved or date repeated.");
                day=m.At.Date;
                locked=hadCore=hadShort=false;
                daily=0;
                startNet=net;
                dayLongs=dayShorts=coreCount=0;
                Log(m.At,"Begin","",m.Price,m.Detail);
                return;
            }
            if (day!=m.At.Date || endExpected!=DateTime.MinValue)
                throw new InvalidDataException("ES message outside active session.");
            if (m.Kind=="Partial")
            {
                partial=true;
                Log(m.At,"Partial","",0,m.Detail);
                if (trade!=null || pending!=null) throw new InvalidDataException("Shortened day with an active trade.");
                day=DateTime.MinValue;
                return;
            }
            if (m.Kind=="Session")
            {
                if (coreCount!=m.Price) throw new InvalidDataException("ES core count mismatch.");
                endExpected=m.At;
                return;
            }
            if (m.Kind!="Signal" || pending!=null || m.At<=lastSignal || now>=m.At.AddMinutes(1))
                throw new InvalidDataException("Unknown, duplicate or stale ES signal "+m.Key);
            lastSignal=m.At;
            Log(m.At,"Signal",m.Key,m.Price,m.Detail);
            if (m.Short)
            {
                if (hadShort || hadCore || trade!=null) throw new InvalidDataException("Conflicting short.");
                hadShort=true;
                if (!IncludeShorts) { Log(now,"BaselineOnly",m.Key,0,m.Detail); return; }
            }
            else
            {
                hadCore=true;
                coreCount++;
            }
            pending=m;
        }

        private void FinishSession()
        {
            if (endExpected==DateTime.MinValue) return;
            if (now>=endExpected.AddMinutes(1)) throw new InvalidDataException("Missing MES close or unresolved end-of-day orders.");
            if (lastBar<endExpected || trade!=null || pending!=null || !Clear()) return;
            int n;
            coverage.TryGetValue(day,out n);
            if (n!=390) partial=true;
            if (!sessions.Add(day)) throw new InvalidDataException("Duplicate completed session.");
            Row("sessions",day.ToString("yyyy-MM-dd",Inv),contract,n==390 ? "Complete" : "MissingMES",
                n,dayLongs,dayShorts,daily,net-startNet,net,openDraw);
            Log(endExpected,"Session","",dayLongs+dayShorts,n==390 ? "Complete" : "MissingMES");
            if (sessions.Count==1 || sessions.Count%10==0 || n!=390)
                Print(Name+" | "+day.ToString("yyyy-MM-dd",Inv)+" | "+sessions.Count+" sessions | "+
                    booked+" trades | "+n+"/390 MES minutes | Net "+net.ToString("F2",Inv));
            day=endExpected=DateTime.MinValue;
        }

        protected override void OnMarketData(MarketDataEventArgs e)
        {
            if (!armed || State!=State.Realtime || e==null || e.MarketDataType!=MarketDataType.Last) return;
            if (fault!=null) { StopIfNeeded(); return; }
            try
            {
                if (e.Time<now) throw new InvalidDataException("MES ticks moved backwards. Restart both charts.");
                now=e.Time;
                if (pipe.Closed) throw new InvalidOperationException("ES publisher disconnected.");
                if (trade==null && pending==null && endExpected==DateTime.MinValue && pipe.Empty) return;
                if (!Gate()) throw new InvalidOperationException("Playback gate lost.");
                StructuralPipe.Message message;
                while ((message=pipe.Read(now))!=null) Receive(message);
                if ((trade!=null || pending!=null) && now>=pipe.LastMinute.AddMinutes(2))
                    throw new InvalidDataException("ES source stopped updating during execution.");
                if (trade!=null) Manage(trade,e.Price);
                // Playback fills can arrive inside ExitShort. Wait for both flat
                // positions and all bracket cancellations before handing off to a long.
                if (pending!=null && fault==null)
                {
                    if (now>=pending.At.AddMinutes(1)) throw new InvalidDataException("Expired handoff "+pending.Key);
                    if (trade==null && Clear()) StartTrade(pending,e.Price);
                }
                if (fault==null) FinishSession();
            }
            catch (Exception ex) { Fault(ex.Message); }
            StopIfNeeded();
        }

        private void StartTrade(StructuralPipe.Message m,double last)
        {
            pending=null;
            double dayNet=net-startNet;
            int qty=m.Short ? StructuralRisk.ShortSize(SmallSize) : StructuralRisk.LongSize(false,m.Reduced,dayNet,locked,SmallSize);
            if (qty==0)
            {
                Log(now,"DailyLock",m.Key,dayNet,locked ? "Stopped" : "Daily budget");
                return;
            }
            if (!Gate() || pipe.Closed) throw new InvalidOperationException("Entry gate lost.");
            var s=new StructuralMesTrade(m,now,qty,SmallSize);
            trade=s;
            booked++;
            Log(now,"Submit",m.Key,last,s.Name);
            // Install the managed stop before entry, including for synchronous Playback fills.
            Log(now,"InitialStop",m.Key,s.StopTicks,m.Short ? "Short" : m.Reduced ? "Reduced" : "Normal");
            SetStopLoss(s.Name,CalculationMode.Ticks,s.StopTicks,false);
            if (s.Short)
            {
                SetProfitTarget(s.Name,CalculationMode.Ticks,72);
                EnterShort(0,s.Qty,s.Name);
            }
            else EnterLong(0,s.Qty,s.Name);
        }

        private void Manage(StructuralMesTrade s,double price)
        {
            if (s.Filled>0)
            {
                s.Last(now,price);
                Mark(s.Value(price));
            }
            s.Check(now);
            if (s.Filled!=s.Qty || s.ExitRequested || s.Exited>0 || !s.Covered) return;
            string reason=now>=s.Deadline ? "Time" : s.Short && pending!=null ? "Yield" : null;
            bool amend=!s.Short && s.Desired>s.Requested;
            if (reason==null && !amend) return;
            MarketPosition side=s.Short ? MarketPosition.Short : MarketPosition.Long;
            if (Position.MarketPosition!=side || Position.Quantity!=s.Qty || PositionAccount==null ||
                PositionAccount.MarketPosition!=side || PositionAccount.Quantity!=s.Qty)
                throw new InvalidOperationException("Position differs from MES executions.");
            if (reason==null && !(GetCurrentBid(0)>s.Desired)) reason="Through";
            if (reason!=null)
            {
                s.ExitRequested=true;
                s.WaitSince=now;
                s.Reason=reason;
                Log(now,"Exit",s.Signal.Key,price,reason);
                if (s.Short) ExitShort(0,s.Qty,"NX6X_"+s.Signal.Key,s.Name);
                else ExitLong(0,s.Qty,"NX6X_"+s.Signal.Key,s.Name);
                return;
            }
            s.Requested=s.Desired;
            s.WaitSince=now;
            Log(now,"Protect",s.Signal.Key,s.Requested,"Completed MES minute");
            SetStopLoss(s.Name,CalculationMode.Price,s.Requested,false);
        }

        private void Mark(double open)
        {
            double value=net+open;
            equityPeak=Math.Max(equityPeak,value);
            openDraw=Math.Max(openDraw,equityPeak-value);
        }

        protected override void OnOrderUpdate(Order order,double limitPrice,double stopPrice,int quantity,
            int filled,double averageFillPrice,OrderState orderState,DateTime time,ErrorCode error,string comment)
        {
            if (order==null || files.Count==0) return;
            try
            {
                Row("orders",Stamp(time),order.Name,order.FromEntrySignal,order.OrderId,orderState,quantity,filled,
                    averageFillPrice,stopPrice,limitPrice,error,comment);
                if (orderState==OrderState.Rejected) stopping=true; // platform StopCancelClose owns this rejection
                if (error!=ErrorCode.NoError || orderState==OrderState.Rejected || orderState==OrderState.Unknown)
                    throw new InvalidOperationException("Order error "+order.Name+" "+orderState+" "+error+" "+comment);
                if (stopping || fault!=null) return;
                if (orderState==OrderState.Cancelled && order.Name.StartsWith("NX6",StringComparison.Ordinal))
                    throw new InvalidOperationException("Market order cancelled.");
                var s=trade;
                if (s==null || order.FromEntrySignal!=s.Name) return;
                if (orderState==OrderState.Accepted || orderState==OrderState.Working)
                {
                    if (order.Name=="Stop loss")
                    {
                        s.StopAck=stopPrice;
                        s.StopSize=quantity;
                    }
                    if (order.Name=="Profit target") s.TargetAck=limitPrice;
                }
                if (orderState==OrderState.Cancelled && !s.ExitRequested && s.Exited==0)
                {
                    // Allow the sibling fill of an OCO pair to arrive before the next check.
                    if (order.Name=="Stop loss")
                    {
                        if (!s.Short && s.Filled>0) throw new InvalidOperationException("Long stop cancelled during trade.");
                        s.StopAck=0;
                    }
                    if (order.Name=="Profit target") s.TargetAck=0;
                }
            }
            catch (Exception ex) { Fault(ex.Message); }
        }

        protected override void OnExecutionUpdate(Execution execution,string executionId,double price,
            int quantity,MarketPosition marketPosition,string orderId,DateTime time)
        {
            if (files.Count==0) return;
            try
            {
                if (execution==null || execution.Order==null) throw new InvalidOperationException("Unnamed MES fill.");
                var order=execution.Order;
                var s=trade;
                Row("fills",Stamp(time),s==null ? "" : s.Signal.Key,order.Name,executionId,orderId,order.OrderAction,quantity,price);
                if (fault!=null || stopping) return;
                if (s==null || order.Instrument==null || order.Instrument.FullName!=contract ||
                    string.IsNullOrEmpty(executionId) || !executionIds.Add(executionId))
                    throw new InvalidOperationException("Unmatched instrument, duplicate or missing execution.");
                if (order.Name==s.Name && order.OrderAction==(s.Short ? OrderAction.SellShort : OrderAction.Buy))
                {
                    s.Enter(time,quantity,price);
                    if (booked==1 && s.Filled==s.Qty) Print(Name+" | First Playback101 fill | "+s.Signal.Key+" | "+s.Signal.Detail);
                    return;
                }
                if (order.FromEntrySignal!=s.Name || order.OrderAction!=(s.Short ? OrderAction.BuyToCover : OrderAction.Sell))
                    throw new InvalidOperationException("MES exit side or entry tag mismatch.");
                if (order.Name=="Stop loss")
                    s.Reason=s.Short ? "Stop" : s.StopAck>s.Entry ? "Trail" : "Initial";
                else if (s.Short && order.Name=="Profit target") s.Reason="Target";
                else if (!s.ExitRequested || order.Name!="NX6X_"+s.Signal.Key)
                    throw new InvalidOperationException("Unexpected MES exit.");
                s.Exit(time,quantity,price);
                Mark(s.Value(price));
                if (s.Exited!=s.Qty) return;
                double gross=s.Value(price), fees=4*s.Qty, result=gross-fees;
                net+=result;
                Mark(0);
                if (s.Short) { dayShorts++; shorts++; }
                else
                {
                    daily+=result;
                    locked=locked || s.Reason=="Initial" || net-startNet<=-StructuralRisk.Budget(SmallSize);
                    dayLongs++; longs++;
                }
                Row("native",s.Signal.Key,s.Signal.Detail,Stamp(s.Signal.At),Stamp(s.Opened),s.Entry,Stamp(time),
                    s.AverageExit,s.Reason,s.Qty,s.Short ? "Short" : "Long",gross,fees,result,
                    s.High,s.Low,s.Within,s.Marks,net,openDraw);
                trade=null;
            }
            catch (Exception ex) { Fault(ex.Message); }
        }
    }

    internal sealed class StructuralMesTrade
    {
        internal readonly StructuralPipe.Message Signal;
        internal readonly int Qty;
        internal readonly bool Short;
        internal readonly string Name;
        internal readonly DateTime Deadline;
        internal DateTime WaitSince, Opened;
        internal int Filled, Exited, Marks, StopSize;
        internal int StopTicks { get { return Short ? StructuralRisk.ShortTicks : StructuralRisk.MesTicks; } }
        internal bool Covered
        {
            get
            {
                if (Filled<=0 || StopSize!=Filled || StopAck<=0) return false;
                if (Requested>0) return StopAck==Requested;
                // The aggregate order rounds a fractional average fill to the nearest tick.
                double expected=Entry+(Short ? 1 : -1)*StopTicks*.25;
                return Math.Abs(StopAck-expected)<.25 && (!Short || Math.Abs(TargetAck-(Entry-18))<.25);
            }
        }
        internal double High, Low, Within, Desired, Requested, StopAck, TargetAck;
        internal bool ExitRequested;
        internal string Reason;
        private double entrySum, exitSum, firstHigh, peak;
        private DateTime lastEnd;
        internal double Entry { get { return entrySum/Filled; } }
        internal double AverageExit { get { return exitSum/Exited; } }

        internal StructuralMesTrade(StructuralPipe.Message signal,DateTime now,int quantity,bool small=false)
        {
            Signal=signal;
            Short=signal.Short;
            int maximum=Short ? StructuralRisk.ShortSize(small) : StructuralRisk.LongSize(false,signal.Reduced,0,false,small);
            if (Short ? quantity!=maximum : quantity<1 || quantity>maximum)
                throw new InvalidOperationException("Invalid risk size.");
            Qty=quantity;
            Name=(Short ? "NX6S_" : "NX6L_")+signal.Key;
            WaitSince=now;
            lastEnd=signal.At;
            Deadline=signal.At.AddMinutes(Short ? 55 : 60);
        }
        internal void Enter(DateTime time,int n,double price)
        {
            if (n<=0 || price<=0 || Filled+n>Qty || Exited!=0 || time<Signal.At || time>=Signal.At.AddMinutes(1))
                throw new InvalidDataException("Invalid MES entry quantity, price or time.");
            if (Filled==0) Opened=time;
            entrySum+=price*n;
            Filled+=n;
            if (Filled==Qty) { firstHigh=peak=Entry; WaitSince=time; }
            Record(price);
        }

        internal double Value(double price)
        {
            return (Short ? -5 : 5)*(exitSum+(Filled-Exited)*price-entrySum);
        }
        private void Record(double price)
        {
            double value=Value(price);
            High=Math.Max(High,value);
            Low=Math.Min(Low,value);
            Within=Math.Max(Within,High-value);
        }
        internal void Last(DateTime time,double price)
        {
            if (time<Opened) return;
            Record(price);
            Marks++;
            if (Filled==Qty && time<Signal.At.AddMinutes(1)) firstHigh=Math.Max(firstHigh,price);
        }
        internal void Complete(DateTime end,double high)
        {
            // The two charts can deliver the signal-minute bar and fill in either order.
            if (end<=Signal.At) return;
            if (end!=lastEnd.AddMinutes(1) || Filled!=Qty)
                throw new InvalidDataException("Missing MES execution minute or incomplete entry.");
            lastEnd=end;
            if (Short || end>=Deadline) return;
            peak=Math.Max(peak,end==Signal.At.AddMinutes(1) ? firstHigh : high);
            int gain=(int)Math.Floor((peak-Entry)*4+1e-7);
            // L2: whole ticks, two thirds of peak, armed only after a completed +20 points.
            if (gain>=80) Desired=Math.Floor(Entry*4+gain*2/3+1e-7)*.25;
        }
        internal void Check(DateTime time)
        {
            if (time>=Deadline.AddMinutes(1)) throw new InvalidDataException("Stale MES position.");
            bool missing=Filled>0 && !ExitRequested && Exited==0 && !Covered;
            if (missing && time>=WaitSince.AddSeconds(2))
                throw new InvalidDataException("Missing MES stop, incorrect size or price, or missing target.");
            if ((Filled!=Qty || ExitRequested || Exited!=0) && time>=WaitSince.AddSeconds(10))
                throw new InvalidDataException("MES order, bracket acknowledgement or fill timed out.");
        }
        internal void Exit(DateTime time,int n,double price)
        {
            if (n<=0 || price<=0 || Filled!=Qty || Exited+n>Qty || time<Opened)
                throw new InvalidDataException("Invalid MES exit quantity, price or time.");
            if (Exited==0) WaitSince=time;
            Exited+=n;
            exitSum+=n*price;
            Record(price);
        }
    }
}
