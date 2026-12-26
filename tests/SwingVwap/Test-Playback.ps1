# Run from a fresh PowerShell 7 process. No NinjaTrader installation or connections.
# Compile the strategy with isolated test doubles. Fills here only exercise callbacks.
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
    public enum OrderAction { Buy, Sell, SellShort, BuyToCover }
    public enum ErrorCode { NoError }
    public enum EntryHandling { AllEntries }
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
        public List<Order> Orders = new List<Order>();
    }
    public class Position { public MarketPosition MarketPosition; public int Quantity; }
    public class MasterInstrument { public double PointValue = 2; }
    public class Instrument
    {
        public string FullName = "MNQ 03-27";
        public MasterInstrument MasterInstrument = new MasterInstrument();
    }
    public class Order
    {
        public string Name, OrderId, FromEntrySignal;
        public OrderAction OrderAction;
        public OrderState OrderState;
        public Instrument Instrument;
    }
    public class Execution { public Order Order; }
}
namespace NinjaTrader.Data
{
    public enum BarsPeriodType { Minute, Tick }
    public enum MarketDataType { Last, Bid, Ask }
    public class BarsPeriod { public BarsPeriodType BarsPeriodType; public MarketDataType MarketDataType; public int Value = 5; }
    public class TradingHours { public string Name = "CME US Index Futures ETH"; }
    public class Bars { public Instrument Instrument=new Instrument(); public TradingHours TradingHours = new TradingHours(); }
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
        public bool IsExitOnSessionCloseStrategy, IsInstantiatedOnEachOptimizationIteration;
        public EntryHandling EntryHandling;

        public StartBehavior StartBehavior;
        public RealtimeErrorHandling RealtimeErrorHandling;
        public SetOrderQuantity SetOrderQuantity;
        public double TickSize = .25;
        public Instrument Instrument = new Instrument();
        public BarsPeriod BarsPeriod = new BarsPeriod();
        public Bars[] BarsArray = {new Bars(),new Bars()};
        public Account Account = new Account();
        public Position Position = new Position(), PositionAccount = new Position();

