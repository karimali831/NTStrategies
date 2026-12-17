// Test doubles only. This file stays outside NinjaTrader's Custom tree.
// Synchronous chart fills exercise the real adapter's startup, gates and CSV lifecycle.
// This is not a fill model or a substitute for an NT8 compile and Playback101 run.
using System;
using System.Collections.Generic;
using System.IO;
using NinjaTrader.Cbi;
using NinjaTrader.Data;
using NinjaTrader.NinjaScript;
using NinjaTrader.NinjaScript.Strategies;
using Period = Ninjex.ESResearch.PlaybackPeriod;

// Shared strategies such as NinjexOpeningBracketMath declare this sibling namespace.
// Include it in the isolated build so relative Ninjex.ESResearch references fail here too.
namespace NinjaTrader.NinjaScript.Ninjex
{
    internal static class SharedNamespaceMarker { }
}

namespace System.ComponentModel.DataAnnotations
{
    public sealed class DisplayAttribute : Attribute
    {
        public string Name { get; set; }
        public string GroupName { get; set; }
        public int Order { get; set; }
    }
}
namespace NinjaTrader.Core
{
    public static class Globals
    {
        public static string UserDataDir;
        public static Options GeneralOptions = new Options();
    }
    public class Options
    {
        public TimeZoneInfo TimeZoneInfo = System.TimeZoneInfo.FindSystemTimeZoneById("Eastern Standard Time");
    }
}
namespace NinjaTrader.Cbi
{
    public enum ConnectionStatus { Connected }
    public enum MarketPosition { Flat, Long, Short }
    public enum OrderState { Accepted, Working, Filled, Cancelled, Rejected, Unknown }
    public enum OrderAction { Buy, Sell, SellShort, BuyToCover }
    public enum ErrorCode { NoError }
    public enum EntryHandling { AllEntries }
    public enum SetOrderQuantity { Strategy }
    public enum StopTargetHandling { ByStrategyPosition, PerEntryExecution }
    public enum TimeInForce { Gtc }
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
    public class MasterInstrument { public string Name = "ES"; public double PointValue = 50; }
    public class Instrument
    {
        public string FullName = "ES 06-25";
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
    public enum BarsPeriodType { Minute }
    public enum MarketDataType { Last }
    public class BarsPeriod { public BarsPeriodType BarsPeriodType; public MarketDataType MarketDataType; public int Value = 5; }
    public class TradingHours { public string Name = "CME US Index Futures ETH"; }
    public class Bars { public TradingHours TradingHours = new TradingHours(); }
    public class MarketDataEventArgs { public DateTime Time; public double Price; public MarketDataType MarketDataType; }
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
        public StopTargetHandling StopTargetHandling;
        public State State;
        public Calculate Calculate;
        public int EntriesPerDirection, BarsRequiredToTrade;
        public bool IsExitOnSessionCloseStrategy, IsInstantiatedOnEachOptimizationIteration;
        public EntryHandling EntryHandling;
        public TimeInForce TimeInForce;
        public StartBehavior StartBehavior;
        public RealtimeErrorHandling RealtimeErrorHandling;
        public SetOrderQuantity SetOrderQuantity;
        public double TickSize = .25;
        public Instrument Instrument = new Instrument();
        public BarsPeriod BarsPeriod = new BarsPeriod();
        public Bars[] BarsArray = {new Bars(),new Bars()};
        public Account Account = new Account();
        public Position Position = new Position(), PositionAccount = new Position();
        public int BarsInProgress;
        public int[] CurrentBars = {0,0};
        public DateTime[][] Times = {new DateTime[1],new DateTime[1]};
        public double[][] Opens = {new double[1],new double[1]}, Highs = {new double[1],new double[1]};
        public double[][] Lows = {new double[1],new double[1]}, Closes = {new double[1],new double[1]};
        public List<string> Output = new List<string>();
        public List<DateTime> Buys = new List<DateTime>();
        private DateTime clock;
        public int ShortOrders, Exits;
        public bool DelayExit, RejectEntry;
        private string delayedName, delayedFrom;
        private int delayedQty;
        public double TestPrice=5000, TestBid=4999.75;
        private string bracket;
        private int stopTicks, bracketQty;
        private double stopLevel;
        public bool LoseStop;
        public int Stopped;
        private void Acknowledge(string tag,string name,double limit,double stop,OrderState status=OrderState.Working)
        {
            var order=new Order { Name=name, FromEntrySignal=tag, Instrument=Instrument, OrderId=name+tag };
            OnOrderUpdate(order,limit,stop,bracketQty,0,0,status,clock,ErrorCode.NoError,"");
        }
        protected void SetStopLoss(string tag,CalculationMode mode,double amount,bool simulated)
        {
            if (simulated) throw new InvalidDataException("Simulated stop");
            if (mode==CalculationMode.Ticks && amount==(tag.StartsWith("NX6S") ? 48 : tag.StartsWith("NX6L") ? 128 : 80))
            { bracket=tag; stopTicks=(int)amount; }
            else if (mode==CalculationMode.Price && tag==bracket && amount>stopLevel)
            { stopLevel=amount; Acknowledge(tag,"Stop loss",0,amount); }
            else throw new InvalidDataException("Wrong bracket stop");
        }
        protected void SetProfitTarget(string tag,CalculationMode mode,double amount)
        {
            if (tag!=bracket || mode!=CalculationMode.Ticks || amount!=72) throw new InvalidDataException("Wrong target");
        }
        protected void EnterShort(int index,int qty,string name)
        {
            if (bracket!=name || (qty!=4 && qty!=2) || Position.Quantity!=0) throw new InvalidDataException("Missing bracket or overlap");
            bracketQty=qty; ShortOrders++;
            Fill(qty,name,OrderAction.SellShort,"");
            Acknowledge(name,"Stop loss",0,TestPrice+12);
            Acknowledge(name,"Profit target",TestPrice-18,0);
        }
        protected void ExitShort(int index,int qty,string name,string from)
        {
            if (DelayExit) { delayedName=name; delayedFrom=from; delayedQty=qty; return; }
            Fill(qty,name,OrderAction.BuyToCover,from);
        }
        public void ConfirmCover() { Fill(delayedQty,delayedName,OrderAction.BuyToCover,delayedFrom); }
        public void Target() { Fill(bracketQty,"Profit target",OrderAction.BuyToCover,bracket); }
        public void Tick(DateTime time,double price)
        {
            clock=time;
            OnMarketData(new MarketDataEventArgs { Time=time, Price=price, MarketDataType=MarketDataType.Last });
        }
        protected virtual void OnStateChange() {}
        protected virtual void OnBarUpdate() {}
        protected virtual void OnMarketData(MarketDataEventArgs e) {}
        protected virtual void OnOrderUpdate(Order a,double b,double c,int d,int e,double f,OrderState g,DateTime h,ErrorCode i,string j) {}
        protected virtual void OnExecutionUpdate(Execution a,string b,double c,int d,MarketPosition e,string f,DateTime g) {}
        protected void AddDataSeries(BarsPeriodType type,int minutes) {}
        protected void Print(string s) { Output.Add(s); }
        protected double GetCurrentBid(int i) { return TestBid; }
        protected void CloseStrategy(string why) { throw new InvalidDataException(why); }
        protected void ExitLongStopMarket(int i,bool live,int n,double price,string name,string from) { throw new InvalidDataException(name); }
        protected void ChangeOrder(Order order,int n,double a,double b) { throw new InvalidDataException(order.Name); }
        protected void CancelOrder(Order order) { throw new InvalidDataException(order.Name); }
        protected void EnterLong(int i,int n,string name)
        {
            if (Position.Quantity!=0 || n<1 || n>(name.StartsWith("NX6") ? 7 : 1) || bracket!=name)
                throw new InvalidDataException("Long overlap, wrong size or stop missing before entry");
            bracketQty=n;
            stopLevel=TestPrice-stopTicks*.25;
            Buys.Add(clock); Fill(n,name,OrderAction.Buy,"");
            if (!RejectEntry && !LoseStop) Acknowledge(name,"Stop loss",0,stopLevel);
        }
        protected void ExitLong(int i,int n,string name,string from)
        {
            Fill(n,name,OrderAction.Sell,from);
            Acknowledge(from,"Stop loss",0,stopLevel,OrderState.Cancelled);
        }
        private void Fill(int n,string name,OrderAction side,string from)
        {
            var order = new Order { Name=name, OrderId=name+from, OrderAction=side, OrderState=OrderState.Filled,
                Instrument=Instrument, FromEntrySignal=from };
            if (RejectEntry) { OnOrderUpdate(order,0,0,n,0,0,OrderState.Rejected,clock,ErrorCode.NoError,"reject"); return; }
            OnOrderUpdate(order,0,name=="Stop loss" ? stopLevel : 0,n,n,TestPrice,OrderState.Filled,clock,ErrorCode.NoError,"");
            bool entry=side==OrderAction.Buy || side==OrderAction.SellShort;
            Position.MarketPosition = PositionAccount.MarketPosition = !entry ? MarketPosition.Flat :
                side==OrderAction.Buy ? MarketPosition.Long : MarketPosition.Short;
            Position.Quantity = PositionAccount.Quantity = entry ? n : 0;
            if (!entry) Exits++;
            if (side==OrderAction.BuyToCover)
            {
                Acknowledge(from,"Stop loss",0,TestPrice+12,OrderState.Cancelled);
                if (name!="Profit target") Acknowledge(from,"Profit target",TestPrice-18,0,OrderState.Cancelled);
            }
            OnExecutionUpdate(new Execution { Order=order },order.OrderId,TestPrice,n,Position.MarketPosition,order.OrderId,clock);
        }
        public void SetState(State next) { State=next; OnStateChange(); }
        public void Bar(DateTime end,bool five,double high)
        {
            Custom(end,five,5000,high,4999,5000);
        }
        public void Custom(DateTime end,bool five,double open,double high,double low,double close)
        {
            int i=BarsInProgress=five ? 0 : 1;
            Times[i][0]=clock=end;
            Opens[i][0]=open; Closes[i][0]=close;
            Highs[i][0]=high;
            Lows[i][0]=low;
            if (State==State.Realtime && Position.MarketPosition==MarketPosition.Long && TestPrice<=stopLevel && !LoseStop)
            {
                Stopped++;
                Fill(bracketQty,"Stop loss",OrderAction.Sell,bracket);
            }
            OnBarUpdate();
            if (State==State.Realtime)
                OnMarketData(new MarketDataEventArgs { Time=end, Price=TestPrice, MarketDataType=MarketDataType.Last });
        }
    }
}

