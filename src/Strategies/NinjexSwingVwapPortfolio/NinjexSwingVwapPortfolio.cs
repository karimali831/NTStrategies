// EdgeLab V6E.2 research preview. MNQ 5-minute Last chart. Playback101 only.
// Keep the expiry in sync with the hard-coded secondary NQ series below.
using System;
using System.Collections.Generic;
using System.ComponentModel.DataAnnotations;
using System.Globalization;
using System.IO;
using NinjaTrader.Cbi;
using NinjaTrader.Data;
using global::Ninjex.EdgeLab.V6;
namespace Ninjex.EdgeLab.V6
{
    // All money is in USD. The account is flat before a new entry.
    public static class Rules
    {
        public static double Floor(double bestClose) { return Math.Min(100,Math.Max(0,bestClose)-2000); }
        public static int Risk(string key,int side,int priceTicks,int swingTicks) {
            return Math.Max(key=="D"?100:80,side*(priceTicks-swingTicks)+12);
        }
        public static int Target(string key,int risk) { return (risk*(key=="D"?120:150)+99)/100; }
        public static readonly string[] Names={"Fixed21","Fixed11","Fixed22","Half","Early","Boost","Guard35","Guard35Day","Half22"};
        // Negative/zero result parks the remainder of this session. No resizing open trades.
        public static int Size(int policy,bool funded,double room,double today,double oneRisk) {
            if(!(room>0) || !(oneRisk>0) || policy<0 || policy>=Names.Length) return 0;
            if(policy==0)return funded?1:2;
            if(policy==1)return 1;
            if(policy==2)return 2;
            int cap=funded && policy!=8 ? 1:2;
            if(policy==4) return room<1500?1:cap;
            if(policy==5 && !funded && room>=2000)return 3;
            int n=room<1000?1:cap;
            if(policy==6 || policy==7){
                if(policy==7 && today<=-500)return 0;
                while(n>0 && n*oneRisk>Math.Min(room*.35,room-100))n--;
            }
            return n;
        }
    }
    // One sequential engine per ET date. Feed ticks or completed five-second aggregates, never both.
    public sealed class SignalEngine
    {
        public sealed class Idea {
            public string Key; public int Side, Swing, Minute, Pivot;
            public Idea(string key,int side,int swing,int minute,int pivot) {
                Key=key;Side=side;Swing=swing;Minute=minute;Pivot=pivot;
            }
        }
        readonly int[] high=new int[108], low=new int[108], close=new int[540];
        readonly int[,] previous=new int[3,2];
        readonly long[] pv=new long[108], volume=new long[108];
        long sum, size;
        int current=-1;
        public bool Gap {get;private set;}
        public int Minutes {get{return current+1;}}
        // minute 0 = 07:00:00 through 07:00:59.999 ET. Emit only on the next minute.
        public Idea Push(int minute,int hi,int lo,int last,long v,long ticksVolume) {
            if(minute<0 || minute>540 || minute<current)throw new ArgumentException("Minute sequence");
            if(minute==540 && current==540)return null;
            Idea idea=null;
            if(minute!=current) {
                if(minute!=current+1)Gap=true;
                if(!Gap && minute>0 && minute<540 && minute%5==0)idea=Confirm(minute);
                current=minute;
            }
            if(minute==540)return null;
            if(!(v>0 && lo>0 && hi>=last && last>=lo && ticksVolume>=v*lo && ticksVolume<=v*hi))
                throw new ArgumentException("Invalid price, volume or VWAP input");
            int k=minute/5;
            high[k]=Math.Max(high[k],hi);low[k]=low[k]==0?lo:Math.Min(low[k],lo);
            close[minute]=last;
            checked { sum+=ticksVolume;size+=v; }
            pv[k]=sum;volume[k]=size;
            return idea;
        }
        Idea Confirm(int end) {
            Idea pick=null;
            for(int r=1;r<=2;r++) {
                int p=end/5-1-r,start=p*5;
                if(p<r)continue;
                for(int h=0;h<2;h++){
                    int[] levels=h==1?high:low;int price=levels[p],q=h==1?-1:1;
                    bool turn=true;
                    for(int i=p-r;i<=p+r;i++)if(i!=p && q*(price-levels[i])>=0)turn=false;
                    if(!turn)continue;
                    int prior=previous[r,h];previous[r,h]=price;
                    if(prior==0 || price==prior || start<150)continue;
                    long above=price*volume[p]-pv[p];
                    if(above==0)continue;
                    int c=close[end-1],c5=close[end-6];
                    bool reversal=q*(close[start-1]-close[start-6])<0 && q*(c-close[start+4])>0;
                    string key=null;
                    if(h==1 && above>0 && start>=150 && end<210 && c<c5) {
                        if(r==1 && price<prior)key="H";
                        if(r==2 && price>prior && c<close[end-61] && reversal)key="COpen";
                    }
                    if(h==1 && r==1 && price>prior && above>0 && start>=300 && end<420 && c<close[end-16] && reversal)key="CMid";
                    if(h==1 && r==1 && price<prior && above<0 && start>=420 && end<480)key="D";
                    if(h==0 && r==1 && price>prior && above<0 && start>=480 && end<540 && c>c5) {
                        int count=0,mid=high[p]+low[p];
                        for(int j=end-5;j<end;j++)if(2*close[j]>mid)count++;
                        if(count>=3 && 2*c>mid)key="E";
                    }
                    if(key!=null){
                        if(pick!=null)throw new InvalidOperationException("Simultaneous signals require review");
                        pick=new Idea(key,q,price,end,start);
                    }
                }
            }
            return pick;
        }
    }
}
namespace NinjaTrader.NinjaScript.Strategies
{
    public class NinjexSwingVwapPortfolio : Strategy
    {
        const string Expiry="03-27";
        const string Models="|H|COpen|D|E|CMid|";
        const int Policy=3;
        const bool Funded=false;
        const int WaitSeconds=10;
        readonly CultureInfo inv=CultureInfo.InvariantCulture;
        SignalEngine engine;
        SignalEngine.Idea pending;
        DateTime day, due, lastNQ, lastMNQ, sentAt, exitAt;
        bool armed, halted, parked, closing, closedDay, stopSeen, targetSeen;
        int requested, received, open, direction;
        double net, bestClose, starting, average;
        string tag;
        StreamWriter writer;
        readonly HashSet<string> executions=new HashSet<string>();

