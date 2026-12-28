# Run from a fresh PowerShell 7 process. No NinjaTrader installation or connections.
# Compile the strategy with isolated test doubles. Fills here only exercise callbacks.
[CmdletBinding()]
param([string]$ParityOutput)
$ErrorActionPreference = "Stop"
$source = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot '../../src/Strategies/NinjexSwingVwapPortfolio/NinjexSwingVwapPortfolio.cs')
$doubles = @'
namespace NinjaTrader.Core
{
    public static class Globals
    {
        public static string UserDataDir;
        public static Options GeneralOptions = new Options();
    }
    public class Options
    {
        public TimeZoneInfo TimeZoneInfo = System.TimeZoneInfo.CreateCustomTimeZone("Eastern Standard Time",TimeSpan.FromHours(-5),"ET","ET");
    }
}
namespace NinjaTrader.Cbi
{
    public enum ConnectionStatus { Connected, Disconnected }
    public enum MarketPosition { Flat, Long, Short }
    public enum OrderState { Accepted, Working, PartFilled, Filled, Cancelled, Rejected, Unknown }
    public enum OrderType { Market, StopMarket, Limit }
    public enum ConnectionLossHandling { Recalculate, StopStrategy, KeepRunning }
    public enum OrderAction { Buy, Sell, SellShort, BuyToCover }
    public enum ErrorCode { NoError }
    public enum EntryHandling { AllEntries }
    public enum StopTargetHandling { PerEntryExecution, ByStrategyPosition }
    public enum SetOrderQuantity { Strategy }

    public enum StartBehavior { WaitUntilFlat }
    public enum RealtimeErrorHandling { StopCancelClose }
    public class Connection
    {
        public static Connection PlaybackConnection = new Connection();
        public ConnectionStatus Status = ConnectionStatus.Connected;
        public class Config { public string Name = "Playback"; }
        public Config Options = new Config();
    }
    public enum Currency { UsDollar, Euro }
    public enum AccountItem { CashValue, NetLiquidation }
    public class ConnectionStatusEventArgs {
        public Connection Connection;
        public ConnectionStatus Status, PriceStatus;
    }
    public class Account
    {
        public Currency Denomination=Currency.UsDollar;
        public List<Position> Positions=new List<Position>();
        public double cash=50000,equity=50000;
        public double Get(AccountItem item,Currency c){return item==AccountItem.CashValue?cash:equity;}
        public string Name = "Playback101";
        public Connection Connection = NinjaTrader.Cbi.Connection.PlaybackConnection;
        public List<Execution> Executions=new List<Execution>();
        public List<Order> Orders = new List<Order>();
    }
    public class Position { public MarketPosition MarketPosition; public int Quantity; }
    public class MasterInstrument { public double PointValue = 2, TickSize=.25; }
    public class Instrument
    {
        public string FullName = "MNQ 03-27";
        public MasterInstrument MasterInstrument = new MasterInstrument();
    }
    public class Order
    {
        public string Name, OrderId, FromEntrySignal, Oco;
        public OrderType OrderType;
        public OrderAction OrderAction;
        public OrderState OrderState;
        public Instrument Instrument;
    }
    public class Execution {
        public Order Order; public DateTime Time; public string ExecutionId;
        public Instrument Instrument; public double Price; public int Quantity;
    }
}
namespace NinjaTrader.Data
{
    public enum BarsPeriodType { Minute, Tick }
    public enum MarketDataType { Last, Bid, Ask }
    public class BarsPeriod { public BarsPeriodType BarsPeriodType; public MarketDataType MarketDataType; public int Value = 5; }
    public class TradingHours { public string Name = "CME US Index Futures ETH"; public int endHour=17,startHour=0; }
    public class SessionIterator {
        readonly TradingHours hours;
        public DateTime ActualSessionBegin,ActualSessionEnd;
        public SessionIterator(Bars b){hours=b.TradingHours;}
        public bool GetNextSession(DateTime t,bool includeEnd){
            ActualSessionBegin=t.Date.AddHours(hours.startHour);ActualSessionEnd=t.Date.AddHours(hours.endHour);
            return hours.endHour>0;
        }
    }
    public class Bars { public Instrument Instrument=new Instrument(); public TradingHours TradingHours = new TradingHours();
        public List<DateTime> Times=new List<DateTime>();
        public List<double> Prices=new List<double>();
        public int Count { get{return Times.Count;} }
        public DateTime GetTime(int i){return Times[i];}
        public double GetClose(int i){return Prices[i];}
        public long GetVolume(int i){return 1;}
        public void Add(DateTime t,double price){Times.Add(t);Prices.Add(price);}
    }
    public class BarsRequest {
        public static BarsRequest Last;
        public Instrument Instrument;
        public DateTime Start,End;
        public BarsPeriod BarsPeriod;
        public TradingHours TradingHours;
        public Bars Bars=new Bars();
        public int Disposals;
        public Action<BarsRequest,ErrorCode,string> Reply;
        public BarsRequest(Instrument i,DateTime from,DateTime to){Last=this;Instrument=i;Start=from;End=to;}
        public void Request(Action<BarsRequest,ErrorCode,string> callback){Reply=callback;}
        public void Dispose(){Disposals++;}
    }
    public class MarketDataEventArgs { public Instrument Instrument; public long Volume; public DateTime Time; public double Price; public MarketDataType MarketDataType; }
}
namespace NinjaTrader.NinjaScript
{
    public class NinjaScriptPropertyAttribute : Attribute {}
    public enum State { SetDefaults, Configure, DataLoaded, Historical, Realtime, Terminated }
    public enum Calculate { OnBarClose }
    public enum CalculationMode { Price, Ticks }
}
namespace NinjaTrader.NinjaScript.Strategies
{
    using global::Ninjex.EdgeLab.Deployment;
    public class Strategy
    {
        public string Name, Description;
        public State State;
        public Calculate Calculate;
        public int EntriesPerDirection, BarsRequiredToTrade;
        public bool TraceOrders, ignoreEntry, silentEntry;
        public int attempts;
        protected virtual void OnOrderTrace(DateTime timestamp,string message) {}
        public bool IsExitOnSessionCloseStrategy, IsInstantiatedOnEachOptimizationIteration;
        public EntryHandling EntryHandling;