internal static class PlaybackHarness
{
    private static void Need(bool ok,string detail)
    {
        if (!ok) throw new InvalidDataException(detail);
    }

    private static void Test(bool full,bool optIn,string account,bool realtime,int wanted)
    {
        var s=new NinjexEsStructuralPlayback();
        s.SetState(State.SetDefaults);
        Need(!s.EnablePlaybackOrders && s.PlaybackWindow==Period.PlaybackDates,"Unsafe defaults");
        // Existing saved checkbox settings must continue to select their original ranges.
        s.UsePhase3B=full;
        Need(s.PlaybackWindow==(full ? Period.Phase3B : Period.Phase3A),"Legacy checkbox");
        s.EnablePlaybackOrders=optIn;
        s.Account.Name=account;
        s.SetState(State.Configure);
        s.SetState(State.DataLoaded);
        string phase=full ? "3B" : "3A";
        string parent=Path.Combine(NinjaTrader.Core.Globals.UserDataDir,"NinjexData",s.Name,phase,"ES_06-25");
        string run=Directory.GetDirectories(parent)[0];
        Need(Directory.GetFiles(run,"*.csv").Length==7,"Missing startup files");
        s.SetState(State.Historical);
        s.Bar(new DateTime(2025,3,17,15,59,0),false,5001);
        if (realtime) s.SetState(State.Realtime);
        for (DateTime d=new DateTime(2025,3,18);d<=new DateTime(2025,4,14);d=d.AddDays(1))
        {
            if (d.DayOfWeek==DayOfWeek.Saturday || d.DayOfWeek==DayOfWeek.Sunday) continue;
            int cut=d<new DateTime(2025,3,30) ? 240 : 180;
            // Synthetic one-trade days, including out-of-window 18 March and 14 April.
            bool signal=d.Month==3 ? d.Day<=25 : d.Day<=3 || d.Day>=9;
            for (int m=-355;m<=cut;m+=5) s.Bar(d.AddMinutes(m),true,5010);
            for (int m=cut+1;m<=960;m++) s.Bar(d.AddMinutes(m),false,signal && m==575 ? 5011 : 5001);
        }
        s.SetState(State.Terminated);
        Need(s.Buys.Count==wanted,"Unexpected entries "+phase+" "+s.Buys.Count);
        Need(File.ReadAllLines(Path.Combine(run,"fills.csv")).Length==1+2*wanted,"Fill count");
        Need(File.ReadAllLines(Path.Combine(run,"native.csv")).Length==1+wanted,"Trade count");
        string[] actions=File.ReadAllLines(Path.Combine(run,"actions.csv"));
        Need(actions[1].EndsWith(",Window,,0,"+phase),"Missing phase");
        Need(actions[actions.Length-1].Contains(wanted==0 ? ",Incomplete," : ",Finished,"),"Completion");
        if (wanted>0)
        {
            Need(s.Buys[0]==(full ? new DateTime(2025,3,19,9,35,0) : new DateTime(2025,4,1,9,35,0)),"First entry");
            Need(s.Buys[wanted-1].Day==(full ? 11 : 2),"Last entry");
        }
        Directory.Delete(run,true);
    }