        [NinjaScriptProperty]
        [Display(Name="Allow Playback101 orders", GroupName="Research", Order=1)]
        public bool EnablePlaybackOrders {get;set;}

        // Check order permissions at startup, before orders and during exposure.
        // A market data callback may be for NQ. Only the primary MNQ series trades.
        string GateProblem(){
            if(State!=State.Realtime)return "Strategy is not realtime";
            if(!EnablePlaybackOrders)return "Allow Playback101 orders is off";
            if(Account==null || Account.Name!="Playback101")return "Requires Playback101 account";
            var connection=Account.Connection;
            if(connection==null)return "No account connection";
            var playback=NinjaTrader.Cbi.Connection.PlaybackConnection;
            if(playback==null)return "Playback connection unavailable";
            if(!object.ReferenceEquals(connection,playback)){
                var options=connection.Options;
                if(options==null || (options.Name!="Playback Connection" && options.Name!="Playback"))
                    return "Account connection is not Playback";
            }
            var status=connection.Status;
            if(status!=ConnectionStatus.Connected)return "Playback status="+status;
            if(StartBehavior!=StartBehavior.WaitUntilFlat)return "Requires WaitUntilFlat";
            if(SetOrderQuantity!=SetOrderQuantity.Strategy)return "Requires strategy order quantity";
            if(RealtimeErrorHandling!=RealtimeErrorHandling.StopCancelClose)return "Requires StopCancelClose";
            if(BarsArray[0].Instrument.FullName!="MNQ "+Expiry)return "Primary must be MNQ "+Expiry;
            return null;
        }
        bool Flat(){
            if(Position==null || PositionAccount==null || Position.MarketPosition!=MarketPosition.Flat ||
               PositionAccount.MarketPosition!=MarketPosition.Flat)return false;
            lock(Account.Orders)foreach(Order o in Account.Orders)
                if(o.Instrument!=null && o.Instrument.FullName==BarsArray[0].Instrument.FullName &&
                   o.OrderState!=OrderState.Filled && o.OrderState!=OrderState.Cancelled && o.OrderState!=OrderState.Rejected)return false;
            return true;
        }
        protected override void OnStateChange(){
            if(State==State.SetDefaults){
                Name="NinjexSwingVwapPortfolio";
                Description="V6E.2 | 5 min | Frozen V6 Control | "+Expiry+" | "+Models+" | policy "+Policy+" | Playback101 research";
                Calculate=Calculate.OnBarClose;
                EntriesPerDirection=1; BarsRequiredToTrade=1;
                EntryHandling=EntryHandling.AllEntries;
                StartBehavior=StartBehavior.WaitUntilFlat;
                SetOrderQuantity=SetOrderQuantity.Strategy;
                RealtimeErrorHandling=RealtimeErrorHandling.StopCancelClose;
                IsExitOnSessionCloseStrategy=false;
                EnablePlaybackOrders=false;
                IsInstantiatedOnEachOptimizationIteration=true;
            }else if(State==State.Configure){
                AddDataSeries("NQ 03-27",BarsPeriodType.Minute,5);
            }else if(State==State.DataLoaded){
                string zone=NinjaTrader.Core.Globals.GeneralOptions.TimeZoneInfo.Id;
                if(zone!="Eastern Standard Time" && zone!="America/New_York" && zone!="US/Eastern")
                    throw new InvalidOperationException("Select Eastern time in NinjaTrader.");
                if(Instrument.FullName!="MNQ "+Expiry || BarsArray[1].Instrument.FullName!="NQ "+Expiry ||
                   BarsPeriod.BarsPeriodType!=BarsPeriodType.Minute || BarsPeriod.Value!=5 ||
                   BarsPeriod.MarketDataType!=MarketDataType.Last || TickSize!=.25 || Instrument.MasterInstrument.PointValue!=2 ||
                   Calculate!=Calculate.OnBarClose || IsExitOnSessionCloseStrategy)
                    throw new InvalidOperationException("Use MNQ "+Expiry+" Last 5 Minute, On bar close. Disable Exit on session close.");
                foreach(var series in BarsArray)if(series.TradingHours.Name!="CME US Index Futures ETH")
                    throw new InvalidOperationException("Use CME US Index Futures ETH on both instruments.");
            }else if(State==State.Realtime){
                string dir=Path.Combine(NinjaTrader.Core.Globals.UserDataDir,"NinjexData","EdgeLab","V6E");
                Directory.CreateDirectory(dir);
                string path=Path.Combine(dir,"V6E2-"+Expiry+"-"+DateTime.UtcNow.ToString("yyyyMMdd-HHmmss",inv)+"-"+Guid.NewGuid().ToString("N").Substring(0,6)+".csv");
                writer=new StreamWriter(path,false);writer.AutoFlush=true;
                writer.WriteLine("TimeET,Event,Detail,Net,BestClose,RemainingAtFlat");
                string problem=GateProblem();
                if(problem==null && !Flat())problem="MNQ position or working orders at startup";
                armed=problem==null;
                Log(DateTime.MinValue,armed?"Armed":"Observe",Models+" "+Rules.Names[Policy]+" Funded="+Funded+" seconds="+WaitSeconds+
                    (armed?"":" reason="+problem));
                Print(Name+" V6E.2 | "+(armed?"Playback101":"Observe only - "+problem)+" | "+path);
            }else if(State==State.Terminated){
                armed=false;
                if(writer!=null){
                    Log(lastMNQ,"Terminated","Open="+open+" pending="+requested+" dayClosed="+closedDay);
                    writer.Dispose();writer=null;
                }
            }
        }
        double Room(){return net-Rules.Floor(bestClose);}
        void Log(DateTime time,string evt,string detail){
            if(writer!=null)writer.WriteLine(string.Format(inv,"{0:yyyy-MM-dd HH:mm:ss.fff},{1},{2},{3},{4},{5}",time,evt,detail.Replace(',',' ').Replace('\n',' ').Replace('\r',' '),net,bestClose,Room()));
        }
        void Fault(DateTime time,string why){
            if(halted)return;
            halted=true;pending=null;
            try {Log(time,"Halt",why);} catch(Exception) {}
            Print(Name+" halted | "+why);
            if(armed && GateProblem()==null)CloseStrategy("EL6Fault");
            armed=false;
        }
        bool Chosen(string key){return Models.Contains("|"+key+"|");}
        // OnMarketData is the only source of trades. Chart times are bar-end times.
        // Do not replay bar closes or cumulative chart volume into the engine.
        protected override void OnBarUpdate() {}