        public StartBehavior StartBehavior;
        public RealtimeErrorHandling RealtimeErrorHandling;
        public SetOrderQuantity SetOrderQuantity;
        public ConnectionLossHandling ConnectionLossHandling;
        public StopTargetHandling StopTargetHandling;
        public double TickSize = .25;
        public Instrument Instrument = new Instrument();
        public BarsPeriod BarsPeriod = new BarsPeriod();
        public Bars[] BarsArray = {new Bars(),new Bars()};
        public Account Account = new Account();
        int orderSeries,added;
        public int bidSeries,askSeries;
        public List<int> submittedSeries=new List<int>();
        public Position[] Positions = {new Position(),new Position()};
        public Position[] PositionsAccount = {new Position(),new Position()};
        public Position Position { get{return Positions[orderSeries];} }
        public Position PositionAccount { get{return PositionsAccount[orderSeries];} }
        public int[] CurrentBars = {0,0};
        public DateTime[][] Times = {new DateTime[1],new DateTime[1]};
        public int stop,target,orders;
        public string entry;
        public List<string> Output=new List<string>();
        protected void SetStopLoss(string tag, CalculationMode mode,double value,bool simulated){stop=(int)value;}
        protected void SetProfitTarget(string tag, CalculationMode mode,double value){target=(int)value;if(delaySubmit)clock=clock.AddSeconds(3);}
        protected void EnterShort(int bip,int n,string tag){Submit(bip,n,tag,false);}
        protected void EnterLong(int bip,int n,string tag){Submit(bip,n,tag,true);}
        public Order nativeEntry;
        public readonly List<Order> brackets=new List<Order>();
        public bool hold,omitBid,omitAsk,delaySubmit,holdClose;
        public int exitRequests;
        public void AcknowledgeExit(){CompleteClose(Position.Quantity,"EL6Time",entry);}
        public DateTime clock=new DateTime(2026,12,14,9,40,10);
        public void Notify(Order o,OrderState state,int qty,double limit=0,double sl=0,int filled=0){
            if(o.Instrument==null)o.Instrument=BarsArray[orderSeries].Instrument;
            o.OrderState=state;
            OnOrderUpdate(o,limit,sl,qty,filled,0,state,Times[orderSeries][0],ErrorCode.NoError,"");
        }
        public void Fill(Order o,string id,int n,double price){
            if(o==nativeEntry){
                Position.Quantity+=n;
                Position.MarketPosition=o.OrderAction==OrderAction.SellShort?MarketPosition.Short:MarketPosition.Long;
            }else{
                Position.Quantity-=n;
                if(Position.Quantity==0)Position.MarketPosition=MarketPosition.Flat;
            }
            PositionAccount.Quantity=Position.Quantity;PositionAccount.MarketPosition=Position.MarketPosition;
            if(o.Instrument==null)o.Instrument=BarsArray[orderSeries].Instrument;
            var execution=new Execution{Order=o,ExecutionId=id,Price=price,Quantity=n,Instrument=BarsArray[orderSeries].Instrument,Time=Times[orderSeries][0]};
            Account.Executions.Add(execution);
            OnExecutionUpdate(execution,id,price,n,Position.MarketPosition,o.OrderId,Times[orderSeries][0]);
        }
        public void Repeat(Order o,string id,int qty,double price){
            OnExecutionUpdate(new Execution{Order=o},id,price,qty,Position.MarketPosition,o.OrderId,Times[orderSeries][0]);
        }
        public Order Leg(bool isStop,string group="G"){
            var o=new Order{FromEntrySignal=entry,Name=isStop?"Stop loss":"Profit target",
                Oco=group,OrderType=isStop?OrderType.StopMarket:OrderType.Limit,OrderAction=nativeEntry.OrderAction==OrderAction.Buy?OrderAction.Sell:OrderAction.BuyToCover};
            brackets.Add(o);
            return o;
        }
        public void Pair(string group,int n,double price){
            int sign=nativeEntry.OrderAction==OrderAction.Buy?1:-1;
            Notify(Leg(true,group),OrderState.Accepted,n,0,price-sign*stop*.25);
            Notify(Leg(false,group),OrderState.Working,n,price+sign*target*.25);
        }
        public void Disconnect(bool orderLost=true){
            OnConnectionStatusUpdate(new ConnectionStatusEventArgs{Connection=Account.Connection,
                Status=orderLost?ConnectionStatus.Disconnected:ConnectionStatus.Connected,
                PriceStatus=ConnectionStatus.Disconnected});
        }
        void Submit(int bip,int n,string tag,bool buy){
            attempts++;
            if(silentEntry)return;
            if(CurrentBars[0]<BarsRequiredToTrade || ignoreEntry){
                if(TraceOrders)OnOrderTrace(Times[bip][0],"Ignored SubmitOrderManaged() SignalName='"+tag+"'");
                return;
            }
            if(bip!=bidSeries || bip!=askSeries || !BarsArray[bip].Instrument.FullName.StartsWith("MNQ "))
                throw new Exception("Incorrect quote or order routing");
            orderSeries=bip;submittedSeries.Add(bip);
            if(n<1 || stop<80 || target<120 || entry!=null)throw new Exception("No bracket or duplicate");
            entry=tag;orders++;brackets.Clear();
            nativeEntry=new Order{Name=tag,OrderId=tag,OrderAction=buy?OrderAction.Buy:OrderAction.SellShort};
            Notify(nativeEntry,OrderState.Working,n);
            if(hold)return;

            Notify(nativeEntry,OrderState.Filled,n,0,0,n);
            Fill(nativeEntry,tag+"-fill",n,25000);
            Pair("G",n,25000);
        }
        protected void ExitShort(int bip,int n,string tag,string from){if(bip!=orderSeries)throw new Exception("Wrong exit series");Close(n,tag,from);}
        protected void ExitLong(int bip,int n,string tag,string from){if(bip!=orderSeries)throw new Exception("Wrong exit series");Close(n,tag,from);}
        void Close(int n,string tag,string from){
            exitRequests++;
            if(!holdClose)CompleteClose(n,tag,from);
        }
        void CompleteClose(int n,string tag,string from){
            if(entry!=from || Position.Quantity!=n)throw new Exception("Exit tag/qty");
            foreach(var leg in brackets)Notify(leg,OrderState.Cancelled,n);
            Fill(new Order{Name=tag,FromEntrySignal=from,OrderAction=Position.MarketPosition==MarketPosition.Short?
                OrderAction.BuyToCover:OrderAction.Sell},from+"-exit",n,24995);
            Position.Quantity=0;Position.MarketPosition=MarketPosition.Flat;entry=null;
        }
        public Action<object> safety;
        protected void TriggerCustomEvent(Action<object> action,object arg){safety=action;}
        protected virtual void OnAccountItemUpdate(Account a,AccountItem item,double value) {}
        protected virtual void OnConnectionStatusUpdate(ConnectionStatusEventArgs change) {}
        protected virtual void OnStateChange() {}
        protected virtual void OnBarUpdate() {}
        protected virtual void OnMarketData(MarketDataEventArgs update) {}
        protected virtual void OnOrderUpdate(Order a,double b,double c,int d,int e,double f,OrderState g,DateTime h,ErrorCode i,string j) {}
        protected virtual void OnExecutionUpdate(Execution a,string b,double c,int d,MarketPosition e,string f,DateTime g) {}
        protected void AddDataSeries(string name,BarsPeriodType type,int minutes) {
            int i=++added;
            if(i>=BarsArray.Length){
                Array.Resize(ref BarsArray,i+1);BarsArray[i]=new Bars();
                Array.Resize(ref Positions,i+1);Positions[i]=new Position();
                Array.Resize(ref PositionsAccount,i+1);PositionsAccount[i]=new Position();
                Array.Resize(ref CurrentBars,i+1);CurrentBars[i]=99;
                Array.Resize(ref Times,i+1);Times[i]=new DateTime[1];
            }
            BarsArray[i].Instrument.FullName=name;
            BarsArray[i].Instrument.MasterInstrument.PointValue=name.StartsWith("MNQ ")?2:20;
        }
        protected void Print(string s) { Output.Add(s); }
        public double bid=25000;
        protected double GetCurrentBid(int i) { bidSeries=i;return bid; }
        protected double GetCurrentAsk(int i) { askSeries=i;return 25000.25; }
        protected void CloseStrategy(string why) { Output.Add("CloseStrategy "+why); }
        public void Change(State state){State=state;OnStateChange();}
        public void Tick(int i,DateTime time,int price){
            Instrument=BarsArray[i].Instrument;Times[i][0]=time;
            if(time.Minute%5==0 && time.Second==0)OnBarUpdate();
            var e=new MarketDataEventArgs{Time=time,Price=price*.25,MarketDataType=MarketDataType.Last,Volume=1,Instrument=Instrument};
            if(!omitBid){e.MarketDataType=MarketDataType.Bid;e.Price=bid;OnMarketData(e);}
            if(!omitAsk){e.MarketDataType=MarketDataType.Ask;e.Price=25000.25;OnMarketData(e);}
            e.MarketDataType=MarketDataType.Last;e.Price=price*.25;OnMarketData(e);
            e.MarketDataType=MarketDataType.Last; e.Instrument=new Instrument{FullName="MES 03-27"}; OnMarketData(e);
        }
    }
    public static class PlaybackTests {
        static readonly DateTime start=new DateTime(2026,12,14,7,0,0);
        static NinjexSwingVwapPortfolio Start(bool enable=true,string account="Playback101",string blueprint=null){
            Connection.PlaybackConnection=new Connection();
            var a=new NinjexSwingVwapPortfolio();
            a.CurrentBars=new int[]{99,99};
            a.Change(State.SetDefaults);
            if(blueprint!=null)a.Blueprint=blueprint;
            a.Change(State.Configure);
            a.Change(State.DataLoaded);
            a.EnablePlaybackOrders=enable;
            a.Mode=global::Ninjex.EdgeLab.Deployment.ExecutionRoute.Playback101;
            a.Account.Name=account;
            a.Change(State.Realtime);
            return a;
        }
        static string Finish(NinjexSwingVwapPortfolio a,bool keep=false){
            a.Change(State.Terminated);
            string file=Directory.GetFiles(NinjaTrader.Core.Globals.UserDataDir,"*.csv",SearchOption.AllDirectories)[0];
            string log=File.ReadAllText(file);
            File.Delete(file);
            // Synthetic cases are independent except explicit restart tests.
            if(!keep){
                string directory=Path.Combine(NinjaTrader.Core.Globals.UserDataDir,"NinjexData","EdgeLab","V6E","Safety");
                foreach(string name in new[]{"Sim101.session","Sim101.session.pending","Sim101.lock"}){
                    string candidate=Path.Combine(directory,name);
                    if(File.Exists(candidate))try{File.Delete(candidate);}catch(IOException){}
                }
            }
            if(!keep)foreach(string marker in Directory.GetFiles(NinjaTrader.Core.Globals.UserDataDir,"*.pending",SearchOption.AllDirectories))
                if(Path.GetFileName(Path.GetDirectoryName(marker))=="Safety")File.Delete(marker);
            return log;
        }
        static void Check(bool ok,string context){
            if(!ok)throw new Exception(context);
        }
        // Construct a lower swing high above VWAP for H, confirmed at 09:40.
        static void SetupH(NinjexSwingVwapPortfolio a){
            var endClock=a.clock;
            for(int m=0;m<=160;m++){
                DateTime now=start.AddMinutes(m);
                a.clock=now;
                int price=m==140?100100:m==150?100050:m==154?100020:100000;
                a.Tick(1,now,price);
                a.Tick(0,now,100000);
            }
            a.clock=endClock;
        }
        static NinjexSwingVwapPortfolio Configure(Action<NinjexSwingVwapPortfolio> set){
            Connection.PlaybackConnection=null;
            var a=new Timed();
            a.CurrentBars=new int[]{99,99};
            a.Change(State.SetDefaults);
            Check(a.Mode==ExecutionRoute.ObserveOnly && !a.EnablePlaybackOrders && !a.EnableSimOrders,"Unsafe defaults");
            a.Account.Name="Sim101";
            a.Account.Connection=new Connection();
            a.Account.Connection.Options.Name="Test";
            set(a);
            a.Change(State.Configure);
            a.Change(State.DataLoaded);
            a.Change(State.Realtime);
            return a;
        }
        static void Sim(NinjexSwingVwapPortfolio a){
            a.Mode=ExecutionRoute.Sim101;
            a.Profile=AccountPlan.LucidFlex50KDaily1200;
            a.EnableSimOrders=true;
        }
        static void Preflight(NinjexSwingVwapPortfolio a){
            a.Mode=ExecutionRoute.PropPreflight;
            a.Account.Name="Test-Prop-82";
            a.ExpectedAccount=a.Account.Name;
            a.Profile=AccountPlan.LucidFlex50KDaily1200;
        }
        static string Trigger(NinjexSwingVwapPortfolio a,Action<NinjexSwingVwapPortfolio> change=null){
            SetupH(a);
            var due=start.AddMinutes(160).AddSeconds(10);
            a.Tick(1,due,100000);
            if(change!=null)change(a);
            a.Tick(0,due,100000);
            return Finish(a);
        }
        static void Denied(Action<NinjexSwingVwapPortfolio> setup,string reason,
            Action<NinjexSwingVwapPortfolio> change=null){
            var a=Configure(setup);
            string log=Trigger(a,change);
            Check(a.orders==0 && a.stop==0 && a.target==0 && !log.Contains(",Intent,") && log.Contains(reason) &&
                !a.Output.Exists(s=>s.Contains("CloseStrategy")),reason+" expected, got "+log);
        }
        sealed class Observed : NinjexSwingVwapPortfolio {
            public DateTime now=start;
            internal override DateTime EasternNow(){return now;}
            public void Mark(double value){
                Account.equity=value;
                OnAccountItemUpdate(Account,AccountItem.NetLiquidation,value);
            }
            public void Settle(double value){
                Account.cash=value;
                OnAccountItemUpdate(Account,AccountItem.CashValue,value);
                Mark(value);
            }
            public void MonitorDisconnect(){
                OnConnectionStatusUpdate(new ConnectionStatusEventArgs{Connection=Account.Connection,Status=ConnectionStatus.Disconnected});
            }
        }
        static Observed Monitor(string id,Action<Observed> set=null){
            Connection.PlaybackConnection=null;
            var a=new Observed();
            a.CurrentBars=new int[]{99,99};a.Change(State.SetDefaults);
            a.Account.Name=a.ExpectedAccount=id;
            a.Account.Connection=new Connection();a.Account.Connection.Options.Name="Test";
            a.Mode=ExecutionRoute.AccountMonitor;
            a.Profile=AccountPlan.LucidFlex50KDaily1200;
            a.ConfirmedOpening=50000;a.ConfirmedFloor=48000;a.ConfirmedDate=20261214;
            a.InitializeHistory=true;
            if(set!=null)set(a);
            a.Change(State.Configure);a.Change(State.DataLoaded);a.Change(State.Realtime);
            return a;
        }
        static void VerifyMonitor(Observed a,string expected,Action<Observed> change=null){
            a.now=start.AddMinutes(160).AddSeconds(10);
            string log=Trigger(a,x=>{if(change!=null)change(a);});
            Check(log.Contains(expected) && !log.Contains(",Intent,") && a.orders==0 && a.stop==0 && a.target==0 &&
                !a.Output.Exists(s=>s.Contains("CloseStrategy")),"Monitor expected "+expected+" got "+log);
            if(expected!="AccountPreview")Check(!log.Contains(",AccountPreview,"),log);
        }
        static void InvalidMonitor(Action<Observed> set,string reason){
            VerifyMonitor(Monitor("Invalid",set),reason);
        }
        static void MonitorChecks(){
            Check(AccountLedger.TradingDate(start.Date.AddHours(17).AddMinutes(59))==start.Date &&
                AccountLedger.TradingDate(start.Date.AddHours(18))==start.Date.AddDays(1),"18 ET date");
            InvalidMonitor(a=>a.ExpectedAccount="different","Expected account mismatch");
            InvalidMonitor(a=>a.EnablePlaybackOrders=true,"both permissions off");
            InvalidMonitor(a=>a.EnableSimOrders=true,"both permissions off");
            InvalidMonitor(a=>a.AnnualReplayId="run","no study");
            InvalidMonitor(a=>a.Account.Denomination=Currency.Euro,"Requires USD");
            InvalidMonitor(a=>a.Account.equity=double.NaN,"invalid USD");
            InvalidMonitor(a=>a.Account.cash=0,"invalid USD");
            InvalidMonitor(a=>a.Account.equity=50001,"disagree");
            InvalidMonitor(a=>a.ConfirmedFloor=47999,"Check confirmed");
            InvalidMonitor(a=>a.ConfirmedDate=20261213,"Confirm current");
            InvalidMonitor(a=>a.InitializeHistory=false,"Missing state");
            InvalidMonitor(a=>a.Account.Positions.Add(new Position{MarketPosition=MarketPosition.Long,Quantity=1}),"exposure");
            InvalidMonitor(a=>a.Account.Orders.Add(new Order{OrderState=OrderState.Working,Instrument=new Instrument{FullName="ES"}}),"working orders");
            InvalidMonitor(a=>Connection.PlaybackConnection=new Connection(),"Disconnect Playback");
            VerifyMonitor(Monitor("Safe"),"AccountPreview");
            VerifyMonitor(Monitor("Funded",a=>a.Phase=AccountPhase.Funded),"AccountPreview");
            VerifyMonitor(Monitor("Stale"),"Stale market time",a=>a.now=a.now.AddSeconds(6));
            VerifyMonitor(Monitor("Floor",a=>a.ConfirmedFloor=49960),"Projected stop reaches confirmed loss floor");
            VerifyMonitor(Monitor("Late"),"Daily limit touched",a=>{a.Mark(48800);a.Mark(50000);});
            VerifyMonitor(Monitor("Safe"),"Account exposure",a=>a.Account.Orders.Add(new Order{OrderState=OrderState.Working}));
            VerifyMonitor(Monitor("Safe"),"AccountPreview",a=>a.MonitorDisconnect());
            VerifyMonitor(Monitor("Safe"),"AccountSkip",a=>a.Account.Connection.Status=ConnectionStatus.Disconnected);
            var restored=Monitor("Safe");
            restored.Account.Connection.Status=ConnectionStatus.Disconnected;
            restored.Mark(0);
            restored.Account.Connection=new Connection();restored.Account.Connection.Options.Name="Test";
            restored.Mark(50000);
            VerifyMonitor(restored,"AccountPreview");
            VerifyMonitor(Monitor("Safe"),"Expected account mismatch",a=>a.Account=new Account());
            VerifyMonitor(Monitor("Safe"),"profile and phase",a=>a.Phase=AccountPhase.Funded);
            VerifyMonitor(Monitor("Safe"),"both permissions off",a=>a.EnableSimOrders=true);
            VerifyMonitor(Monitor("Safe"),"Confirm current",a=>a.now=start.AddHours(11));
            VerifyMonitor(Monitor("Safe",a=>a.Account.Connection.Options.Name="Other"),"mismatch");
            VerifyMonitor(Monitor("Safe",a=>a.Phase=AccountPhase.Funded),"mismatch");
            VerifyMonitor(Monitor("Safe",a=>a.ConfirmedFloor=48100),"changed offline");
            VerifyMonitor(Monitor("Safe",a=>a.Account.equity=a.Account.cash=49999),"changed offline");
            var b=Monitor("Daily");
            b.Mark(48800);b.Mark(50000);
            VerifyMonitor(b,"Daily limit touched");
            VerifyMonitor(Monitor("Daily",a=>a.InitializeHistory=false),"Daily limit touched");
            VerifyMonitor(Monitor("Daily",a=>a.Profile=AccountPlan.LucidFlex50KNoDailyLimit),"mismatch");
            b=Monitor("NoDaily",a=>a.Profile=AccountPlan.LucidFlex50KNoDailyLimit);
            b.Mark(48800);b.Mark(50000);VerifyMonitor(b,"AccountPreview");
            b=Monitor("Sim101");b.Settle(48950);
            VerifyMonitor(b,"AccountPreview");
            b=Monitor("Sim101",a=>{a.InitializeHistory=false;a.Account.cash=a.Account.equity=48950;});
            b.now=start.AddMinutes(160).AddSeconds(10);
            string log=Trigger(b);
            Check(log.Contains("AccountPreview,H qty=1") && log.Contains("room=950.00 today=-1050.00") &&
                log.Contains("dailyRoom=150.00") && b.orders==0,log);
            b=Monitor("Locked");b.Mark(48000);b.Mark(50000);VerifyMonitor(b,"Loss floor touched");
            VerifyMonitor(Monitor("Locked"),"Loss floor touched");
            Console.WriteLine("PASS: read-only account route, equity events, restart sizing, disconnect, exposure, daily and floor locks");
        }
        static void LedgerChecks(string root){
            var policy=new SessionPolicy(AccountPlan.LucidFlex50KDaily1200,AccountPhase.Evaluation);
            string folder=Path.Combine(root,"separate");
            Func<int,double,double,AccountLedger> ledger=(offset,opening,floor)=>new AccountLedger(folder,"Test/../account","Provider",policy,
                start.Date.AddDays(offset),opening,floor,opening,opening,true);
            Action<int,double,double> blocked=(offset,opening,floor)=>{
                try{using(var x=ledger(offset,opening,floor)){}}
                catch(IOException){return;}
                catch(InvalidDataException){return;}
                throw new Exception("Unexpected state accepted");
            };
            using(var x=ledger(0,50000,48000)){
                blocked(0,50000,48000);
                x.Sample(50000,53000);x.Sample(50000,48800);x.Sample(50900,50900);
                Check(x.Floor==48000 && x.LockReason!=null,"Intraday high or daily lock");
            }
            blocked(1,50900,48000);
            using(var x=ledger(1,50900,48900)){
                Check(x.Today==0 && x.Room==2000 && x.LockReason==null,"New confirmed day");
            }
            blocked(2,50000,48000);
            using(var x=ledger(2,53000,50100)){Check(x.Room==2900,"Capped floor");}
            blocked(3,52000,50000);
            blocked(1,53000,50100);
            string file=Directory.GetFiles(folder,"*.state",SearchOption.AllDirectories)[0];
            File.WriteAllText(file+".pending","interrupted");blocked(2,53000,50100);File.Delete(file+".pending");
            File.AppendAllText(file,"broken");blocked(2,53000,50100);
            File.Delete(file);blocked(2,53000,50100);
            Console.WriteLine("PASS: exclusive ledger, confirmed rollover, floor ratchet and cap, interrupted, missing and damaged state");
        }
        static readonly DateTime dueH=start.AddMinutes(160).AddSeconds(10);
        static NinjexSwingVwapPortfolio InFlight(){
            var a=Start();a.hold=true;SetupH(a);a.Tick(1,dueH,100000);a.Tick(0,dueH,100000);
            Check(a.orders==1,"Missing native entry");
            return a;
        }
        static void Advance(NinjexSwingVwapPortfolio a,int seconds){
            a.Tick(1,dueH.AddSeconds(seconds),100000);
            a.Tick(0,dueH.AddSeconds(seconds),100000);
        }
        static void VerifyHalt(NinjexSwingVwapPortfolio a,string reason,int closeCalls=1,bool keep=false){
            Advance(a,12);
            string log=Finish(a,keep);
            Check(Occurrences(log,",Halt,")==1 && log.Contains(reason) && a.orders==1 &&
                a.Output.FindAll(s=>s=="CloseStrategy EL6Fault").Count==closeCalls &&
                !log.Contains(",Checkpoint,"),"Halt expected "+reason+" got "+log+" messages "+string.Join(" / ",a.Output));
        }
        sealed class Timed : NinjexSwingVwapPortfolio {
            internal override DateTime EasternNow(){return clock;}
        }
        static Timed TimedSim(bool hold){
            Connection.PlaybackConnection=null;
            var a=new Timed();
            a.Change(State.SetDefaults);a.Account.Name="Sim101";a.Account.Connection=new Connection();
            a.Account.Connection.Options.Name="Sim feed";
            Sim(a);a.CurrentBars=new int[]{99,99};a.hold=hold;
            a.Change(State.Configure);a.Change(State.DataLoaded);a.Change(State.Realtime);
            SetupH(a);a.Tick(1,dueH,100000);a.Tick(0,dueH,100000);
            Check(a.orders==1,"Sim missing entry");return a;
        }
        static void Pulse(NinjexSwingVwapPortfolio a){
            Check(System.Threading.SpinWait.SpinUntil(()=>a.safety!=null,3000),"No timer callback");
            a.safety(null);
        }
        static Account CompletedLoss(int cap,double exit){
            var a=Configure(x=>{Sim(x);x.SimDailyLossCount=cap;});
            SetupH(a);Advance(a,0);
            Check(a.orders==1 && a.Position.Quantity==2,"Original trade missing");
            a.Notify(a.brackets[0],OrderState.Filled,2,0,25020,2);
            a.Notify(a.brackets[1],OrderState.Cancelled,2);
            a.Fill(a.brackets[0],"loss",2,exit);
            a.entry=null;Advance(a,1);
            string log=Finish(a,true);
            Check(log.Contains(",Reconciled,") && !log.Contains(",Halt,"),log);
            return a.Account;
        }
        static int WarmPrice(int m){return m==140?100100:m==150?100050:m==154?100020:100000;}
        static void PrintPair(NinjexSwingVwapPortfolio a,int m,int seconds=0){
            a.clock=start.AddMinutes(m).AddSeconds(seconds);
            a.Tick(1,a.clock,WarmPrice(m));a.Tick(0,a.clock,100000);
        }
        static void WarmupChecks(){
            foreach(string mode in new[]{"valid","gap","truncated","invalid","error","timeout","disconnect","terminated","buffer","changed","restore","late","fills","livegap","partial","loss","outoforder","skipbuffer","stop"}){
                BarsRequest.Last=null;
                bool restore=mode=="restore" || mode=="changed" || mode=="late";
                if(restore){
                    var seed=Configure(x=>{Sim(x);x.clock=start;});
                    for(int m=0;m<=30;m++)PrintPair(seed,m);
                    Finish(seed,true);
                }
                var loss=mode=="loss"?CompletedLoss(1,25020):null;
                int join=mode=="loss"?170:mode=="late"?162:mode=="partial"?0:130;
                var a=Configure(x=>{Sim(x);if(loss!=null){x.Account=loss;x.SimDailyLossCount=1;}x.clock=start.AddMinutes(mode=="livegap"?0:join).AddSeconds(mode=="partial"?20:0);});
                if(mode=="livegap")for(int m=0;m<=30;m++)PrintPair(a,m);
                PrintPair(a,join,30);
                Check(a.MonitorSnapshot(a.clock).Contains(mode=="loss"?"state=Locked":"state=Warming") && a.MonitorSnapshot(a.clock).Contains("ceiling=0"),mode+" warm gate "+string.Join(" ",a.Output));
                PrintPair(a,join+1);PrintPair(a,join+1,3);
                var q=BarsRequest.Last;
                Check(q!=null && q.Instrument.FullName=="NQ 03-27" && q.Start==start.Date && q.End==start.Date &&
                    q.BarsPeriod.BarsPeriodType==BarsPeriodType.Tick && q.BarsPeriod.Value==1 &&
                    q.BarsPeriod.MarketDataType==MarketDataType.Last && q.TradingHours==a.BarsArray[1].TradingHours,"Wrong tick source");
                q.Bars.Add(start.AddSeconds(-1),1);
                for(int m=0;m<=join;m++){
                    if(mode=="gap" && m==20)continue;
                    if(mode=="outoforder" && m==10)q.Bars.Add(start.AddMinutes(8),25000);
                    if(mode=="loss" && m==160)q.Bars.Add(start.AddMinutes(160),25000);
                    q.Bars.Add(start.AddMinutes(m),mode=="invalid" && m==7?0:mode=="changed" && m==2?99:WarmPrice(m)*.25);
                }
                if(mode!="truncated")q.Bars.Add(start.AddMinutes(join+1),50000); // witness price must be ignored
                if(mode=="timeout"){a.clock=a.clock.AddMinutes(3);Pulse(a);}
                if(mode=="disconnect"){a.Account.Connection.Status=ConnectionStatus.Disconnected;Pulse(a);}
                if(mode=="terminated"){
                    Finish(a);q.Reply(q,ErrorCode.NoError,"");Check(q.Disposals==1 && a.orders==0,mode);continue;
                }
                if(mode=="fills")a.Account.Executions.Add(new Execution{Time=a.clock});
                string stop=Path.Combine(NinjaTrader.Core.Globals.UserDataDir,"NinjexData","EdgeLab","V6E","Safety","Sim101.stop");
                if(mode=="stop")File.WriteAllText(stop,"test");
                if(mode=="buffer")PrintPair(a,join+2);
                q.Reply(q,mode=="error"?(ErrorCode)999:ErrorCode.NoError,"");
                Check(a.orders==0,mode+" callback sent order");
                PrintPair(a,join+(mode=="skipbuffer"?3:mode=="buffer"?2:1),5);
                if(mode=="stop")File.Delete(stop);
                bool valid=mode=="valid" || mode=="restore" || mode=="buffer" || mode=="livegap" || mode=="partial";
                if(valid){
                    for(int m=join+(mode=="buffer"?3:2);m<=160;m++)PrintPair(a,m);
                    PrintPair(a,160,10);
                }
                string log=Finish(a);
                Check(q.Disposals==1 && log.Contains("EL-08C.8G") && log.Contains(",Warmup,"),mode+log);
                if(valid)Check(a.orders==1 && log.Contains(",WarmupReady,") && Occurrences(log,",Intent,H ")==1 && !log.Contains(",Halt,"),mode+log);
                else if(mode=="loss")Check(log.Contains("parked=True") && log.Contains("today=-84.00") &&
                    log.Contains(",WarmupReady,") && a.orders==0,mode+log);
                else if(mode=="late")Check(log.Contains(",WarmupReady,") && !log.Contains(",Candidate,") && a.orders==0,mode+log);
                else Check((mode=="fills" || mode=="stop"?log.Contains(",Halt,"):log.Contains(",WarmupBlocked,")) && a.orders==0 && !log.Contains(",WarmupReady,"),mode+log);
                if(mode=="gap")Check(log.Contains("07:20 ET"),log);
            }
            BarsRequest.Last=null;
            var early=Configure(x=>{Sim(x);x.clock=start.AddMinutes(-15);});
            early.clock=start;early.Tick(0,start,100000);
            Check(early.MonitorSnapshot(start).Contains("state=WaitingForNQ") && early.MonitorSnapshot(start).Contains("ceiling=0"),"Premature readiness");
            early.Tick(1,start,100000);
            Check(early.MonitorSnapshot(start).Contains("state=Armed") && Finish(early).Contains(",SignalLive,") && BarsRequest.Last==null,"Early start");
            var cold=Configure(x=>{Sim(x);x.clock=start.AddMinutes(150);});
            PrintPair(cold,150);
            Check(Finish(cold).Contains("No Sim101 baseline") && BarsRequest.Last==null,"Cold start cutoff bypassed");
            var playback=Start();PrintPair(playback,130);PrintPair(playback,131,4);
            Check(!Finish(playback).Contains("Warmup") && BarsRequest.Last==null,"Playback requested history");
            Console.WriteLine("PASS: EL-08C.8G early, late and restored Sim101, request lifecycle, no retroactive entries, history integrity, loss lock, stop and playback isolation");
        }
        static void RestartChecks(){
            // A fresh lower high after the restart should only execute on an unlocked session.
            foreach(string mode in new[]{"open","losscap","dollar","missing","changed","empty","corrupt","extra","policy","pending"}){
                int cap=mode=="losscap"?1:0;
                var account=CompletedLoss(cap,mode=="dollar"?25299:25020);
                string path=Path.Combine(NinjaTrader.Core.Globals.UserDataDir,"NinjexData","EdgeLab","V6E","Safety","Sim101.session");
                if(mode=="missing")File.Delete(path);
                if(mode=="changed")account.Executions[1].Price+=.25;
                if(mode=="empty")account.Executions.Clear();
                if(mode=="corrupt")File.AppendAllText(path,"x");
                if(mode=="extra")account.Executions.Add(account.Executions[0]);
                if(mode=="pending")File.WriteAllText(path+".pending","test");
                var a=Configure(x=>{Sim(x);x.Account=account;x.SimDailyLossCount=mode=="policy"?1:cap;});
                for(int m=161;m<=200;m++){
                    int px=m==180?100100:m==190?100050:m==194?100020:100000;
                    a.Tick(1,start.AddMinutes(m),px);a.Tick(0,start.AddMinutes(m),100000);
                }
                var due=start.AddMinutes(200).AddSeconds(10);
                a.clock=due;
                a.Tick(1,due,100000);a.Tick(0,due,100000);
                string log=Finish(a);
                if(mode=="open" || mode=="losscap" || mode=="dollar"){
                    Check(log.Contains("Recovered,Sim101 trades=1 wins=0 losses=1 today="+(mode=="dollar"?"-1200.00":"-84.00"))
                        && log.Contains(",Candidate,H ") && !log.Contains(",Halt,"),log);
                    Check(mode=="open"?a.orders==1 && log.Contains(",Intent,H "):
                        a.orders==0 && log.Contains("parked=True") && !log.Contains(",Intent,"),mode+log);
                }else Check(a.orders==0 && log.Contains(",Halt,") && !log.Contains(",Intent,"),mode+log);
            }
            // A normal loss still reduces the dollar budget after a clean restart.
            foreach(int exitPrice in new[]{25280,25290}){
                // Room under 1000 reduces size to one. The next stop needs 43, against 76 or 36 left.
                var loss=CompletedLoss(0,exitPrice);
                var budget=Configure(x=>{Sim(x);x.Account=loss;});
                for(int m=161;m<=200;m++){
                    int px=m==180?100100:m==190?100050:m==194?100020:100000;
                    budget.Tick(1,start.AddMinutes(m),px);budget.Tick(0,start.AddMinutes(m),100000);
                }
                budget.clock=start.AddMinutes(200).AddSeconds(10);
                budget.Tick(1,budget.clock,100000);
                budget.Tick(0,start.AddMinutes(200).AddSeconds(10),100000);
                string capLog=Finish(budget);
                Check(exitPrice==25280 ? budget.orders==1 && capLog.Contains(",Intent,H qty=1") :
                    budget.orders==0 && capLog.Contains("Projected stop reaches daily limit"),capLog);
            }
            var late=Configure(Sim);
            late.Tick(0,start.AddHours(3),100000);
            Check(Finish(late).Contains("No Sim101 baseline"),"Unverified fresh session");
            Console.WriteLine("PASS: Sim101 restart after a loss, independent count and dollar limits, allowed next trade, missing or inconsistent state and fills");
        }
        static void Morning(NinjexSwingVwapPortfolio a,DateTime d){
            for(int m=0;m<=160;m++){
                a.clock=d.AddMinutes(m);
                int px=m==140?100100:m==150?100050:m==154?100020:100000;
                a.Tick(1,a.clock,px);a.Tick(0,a.clock,100000);
            }
            a.clock=d.AddMinutes(160).AddSeconds(10);
            a.Tick(1,a.clock,100000);a.Tick(0,a.clock,100000);
        }
        static void FreshnessChecks(){
            foreach(string mode in new[]{"backlog","future","bid","ask","deadline","submit","offline","nq"}){
                var a=Configure(Sim);
                SetupH(a);
                a.omitBid=mode=="bid";a.omitAsk=mode=="ask";a.delaySubmit=mode=="submit";
                if(mode=="offline"){
                    a.Account.Connection.Status=ConnectionStatus.Disconnected;Pulse(a);
                    a.Account.Connection.Status=ConnectionStatus.Connected;
                }
                a.clock=dueH.AddSeconds(mode=="backlog"?120:mode=="future"?-3:mode=="deadline"?3:mode=="nq"?2:0);
                if(mode=="nq"){a.Tick(1,dueH.AddSeconds(-4),100000);a.Tick(0,dueH,100000);}
                else Advance(a,0);
                a.clock=dueH.AddSeconds(1);a.omitBid=a.omitAsk=a.delaySubmit=false;
                Advance(a,1);
                Check(a.orders==0,"Replayed entry "+mode);
                // The next independent setup can still execute.
                for(int m=161;m<=200;m++){
                    int px=m==180?100100:m==190?100050:m==194?100020:100000;
                    a.clock=start.AddMinutes(m);
                    a.Tick(1,a.clock,px);a.Tick(0,a.clock,100000);
                }
                a.clock=a.clock.AddSeconds(10);
                a.Tick(1,a.clock,100000);a.Tick(0,a.clock,100000);
                string log=Finish(a);
                Check(a.orders==1 && log.Contains(",Skip,H ") && !log.Contains(",Halt,") &&
                    (mode!="submit" || log.Contains("before submission")),mode+log);
            }
            var replay=Start();
            replay.omitBid=replay.omitAsk=true;replay.clock=start.AddYears(1);
            string result=Trigger(replay);
            Check(replay.orders==1,result);
            Console.WriteLine("PASS: delayed, future and missing quotes, stale paired ticks, deadline, reconnect, fresh recovery and playback isolation");
        }
        static void ScheduleChecks(){
            foreach(var date in new[]{new DateTime(2026,12,13),new DateTime(2026,12,19),new DateTime(2026,12,24),
                new DateTime(2026,12,25),new DateTime(2026,12,31),new DateTime(2027,1,1),new DateTime(2027,1,18),
                new DateTime(2027,2,15),new DateTime(2027,3,15),new DateTime(2027,6,14)}){
                var blocked=Configure(x=>{Sim(x);x.clock=date;});
                Morning(blocked,date.AddHours(7));
                string log=Finish(blocked);
                Check(blocked.orders==0 && log.Contains("Entries blocked") && !log.Contains(",Baseline,") &&
                    !log.Contains(",Halt,"),log);
            }
            foreach(int test in new[]{0,1,2,3}){
                var blocked=Configure(x=>{
                    Sim(x);
                    if(test<2)x.BarsArray[test].TradingHours.endHour=13;
                    if(test==2)x.BarsArray[1].TradingHours.startHour=8;
                    if(test==3)x.BarsArray[0].TradingHours.endHour=0;
                });
                string log=Trigger(blocked);
                Check(blocked.orders==0 && log.Contains("shortened or unverified"),log);
            }
            var monday=Configure(x=>{Sim(x);x.clock=new DateTime(2026,12,27);});
            Morning(monday,new DateTime(2026,12,28,7,0,0));
            string valid=Finish(monday);
            Check(monday.orders==1 && monday.Output.Exists(x=>x.Contains("room=2000.00 max MNQ=2")),valid);
            foreach(bool offline in new[]{false,true}){
                var a=TimedSim(false);
                a.clock=start.AddHours(9).AddSeconds(-1);Pulse(a);
                Check(a.entry!=null,"Early time exit");
                if(offline)a.Account.Connection.Status=ConnectionStatus.Disconnected;
                a.clock=start.AddHours(9);Pulse(a);
                if(offline){
                    Check(a.entry!=null,"Blind close while offline");
                    a.Account.Connection.Status=ConnectionStatus.Connected;
                    a.clock=a.clock.AddSeconds(20);Pulse(a);
                }
                Check(a.entry==null && a.Position.Quantity==0,"Watchdog did not flatten");
                Pulse(a);a.Tick(0,a.clock,100000);
                string log=Finish(a);
                Check(Occurrences(log,",Close,")==1 && Occurrences(log,",Fill,EL6Time")==1 &&
                    log.Contains(",Reconciled,") && !log.Contains(",Halt,"),log);
            }
            var waiting=TimedSim(false);
            waiting.holdClose=true;waiting.clock=start.AddHours(9);
            Pulse(waiting);Pulse(waiting);waiting.Tick(0,waiting.clock,100000);
            Check(waiting.exitRequests==1 && waiting.Position.Quantity==2,"Repeated or premature close");
            waiting.AcknowledgeExit();Pulse(waiting);
            string delayed=Finish(waiting);
            Check(Occurrences(delayed,",Close,")==1 && !delayed.Contains(",Halt,"),delayed);
            var staleStart=Configure(Sim);
            staleStart.Tick(1,start,100000);
            Check(Finish(staleStart).Contains("No Sim101 baseline"),"Stale morning tick created a baseline after 09:30");
            var flat=Configure(Sim);
            SetupH(flat);flat.clock=start.AddHours(9);Pulse(flat);Advance(flat,0);
            string close=Finish(flat);
            Check(flat.orders==0 && Occurrences(close,",Close,")==1 && !close.Contains(",Halt,"),close);
            Console.WriteLine("PASS: holidays, expiry, both NT templates, weekend recovery, tickless exit, flat checkpoint and deferred close");
        }
        static void OvernightChecks(){
            foreach(string mode in new[]{"continuous","restart","unfinished","route","phase","daily"}){
                var a=Configure(x=>{Sim(x);x.SimDailyLossCount=1;});
                SetupH(a);Advance(a,0);
                a.Notify(a.brackets[0],OrderState.Filled,2,0,25020,2);
                a.Notify(a.brackets[1],OrderState.Cancelled,2);
                a.Fill(a.brackets[0],"loss",2,mode=="daily"?25299:25280);
                a.entry=null;Advance(a,1);
                if(mode!="unfinished"){
                    a.clock=start.AddHours(9);a.Tick(0,a.clock,100000);
                }
                if(mode!="continuous"){
                    var acc=a.Account;
                    string before=Finish(a,true);
                    Check(before.Contains(",Park,") && before.Contains(",Close,")==(mode!="unfinished"),before);
                    a=Configure(x=>{
                        Sim(x);x.Account=acc;x.SimDailyLossCount=1;
                        if(mode=="route")acc.Connection.Options.Name="Other";
                        if(mode=="phase")x.Phase=AccountPhase.Funded;
                    });
                }
                Morning(a,start.AddDays(1));
                string log=Finish(a);
                if(mode=="continuous" || mode=="restart" || mode=="daily")
                    Check(log.Contains(",Carry,Sim101 trades=0 wins=0 losses=0 today=0.00 parked=False") &&
                        log.Contains(mode=="daily"?"-1200,0,800":"-1124,0,876") &&
                        log.Contains(",Intent,H qty=1") && a.Position.Quantity==1 && !log.Contains(",Halt,"),mode+log);
                else Check(a.orders==0 && log.Contains(",Halt,"),mode+log);
            }
            // Three equal winning days qualify. Further entries must remain locked after a restart.
            var win=Configure(Sim);
            for(int i=0;i<4;i++){
                var d=start.AddDays(i);
                Morning(win,d);
                if(i==3){
                    var blocked=Finish(win);
                    Check(win.orders==0 && blocked.Contains("Evaluation completed") &&
                        blocked.Contains("floor=100.00 bestDay=1000.00 qualified=True"),blocked);
                    break;
                }
                win.Notify(win.brackets[1],OrderState.Filled,2,24749,0,2);
                win.Notify(win.brackets[0],OrderState.Cancelled,2);
                win.Fill(win.brackets[1],"win"+i,2,24749);win.entry=null;
                win.clock=d.AddHours(9);win.Tick(0,win.clock,100000);
                var acc=win.Account;
                var log=Finish(win,true);
                Check(log.Contains(",Close,") && !log.Contains(",Halt,"),log);
                win=Configure(x=>{Sim(x);x.Account=acc;});
            }
            var roll=new DateTime(2027,3,15);
            Check(SimSchedule.CanRoll("03-27",roll.AddDays(-3),"06-27",roll) &&
                !SimSchedule.CanRoll("03-27",roll.AddDays(-4),"06-27",roll.AddDays(-3)) &&
                !SimSchedule.CanRoll("06-27",roll,"03-27",roll.AddDays(1)),"Roll direction and window");
            Console.WriteLine("PASS: overnight continuity, daily reset, one MNQ after restart, qualification, identity, incomplete close and rollover");
        }
        static void GapRecoveryChecks(){
            DateTime d=AnnualPlayback.First.AddHours(7);
            Action<NinjexSwingVwapPortfolio> allow=a=>a.AllowStudyGaps=true;
            var x=Segment("03-26","Gapped",allow);
            for(int m=0;m<540;m++){
                // 10:41-43 MNQ and 11:58-59 NQ absent. Rebuild a CMid signal after noon.
                int px=m==305?100100:m==314?100010:m==315?100150:m==319?100030:m==324?99990:100000;
                if(m!=298 && m!=299)x.Tick(1,d.AddMinutes(m),px);
                if(m<221 || m>223)x.Tick(0,d.AddMinutes(m),100000);
                if(m==325){x.Tick(1,d.AddMinutes(m).AddSeconds(10),100000);x.Tick(0,d.AddMinutes(m).AddSeconds(10),100000);}
            }
            x.Tick(0,d.AddHours(9),100000);
            string log=Finish(x);
            Check(x.orders==1 && log.Contains(",Intent,CMid") && log.Contains("10:41 count=3") &&
                log.Contains("11:58 count=2") && log.Contains(",Close,Gap=True Minutes=538") &&
                log.Contains(",Checkpoint,") && !log.Contains(",Halt,"),log);
            Check(Finish(Segment("03-26","Gapped")).Contains("Strict mode cannot resume"),"Incomplete label missing");
            x=Segment("03-26","Gapped",allow);
            PairedDay(x,d.Date.AddDays(1));
            log=Finish(x);Check(log.Contains("incompleteDays=1") && log.Contains("Gap=False Minutes=540")
                && log.Contains("Next 2026-01-02") && !log.Contains(",Halt,"),log);
            x=Segment("03-26","Oversized",allow);
            x.Tick(1,d,100000);x.Tick(1,d.AddMinutes(7),100000);
            log=Finish(x);Check(log.Contains(",Halt,Missing NQ") && !log.Contains(",Checkpoint,"),log);
            x=Segment("03-26","ExposedGap",allow);
            for(int m=0;m<=160;m++){
                int px=m==140?100100:m==150?100050:m==154?100020:100000;
                x.Tick(1,d.AddMinutes(m),px);x.Tick(0,d.AddMinutes(m),100000);
            }
            x.Tick(1,d.AddMinutes(160).AddSeconds(10),100000);x.Tick(0,d.AddMinutes(160).AddSeconds(10),100000);
            x.Tick(0,d.AddMinutes(162),100000);
            log=Finish(x);
            Check(x.orders==1 && log.Contains(",Halt,Missing MNQ") && !log.Contains(",Checkpoint,"),log);
            foreach(int gap in new[]{130,145,155}){
                var a=Start();
                for(int m=0;m<=160;m++){
                    int px=m==140?100100:m==150?100050:m==154?100020:100000;
                    if(m!=gap)a.Tick(1,start.AddMinutes(m),px);
                    a.Tick(0,start.AddMinutes(m),100000);
                }
                Advance(a,0);log=Finish(a);
                Check(a.orders==(gap==130?1:0) && !log.Contains(",Halt,") && log.Contains(",Gap,"),log);
            }
            var big=Start();
            for(int m=0;m<=160;m++){
                int px=m==140?100100:m==150?100050:m==154?100020:100000;
                if(m<100 || m>=106)big.Tick(1,start.AddMinutes(m),px);
                big.Tick(0,start.AddMinutes(m),100000);
            }
            Advance(big,0);
            log=Finish(big);
            Check(big.orders==0 && log.Contains("budget exceeded") && !log.Contains(",Halt,"),log);
            Console.WriteLine("PASS: short gaps in both feeds, later CMid, incomplete checkpoint, strict rejection, next day, large gaps and exposed MNQ gap");
        }
        static void ExecutionChecks(){
            var a=InFlight();
            // Follow the native sequence. Protection callbacks arrive before each entry execution.
            a.Pair("A",1,25000);
            a.Fill(a.nativeEntry,"first",1,25000);
            a.nativeEntry.OrderId="changed";
            a.Repeat(a.nativeEntry,"first",1,25000);
            a.Pair("B",1,24999.75);
            a.Fill(a.nativeEntry,"second",1,24999.75);
            Advance(a,4);
            a.Notify(a.brackets[1],OrderState.Filled,1,24970,0,1);
            a.Notify(a.brackets[0],OrderState.Cancelled,1);
            a.Fill(a.brackets[1],"first-target",1,24970);
            Advance(a,6);
            a.Notify(a.brackets[3],OrderState.Filled,1,24969.75,0,1);
            a.Notify(a.brackets[2],OrderState.Cancelled,1);
            a.Fill(a.brackets[3],"second-target",1,24969.75);
            Advance(a,7);
            string log=Finish(a,true);
            Check(!log.Contains(",Halt,") && log.Contains(",Protected,") && log.Contains(",Reconciled,") &&
                Occurrences(log,",Fill,")==4 && log.Contains("open=0,116,0,2116") && a.orders==1,log);
            foreach(string issue in new[]{"no stop","wrong qty","wrong target","wrong OCO","split missing","cancel","duplicate leg","partial timeout"}){
                a=InFlight();
                if(issue=="split missing" || issue=="partial timeout"){
                    a.Pair("A",1,25000);a.Fill(a.nativeEntry,"first",1,25000);
                    if(issue=="split missing")a.Fill(a.nativeEntry,"second",1,24999.75);
                }else{
                    a.Fill(a.nativeEntry,"fill",2,25000);
                    if(issue=="no stop")a.Notify(a.Leg(false),OrderState.Working,2,24970);
                    if(issue=="wrong qty")a.Pair("A",1,25000);
                    if(issue=="wrong target" || issue=="wrong OCO"){
                        a.Notify(a.Leg(true),OrderState.Accepted,2,0,25020);
                        a.Notify(a.Leg(false,issue=="wrong OCO"?"other":"G"),OrderState.Working,2,issue=="wrong target"?24971:24970);
                    }
                    if(issue=="cancel" || issue=="duplicate leg"){
                        a.Pair("A",2,25000);
                        if(issue=="cancel")a.Notify(a.brackets[0],OrderState.Cancelled,2);
                        else a.Notify(a.Leg(true,"A"),OrderState.Accepted,2,0,25020);
                    }
                }
                Advance(a,4);
                VerifyHalt(a,issue=="partial timeout"?"Partial entry fill":"Bracket coverage");
            }
            a=InFlight();
            a.Fill(a.nativeEntry,"fill",2,25000);
            a.Notify(a.Leg(true),OrderState.Rejected,2,0,25020);
            VerifyHalt(a,"native StopCancelClose",0);
            a=InFlight();a.Notify(new Order{Name=a.entry,OrderAction=OrderAction.SellShort},OrderState.Working,2);VerifyHalt(a,"Duplicate native entry");
            a=InFlight();a.Fill(a.nativeEntry,"id",1,25000);a.Fill(a.nativeEntry,"id",1,25001);
            VerifyHalt(a,"Conflicting execution ID");
            a=InFlight();a.Notify(a.nativeEntry,OrderState.Cancelled,2);VerifyHalt(a,"Entry cancelled");
            a=InFlight();a.Fill(a.nativeEntry,"fill",1,25000);a.Pair("A",1,25000);
            a.Fill(a.brackets[1],"premature",1,24970);VerifyHalt(a,"interleaved");
            a=InFlight();a.Fill(a.nativeEntry,"fill",2,25000);a.Pair("A",2,25000);
            a.Disconnect();a.Disconnect();Advance(a,1);
            log=Finish(a,true);
            Check(!log.Contains(",Halt,") && a.orders==1 && !a.Output.Contains("CloseStrategy EL6Fault"),log);
            var blocked=Start();SetupH(blocked);Advance(blocked,0);
            log=Finish(blocked);Check(log.Contains("Unresolved entry") && blocked.orders==0,log);
            a=InFlight();a.Disconnect(false);a.Fill(a.nativeEntry,"fill",2,25000);a.Pair("A",2,25000);
            Advance(a,4);log=Finish(a);Check(!log.Contains(",Halt,") && a.orders==1,log);
            a=InFlight();a.Account.Name="Different";a.Disconnect(false);Advance(a,1);
            VerifyHalt(a,"Requires Playback101",0);
            a=InFlight();a.Fill(a.nativeEntry,"fill",2,25000);a.Pair("A",2,25000);
            a.Notify(a.brackets[1],OrderState.Filled,2,24970,0,2);
            a.Fill(a.brackets[1],"exit",2,24970);Advance(a,4);VerifyHalt(a,"Exit not reconciled");
            a=InFlight();a.Fill(a.nativeEntry,"fill",2,25000);a.Pair("A",2,25000);
            a.PositionAccount.MarketPosition=MarketPosition.Flat;a.PositionAccount.Quantity=0;
            Advance(a,1);Advance(a,4);VerifyHalt(a,"exposure disagree",0);
            a=InFlight();a.Fill(a.nativeEntry,"fill",2,25000);
            var wrong=a.Leg(true);wrong.OrderType=OrderType.Limit;
            a.Notify(wrong,OrderState.Accepted,2,0,25020);VerifyHalt(a,"protective order type");
            foreach(ConnectionLossHandling handling in Enum.GetValues(typeof(ConnectionLossHandling))){
                var native=Configure(x=>{Sim(x);x.ConnectionLossHandling=handling;});
                log=Trigger(native);
                Check(native.ConnectionLossHandling==handling && native.orders==1 && !log.Contains(",Halt,"),log);
            }
            Denied(s=>{Sim(s);s.StopTargetHandling=StopTargetHandling.ByStrategyPosition;},"per-entry execution");
            Denied(s=>{Sim(s);s.Account.Positions.Add(new Position{Quantity=1,MarketPosition=MarketPosition.Long});},"orders at startup");
            string dir=Path.Combine(NinjaTrader.Core.Globals.UserDataDir,"NinjexData","EdgeLab","V6E");
            using(var other=new SimulationLease(dir,"Sim101")){
                Denied(Sim,"Simulator blocked");
            }
            string path=Path.Combine(dir,"Safety","Playback101.stop");
            a=InFlight();File.WriteAllText(path,"stop");Pulse(a);VerifyHalt(a,"Emergency stop");
            log=Finish(Start());Check(log.Contains("Emergency stop") && !log.Contains(",Armed,"),log);
            File.Delete(path);
            var live=TimedSim(true);live.clock=live.clock.AddSeconds(11);Pulse(live);VerifyHalt(live,"Entry acknowledged without execution");
            live=TimedSim(false);live.clock=live.clock.AddSeconds(16);Pulse(live);Pulse(live);
            log=Finish(live);Check(Occurrences(log,",Warning,")==1 && !log.Contains(",Halt,") && live.orders==1,log);
            ReconnectChecks();
            Console.WriteLine("PASS: EL-08C split protection, OCO exits, duplicate callbacks, rejected/missing orders, interruption, restart, timer and emergency stop");
        }
        static void ReconnectChecks(){
            var a=TimedSim(false);
            var original=a.Account.Connection;
            a.Disconnect();a.Account.Connection=null;
            a.clock=a.clock.AddMinutes(2);Pulse(a);
            a.Account.Connection=new Connection();a.Account.Connection.Options.Name=original.Options.Name;
            Pulse(a);Advance(a,2);
            Check(a.Position.Quantity==2 && a.orders==1,"Open exposure changed");
            a.Account.Connection.Status=ConnectionStatus.Disconnected;
            a.clock=start.AddHours(9);
            a.Tick(0,start.AddHours(9),100000);
            Check(a.entry!=null,"Attempted time exit while unavailable");
            a.Account.Connection.Status=ConnectionStatus.Connected;
            a.Tick(0,start.AddHours(9).AddSeconds(1),100000);
            string log=Finish(a);
            Check(a.orders==1 && a.entry==null && log.Contains(",Reconciled,") && !log.Contains(",Halt,")
                && !a.Output.Contains("CloseStrategy EL6Fault"),log);
            a=TimedSim(true);
            a.Account.Connection.Status=ConnectionStatus.Disconnected;
            a.clock=a.clock.AddSeconds(20);Pulse(a);
            a.Account.Connection.Status=ConnectionStatus.Connected;Pulse(a);
            a.Fill(a.nativeEntry,"after",2,25000);a.Pair("A",2,25000);Pulse(a);
            log=Finish(a);Check(a.orders==1 && log.Contains(",Protected,") && !log.Contains(",Halt,"),log);
            a=TimedSim(true);a.Account.Connection.Status=ConnectionStatus.Disconnected;Pulse(a);
            a.clock=a.clock.AddMinutes(2);a.Account.Connection.Status=ConnectionStatus.Connected;Pulse(a);
            a.clock=a.clock.AddSeconds(11);Pulse(a);VerifyHalt(a,"Entry acknowledged without execution");
            var ready=Configure(Sim);
            ready.Account.Connection.Status=ConnectionStatus.Disconnected;Pulse(ready);
            ready.Account.Connection.Status=ConnectionStatus.Connected;
            log=Trigger(ready);Check(!log.Contains(",Halt,") && ready.orders==1,log);
            var flat=Configure(Sim);
            SetupH(flat);flat.Account.Connection.Status=ConnectionStatus.Disconnected;Advance(flat,0);
            flat.Account.Connection.Status=ConnectionStatus.Connected;Advance(flat,1);
            log=Finish(flat);
            Check(flat.orders==0 && log.Contains(",Skip,H Order route unavailable") && !log.Contains(",Halt,"),log);
            var stop=TimedSim(false);stop.Account.Connection.Status=ConnectionStatus.Disconnected;
            string flag=Path.Combine(NinjaTrader.Core.Globals.UserDataDir,"NinjexData","EdgeLab","V6E","Safety","Sim101.stop");
            File.WriteAllText(flag,"stop");Pulse(stop);VerifyHalt(stop,"Emergency stop",0);File.Delete(flag);
            Console.WriteLine("PASS: NT native policy, flat, pending, protected, deferred exit, no re-entry, timeout and offline emergency stop");
        }
        static void DeploymentChecks(){
            var plan=new SessionPolicy(AccountPlan.LucidFlex50KDaily1200,AccountPhase.Evaluation);
            var noDaily=new SessionPolicy(AccountPlan.LucidFlex50KNoDailyLimit,AccountPhase.Evaluation);
            var frozen=new SessionPolicy(AccountPlan.V6Research,AccountPhase.Evaluation);
            Check(plan.BlockReason(2000,0,2,822)==null,"June 17 first stop fits");
            Check(plan.BlockReason(1173,-827,2,518)!=null && noDaily.BlockReason(1173,-827,2,518)==null,
                "June 17 second stop would exceed the daily budget");
            Check(plan.BlockReason(2000,0,2,1194)!=null && plan.BlockReason(2000,0,2,1193)==null,"Exact daily touch");
            Check(noDaily.BlockReason(86,0,2,80)!=null && frozen.BlockReason(86,0,2,80)==null,"Loss floor guard");
            Check(plan.BlockReason(2000,double.NaN,1,80)!=null && plan.BlockReason(2000,0,3,80)!=null,"Invalid risk");
            Check(plan.Qualified(3000,1200) && !plan.Qualified(3000,1201) && !plan.Qualified(2999,700) &&
                !frozen.Qualified(3000,1000),"Evaluation threshold");
            Denied(a=>{}, "Observe only");
            Denied(a=>{Sim(a);a.EnableSimOrders=false;}, "Allow Sim101 orders is off");
            Denied(a=>{Sim(a);a.EnablePlaybackOrders=true;}, "Conflicting order permissions");
            Denied(a=>{Sim(a);a.Account.Name="Sim101-Live";}, "Requires Sim101 account");
            Denied(a=>{Sim(a);a.Account=null;}, "Account missing");
            Denied(a=>{Sim(a);a.Profile=AccountPlan.V6Research;}, "Select a simulation account profile");
            Denied(a=>{Sim(a);a.Mode=(ExecutionRoute)99;}, "Unknown execution mode");
            Denied(a=>{Sim(a);a.Phase=(AccountPhase)99;}, "Invalid account profile");
            Denied(a=>{Sim(a);Connection.PlaybackConnection=new Connection();}, "Disconnect Playback");
            Denied(a=>{Sim(a);a.Account.Connection.Status=ConnectionStatus.Disconnected;}, "Order route unavailable");
            Denied(a=>{Sim(a);a.PositionAccount.MarketPosition=MarketPosition.Long;}, "working orders at startup");
            Denied(a=>{Sim(a);a.Account.Orders.Add(new Order{Instrument=a.Instrument,OrderState=OrderState.Working});},
                "working orders at startup");
            Denied(Preflight,"account checks passed");
            Denied(a=>{Sim(a);a.bid=24700;},"Projected stop reaches daily limit");
            Denied(a=>{Sim(a);a.bid=24500;},"Projected stop reaches virtual loss floor");
            Denied(a=>{Sim(a);a.Account.Connection.Options.Name="Playback";},"Disconnect Playback");
            var wide=Configure(a=>{Sim(a);a.Profile=AccountPlan.LucidFlex50KNoDailyLimit;a.bid=24700;});
            string wideLog=Trigger(wide);
            Check(wide.orders==1 && wideLog.Contains(",Intent,H qty=2"),wideLog);
            var marked=Configure(Sim);
            SetupH(marked);
            DateTime due=start.AddMinutes(160).AddSeconds(10);
            marked.Tick(1,due,100000);
            marked.Tick(0,due,100000);
            marked.Tick(0,due.AddSeconds(1),101196);
            string markedLog=Finish(marked);
            Check(markedLog.Contains("Virtual daily limit touched") && marked.Output.Contains("CloseStrategy EL6Fault"),markedLog);
            Denied(a=>{Preflight(a);a.ExpectedAccount="test-prop-82";},"Expected account mismatch");
            Denied(a=>{Preflight(a);a.EnableSimOrders=true;},"Switch both order permissions off");
            Denied(Sim,"Account missing or changed",a=>a.Account=new Account{Name="Sim101",Connection=a.Account.Connection});
            Denied(Sim,"connection missing or changed",a=>a.Account.Connection=new Connection());
            Denied(Sim,"settings changed",a=>a.Profile=AccountPlan.LucidFlex50KNoDailyLimit);
            Denied(Sim,"Allow Sim101 orders is off",a=>a.EnableSimOrders=false);
            Denied(Sim,"working orders at entry",a=>a.PositionAccount.MarketPosition=MarketPosition.Short);
            foreach(var phase in new[]{AccountPhase.Evaluation,AccountPhase.Funded}){
                var sim=Configure(a=>{Sim(a);a.Phase=phase;});
                string log=Trigger(sim);
                Check(sim.orders==1 && sim.Position.Quantity==(phase==AccountPhase.Evaluation?2:1)
                    && log.Contains("mode=Sim101") && log.Contains("profile=LucidFlex50KDaily1200"),log);
            }
            Console.WriteLine("PASS: EL-08A simulation permissions, prop preflight, profiles, phases, risk and consistency");
        }
        static NinjexSwingVwapPortfolio Segment(string expiry,string id,Action<NinjexSwingVwapPortfolio> edit=null){
            Connection.PlaybackConnection=new Connection();
            NinjexSwingVwapPortfolio a;
            switch(expiry){
                case "auto06-26":a=new NinjexSwingVwapPortfolioAnnual0626();break;
                case "auto09-26":a=new NinjexSwingVwapPortfolioAnnual0926();break;
                case "auto12-26":a=new NinjexSwingVwapPortfolioAnnual1226();break;
                case "auto03-27":a=new NinjexSwingVwapPortfolioAnnual0327();break;
                case "auto":a=new NinjexSwingVwapPortfolioAnnual();break;
                case "03-26":a=new NinjexSwingVwapPortfolio0326();break;
                case "06-26":a=new NinjexSwingVwapPortfolio0626();break;
                case "09-26":a=new NinjexSwingVwapPortfolio0926();break;
                case "12-26":a=new NinjexSwingVwapPortfolio1226();break;
                default:a=new NinjexSwingVwapPortfolio();break;
            }
            a.CurrentBars=new int[]{99,99};
            a.Change(State.SetDefaults);
            Check(a.AnnualReplayId=="" && !a.EnableSimOrders && !a.EnablePlaybackOrders,"Unsafe permissions");
            if(expiry.StartsWith("auto")){
                var annual=(NinjexSwingVwapPortfolioAnnual)a;
                Check(annual.ContinueIncompleteDays && a.AllowStudyGaps && a.ContinueEvaluation &&
                    a.Mode==ExecutionRoute.Playback101 && a.Profile==AccountPlan.LucidFlex50KDaily1200 &&
                    a.Phase==AccountPhase.Evaluation && a.Blueprint=="Built-in V6 Control","Annual defaults");
                annual.ContinueIncompleteDays=false;a.AllowStudyGaps=false; // legacy strict fixtures
            }else Check(!a.ContinueEvaluation && !a.AllowStudyGaps,"Single-pair defaults");
            a.Instrument=a.BarsArray[0].Instrument;
            if(expiry.StartsWith("auto"))expiry=expiry=="auto"?"03-26":expiry.Substring(4);
            a.Instrument.FullName="MNQ "+expiry;
            a.Mode=ExecutionRoute.Playback101;
            a.Profile=AccountPlan.LucidFlex50KDaily1200;
            a.ContinueEvaluation=true;
            Check(a.FirstPairedSession==ReplayStart.Dec31_2025,"Default paired date");
            a.FirstPairedSession=ReplayStart.Dec30_2025; // existing EL-08A.1 tests
            a.AnnualReplayId=id;
            a.EnablePlaybackOrders=true;
            if(edit!=null)edit(a);
            a.Change(State.Configure);
            Check(a.BarsArray[1].Instrument.FullName=="NQ "+expiry,"Wrong NQ expiry");
            a.Change(State.DataLoaded);
            a.Change(State.Realtime);
            return a;
        }
        static void PairedDay(NinjexSwingVwapPortfolio a,DateTime date,int pair=0,bool noise=false,
            int nqStart=-1,int nqEnd=-1,int mnqStart=-1,int mnqEnd=-1){
            DateTime at=date.AddHours(7);
            for(int m=0;m<540;m++){
                if(noise && m%10==0){
                    // Crossed prices and future times on inactive expiries must be ignored.
                    for(int n=0;n<a.BarsArray.Length;n++)if(n/2!=pair/2)a.Tick(n,at.AddMinutes(m+3),90000+n);
                }
                int price=m==140?100100:m==150?100050:m==154?100020:100000;
                if(m<nqStart || m>=nqEnd)a.Tick(pair+1,at.AddMinutes(m),price);
                if(m<mnqStart || m>=mnqEnd)a.Tick(pair,at.AddMinutes(m),100000);
                if(m==160){
                    a.Tick(pair+1,at.AddMinutes(m).AddSeconds(10),100000);
                    a.Tick(pair,at.AddMinutes(m).AddSeconds(10),100000);
                }
            }
            a.Tick(pair,at.AddHours(9),100000);
            a.Tick(pair,at.AddHours(9).AddSeconds(1),100000);
        }
        static int Occurrences(string s,string tag){return s.Split(new[]{tag},StringSplitOptions.None).Length-1;}
        static void PulseChecks(){
            var first=AnnualPlayback.First;
            var a=Segment("auto","LocalStatus");
            Check(!a.WriteMonitorStatus,"Local status is opt-in");
            PairedDay(a,first);
            var log=Finish(a);
            var wall=new DateTime(2026,12,28,12,0,0,DateTimeKind.Utc);
            var b=Segment("auto","LocalStatus2",x=>x.WriteMonitorStatus=true);
            PairedDay(b,first);
            var snapshot=b.MonitorSnapshot(wall);
            Check(snapshot.Contains("state=Closed") && snapshot.Contains("open=0") &&
                snapshot.Contains("route=Playback101") && !snapshot.Contains("LocalStatus2"),snapshot);
            var path=Path.Combine(NinjaTrader.Core.Globals.UserDataDir,"demo.pulse");
            NinjexSwingVwapPortfolio.SavePulse(path,"old");
            NinjexSwingVwapPortfolio.SavePulse(path,snapshot);
            Check(File.ReadAllText(path)==snapshot,"Pulse replacement");
            Check(Finish(b).Replace("LocalStatus2","LocalStatus")==log,"Local status changed replay");
            var observed=Monitor("StatusPrivate",x=>x.WriteMonitorStatus=true);
            snapshot=observed.MonitorSnapshot(wall);
            Check(snapshot.Contains("state=ReadOnly") && !snapshot.Contains("StatusPrivate") &&
                !snapshot.Contains("open=") && observed.orders==0,snapshot);
            Finish(observed);
            Console.WriteLine("PASS: opt-in status, CSV parity, atomic replacement and account privacy");
        }
        static void ResilienceChecks(){
            string root=Path.Combine(NinjaTrader.Core.Globals.UserDataDir,"NinjexData","EdgeLab","V6E");
            var first=AnnualPlayback.First;
            var july=new DateTime(2026,7,17);
            var at=first.AddHours(7);
            Action<NinjexSwingVwapPortfolio> recover=x=>{
                x.AllowStudyGaps=true;
                ((NinjexSwingVwapPortfolioAnnual)x).ContinueIncompleteDays=true;
            };
            // Legacy built-in profile, no pin. Synthetic returns and a June short gap.
            string folder=Path.Combine(root,"Annual","run-JulyLegacy");
            Directory.CreateDirectory(folder);
            int count=0;
            for(var d=first.AddDays(1);d<july;d=AnnualPlayback.Following(d)){
                var stamp=d.ToString("yyyyMMdd",CultureInfo.InvariantCulture);
                int peak=Math.Min(15311,++count*1473);
                int net=d==july.AddDays(-1)?15065:peak;
                File.WriteAllText(Path.Combine(folder,stamp+".state"),
                    "EL08A1|LucidFlex50KDaily1200|Evaluation|20251231|"+stamp+"|"+net+"|"+peak+"|1473|"+
                    (peak>=4000)+(stamp=="20260611"?"|Incomplete":""));
            }
            string last=Path.Combine(folder,"20260716.state");
            string saved=File.ReadAllText(last);
            Action<NinjexSwingVwapPortfolio> julySettings=x=>{recover(x);x.FirstPairedSession=ReplayStart.Dec31_2025;};
            var a=Segment("auto","JulyLegacy",julySettings);
            a.CurrentBars[0]=-1;
            PairedDay(a,july,4);
            var cold=Finish(a,true);
            Check(a.attempts==0 && cold.Contains("Primary bars not ready") && cold.Contains("Annual0926") &&
                !cold.Contains(",Intent,") && !cold.Contains(",Checkpoint,") &&
                !File.Exists(Path.Combine(root,"Safety","Playback101.pending")) &&
                Directory.GetFiles(folder,"*.state").Length==135,cold);
            Check(Finish(Segment("auto12-26","JulyLegacy",julySettings)).Contains("needs NinjexSwingVwapPortfolioAnnual0926"),
                "Cannot skip the September contract");
            a=Segment("auto09-26","JulyLegacy",julySettings);
            Check(count==135 && a.Output.Exists(x=>x.Contains("Selected MNQ / NQ 09-26 | next 2026-07-17 | net 15065 | remaining 14965"))
                && a.Output.Exists(x=>x.Contains("clean=134 short=1")),"July restore "+string.Join(" / ",a.Output));
            PairedDay(a,july.AddDays(-1),0);
            Check(a.orders==0,"Warm-up repeated");
            PairedDay(a,july,0);
            string log=Finish(a);
            Check(a.orders==1 && a.submittedSeries[0]==0 && log.Contains("Next 2026-07-20 MNQ 09-26") &&
                log.Contains("Gap=False Minutes=540") && !log.Contains(",Halt,") &&
                File.ReadAllText(last)==saved && Directory.GetFiles(folder,"*.state").Length==136,log);

            // A 67 minute NQ hole after entry must leave the existing MNQ bracket
            // under management. Carry only the real simulated fills into the next day.
            a=Segment("auto","SignalHole",recover);
            PairedDay(a,first,0,false,239,306);
            Check(a.orders==1 && a.exitRequests==1 && a.Position.Quantity==0,"Lost supervision");
            PairedDay(a,first.AddDays(1));
            log=Finish(a);
            Check(a.orders==2 && log.Contains("10:59 count=67") && log.Contains("Parked | NQ minutes missing 67") &&
                log.Contains("Gap=True Minutes=473") && log.Contains("Gap=False Minutes=540") && !log.Contains(",Halt,"),log);
            Check(Finish(Segment("auto","SignalHole",x=>x.AllowStudyGaps=true)).Contains("requires annual incomplete-day recovery"),"Short-only resumed parked");
            a=Segment("auto","SignalHole",recover);
            Check(a.Output.Exists(x=>x.Contains("clean=1 short=0 parked=1 skipped=0")),"Lost quality on restart");
            Finish(a);

            foreach(int gap in new[]{5,6}){
                a=Segment("auto","FlatGap"+gap,recover);
                PairedDay(a,first,0,false,-1,-1,10,10+gap);
                Check(a.orders==(gap==5?1:0),"MNQ flat gap boundary");
                PairedDay(a,first.AddDays(1));
                log=Finish(a);
                Check(log.Contains(gap==5?",Quality,Incomplete":",Quality,Parked") &&
                    a.orders==(gap==5?2:1) && !log.Contains(",Halt,"),log);
            }
            a=Segment("auto","ExecutionHole",recover);
            PairedDay(a,first,0,false,-1,-1,200,201);
            log=Finish(a);
            Check(a.orders==1 && log.Contains(",Halt,Missing MNQ") && !log.Contains(",Checkpoint,"),log);
            a=Segment("auto","LostTail",recover);
            a.Tick(0,at,100000);a.Tick(1,at,100000);
            PairedDay(a,first.AddDays(1));
            log=Finish(a);
            Check(log.Contains("Parked | NQ minutes missing 539 | MNQ minutes missing 539") &&
                Occurrences(log,",Checkpoint,")==2 && a.orders==1 && !log.Contains(",Halt,"),log);
            a=Segment("auto","EmptyDay",recover);
            PairedDay(a,first);
            PairedDay(a,first.AddDays(3));
            log=Finish(a);
            Check(log.Contains("Skipped | NQ minutes missing 540 | MNQ minutes missing 540") &&
                Occurrences(log,",Checkpoint,")==3 && a.orders==2 && !log.Contains(",Halt,"),log);
            a=Segment("auto","EmptyDay",recover);
            Check(a.Output.Exists(x=>x.Contains("clean=2 short=0 parked=0 skipped=1")),"Skipped restart");
            Finish(a);
            a=Segment("auto","WrongResume",recover);
            a.Tick(0,at.AddDays(1),100000);
            log=Finish(a);
            Check(log.Contains(",Halt,Missing session") && !log.Contains(",Checkpoint,"),log);
            a=Segment("auto","LateEnable",recover);
            a.Tick(0,at.AddMinutes(5),100000);
            log=Finish(a);
            Check(log.Contains(",Halt,Late annual start") && !log.Contains(",Checkpoint,"),log);
            a=Segment("auto","PartialOpen",recover);
            a.Tick(1,at.AddMinutes(-5),100000);
            PairedDay(a,first,0,false,0,2,0,2);
            log=Finish(a);
            Check(a.orders==0 && log.Contains(",Quality,Parked") && !log.Contains(",Halt,"),log);
            a=Segment("auto","LongJump",recover);
            PairedDay(a,first);
            a.Tick(0,at.AddDays(5),100000);
            log=Finish(a);
            Check(log.Contains(",Halt,Missing session") && Occurrences(log,",Checkpoint,")==1,log);
            a=Segment("auto","HolidayTail",recover);
            PairedDay(a,first);
            a.Tick(0,at.AddDays(1),100000);
            a.Tick(1,at.AddDays(2),100000); // Jan 1 is excluded.
            PairedDay(a,first.AddDays(3));
            log=Finish(a);
            Check(!log.Contains(",Halt,") && Occurrences(log,",Checkpoint,")==3 && a.orders==2,log);
            a=Segment("auto","UnsafeBoundary",recover);
            a.Tick(0,at,100000);
            a.PositionsAccount[6].Quantity=1;
            a.Tick(0,at.AddDays(1),100000);
            log=Finish(a);
            Check(log.Contains(",Halt,Unverified account") && !log.Contains(",Checkpoint,"),log);
            // A missing Friday close cannot route the first Monday tick back into March.
            var friday=new DateTime(2026,3,13);
            using(var seed=new AnnualPlayback(root,"ParkedRoll",AccountPlan.LucidFlex50KDaily1200,"03-26",ReplayStart.Dec30_2025)){
                while(seed.Next<friday)seed.Record(seed.Next,0,0,0,false);
            }
            a=Segment("auto","ParkedRoll",recover);
            a.Tick(0,friday.AddHours(7),100000);
            PairedDay(a,friday.AddDays(3),2);
            a.Change(State.Terminated);
            var files=Directory.GetFiles(root,"*.csv");
            Check(files.Length==2 && a.orders==1 && a.submittedSeries[0]==2,"Missing close at rollover");
            foreach(var file in files){
                log=File.ReadAllText(file);
                Check(!log.Contains(",Halt,") && Occurrences(log,",Checkpoint,")==1 &&
                    log.Contains(file.Contains("03-26-")?",Quality,Parked":"Gap=False Minutes=540"),log);
                File.Delete(file);
            }
            Console.WriteLine("PASS: annual gap policies, July resume, incomplete days, exposure and date guards");
        }
        static void AutomaticChecks(){
            var first=AnnualPlayback.First;
            var root=Path.Combine(NinjaTrader.Core.Globals.UserDataDir,"NinjexData","EdgeLab","V6E");
            var annual=Path.Combine(root,"Annual");
            string[] pairs={"03-26","06-26","09-26","12-26","03-27"};
            int[] counts={51,63,62,63,8};
            var a=Segment("auto","Automatic");
            Check(a.Name=="NinjexSwingVwapPortfolioAnnual" && a.BarsArray.Length==10,"Annual registration");
            int days=0;
            for(var d=first;d<=AnnualPlayback.Last;d=d.AddDays(1)){
                var expiry=AnnualPlayback.Contract(d);
                if(expiry==null)continue;
                int pair=2*Array.IndexOf(pairs,expiry);
                PairedDay(a,d,pair,true);
                Check(a.orders==++days && a.submittedSeries[days-1]==pair && a.Position.Quantity==0,
                    "Routing failed "+d+" "+string.Join(" / ",a.Output));
                string state=d.ToString("yyyyMMdd",CultureInfo.InvariantCulture)+".state";
                Check(File.ReadAllText(Path.Combine(annual,"run-Automatic",state))==
                    File.ReadAllText(Path.Combine(annual,"run-FullYear",state)),"Manual and automatic ledger diverged "+d);
            }
            PairedDay(a,AnnualPlayback.Last.AddDays(1),8);
            Check(days==247 && a.orders==days && a.exitRequests==days &&
                a.Output.FindAll(x=>x.Contains("Rolled to")).Count==4 && a.Output.Exists(x=>x.Contains("| Complete |")),"Incomplete year");
            a.Change(State.Terminated);
            Check(Directory.GetFiles(root,"*.csv").Length==5,"Expect five logs");
            int qualified=0;
            for(int k=0;k<5;k++){
                var files=Directory.GetFiles(root,"V6E2-"+pairs[k]+"-*.csv");
                Check(files.Length==1,"Wrong log count "+pairs[k]);
                string log=File.ReadAllText(files[0]);File.Delete(files[0]);
                Check(Occurrences(log,",Armed,")==1 && log.Contains("autoPairs=True") &&
                    Occurrences(log,",Close,")==counts[k] && Occurrences(log,",Intent,")==counts[k] &&
                    Occurrences(log,",Checkpoint,")==counts[k] && !log.Contains(",Halt,") && !log.Contains(",Gap,"),pairs[k]);
                qualified+=Occurrences(log,",Qualified,");
            }
            Check(qualified==1 && Finish(Segment("auto","Automatic")).Contains("already completed"),"Completed annual study");
            Console.WriteLine("PASS: one strategy, 10 series, four automatic rolls, 247 matching checkpoints, five separate logs and no inactive feed trades");

            // Reopen a copy of each prefix and trade from within its window all the
            // way through the remaining rolls. Compare every checkpoint to full replay.
            for(int k=0;k<pairs.Length;k++){
                string id="Resume"+k;
                var copy=Path.Combine(annual,"run-"+id);
                Directory.CreateDirectory(copy);
                DateTime restart=first;
                while(AnnualPlayback.Contract(restart)!=pairs[k])restart=AnnualPlayback.Following(restart);
                restart=AnnualPlayback.Following(restart);
                for(var day=first;day<restart;day=AnnualPlayback.Following(day)){
                    string fn=day.ToString("yyyyMMdd",CultureInfo.InvariantCulture)+".state";
                    File.Copy(Path.Combine(annual,"run-Automatic",fn),Path.Combine(copy,fn));
                }
                var resumedStrategy=Segment(k==0?"auto":"auto"+pairs[k],id);
                Check(resumedStrategy.BarsArray.Length==2*(5-k) && resumedStrategy.TraceOrders,"Fixed resume layout");
                int trades=0;
                for(var day=restart;day<=AnnualPlayback.Last;day=AnnualPlayback.Following(day)){
                    int series=2*(Array.IndexOf(pairs,AnnualPlayback.Contract(day))-k);
                    PairedDay(resumedStrategy,day,series,true);
                    string fn=day.ToString("yyyyMMdd",CultureInfo.InvariantCulture)+".state";
                    Check(resumedStrategy.submittedSeries[trades++]==series &&
                        File.ReadAllText(Path.Combine(copy,fn))==File.ReadAllText(Path.Combine(annual,"run-Automatic",fn)),id+" "+fn);
                }
                resumedStrategy.Change(State.Terminated);
                Check(resumedStrategy.orders==trades && Directory.GetFiles(copy,"*.state").Length==247,id);
                foreach(string csv in Directory.GetFiles(root,"*.csv"))File.Delete(csv);
            }
            foreach(string mode in new[]{"ignored","silent","working"}){
                string id="Timeout"+mode;
                a=Segment("auto",id,x=>{x.ignoreEntry=mode=="ignored";x.silentEntry=mode=="silent";x.hold=true;});
                PairedDay(a,first);
                string report=Finish(a,true);
                string reason=mode=="ignored"?"Entry ignored by NinjaTrader":mode=="silent"?"Entry not acknowledged":"Entry acknowledged without execution";
                Check(a.attempts==1 && report.Contains(",Halt,"+reason) && report.Contains("filled=0/2") &&
                    !report.Contains(",Checkpoint,") && File.Exists(Path.Combine(root,"Safety","Playback101.pending")),report);
                Check(Finish(Segment("auto",id)).Contains("Unresolved entry"),"Restart bypassed unresolved marker");
            }
            Console.WriteLine("PASS: five cold restart windows, later rollovers, ledger parity, ignored, unacknowledged and working entry timeouts");

            // A default Dec 31 study can resume mid-year with an incomplete day.
            string folder=Path.Combine(annual,"run-JuneResume");
            var june=new DateTime(2026,6,15);
            using(var prior=new AnnualPlayback(root,"JuneResume",AccountPlan.LucidFlex50KDaily1200,"03-26",ReplayStart.Dec31_2025,true)){
                while(prior.Next<june){
                    var d=prior.Next;
                    prior.Record(d,d==june.AddDays(-3)?-1124:0,0,0,false,d==june.AddDays(-4));
                }
            }
            Action<NinjexSwingVwapPortfolio> resume=x=>{x.FirstPairedSession=ReplayStart.Dec31_2025;x.AllowStudyGaps=true;};
            Check(Finish(Segment("auto","JuneResume",x=>x.FirstPairedSession=ReplayStart.Dec31_2025)).Contains("Strict mode"),"Strict resume");
            a=Segment("auto","JuneResume",resume);
            a.CurrentBars[1]=-1; // inactive signal series may be cold, primary is warm
            PairedDay(a,june.AddDays(-3),2);
            PairedDay(a,june,4,true);
            string resumed=Finish(a);
            Check(a.Output.Exists(x=>x.Contains("Selected MNQ / NQ 09-26 | next 2026-06-15 | net -1124 | remaining 876")),resumed);
            Check(a.orders==1 && a.submittedSeries[0]==4 && resumed.Contains("next=20260615") && resumed.Contains("incompleteDays=1") &&
                resumed.Contains(",Intent,H qty=1") && resumed.Contains(",Checkpoint,Next 2026-06-16 MNQ 09-26") &&
                File.Exists(Path.Combine(folder,"20260615.state")),resumed);
            Check(Finish(Segment("auto","")).Contains("requires an annual replay ID"),"Run ID mandatory");
            Check(Finish(Segment("auto","Disabled",x=>x.EnablePlaybackOrders=false)).Contains("orders is off"),"Permission");
            Check(Finish(Segment("auto","Sim",Sim)).Contains("require Playback101"),"Sim route");
            Check(Finish(Segment("auto","Wrong",x=>x.Account.Name="Other")).Contains("Requires Playback101 account"),"Account route");
            bool wrongAnchor=false;
            try{Segment("auto","WrongAnchor",x=>x.Instrument.FullName="MNQ 09-26");}
            catch(InvalidOperationException){wrongAnchor=true;}
            Check(wrongAnchor,"Annual chart must be MNQ 03-26");
            a=Segment("auto","BadFeed");
            a.Tick(8,first.AddDays(1).AddHours(7),100000);
            Check(Finish(a).Contains("Missing session"),"Silently skipped empty contract");
            a=Segment("auto","MissingBid");
            a.CurrentBars[1]=-1;
            PairedDay(a,first);
            Check(a.orders==0 && Finish(a).Contains("Bars not ready"),"Readiness");
            a=Segment("auto","StrayPosition");
            a.PositionsAccount[6].Quantity=1;
            a.Tick(0,first.AddHours(7),100000);
            a.Tick(1,first.AddHours(7),100000);
            for(int i=1;i<=540;i++){
                a.Tick(1,first.AddMinutes(420+i),100000);
                a.Tick(0,first.AddMinutes(420+i),100000);
            }
            var blocked=Finish(a);
            Check(blocked.Contains("flat account") && !blocked.Contains(",Checkpoint,"),blocked);
            a=Segment("auto","WrongOrder");
            a.Notify(new Order{Instrument=a.BarsArray[2].Instrument,Name="foreign"},OrderState.Working,1);
            Check(Finish(a).Contains("Order outside selected"),"Wrong expiry order accepted");
            // Reach a rollover with a still-unacknowledged close. No checkpoint
            // or new series may be selected while a native exit is outstanding.
            using(var seed=new AnnualPlayback(root,"ExitWait",AccountPlan.LucidFlex50KDaily1200,"03-26",ReplayStart.Dec30_2025)){
                while(seed.Next<new DateTime(2026,3,13))seed.Record(seed.Next,0,0,0,false);
            }
            a=Segment("auto","ExitWait");
            a.holdClose=true;
            var friday=new DateTime(2026,3,13);
            PairedDay(a,friday);
            Check(a.exitRequests==1 && a.Position.Quantity==2 && !a.Output.Exists(x=>x.Contains("Rolled to")),"Early roll");
            a.AcknowledgeExit();
            a.Tick(0,friday.AddHours(16).AddSeconds(2),100000);
            Check(a.Output.Exists(x=>x.Contains("Rolled to MNQ / NQ 06-26")),"Did not roll after confirmation");
            a.Account.Orders.Add(new Order{Instrument=a.BarsArray[0].Instrument,OrderState=OrderState.Working});
            a.Tick(2,friday.AddDays(3).AddHours(7),100000);
            string after=Finish(a);
            Check(after.Contains("Check Playback101 before starting") && Occurrences(after,",Checkpoint,")==1 && a.orders==1,after);
            a=Segment("auto","ExitWait");
            PairedDay(a,friday.AddDays(3),2);
            Check(a.orders==1 && a.submittedSeries[0]==2 && Finish(a).Contains("next=20260316"),"Restart at rollover");
            a=Segment("auto","Owner");
            var other=Segment("auto","Duplicate");
            other.Change(State.Terminated);
            Check(other.Output.Exists(x=>x.Contains("Simulator blocked")),"Exclusive Playback101 lease missing");
            Connection.PlaybackConnection=a.Account.Connection;
            PairedDay(a,first);
            Check(a.orders==1,"Primary lease lost");
            a.Change(State.Terminated);
            foreach(string logFile in Directory.GetFiles(root,"*.csv"))File.Delete(logFile);
            Console.WriteLine("PASS: June resume at one MNQ, incomplete study, exclusive account, route, feed, wrong contract and flat checks");
        }
        static void PartialDecemberChecks(){
            DateTime dec30=AnnualPlayback.First,dec31=dec30.AddDays(1),jan2=dec30.AddDays(3);
            Action<NinjexSwingVwapPortfolio> from31=s=>s.FirstPairedSession=ReplayStart.Dec31_2025;
            Action<NinjexSwingVwapPortfolio> from2=s=>s.FirstPairedSession=ReplayStart.Jan02_2026;
            var a=Segment("03-26","LateMNQ",from31);
            a.Tick(1,dec30.AddHours(7),100000);
            a.Tick(0,dec30.AddHours(18),100000);
            for(int m=420;m<=960;m++){
                a.Tick(1,dec31.AddMinutes(m),100000);
                a.Tick(0,dec31.AddMinutes(m),100000);
            }
            string log=Finish(a);
            Check(a.orders==0 && Occurrences(log,",Session,")==1 &&
                log.Contains(",Checkpoint,Next 2026-01-02 MNQ 03-26,0,0,2000") && !log.Contains(",Halt,"),log);
            Check(Finish(Segment("03-26","LateMNQ",from2)).Contains("Initial checkpoint does not match"),"Start mismatch");
            a=Segment("03-26","LateMNQ",from31);
            PairedDay(a,jan2.AddDays(-1));
            PairedDay(a,jan2);
            log=Finish(a);
            Check(a.orders==1 && log.Contains("next=20260102") && log.Contains("Next 2026-01-05"),log);
            a=Segment("03-26","JanOnly",from2);
            PairedDay(a,dec31);
            PairedDay(a,jan2);
            log=Finish(a);
            Check(a.orders==1 && !log.Contains(",Halt,") && Occurrences(log,",Session,")==1,log);
            a=Segment("03-26","GapCheck",from31);
            a.Tick(1,jan2.AddHours(7),100000);
            Check(Finish(a).Contains("Missing session 2025-12-31"),"Unselected gap bypass");
            Check(Finish(Segment("03-26","BadDate",s=>s.FirstPairedSession=(ReplayStart)99))
                .Contains("Unknown annual start"),"Invalid date");
            Console.WriteLine("PASS: partial December, flat Dec 31 checkpoint, Jan 2 restart, explicit Jan 2 start and gap checks");
        }
        static void AnnualChecks(){
            DateTime first=AnnualPlayback.First;
            var a=Segment("03-26","Missing");
            a.Tick(1,first.AddHours(7),100000);
            a.Tick(0,first.AddHours(7).AddMinutes(1),100000);
            Check(Finish(a).Contains("Missing MNQ minute"),"Missing execution data");
            a=Segment("03-26","MinuteJump");
            // Mirror the 10:40:01.252 to 10:44:31.340 jump in the June 11 Last export.
            for(int i=0;i<220;i++)a.Tick(0,first.AddHours(7).AddMinutes(i),100000);
            a.Tick(0,first.AddHours(10).AddMinutes(40).AddMilliseconds(1252),100000);
            a.Tick(0,first.AddHours(10).AddMinutes(44).AddMilliseconds(31340),100000);
            string gapLog=Finish(a);
            Check(gapLog.Contains("First missing ET 10:41 count=3 previous=10:40:01.2520000 received=10:44:31.3400000")
                && !gapLog.Contains(",Checkpoint,"),gapLog);
            a=Segment("03-26","Missing");
            a.Tick(1,first.AddDays(1).AddHours(7),100000);
            Check(Finish(a).Contains("Missing session"),"Skipped start");
            a=Segment("03-26","Missing");
            a.Tick(1,first.AddHours(7).AddMinutes(1),100000);
            Check(Finish(a).Contains("Missing NQ minute"),"Missing signal data");
            Check(Finish(Segment("03-26","../bad")).Contains("Annual playback blocked"),"Invalid run name");
            Check(Finish(Segment("06-26","Missing")).Contains("needs MNQ 03-26"),"Wrong segment");
            Check(Finish(Segment("03-26","Missing",s=>s.ContinueEvaluation=false)).Contains("requires Continue"),"Run without continue");
            Check(Finish(Segment("03-26","",s=>s.Phase=AccountPhase.Funded)).Contains("requires a LucidFlex evaluation"),"Funded continuity");
            Check(Finish(Segment("03-26","",s=>{s.ContinueEvaluation=false;Sim(s);})).Contains("require Playback101"),"Historical Sim101");
            Denied(s=>{Sim(s);s.ContinueEvaluation=true;},"require Playback101");
            Denied(s=>{Preflight(s);s.AnnualReplayId="test";},"cannot be used for preflight");
            bool mismatch=false;
            try{Segment("03-26","",s=>s.Instrument.FullName="MNQ 06-26");}
            catch(InvalidOperationException){mismatch=true;}
            Check(mismatch,"Mismatched primary chart accepted");
            a=Segment("03-26","Resume");
            PairedDay(a,first);
            Check(Finish(a).Contains(",Checkpoint,Next 2025-12-31"),"First checkpoint");
            Check(Finish(Segment("03-26","Resume",s=>s.Profile=AccountPlan.LucidFlex50KNoDailyLimit))
                .Contains("profile or date mismatch"),"Plan changed");
            a=Segment("03-26","Resume");
            PairedDay(a,first);
            Check(a.orders==0,"Duplicated warmup orders");
            PairedDay(a,first.AddDays(1));
            string resumed=Finish(a);
            Check(a.orders==1 && resumed.Contains(",32,32,2000") && resumed.Contains("Next 2026-01-02"),resumed);
            string root=Path.Combine(NinjaTrader.Core.Globals.UserDataDir,"NinjexData","EdgeLab","V6E","Annual");
            File.WriteAllText(Path.Combine(root,"run-Resume","20251231.state"),"broken");
            Check(Finish(Segment("03-26","Resume")).Contains("Annual playback blocked"),"Corrupt history");
            int total=0,qualifiedCount=0;
            string[] pairs={"03-26","06-26","09-26","12-26","03-27"};
            int[] sessions={51,63,62,63,8};
            for(int k=0;k<pairs.Length;k++){
                a=Segment(pairs[k],"FullYear");
                for(DateTime date=first;date<=AnnualPlayback.Last;date=date.AddDays(1)){
                    if(AnnualPlayback.Contract(date)==pairs[k])PairedDay(a,date);
                }
                string log=Finish(a);
                Check(!log.Contains(",Halt,") && Occurrences(log,",Checkpoint,")==sessions[k] &&
                    Occurrences(log,"Gap=False Minutes=540")==sessions[k] && a.orders==sessions[k],pairs[k]+" "+a.orders);
                total+=a.orders;
                qualifiedCount+=Occurrences(log,",Qualified,");
                Check(log.Contains(","+(16*total)+","+(16*total)+","),"Virtual balance did not carry");
            }
            Check(total==247 && qualifiedCount==1,"Qualification must occur once without suppressing later orders");
            Check(Finish(Segment("03-27","FullYear")).Contains("already completed"),"No rerun under completed ID");
            Console.WriteLine("PASS: 247 synthetic sessions, five expiry pairs, qualification, recovery, rejected gaps and profile changes");
        }
        static byte[] Envelope(string body){
            return System.Text.Encoding.UTF8.GetBytes("{\"blueprint\":"+body+",\"sha256\":\""+
                AccountLedger.Digest(body).ToLowerInvariant()+"\"}\n");
        }
        static void Invalid(byte[] data){
            try{new V6Blueprint(data);}
            catch(InvalidDataException){return;}
            catch(System.Text.DecoderFallbackException){return;}
            throw new Exception("Invalid blueprint accepted");
        }
        static void BlueprintChecks(string fixtures){
            byte[] one=File.ReadAllBytes(Path.Combine(fixtures,"BP-0001.elblueprint"));
            byte[] two=File.ReadAllBytes(Path.Combine(fixtures,"BP-0002.elblueprint"));
            var control=new V6Blueprint(one);
            var custom=new V6Blueprint(two);
            Check(control.Digest=="bae123ffa28d2f7c3a70542bc8320869fd75ff8ff46a1e49e37d979223b7f902" &&
                custom.Digest=="297c336c330ca735945910370e5ef725981b8ba9cee4d3e8f37162928b284fc4","Dashboard fixture changed");
            int i=0;
            foreach(string key in new[]{"H","COpen","CMid","D","E"}){
                foreach(int side in new[]{1,-1})foreach(int distance in new[]{-20,12,85,190,225}){
                    int pivot=100000-side*distance;
                    int risk=Rules.Risk(key,side,100000,pivot);
                    Check(control.Risk(key,side,100000,pivot)==risk && control.Target(key,risk)==Rules.Target(key,risk),"Control "+key);
                    Check(custom.Risk(key,side,100000,pivot)==Math.Max(200,distance+12),"Custom swing "+key);
                }
                Check(custom.Target(key,201)==new[]{302,342,322,222,503}[i++],"Custom ceiling "+key);
            }
            Check(custom.Target("E",10000000)==25000000,"Wide target intermediate");
            string text=System.Text.Encoding.UTF8.GetString(two);
            string body=text.Substring(13,text.IndexOf(",\"sha256\"",StringComparison.Ordinal)-13);
            foreach(string bad in new[]{
                body.Replace("research","live"),body.Replace("v6/1","v6/2"),body.Replace("ELBP1","ELBP2"),
                body.Replace("\"revision\":1","\"revision\":1,\"revision\":2"),body.Replace("\"revision\":1","\"revision\":2147483648"),
                body.Replace("\"studyId\":2","\"studyId\":02"),body.Replace("BP-0002","BP-abc"),
                body.Replace("200,","200,\"qty\":1,"),body.Replace("true","false"),body.Replace("true","1"),
                body.Replace("CMid","COpen"),body.Replace("swing\"","fixed\""),body.Replace("\"Custom\"","\"Control\""),
                body.Replace("delaySeconds\":10","delaySeconds\":6"),body.Replace("200,","10001,"),
                body.Replace("150}","9}"),body.Replace("150}","2001}"),body.Replace("V6 Custom"," V6 Custom"),
                body.Replace("V6 Custom","V6\u200bCustom"),body.Replace("V6 Custom","V6\\u0020Custom"),
                body.Replace(",\"plan\"",", \"plan\""),body.Replace("V6 Custom",new string('a',81))
            }){
                Check(bad!=body,"Invalid test vector");
                Invalid(Envelope(bad)); // Recomputed checksum must not hide invalid content.
            }
            Invalid(new byte[8193]);Invalid(new byte[]{0xc0,0xaf});
            foreach(string bad in new[]{"\ufeff"+text,text.TrimEnd(),text+"\n",text.Replace("\n","\r\n"),text.Replace("V6 Custom","Other")})
                Invalid(System.Text.Encoding.UTF8.GetBytes(bad));
            Check(new V6Blueprint(Envelope(body.Replace("V6 Custom","W\\\"\\\\\U0001F31F"))).Name=="W\"\\\U0001F31F 200","Unicode label");
            Console.WriteLine("PASS: dashboard ELBP1 vectors, both directions, all five brackets, ceiling and malformed inputs");

            var prop=System.ComponentModel.TypeDescriptor.GetProperties(typeof(NinjexSwingVwapPortfolioAnnual))["Blueprint"];
            var menu=prop.Converter;
            Check(menu.GetStandardValuesSupported() && menu.GetStandardValuesExclusive() &&
                menu.GetStandardValues().Count==1,"Built-in dropdown");
            string root=BlueprintCatalog.Folder;
            string first=Path.Combine(root,"renamed.elblueprint"),second=Path.Combine(root,"two.elblueprint"),
                other=Path.Combine(root,"copy.elblueprint");
            File.WriteAllBytes(first,one);File.WriteAllBytes(second,two);File.WriteAllBytes(other,two);
            File.WriteAllText(Path.Combine(root,"invalid.elblueprint"),"not valid");
            var choices=new List<string>();
            foreach(string s in menu.GetStandardValues())choices.Add(s);
            Check(choices.Count==3 && choices[0]==V6Blueprint.BuiltIn && choices[1]==control.Selection && choices[2]==custom.Selection &&
                (string)menu.ConvertFromInvariantString(menu.ConvertToInvariantString(custom.Selection))==custom.Selection,"Template pin");
            byte[] changed=Envelope(body.Replace("V6 Custom","Different"));
            File.WriteAllBytes(other,changed);
            Check(menu.GetStandardValues().Count==2,"Ambiguous revision");
            Action<string> rejected=selection=>{
                try{Start(blueprint:selection);}
                catch(InvalidDataException ex){Check(ex.Message.Contains("Selected blueprint"),ex.Message);return;}
                throw new Exception("Invalid selection started");
            };
            rejected(custom.Selection);rejected("");rejected(second);
            File.Delete(second);
            rejected(custom.Selection); // Even one self-consistent replacement is not a match.
            File.Delete(other);
            rejected(custom.Selection);
            File.WriteAllBytes(second,two);
            var a=Start(blueprint:custom.Selection);
            string log=Trigger(a,x=>File.WriteAllBytes(second,changed));
            Check(a.orders==0 && log.Contains(",Halt,") && !log.Contains(",Intent,"),log);
            File.WriteAllBytes(second,two);
            a=Start(blueprint:custom.Selection);
            log=Trigger(a,x=>x.Blueprint=V6Blueprint.BuiltIn);
            Check(a.orders==0 && log.Contains("Blueprint selection changed"),log);
            foreach(var route in new[]{ExecutionRoute.Sim101,ExecutionRoute.PropPreflight,ExecutionRoute.AccountMonitor}){
                bool denied=false;
                try{Configure(x=>{x.Mode=route;x.Blueprint=custom.Selection;x.EnableSimOrders=true;});}
                catch(InvalidOperationException ex){denied=ex.Message.Contains("Research blueprints require");}
                Check(denied,"External route "+route);
            }
            a=Configure(x=>x.Blueprint=custom.Selection);
            log=Trigger(a);
            Check(a.orders==0 && log.Contains(",Preview,") && log.Contains("riskTicks=200 targetTicks=300"),log);
            Console.WriteLine("PASS: inherited dropdown, saved pin, renamed, duplicate, invalid, missing and replaced files, route isolation");

            a=Start(blueprint:control.Selection);
            SetupH(a);Advance(a,-5);Check(a.orders==0,"10s delay ignored");Advance(a,0);
            Check(a.orders==1 && a.stop==80 && a.target==120,"Control bracket");
            a.Tick(0,start.AddHours(9),100000);
            log=Finish(a);Check(log.Contains(control.Pin) && !log.Contains(",Halt,"),log);
            string alt=body.Replace("\"revision\":1","\"revision\":2").Replace("delaySeconds\":10","delaySeconds\":5")
                .Replace("\"swing\"","\"fixed\"").Replace("200,","91,").Replace("12,","0,")
                .Replace("\"r100\"","\"ticks\"").Replace("150}","131}");
            File.WriteAllBytes(other,Envelope(alt));
            var rev=new V6Blueprint(File.ReadAllBytes(other));
            Check(menu.GetStandardValues().Count==4 && rev.Risk("H",-1,100000,100500)==91,"Distinct revision / fixed stop");
            a=Start(blueprint:rev.Selection);
            SetupH(a);Advance(a,-6);Check(a.orders==0,"Premature order");Advance(a,-5);
            Check(a.orders==1 && a.stop==91 && a.target==131,"Fixed stop/target at 5s");
            File.Delete(other);
            a.Tick(0,start.AddHours(9),100000);
            log=Finish(a);Check(log.Contains("EL6Time") && !log.Contains(",Halt,") && a.entry==null,"Exit after file removal "+log);
            File.WriteAllBytes(other,Envelope(alt.Replace("\"H\",\"enabled\":true","\"H\",\"enabled\":false")));
            a=Start(blueprint:new V6Blueprint(File.ReadAllBytes(other)).Selection);
            log=Trigger(a);
            Check(a.orders==0 && log.Contains("Disabled H"),log);
            Console.WriteLine("PASS: simulated Control, 5 and 10 seconds, disabled model, fixed bracket and protected time exit after removal");

            string id="BlueprintTest";
            a=Segment("auto",id,x=>x.Blueprint=custom.Selection);
            PairedDay(a,new DateTime(2025,12,30));
            Check(a.orders==1 && a.stop==200 && a.target==300 && a.Output.Exists(x=>x.Contains("ELBP1-03-26-")),"Annual custom bracket or filename");
            log=Finish(a);
            Check(log.Contains(",Checkpoint,") && log.Contains(custom.Pin) && !log.Contains(",Halt,"),log);
            foreach(string choice in new[]{V6Blueprint.BuiltIn,control.Selection}){
                a=Segment("auto",id,x=>x.Blueprint=choice);
                log=Finish(a);Check(log.Contains("Blueprint mismatch") && !log.Contains(",Armed,"),log);
            }
            a=Segment("auto",id,x=>x.Blueprint=custom.Selection);
            log=Finish(a);Check(log.Contains(",Armed,") && log.Contains("next=20251231"),log);
            a=Segment("auto","OldControl");
            PairedDay(a,new DateTime(2025,12,30));Finish(a);
            File.Delete(Path.Combine(NinjaTrader.Core.Globals.UserDataDir,"NinjexData","EdgeLab","V6E","Annual","run-OldControl","blueprint.pin"));
            a=Segment("auto","OldControl",x=>x.Blueprint=control.Selection);
            log=Finish(a);Check(log.Contains("No matching blueprint pin"),log);
            a=Segment("auto","OldControl");
            log=Finish(a);Check(log.Contains(",Armed,") && log.Contains("next=20251231"),log);
            Console.WriteLine("PASS: annual pin, same-file resume, changed selection blocked, legacy Control checkpoint retained");
        }
        // Synthetic session with exactly one known pivot. The same signal ticks
        // drive every configuration. Exit callbacks exercise the actual brackets.
        static void ParityDay(NinjexSwingVwapPortfolio a,DateTime date,int pair,int day,bool custom){
            int k=day%5, confirmed=new[]{160,165,310,430,490}[k];
            string model=new[]{"H","COpen","CMid","D","E"}[k];
            int stop=custom?200:new[]{80,112,112,100,80}[k];
            int target=custom?new[]{300,340,320,220,500}[k]:new[]{120,168,168,120,120}[k];
            DateTime at=date.AddHours(7);
            int before=a.orders;
            for(int m=0;m<540;m++){
                int px=100000;
                if(k==0)px=m==140?100100:m==150?100050:m==154?100020:px;
                if(k==1 || k==2){
                    int diff=m-(k==1?150:300);
                    px=diff==-20?100050:diff==-1?100010:diff==0?100100:diff==4?100020:
                        diff==(k==1?14:9)?99999:px;
                }
                if(k==3 && m>=390)px=m==410?99980:m==420?99950:99900;
                if(k==4)px=m==470?99900:m==480?99950:m==484?99980:px;
                DateTime t=at.AddMinutes(m);
                a.Tick(pair+1,t,px);a.Tick(pair,t,100000);
                if(m!=confirmed)continue;
                a.Tick(pair+1,t.AddSeconds(5),px);a.Tick(pair,t.AddSeconds(5),100000);
                Check(a.orders==before,"Premature entry "+model+" "+date);
                a.Tick(pair+1,t.AddSeconds(10),px);a.Tick(pair,t.AddSeconds(10),100000);
                Check(a.orders==before+1 && a.entry=="EL6"+model+t.AddSeconds(10).ToString("yyyyMMddHHmmss",CultureInfo.InvariantCulture)
                    && a.submittedSeries[before]==pair && a.stop==stop && a.target==target && a.Position.Quantity==2 &&
                    a.Position.MarketPosition==(k==4?MarketPosition.Long:MarketPosition.Short),
                    "Unexpected "+model+" "+date+" "+a.entry+" "+a.stop+"/"+a.target+" "+string.Join(" / ",a.Output));
                bool loss=day%4==3;
                int leg=loss?0:1;
                double price=25000+(k==4?1:-1)*(loss?-stop:target)*.25;
                a.Tick(pair,t.AddSeconds(11),100000);
                a.Notify(a.brackets[leg],OrderState.Filled,2,loss?0:price,loss?price:0,2);
                a.Notify(a.brackets[1-leg],OrderState.Cancelled,2);
                a.Fill(a.brackets[leg],"exit"+day,2,price);
                a.entry=null;
            }
            a.Tick(pair,at.AddHours(9),100000);
            Check(a.Position.Quantity==0 && a.orders==before+1,"Position or duplicate entry "+date);
        }
        static void BlueprintParity(string fixtures){
            string root=Path.Combine(NinjaTrader.Core.Globals.UserDataDir,"NinjexData","EdgeLab","V6E");
            string[] pairs={"03-26","06-26","09-26","12-26","03-27"};
            for(int run=0;run<3;run++){
                string id="Parity"+run;
                var spec=run==0?null:new V6Blueprint(File.ReadAllBytes(Path.Combine(fixtures,"BP-000"+run+".elblueprint")));
                Action<NinjexSwingVwapPortfolio> select=x=>x.Blueprint=spec==null?V6Blueprint.BuiltIn:spec.Selection;
                var a=Segment("auto",id,select);
                int days=0,rolls=0;
                for(var d=AnnualPlayback.First;d<=AnnualPlayback.Last;d=d.AddDays(1)){
                    string expiry=AnnualPlayback.Contract(d);
                    if(expiry==null)continue;
                    int pair=2*Array.IndexOf(pairs,expiry);
                    ParityDay(a,d,pair,days++,run==2);
                    string name=d.ToString("yyyyMMdd",CultureInfo.InvariantCulture)+".state";
                    string state=File.ReadAllText(Path.Combine(root,"Annual","run-"+id,name));
                    if(spec!=null)Check(state.Contains("|ELBP1|"+spec.Pin+"|"),"Lost checkpoint pin");
                    if(run==1)Check(state.Replace("ELBP1|"+spec.Pin+"|","")==
                        File.ReadAllText(Path.Combine(root,"Annual","run-Parity0",name)),"Control checkpoint differed "+name);
                    if(days==100){
                        // Stop after a losing session, resume mid-contract with the saved equity.
                        rolls+=a.Output.FindAll(x=>x.Contains("Rolled to")).Count;
                        a.Change(State.Terminated);
                        string[] fields=state.Split('|');
                        string net=fields[fields.Length-4];
                        a=Segment("auto",id,select);
                        Check(a.Output.Exists(x=>x.Contains(" | net "+net+" | remaining ")),"Restart equity "+id);
                    }
                }
                Check(days==247 && rolls+a.Output.FindAll(x=>x.Contains("Rolled to")).Count==4 &&
                    a.Output.Exists(x=>x.Contains("| Complete |")),"Incomplete annual run "+id);
                a.Change(State.Terminated);
                string output=Path.Combine(root,id);
                Directory.CreateDirectory(output);
                int logs=0;
                foreach(string file in Directory.GetFiles(root,"*.csv")){
                    var events=File.ReadAllLines(file);
                    string all=string.Join("\n",events);
                    Check(!all.Contains(",Halt,") && !all.Contains(",Gap,") && all.Contains(",Checkpoint,") &&
                        (spec==null || events[1].Contains(spec.Audit)),"Invalid segment "+file);
                    File.Move(file,Path.Combine(output,Path.GetFileName(file)));logs++;
                }
                Check(logs==6,"Expected five pairs and a restart");
            }
            Console.WriteLine("PASS: 3 x 247 synthetic sessions, all five models, exact brackets, stops, targets, rollover and restart after loss");
        }
        public static void Run(string path,string fixtures){
            NinjaTrader.Core.Globals.UserDataDir=path;
            BlueprintChecks(fixtures);
            DeploymentChecks();
            ExecutionChecks();
            WarmupChecks();
            RestartChecks();
            OvernightChecks();
            FreshnessChecks();
            ScheduleChecks();
            GapRecoveryChecks();
            MonitorChecks();
            LedgerChecks(path);
            AnnualChecks();
            AutomaticChecks();
            ResilienceChecks();
            PulseChecks();
            PartialDecemberChecks();
            var a=Start();
            a.Account.Connection.Status=ConnectionStatus.Disconnected;
            foreach(int i in new[]{0,1}){
                a.Tick(i,start.Date.AddMilliseconds(2488),100000);
                a.Tick(i,start.Date.AddMilliseconds(2136),100000);
                a.Tick(i,start.AddHours(9).AddMinutes(31).AddMilliseconds(49836),100000);
                a.Tick(i,start.AddHours(9).AddMinutes(31).AddMilliseconds(49312),100000);
            }
            string log=Finish(a);
            Check(!log.Contains(",Halt,") && !log.Contains(",Close,") && !log.Contains(",Session,"),log);

            a=Start();
            a.Tick(0,start.AddMinutes(-30),100000);
            a.Tick(1,start.AddMilliseconds(900),100000);
            a.Tick(1,start.AddMilliseconds(400),100200);
            a.Tick(0,start.AddMilliseconds(950),100000);
            a.Tick(0,start.AddMilliseconds(300),100000);
            for(int m=1;m<540;m++)a.Tick(1,start.AddMinutes(m),100000);
            a.Tick(0,start.AddHours(9),100000);
            a.Tick(0,start.AddHours(9).AddSeconds(4),100000);
            a.Tick(0,start.AddHours(9).AddSeconds(2),100000);
            a.Tick(1,start.AddDays(1),100000);
            log=Finish(a);
            Check(log.Contains("Gap=False Minutes=540 LateNQ=1 LateMNQ=1") && !log.Contains(",Halt,") &&
                log.IndexOf(",Close,")==log.LastIndexOf(",Close,") && log.Contains("2026-12-15 07:00:00.000,Session"),log);

            a=Start();
            a.Tick(1,start.AddHours(2),100000);
            a.Tick(0,start.AddHours(9),100000);
            log=Finish(a);
            Check(log.Contains("Gap=True Minutes=1 ") && a.orders==0,log);

            foreach(int i in new[]{0,1}){
                a=Start();
                a.Tick(i,start.AddSeconds(60),100000);
                a.Tick(i,start.AddMilliseconds(59900),100000);
                log=Finish(a);
                Check(log.Contains("Clock reversed "+(i==0?"MNQ":"NQ")) && log.Contains("deltaMs=100"),log);
                a=Start();
                a.Tick(i,start.AddSeconds(3),100000);
                a.Tick(i,start.AddSeconds(2.4),100000);
                a.Tick(i,start.AddSeconds(1.9),100000);
                log=Finish(a);
                Check(log.Contains("Clock reversed") && log.Contains("deltaMs=1100"),log);
            }

            DateTime due=start.AddMinutes(160).AddSeconds(10);
            foreach(string mode in new[]{"disabled","wrong account","changed account","disconnected","exposed","normal"}){
                a=Start(mode!="disabled",mode=="wrong account"?"Other":"Playback101");
                if(mode=="normal"){
                    a.Account.Connection.Status=ConnectionStatus.Disconnected;
                    a.Tick(0,start.AddMinutes(-2),100000);
                    a.Account.Connection.Status=ConnectionStatus.Connected;
                }
                SetupH(a);
                a.Tick(1,due,100000);
                if(mode=="changed account")a.Account.Name="Other";
                if(mode=="disconnected")a.Account.Connection.Status=ConnectionStatus.Disconnected;
                a.Tick(0,due,100000);
                if(mode=="exposed"){
                    a.Account.Connection.Status=ConnectionStatus.Disconnected;
                    a.Tick(1,due.AddSeconds(2),100000);
                }
                if(mode=="normal"){
                    for(int m=161;m<540;m++)a.Tick(1,start.AddMinutes(m),100000);
                    a.Tick(1,start.AddHours(9),100000);
                    a.Tick(0,start.AddHours(9),100000);
                }
                log=Finish(a);
                bool submit=mode=="normal" || mode=="exposed";
                Check(log.Contains(",Intent,H qty=2")==submit && a.orders==(submit?1:0),mode+log);
                if(mode=="disabled" || mode=="wrong account")Check(log.Contains(",Preview,H qty=2"),log);
                if(mode=="normal")Check(a.entry==null && log.Contains("EL6Time") && log.Contains("Gap=False") && !log.Contains(",Halt,"),log);
                if(mode=="disconnected")Check(log.Contains(",Skip,H Order route unavailable") && !log.Contains(",Halt,"),log);
                if(mode=="changed account")Check(log.Contains("Entry blocked - Requires Playback101"),log);
                if(mode=="exposed")Check(!log.Contains(",Halt,") && a.Position.Quantity==2,log);
            }
            BlueprintParity(fixtures);
            Console.WriteLine("PASS: idle ticks, session close, clock handling, Playback101 gates and simulated entry/exit");
        }
    }
}
'@
Add-Type -TypeDefinition ($source + [Environment]::NewLine + $doubles)
$folder = Join-Path ([IO.Path]::GetTempPath()) ("SwingVwap-" + [guid]::NewGuid())
try {
    [NinjaTrader.NinjaScript.Strategies.PlaybackTests]::Run($folder,(Join-Path $PSScriptRoot 'Blueprints'))
    $compare = Join-Path $PSScriptRoot 'Compare-Playback.ps1'
    $root = Join-Path $folder 'NinjexData/EdgeLab/V6E'
    $count = 0
    foreach ($first in (Get-ChildItem (Join-Path $root 'Parity0') -Filter '*.csv')) {
        $rows = @(Import-Csv -LiteralPath $first.FullName)
        $start = $rows[1].TimeET
        $last = @($rows | Where-Object Event -eq 'Close')[-1].TimeET.Substring(0,10)
        $count += @($rows | Where-Object Event -eq 'Close').Count
        $second = @(Get-ChildItem (Join-Path $root 'Parity1') -Filter '*.csv' | Where-Object {
            @(Import-Csv -LiteralPath $_.FullName)[1].TimeET -eq $start
        })
        if ($second.Count -ne 1) { throw "Missing Control segment for $start" }
        $null = & $compare -BlueprintControl -BuiltInLog $first.FullName -BlueprintLog $second[0].FullName -Through $last
    }
    if ($count -ne 247) { throw 'Missing Control sessions' }
    # Negative controls use copies in the disposable harness directory.
    $first = @(Get-ChildItem (Join-Path $root 'Parity0') -Filter 'V6E2-03-26-*')[0]
    $sample = @(Get-ChildItem (Join-Path $root 'Parity1') -Filter 'ELBP1-03-26-*')[0]
    $original = Get-Content -Raw -LiteralPath $sample.FullName
    $bad = Join-Path $folder 'ELBP1-03-26-rejected.csv'
    foreach ($change in @(
        @{From='plan=Control'; To='plan=Custom'; Reason='Expected exported Control'},
        @{From='seconds=10'; To='seconds=5'; Reason='Expected a complete'},
        @{From='study=Parity1'; To='study=Parity0'; Reason='Use a fresh'},
        @{From='riskTicks=80'; To='riskTicks=81'; Reason='Review '},
        @{From='Gap=False'; To='Gap=True'; Reason='Unverified close'}
    )) {
        [IO.File]::WriteAllText($bad,$original.Replace($change.From,$change.To))
        $rejected=$false
        try { $null = & $compare -BlueprintControl -BuiltInLog $first.FullName -BlueprintLog $bad -WarningAction SilentlyContinue }
        catch {
            if (!$_.Exception.Message.StartsWith($change.Reason)) { throw }
            $rejected=$true
        }
        if (!$rejected) { throw "Accepted changed $($change.From)" }
    }
    if ($ParityOutput) {
        # Never mix a previous sample with this one or copy account data.
        $destination = New-Item -ItemType Directory -Path $ParityOutput -ErrorAction Stop
        foreach ($id in 'Parity0','Parity1','Parity2') {
            Copy-Item -LiteralPath (Join-Path $root $id) -Destination $destination.FullName -Recurse
        }
    }
    Write-Output 'PASS: built-in and exported Control match event for event across 247 complete sessions and six log segments'
    $control = Join-Path $PSScriptRoot 'Set-SimulatorStop.ps1'
    $options = @{ Account='Playback101'; UserDataDir=$folder }
    $status = & $control @options -Action Stop -WarningAction SilentlyContinue
    if (!$status.StopRequested) { throw 'Emergency signal missing' }
    $marker = Join-Path $status.Directory 'Playback101.pending'
    [IO.File]::WriteAllText($marker,'test only')
    $denied=$false
    try { & $control @options -Action Reset } catch { $denied=$true }
    if (!$denied) { throw 'Reset allowed without review' }
    $handle = [IO.File]::Open((Join-Path $status.Directory 'Playback101.lock'),'OpenOrCreate','ReadWrite','None')
    try {
        $denied=$false
        try { & $control @options -Action Reset -VerifiedFlatNoWorkingOrders } catch { $denied=$true }
        if (!$denied) { throw 'Active simulator reset' }
    } finally { $handle.Dispose() }
    $status = & $control @options -Action Reset -VerifiedFlatNoWorkingOrders
    if ($status.StopRequested -or $status.UnresolvedEntry -or
        @(Get-ChildItem $status.Directory -Filter 'Playback101.*.reviewed').Count -ne 2) { throw 'Safety archive failed' }
    $null = & $control @options -Action Stop -WarningAction SilentlyContinue
    $entry='EL6CMid20260717122510'
    [IO.File]::WriteAllText($marker,"$entry MNQ 09-26 CMid qty=2")
    foreach ($bad in @(@{ExpectedEntry=$entry},@{ExpectedEntry='EL6H20260717122510';VerifiedFlatNoWorkingOrders=$true})) {
        $denied=$false
        try { & $control @options -Action ArchiveEntry @bad } catch { $denied=$true }
        if (!$denied -or !(Test-Path $marker)) { throw 'Entry archive allowed without matching review' }
    }
    $status = & $control @options -Action ArchiveEntry -ExpectedEntry $entry -VerifiedFlatNoWorkingOrders
    if (!$status.StopRequested -or $status.UnresolvedEntry -or
        @(Get-ChildItem $status.Directory -Filter 'Playback101.pending.*.reviewed').Count -ne 2) { throw 'Entry-only archive failed' }
    Write-Output 'PASS: simulator stop signal, exclusive reset and recovery archive'
} finally {
    if (Test-Path -LiteralPath $folder) { Remove-Item -LiteralPath $folder -Recurse -Force }
}