    private static void Session(NinjexEsStructuralPlayback s,DateTime d,int cutoff,int signal)
    {
        for (int m=-355;m<=cutoff;m+=5) s.Bar(d.AddMinutes(m),true,5010);
        for (int m=cutoff+1;m<=960;m++) s.Bar(d.AddMinutes(m),false,m==signal ? 5011 : 5001);
    }

    private static void ChartExpiry(string contract,bool stress)
    {
        var s=new NinjexEsStructuralPlayback();
        s.SetState(State.SetDefaults);
        if (stress)
        {
            s.PlaybackWindow=Period.Phase3C;
            s.UsePhase3B=true;
            Need(s.PlaybackWindow==Period.Phase3C,"Explicit window was overwritten");
        }
        s.EnablePlaybackOrders=true;
        s.Instrument.FullName=contract;
        // An order in the former hard-coded expiry must not block this chart.
        s.Account.Orders.Add(new Order { Instrument=new Instrument(), OrderState=OrderState.Working });
        s.SetState(State.Configure);
        s.SetState(State.DataLoaded);
        string phase=stress ? "3C" : "PlaybackDates";
        string parent=Path.Combine(NinjaTrader.Core.Globals.UserDataDir,"NinjexData",s.Name,phase,contract.Replace(' ','_'));
        string run=Directory.GetDirectories(parent)[0];
        s.SetState(State.Historical);
        DateTime warm=stress ? new DateTime(2025,2,26) : new DateTime(2026,8,3);
        s.Bar(warm.AddDays(-1).AddMinutes(959),false,5001);
        Session(s,warm,180,605);
        Need(s.Buys.Count==0,"Order during chart preload");
        s.SetState(State.Realtime);
        if (stress)
        {
            for (DateTime d=warm.AddDays(1); d<=new DateTime(2025,3,13); d=d.AddDays(1))
            {
                if (d.DayOfWeek==DayOfWeek.Saturday || d.DayOfWeek==DayOfWeek.Sunday) continue;
                Session(s,d,d<new DateTime(2025,3,9) ? 180 : 240,605);
            }
            Need(s.Buys.Count==9 && s.Buys[0]==new DateTime(2025,2,28,10,5,0)
                && s.Buys[8]==new DateTime(2025,3,12,10,5,0),"3C dates");
        }
        else
        {
            Session(s,warm.AddDays(1),180,0);
            Session(s,warm.AddDays(2),180,605);
            Need(s.Buys.Count==1 && s.Buys[0]==warm.AddDays(2).AddMinutes(605),"Non-preset dates");
        }
        s.SetState(State.Terminated);
        string[] actions=File.ReadAllLines(Path.Combine(run,"actions.csv"));
        Need(actions[2].EndsWith(",Contract,,0,"+contract),"Contract marker");
        string last=actions[actions.Length-1];
        Need(last.Contains(",Finished,") && last.Contains(stress ?
            "9/9 complete sessions | 9/9 simulated trades" : "2 complete sessions | 1 simulated trade"),"Coverage "+last);
        if (!stress) Need(Array.FindAll(actions,x=>x.Contains(",Session,")).Length==2,"Preload counted");
        foreach (string file in new string[] {"sessions","trades","events"})
        {
            string[] rows=File.ReadAllLines(Path.Combine(run,file+".csv"));
            Need(rows.Length>1,"Empty "+file);
            for (int i=1;i<rows.Length;i++) Need(rows[i].Split(',')[1]==contract,"Wrong contract in "+file);
        }
        Directory.Delete(run,true);
    }