        int activeMinute=-1, bucketHigh,bucketLow,bucketLast;
        long bucketQty,bucketPV;
        DateTime gateAt;
        int lateNQ,lateMNQ,minutesCaptured;
        SignalEngine.Idea Capture(int minute,double last,long size,bool late){
            int price=checked((int)Math.Round(last*4));
            if(price<=0 || size<=0)throw new InvalidDataException("Invalid NQ print");
            if(minute==activeMinute){
                if(price>bucketHigh)bucketHigh=price;
                if(price<bucketLow)bucketLow=price;
                // Preserve the newest close while incorporating all volume and extremes.
                if(!late)bucketLast=price;
                checked{bucketQty+=size;bucketPV+=price*size;}
                return null;
            }
            // First print advances the engine clock. All subsequent prints of the
            // same minute are folded together before the next confirmation.
            if(bucketQty>0)engine.Push(activeMinute,bucketHigh,bucketLow,bucketLast,bucketQty,bucketPV);
            bucketQty=bucketPV=0;activeMinute=minute;minutesCaptured++;
            // Include the first price in the range even if every following print is late.
            bucketLast=bucketHigh=bucketLow=price;
            return engine.Push(minute,price,price,price,size,checked(price*size));
        }

        protected override void OnMarketData(MarketDataEventArgs update){
            if(update.MarketDataType!=MarketDataType.Last || State!=State.Realtime ||
                halted || writer==null || update.Instrument==null)return;
            int series;
            if(object.ReferenceEquals(update.Instrument,BarsArray[0].Instrument))series=0;
            else if(object.ReferenceEquals(update.Instrument,BarsArray[1].Instrument))series=1;
            else if(update.Instrument.FullName=="MNQ "+Expiry)series=0;
            else if(update.Instrument.FullName=="NQ "+Expiry)series=1;
            else return;
            DateTime t=update.Time;
            int minute=t.Hour*60+t.Minute-420;
            bool exposed=open>0 || requested>0 || closing;
            // Ignore idle ETH ticks before touching either clock. Only MNQ can
            // settle an existing session. After-hours startup must not create one.
            bool settle=minute>=540 && series==0 && day==t.Date && !closedDay && activeMinute>=0;
            if(!exposed && (minute<0 || minute>=540) && !settle)return;
            try{
                if(armed && exposed && t>=gateAt){
                    string problem=GateProblem();
                    if(problem!=null){Fault(t,"Exposure check - "+problem);return;}
                    gateAt=t.AddSeconds(1);
                }
                if(day>t.Date){Fault(t,"Earlier date after "+day.ToString("yyyy-MM-dd",inv));return;}
                DateTime previous=series==0?lastMNQ:lastNQ;
                bool late=t<previous;
                if(late){
                    // Never revise a completed minute or let small delays accumulate.
                    TimeSpan delta=previous-t;
                    if(delta>=TimeSpan.FromSeconds(1) || t.Minute!=previous.Minute){
                        Fault(t,"Clock reversed "+update.Instrument.FullName+" previous="+
                            previous.ToString("yyyy-MM-dd HH:mm:ss.fffffff",inv)+" deltaMs="+delta.TotalMilliseconds.ToString("0.####",inv));
                        return;
                    }
                    int count=series==0?++lateMNQ:++lateNQ;
                    if(count==1)Log(t,"Late",update.Instrument.FullName+" previous="+previous.ToString("HH:mm:ss.fffffff",inv));
                }else if(series==0)lastMNQ=t;else lastNQ=t;
                if(day!=t.Date){
                    if(exposed || (day!=DateTime.MinValue && !closedDay && net!=starting)){
                        Fault(t,"Previous session incomplete");return;
                    }
                    activeMinute=-1;bucketQty=bucketPV=0;lateNQ=lateMNQ=minutesCaptured=0;
                    Log(t,"Session","07:00-16:00 ET");
                    day=t.Date;engine=new SignalEngine();starting=net;parked=false;closedDay=false;pending=null;
                }
                if(series==0 && minute<540 && pending==null && open==0 && requested==0)return;
                if(minute<0)return;
                if(minute>=540){
                    if(series!=0)return;
                    if(bucketQty>0){
                        engine.Push(activeMinute,bucketHigh,bucketLow,bucketLast,bucketQty,bucketPV);
                        bucketQty=bucketPV=0;
                    }
                    pending=null;
                    if(requested>0){Fault(t,"Entry pending at close");return;}
                    if(open>0 && !closing){
                        string problem=GateProblem();
                        if(!armed || problem!=null){Fault(t,"Time exit - "+(problem ?? "Disarmed"));return;}
                        closing=true;exitAt=t;
                        if(direction==1)ExitLong(0,open,"EL6Time",tag);
                        else ExitShort(0,open,"EL6Time",tag);
                    }
                    if(open>0 && closing && (t-exitAt).TotalSeconds>10){Fault(t,"Exit timeout");return;}
                    if(!closedDay && open==0){
                        engine.Push(540,0,0,0,0,0);
                        bestClose=Math.Max(bestClose,net);closedDay=true;
                        Log(t,"Close","Gap="+engine.Gap+" Minutes="+minutesCaptured+" LateNQ="+lateNQ+" LateMNQ="+lateMNQ);
                    }
                    return;
                }
                if(closedDay)return;
                if(series==1){
                    if(engine.Gap)return;
                    bool wasGap=engine.Gap;
                    SignalEngine.Idea idea=Capture(minute,update.Price,update.Volume,late);
                    if(engine.Gap && !wasGap){Log(t,"Gap","Missing NQ minute or partial start. No further entries today.");parked=true;pending=null;}
                    if(idea==null)return;
                    DateTime confirmed=day.AddMinutes(420+idea.Minute);
                    Log(confirmed,"Candidate",idea.Key+" "+idea.Swing+" "+idea.Side+" "+idea.Pivot);
                    if(!Chosen(idea.Key)){Log(t,"Skip","Disabled "+idea.Key);return;}
                    if(parked || open>0 || requested>0 || pending!=null || closing){
                        Log(t,"Skip","Parked or busy "+idea.Key);return;
                    }
                    pending=idea;due=confirmed.AddSeconds(WaitSeconds);
                    return;
                }
                if(requested>0 && (t-sentAt).TotalSeconds>10){Fault(t,"Entry not completely filled");return;}
                if(open>0){
                    if((!stopSeen || !targetSeen) && (t-sentAt).TotalSeconds>3){Fault(t,"Bracket not confirmed");return;}
                    double mark=(update.Price-average)*direction*2*open-2*open;
                    if(Room()+mark<=0)Fault(t,"Virtual loss floor touched");
                    return;
                }
                if(late || pending==null || t<due)return;
                var next=pending;pending=null;
                if(parked || (t-due).TotalSeconds>2 || Math.Abs((t-lastNQ).TotalSeconds)>5){
                    Log(t,"Skip","Stale feeds or parked "+next.Key);return;
                }
                if(CurrentBars[0]<BarsRequiredToTrade || CurrentBars[1]<BarsRequiredToTrade){
                    Log(t,"Skip","Bars not ready");return;
                }
                double bid=GetCurrentBid(0),ask=GetCurrentAsk(0);
                if(!(bid>0 && ask>bid)){Log(t,"Skip","No MNQ quote "+next.Key);return;}
                int q=next.Side;
                int priceTicks=(int)Math.Round((q>0?ask:bid)*4);
                int risk=Rules.Risk(next.Key,q,priceTicks,next.Swing);
                int target=Rules.Target(next.Key,risk);
                int qty=Rules.Size(Policy,Funded,Room(),net-starting,.5*(risk+2)+2);
                Log(t,"Intent",next.Key+" qty="+qty+" riskTicks="+risk+" targetTicks="+target+" side="+q);
                if(qty==0){parked=true;return;}
                if(!armed){Log(t,"Skip","Observe only");return;}
                string entryProblem=GateProblem();
                if(entryProblem!=null){Fault(t,"Entry blocked - "+entryProblem);return;}
                if(!Flat()){Fault(t,"MNQ position or working orders at entry");return;}
                tag="EL6"+next.Key+t.ToString("yyyyMMddHHmmss",inv);
                sentAt=t;direction=q;requested=qty;received=0;average=0;stopSeen=targetSeen=false;
                SetStopLoss(tag,CalculationMode.Ticks,risk,false);
                SetProfitTarget(tag,CalculationMode.Ticks,target);
                if(q>0)EnterLong(0,qty,tag);else EnterShort(0,qty,tag);
            }catch(Exception ex){Fault(t,ex.Message);}
        }
        protected override void OnOrderUpdate(Order order,double limitPrice,double stopPrice,int quantity,
            int filled,double averageFillPrice,OrderState orderState,DateTime time,ErrorCode error,string comment){
            if(!armed || halted || order==null)return;
            Log(time,"Order",order.Name+" "+orderState+" qty="+quantity+" stop="+stopPrice+" limit="+limitPrice+" "+error);
            if(error!=ErrorCode.NoError || orderState==OrderState.Rejected || orderState==OrderState.Unknown ||
                (order.Name==tag && orderState==OrderState.Cancelled)){
                Fault(time,"Order error "+order.Name+" "+orderState);return;
            }
            if(order.FromEntrySignal==tag && (orderState==OrderState.Accepted || orderState==OrderState.Working)){
                if(stopPrice>0)stopSeen=true;
                if(limitPrice>0)targetSeen=true;
            }
        }
        protected override void OnExecutionUpdate(Execution execution,string executionId,double price,
            int quantity,MarketPosition marketPosition,string orderId,DateTime time){
            if(!armed || halted)return;
            if(execution==null || execution.Order==null || string.IsNullOrEmpty(executionId) || quantity<=0){
                Fault(time,"Incomplete execution");return;
            }
            if(!executions.Add(orderId+"/"+executionId))return;
            Order o=execution.Order;
            if(o.Name==tag && requested>0 && received+quantity<=requested){
                average=(average*open+price*quantity)/(open+quantity);
                open+=quantity;received+=quantity;
                if(received==requested)requested=0;
            }else if(o.FromEntrySignal==tag && open>=quantity && requested==0){
                net+=((price-average)*direction*2-2)*quantity;
                open-=quantity;if(open==0)closing=false;
            }else{Fault(time,"Unexpected or interleaved fill");return;}
            Log(time,"Fill",o.Name+" "+tag+" qty="+quantity+" price="+price+" open="+open);
            if(Room()<=0)Fault(time,"Virtual loss floor reached");
        }
    }
}