        public int[] CurrentBars = {0,0};
        public DateTime[][] Times = {new DateTime[1],new DateTime[1]};
        public int stop,target,orders;
        public string entry;
        public List<string> Output=new List<string>();
        protected void SetStopLoss(string tag, CalculationMode mode,double value,bool simulated){stop=(int)value;}
        protected void SetProfitTarget(string tag, CalculationMode mode,double value){target=(int)value;}
        protected void EnterShort(int bip,int n,string tag){Submit(bip,n,tag,false);}
        protected void EnterLong(int bip,int n,string tag){Submit(bip,n,tag,true);}
        void Submit(int bip,int n,string tag,bool buy){
            if(bip!=0 || n<1 || stop<80 || target<120 || entry!=null)throw new Exception("No bracket or duplicate");
            entry=tag;orders++;Position.Quantity=n;Position.MarketPosition=buy?MarketPosition.Long:MarketPosition.Short;
            OnExecutionUpdate(new Execution{Order=new Order{Name=tag}},"fill",25000,n,Position.MarketPosition,tag,Times[0][0]);
            var o=new Order{FromEntrySignal=tag,Name="Stop loss"};
            OnOrderUpdate(o,0,25030,n,0,0,OrderState.Working,Times[0][0],ErrorCode.NoError,"");
            o.Name="Profit target";
            OnOrderUpdate(o,24900,0,n,0,0,OrderState.Working,Times[0][0],ErrorCode.NoError,"");
        }
        protected void ExitShort(int bip,int n,string tag,string from){Close(n,tag,from);}
        protected void ExitLong(int bip,int n,string tag,string from){Close(n,tag,from);}
        void Close(int n,string tag,string from){
            if(entry!=from || Position.Quantity!=n)throw new Exception("Exit tag/qty");
            OnExecutionUpdate(new Execution{Order=new Order{Name=tag,FromEntrySignal=from}},"exit",24995,n,MarketPosition.Flat,from+"Exit",Times[0][0]);
            Position.Quantity=0;Position.MarketPosition=MarketPosition.Flat;entry=null;
        }
        protected virtual void OnAccountItemUpdate(Account a,AccountItem item,double value) {}
        protected virtual void OnConnectionStatusUpdate(ConnectionStatusEventArgs change) {}
        protected virtual void OnStateChange() {}
        protected virtual void OnBarUpdate() {}
        protected virtual void OnMarketData(MarketDataEventArgs update) {}
        protected virtual void OnOrderUpdate(Order a,double b,double c,int d,int e,double f,OrderState g,DateTime h,ErrorCode i,string j) {}
        protected virtual void OnExecutionUpdate(Execution a,string b,double c,int d,MarketPosition e,string f,DateTime g) {}
        protected void AddDataSeries(string name,BarsPeriodType type,int minutes) {BarsArray[1].Instrument.FullName=name;}
        protected void Print(string s) { Output.Add(s); }
        public double bid=25000;
        protected double GetCurrentBid(int i) { return bid; }
        protected double GetCurrentAsk(int i) { return 25000.25; }
        protected void CloseStrategy(string why) { Output.Add("CloseStrategy "+why); }
        public void Change(State state){State=state;OnStateChange();}
        public void Tick(int i,DateTime time,int price){
            Instrument=BarsArray[i].Instrument;Times[i][0]=time;
            if(time.Minute%5==0 && time.Second==0)OnBarUpdate();
            var e=new MarketDataEventArgs{Time=time,Price=price*.25,MarketDataType=MarketDataType.Last,Volume=1,Instrument=Instrument};
            OnMarketData(e);
            e.MarketDataType=MarketDataType.Bid; e.Price=12; OnMarketData(e);
            e.MarketDataType=MarketDataType.Ask; e.Price=42; OnMarketData(e);
            e.MarketDataType=MarketDataType.Last; e.Instrument=new Instrument{FullName="MES 03-27"}; OnMarketData(e);
        }
    }
    public static class PlaybackTests {
        static readonly DateTime start=new DateTime(2026,12,14,7,0,0);
        static NinjexSwingVwapPortfolio Start(bool enable=true,string account="Playback101"){
            Connection.PlaybackConnection=new Connection();
            var a=new NinjexSwingVwapPortfolio();
            a.CurrentBars=new int[]{99,99};
            a.Change(State.SetDefaults);
            a.Change(State.Configure);
            a.Change(State.DataLoaded);
            a.EnablePlaybackOrders=enable;
            a.Mode=global::Ninjex.EdgeLab.Deployment.ExecutionRoute.Playback101;
            a.Account.Name=account;
            a.Change(State.Realtime);
            return a;
        }
        static string Finish(NinjexSwingVwapPortfolio a){
            a.Change(State.Terminated);
            string file=Directory.GetFiles(NinjaTrader.Core.Globals.UserDataDir,"*.csv",SearchOption.AllDirectories)[0];
            string log=File.ReadAllText(file);
            File.Delete(file);
            return log;
        }
        static void Check(bool ok,string context){
            if(!ok)throw new Exception(context);
        }
        // Construct a lower swing high above VWAP for H, confirmed at 09:40.
        static void SetupH(NinjexSwingVwapPortfolio a){
            for(int m=0;m<=160;m++){
                DateTime now=start.AddMinutes(m);
                int price=m==140?100100:m==150?100050:m==154?100020:100000;
                a.Tick(1,now,price);
                a.Tick(0,now,100000);
            }
        }
        static NinjexSwingVwapPortfolio Configure(Action<NinjexSwingVwapPortfolio> set){
            Connection.PlaybackConnection=null;
            var a=new NinjexSwingVwapPortfolio();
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
            public void Disconnect(){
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
            VerifyMonitor(Monitor("Safe"),"interrupted",a=>a.Disconnect());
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
            Denied(a=>{Sim(a);a.Account.Connection.Status=ConnectionStatus.Disconnected;}, "not connected");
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
                case "03-26":a=new NinjexSwingVwapPortfolio0326();break;
                case "06-26":a=new NinjexSwingVwapPortfolio0626();break;
                case "09-26":a=new NinjexSwingVwapPortfolio0926();break;
                case "12-26":a=new NinjexSwingVwapPortfolio1226();break;
                default:a=new NinjexSwingVwapPortfolio();break;
            }
            a.CurrentBars=new int[]{99,99};
            a.Change(State.SetDefaults);
            Check(!a.ContinueEvaluation && a.AnnualReplayId=="","Unexpected annual defaults");
            a.Instrument=a.BarsArray[0].Instrument;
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
        static void PairedDay(NinjexSwingVwapPortfolio a,DateTime date){
            DateTime at=date.AddHours(7);
            for(int m=0;m<540;m++){
                int price=m==140?100100:m==150?100050:m==154?100020:100000;
                a.Tick(1,at.AddMinutes(m),price);
                a.Tick(0,at.AddMinutes(m),100000);
                if(m==160){
                    a.Tick(1,at.AddMinutes(m).AddSeconds(10),100000);
                    a.Tick(0,at.AddMinutes(m).AddSeconds(10),100000);
                }
            }
            a.Tick(0,at.AddHours(9),100000);
            a.Tick(0,at.AddHours(9).AddSeconds(1),100000);
        }
        static int Occurrences(string s,string tag){return s.Split(new[]{tag},StringSplitOptions.None).Length-1;}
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
        public static void Run(string path){
            NinjaTrader.Core.Globals.UserDataDir=path;
            DeploymentChecks();
            MonitorChecks();
            LedgerChecks(path);
            AnnualChecks();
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
                if(mode=="disconnected")Check(log.Contains("Entry blocked - Playback status=Disconnected"),log);
                if(mode=="changed account")Check(log.Contains("Entry blocked - Requires Playback101"),log);
                if(mode=="exposed")Check(log.Contains("Exposure check - Playback status=Disconnected"),log);
            }
            Console.WriteLine("PASS: idle ticks, session close, clock handling, Playback101 gates and simulated entry/exit");
        }
    }
}
'@
Add-Type -TypeDefinition ($source + [Environment]::NewLine + $doubles)
$folder = Join-Path ([IO.Path]::GetTempPath()) ("SwingVwap-" + [guid]::NewGuid())
try {
    [NinjaTrader.NinjaScript.Strategies.PlaybackTests]::Run($folder)
} finally {
    if (Test-Path -LiteralPath $folder) { Remove-Item -LiteralPath $folder -Recurse -Force }
}