    private static void Reject(string name,double tick,double point,int minutes)
    {
        var s=new NinjexEsStructuralPlayback();
        s.SetState(State.SetDefaults);
        s.EnablePlaybackOrders=true;
        s.Instrument.FullName=name;
        s.Instrument.MasterInstrument.PointValue=point;
        s.TickSize=tick;
        s.BarsPeriod.Value=minutes;
        s.SetState(State.Configure);
        try { s.SetState(State.DataLoaded); }
        catch (InvalidOperationException) { Need(s.Buys.Count==0,"Unexpected buy"); return; }
        throw new InvalidDataException("Accepted wrong instrument or chart "+name);
    }

    internal static void Run()
    {
        var temp=Directory.CreateDirectory(Path.Combine(Path.GetTempPath(),"nx-test-"+Guid.NewGuid().ToString("N")));
        NinjaTrader.Core.Globals.UserDataDir=temp.FullName;
        try
        {
            Test(true,true,"Playback101",true,11);
            Test(false,true,"Playback101",true,2);
            Test(true,false,"Playback101",true,0);
            Test(true,true,"WrongAccount",true,0);
            Test(true,true,"Playback101",false,0);
            ChartExpiry("ES 03-25",true);
            ChartExpiry("ES 09-26",false);
            ChartExpiry("ES 12-26",false);
            CheckPhase6.Run();
            Reject("MES 03-25",.25,5,5);
            Reject("NQ 03-25",.25,50,5);
            Reject("ES ##-##",.25,50,5);
            Reject("ES 02-25",.25,50,5);
            Reject("ES 03-25",.5,50,5);
            Reject("ES 03-25",.25,5,5);
            Reject("ES 03-25",.25,50,1);
            Console.WriteLine("PASS  Adapter paths, startup files, entry gates and simulated session counts with test doubles");
        }
        finally { temp.Delete(true); }
    }
}
