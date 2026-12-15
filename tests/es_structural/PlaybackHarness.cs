// Test doubles only. This file stays outside NinjaTrader's Custom tree.
// Synchronous one-lot fills exercise the real adapter's startup, gates and CSV lifecycle.
// This is not a fill model or a substitute for an NT8 compile and Playback101 run.
using System;
using System.Collections.Generic;
using System.IO;
using NinjaTrader.Cbi;
using NinjaTrader.Data;
using NinjaTrader.NinjaScript;
using NinjaTrader.NinjaScript.Strategies;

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
    public enum MarketPosition { Flat, Long }
    public enum OrderState { Accepted, Working, Filled, Cancelled, Rejected, Unknown }
    public enum OrderAction { Buy, Sell }
    public enum ErrorCode { NoError }
    public enum EntryHandling { AllEntries }
    public enum SetOrderQuantity { Strategy }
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
    public class MasterInstrument { public double PointValue = 50; }
    public class Instrument
    {
        public string FullName = "ES 06-25";
        public MasterInstrument MasterInstrument = new MasterInstrument();
    }
    public class Order
    {
        public string Name, OrderId;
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
        protected virtual void OnStateChange() {}
        protected virtual void OnBarUpdate() {}
        protected virtual void OnMarketData(MarketDataEventArgs e) {}
        protected virtual void OnOrderUpdate(Order a,double b,double c,int d,int e,double f,OrderState g,DateTime h,ErrorCode i,string j) {}
        protected virtual void OnExecutionUpdate(Execution a,string b,double c,int d,MarketPosition e,string f,DateTime g) {}
        protected void AddDataSeries(BarsPeriodType type,int minutes) {}
        protected void Print(string s) { Output.Add(s); }
        protected double GetCurrentBid(int i) { return 4999.75; }
        protected void CloseStrategy(string why) { throw new InvalidDataException(why); }
        protected void ExitLongStopMarket(int i,bool live,int n,double price,string name,string from) { throw new InvalidDataException(name); }
        protected void ChangeOrder(Order order,int n,double a,double b) { throw new InvalidDataException(order.Name); }
        protected void CancelOrder(Order order) { throw new InvalidDataException(order.Name); }
        protected void EnterLong(int i,int n,string name) { Buys.Add(clock); Fill(n,name,OrderAction.Buy); }
        protected void ExitLong(int i,int n,string name,string from) { Fill(n,name,OrderAction.Sell); }
        private void Fill(int n,string name,OrderAction side)
        {
            var order = new Order { Name=name, OrderId=name, OrderAction=side, OrderState=OrderState.Filled };
            OnOrderUpdate(order,0,0,n,n,5000,OrderState.Filled,clock,ErrorCode.NoError,"");
            Position.MarketPosition = PositionAccount.MarketPosition = side==OrderAction.Buy ? MarketPosition.Long : MarketPosition.Flat;
            Position.Quantity = PositionAccount.Quantity = side==OrderAction.Buy ? n : 0;
            OnExecutionUpdate(new Execution { Order=order },name,5000,n,Position.MarketPosition,name,clock);
        }
        public void SetState(State next) { State=next; OnStateChange(); }
        public void Bar(DateTime end,bool five,double high)
        {
            int i=BarsInProgress=five ? 0 : 1;
            Times[i][0]=clock=end;
            Opens[i][0]=Closes[i][0]=5000;
            Highs[i][0]=high;
            Lows[i][0]=4999;
            OnBarUpdate();
            if (State==State.Realtime)
                OnMarketData(new MarketDataEventArgs { Time=end, Price=5000, MarketDataType=MarketDataType.Last });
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
        Need(!s.EnablePlaybackOrders && !s.UsePhase3B,"Unsafe defaults");
        s.UsePhase3B=full;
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
            Console.WriteLine("PASS  Adapter paths, startup files, entry gates and simulated session counts with test doubles");
        }
        finally { temp.Delete(true); }
    }
}
