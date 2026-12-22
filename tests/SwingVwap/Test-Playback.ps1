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
    public class Account
    {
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
        protected virtual void OnStateChange() {}
        protected virtual void OnBarUpdate() {}
        protected virtual void OnMarketData(MarketDataEventArgs update) {}
        protected virtual void OnOrderUpdate(Order a,double b,double c,int d,int e,double f,OrderState g,DateTime h,ErrorCode i,string j) {}
        protected virtual void OnExecutionUpdate(Execution a,string b,double c,int d,MarketPosition e,string f,DateTime g) {}
        protected void AddDataSeries(string name,BarsPeriodType type,int minutes) {BarsArray[1].Instrument.FullName=name;}
        protected void Print(string s) { Output.Add(s); }
        protected double GetCurrentBid(int i) { return 25000; }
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
        public static void Run(string path){
            NinjaTrader.Core.Globals.UserDataDir=path;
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
                Check(log.Contains(",Intent,H qty=2") && a.orders==((mode=="normal" || mode=="exposed")?1:0),mode+log);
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
