// EL-F150.1 adds the Custom200Funded150Playback profile only for single-pair Playback101.
// EdgeLab EL-08C.8G Sim101 / EL-08C.8F annual playback. Frozen V6E.2 signals. MNQ 5-minute Last chart.
// Only Playback101 and Sim101 can send simulated orders. Preflight and account monitoring never submit.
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
        readonly int[] opens=new int[108], high=new int[108], low=new int[108], close=new int[540];
        readonly int[,] previous=new int[3,2];
        readonly long[] pv=new long[108], volume=new long[108];
        long sum, size;
        int current=-1,cleanFrom;
        public int Missing {get;private set;}
        public const int GapBudget=5;
        public bool Enough {get{return Missing<=GapBudget;}}
        public bool Gap {get;private set;}
        public int Minutes {get{return current+1;}}
        // minute 0 = 07:00:00 through 07:00:59.999 ET. Emit only on the next minute.
        public Idea Push(int minute,int hi,int lo,int last,long v,long ticksVolume) {
            if(minute<0 || minute>540 || minute<current)throw new ArgumentException("Minute sequence");
            if(minute==540 && current==540)return null;
            Idea idea=null;
            if(minute!=current) {
                if(minute!=current+1){
                    Gap=true;
                    Missing+=minute-current-1;
                    // Keep the observed session VWAP. Never fabricate OHLC or use a
                    // swing or comparison close from before a missing minute.
                    cleanFrom=((minute+4)/5)*5;
                    Array.Clear(previous,0,previous.Length);
                }
                if(Enough && minute>0 && minute<540 && minute%5==0)idea=Confirm(minute);
                current=minute;
            }
            if(minute==540)return null;
            if(!(v>0 && lo>0 && hi>=last && last>=lo && ticksVolume>=v*lo && ticksVolume<=v*hi))
                throw new ArgumentException("Invalid price, volume or VWAP input");
            int k=minute/5;
            if(low[k]==0)opens[k]=last;
            high[k]=Math.Max(high[k],hi);low[k]=low[k]==0?lo:Math.Min(low[k],lo);
            close[minute]=last;
            checked { sum+=ticksVolume;size+=v; }
            pv[k]=sum;volume[k]=size;
            return idea;
        }
        // Uses the six completed five-minute candles ending at confirmation.
        // The tick that triggered confirmation belongs to the next candle.
        internal bool HVolume(int end){
            int n=end/5;
            if(n<6 || end%5!=0 || (n-6)*5<cleanFrom)return false;
            long up=0,down=0;
            checked{
                for(int j=n-6;j<n;j++){
                    long v=volume[j]-(j>0?volume[j-1]:0);
                    if(close[5*j+4]>=opens[j])up+=v;else down+=v;
                }
                return Math.Max(up,down)*100>(up+down)*65;
            }
        }
        internal bool ChoppyMid(int end){
            int n=end/5;
            if(n<6 || end%5!=0 || (n-6)*5<cleanFrom)throw new InvalidDataException("Incomplete CMid lookback");
            long ranges=0,bodies=0,common=0,span=0;
            for(int j=n-6;j<n;j++){
                ranges+=high[j]-low[j];bodies+=Math.Abs(close[5*j+4]-opens[j]);
                if(j==n-6)continue;
                common+=Math.Max(0,Math.Min(high[j],high[j-1])-Math.Max(low[j],low[j-1]));
                span+=Math.Max(high[j],high[j-1])-Math.Min(low[j],low[j-1]);
            }
            return ranges>0 && span>0 && 2*bodies<=ranges && 5*common>=2*span;
        }
        Idea Confirm(int end) {
            Idea pick=null;
            for(int r=1;r<=2;r++) {
                int p=end/5-1-r,start=p*5;
                if((p-r)*5<cleanFrom)continue;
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
                    bool reversal=start-6>=cleanFrom && q*(close[start-1]-close[start-6])<0 && q*(c-close[start+4])>0;
                    string key=null;
                    if(h==1 && above>0 && start>=150 && end<210 && c<c5) {
                        if(r==1 && price<prior)key="H";
                        if(r==2 && end-61>=cleanFrom && price>prior && c<close[end-61] && reversal)key="COpen";
                    }
                    if(h==1 && r==1 && price>prior && above>0 && start>=300 && end<420 && end-16>=cleanFrom && c<close[end-16] && reversal)key="CMid";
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
namespace Ninjex.EdgeLab.Deployment
{
    // ELBP1 has exactly one wire representation. Consume the ordered grammar
    // directly so duplicate keys, coercion and alternate escapes cannot slip
    // through a permissive JSON deserializer. No external NT assemblies needed.
    internal sealed class V6Blueprint
    {
        internal const string BuiltIn="Built-in V6 Control";
        internal readonly string Id,Name,Plan,Digest,Models;
        internal readonly int Revision,StudyId,Delay;
        readonly Dictionary<string,Bracket> rules=new Dictionary<string,Bracket>(StringComparer.Ordinal);
        internal string Version {get{return Id+" r"+Revision.ToString(CultureInfo.InvariantCulture);}}
        internal string Pin {get{return Version+" "+Digest;}}
        // The property itself persists the complete pin. No reliance on a
        // converter cache, folder order or a template's original file path.
        internal string Selection {get{return Version+" | "+Name+" | "+Digest;}}
        internal string Audit {get{return "ELBP1 "+Pin+" sourceStudy="+StudyId.ToString(CultureInfo.InvariantCulture)+" plan="+Plan+" research";}}

        sealed class Reader
        {
            internal int Index;
            internal readonly string Text;
            internal Reader(byte[] bytes){
                if(bytes.Length>8192)throw new InvalidDataException("Blueprint exceeds 8192 bytes");
                Text=new System.Text.UTF8Encoding(false,true).GetString(bytes);
            }
            internal bool Take(string token){
                if(Text.Length-Index<token.Length || string.CompareOrdinal(Text,Index,token,0,token.Length)!=0)return false;
                Index+=token.Length;
                return true;
            }
            internal void Expect(string token){
                if(!Take(token))throw new InvalidDataException("Invalid ELBP1 structure at "+Index);
            }
            internal int Number(int min,int max){
                int start=Index,n=0;
                while(Index<Text.Length && Text[Index]>='0' && Text[Index]<='9'){
                    int d=Text[Index++]-'0';
                    if(n>max/10 || n*10L+d>max)throw new InvalidDataException("ELBP1 integer out of range");
                    n=n*10+d;
                }
                if(Index==start || (Index>start+1 && Text[start]=='0') || n<min)
                    throw new InvalidDataException("Invalid ELBP1 integer");
                return n;
            }
            internal string Quoted(){
                Expect("\"");
                var s=new System.Text.StringBuilder();
                while(Index<Text.Length){
                    char c=Text[Index++];
                    if(c=='"')return s.ToString();
                    if(c=='\\'){
                        if(Index==Text.Length || (Text[Index]!='"' && Text[Index]!='\\'))
                            throw new InvalidDataException("Invalid ELBP1 escape");
                        c=Text[Index++];
                    }
                    s.Append(c);
                }
                throw new InvalidDataException("Unterminated ELBP1 string");
            }
            internal bool Either(string first,string second){
                if(Take(first))return true;
                Expect(second);
                return false;
            }
        }
        sealed class Bracket
        {
            internal readonly bool Enabled,Swing,Reward;
            internal readonly int Stop,Buffer,Target;
            internal Bracket(Reader r,string key,bool control){
                r.Expect("{\"key\":\""+key+"\",\"enabled\":");
                Enabled=r.Either("true","false");
                r.Expect(",\"stopMode\":");
                Swing=r.Either("\"swing\"","\"fixed\"");
                r.Expect(",\"stopTicks\":");
                Stop=r.Number(1,10000);
                r.Expect(",\"bufferTicks\":");
                Buffer=r.Number(0,Swing?10000:0);
                r.Expect(",\"targetMode\":");
                Reward=r.Either("\"r100\"","\"ticks\"");
                r.Expect(",\"targetValue\":");
                Target=Reward?r.Number(10,2000):r.Number(1,10000);
                r.Expect("}");
                if(control && (!Swing || Stop!=(key=="D"?100:80) || Buffer!=12 ||
                    !Reward || Target!=(key=="D"?120:150)))throw new InvalidDataException("Control mismatch for "+key);
            }
        }
        internal V6Blueprint(byte[] bytes){
            var r=new Reader(bytes);
            r.Expect("{\"blueprint\":");
            int begin=r.Index;
            r.Expect("{\"format\":\"ELBP1\",\"engine\":\"swing-vwap-v6/1\",\"status\":\"research\",\"id\":");
            Id=r.Quoted();
            if(!System.Text.RegularExpressions.Regex.IsMatch(Id,@"\ABP-[A-Z0-9]{4,32}\z"))
                throw new InvalidDataException("Invalid blueprint ID");
            r.Expect(",\"revision\":");
            Revision=r.Number(1,int.MaxValue);
            r.Expect(",\"studyId\":");
            StudyId=r.Number(1,int.MaxValue);
            r.Expect(",\"name\":");
            Name=r.Quoted();
            if(Name.Length<1 || Name.Length>80 || Name!=Name.Trim())throw new InvalidDataException("Invalid blueprint name");
            for(int i=0;i<Name.Length;i++){
                var category=CharUnicodeInfo.GetUnicodeCategory(Name,i);
                if(category==UnicodeCategory.Control || category==UnicodeCategory.Format || category==UnicodeCategory.Surrogate ||
                   category==UnicodeCategory.LineSeparator || category==UnicodeCategory.ParagraphSeparator)
                    throw new InvalidDataException("Invalid blueprint name character");
                if(char.IsHighSurrogate(Name[i]))i++;
            }
            r.Expect(",\"plan\":");
            Plan=r.Either("\"Control\"","\"Custom\"")?"Control":"Custom";
            r.Expect(",\"delaySeconds\":");
            Delay=r.Number(5,10);
            if(Delay!=5 && Delay!=10)throw new InvalidDataException("Unsupported delay");
            r.Expect(",\"models\":[");
            Models="|";
            foreach(string key in new[]{"H","COpen","CMid","D","E"}){
                if(rules.Count!=0)r.Expect(",");
                var b=new Bracket(r,key,Plan=="Control");
                rules.Add(key,b);
                if(b.Enabled)Models+=key+"|";
            }
            if(Models=="|")throw new InvalidDataException("No enabled models");
            r.Expect("]}");
            Digest=AccountLedger.Digest(r.Text.Substring(begin,r.Index-begin)).ToLowerInvariant();
            r.Expect(",\"sha256\":\""+Digest+"\"}\n");
            if(r.Index!=r.Text.Length)throw new InvalidDataException("Unexpected data after blueprint");
        }
        internal int Risk(string key,int side,int price,int pivot){
            var b=rules[key];
            return b.Swing?checked((int)Math.Max(b.Stop,side*((long)price-pivot)+b.Buffer)):b.Stop;
        }
        internal int Target(string key,int risk){
            var b=rules[key];
            return b.Reward?checked((int)(((long)risk*b.Target+99)/100)):b.Target;
        }
    }

    internal sealed class BlueprintCatalog
    {
        internal static string Folder {get{return Path.Combine(NinjaTrader.Core.Globals.UserDataDir,"NinjexData","EdgeLab","Blueprints");}}
        readonly Dictionary<string,V6Blueprint> versions=new Dictionary<string,V6Blueprint>(StringComparer.Ordinal);
        internal int Invalid,Conflicts;
        static V6Blueprint Read(string file){
            if((File.GetAttributes(file)&FileAttributes.ReparsePoint)!=0)throw new InvalidDataException("Linked blueprint");
            using(var stream=new FileStream(file,FileMode.Open,FileAccess.Read,FileShare.Read)){
                if(stream.Length>8192)throw new InvalidDataException("Oversize blueprint");
                using(var reader=new BinaryReader(stream))return new V6Blueprint(reader.ReadBytes(8193));
            }
        }
        internal BlueprintCatalog(){
            Directory.CreateDirectory(Folder);
            int count=0;
            foreach(string file in Directory.EnumerateFiles(Folder,"*.elblueprint",SearchOption.TopDirectoryOnly)){
                if(!string.Equals(Path.GetExtension(file),".elblueprint",StringComparison.OrdinalIgnoreCase))continue;
                if(++count>256)throw new InvalidDataException("Keep at most 256 files in "+Folder);
                V6Blueprint b;
                try{b=Read(file);}
                catch(InvalidDataException){Invalid++;continue;}
                catch(System.Text.DecoderFallbackException){Invalid++;continue;}
                V6Blueprint prior;
                if(!versions.TryGetValue(b.Version,out prior))versions.Add(b.Version,b);
                else if(prior!=null && prior.Digest!=b.Digest){
                    versions[b.Version]=null;
                    Conflicts++;
                }
            }
        }
        internal List<string> Options(){
            var items=new List<string>();
            foreach(var b in versions.Values)if(b!=null)items.Add(b.Selection);
            items.Sort(StringComparer.Ordinal);
            return items;
        }
        internal static V6Blueprint Resolve(string selection){
            if(selection==V6Blueprint.BuiltIn)return null;
            var catalog=new BlueprintCatalog();
            foreach(var b in catalog.versions.Values)if(b!=null && b.Selection==selection)return b;
            throw new InvalidDataException("Selected blueprint missing, changed, invalid or ambiguous. Invalid files="+
                catalog.Invalid+", conflicting revisions="+catalog.Conflicts+". Check "+Folder+" and reselect explicitly.");
        }
    }

    public sealed class BlueprintConverter : System.ComponentModel.StringConverter
    {
        public override bool GetStandardValuesSupported(System.ComponentModel.ITypeDescriptorContext context){return true;}
        public override bool GetStandardValuesExclusive(System.ComponentModel.ITypeDescriptorContext context){return true;}
        public override StandardValuesCollection GetStandardValues(System.ComponentModel.ITypeDescriptorContext context){
            var items=new List<string>{V6Blueprint.BuiltIn};
            try{items.AddRange(new BlueprintCatalog().Options());}
            catch(Exception ex){
                // Keep the property grid usable. Resolve still fails closed at startup.
                System.Diagnostics.Trace.WriteLine("EdgeLab blueprint directory unavailable: "+ex.Message);
            }
            return new StandardValuesCollection(items);
        }
    }

    public enum ExecutionRoute { ObserveOnly, Playback101, Sim101, PropPreflight, AccountMonitor }
    public enum AccountPlan { V6Research, LucidFlex50KDaily1200, LucidFlex50KNoDailyLimit, Custom200Funded150Playback }
    public enum AccountPhase { Evaluation, Funded }
    public enum ReplayStart { Dec31_2025, Dec30_2025, Jan02_2026 }

    // The saved account history may cross a verified roll only between flat sessions.
    public static class SimSchedule
    {
        public static string Contract(DateTime date){
            if(date.Date>=new DateTime(2026,12,14) && date.Date<new DateTime(2027,3,15))return "03-27";
            if(date.Date>=new DateTime(2027,3,15) && date.Date<new DateTime(2027,6,14))return "06-27";
            return null;
        }
        public static string Block(DateTime date,string expiry){
            date=date.Date;
            string active=Contract(date);
            if(active==null || active!=expiry)return "Check rollover and calendar. Expected "+(active??"a reviewed expiry");
            if(date.DayOfWeek==DayOfWeek.Saturday || date.DayOfWeek==DayOfWeek.Sunday)return "Weekend";
            // Conservative exclusions for the current pair, independent of template updates.
            if(expiry!="03-27")return "Review holiday exclusions for next pair";
            if(date==new DateTime(2026,12,24) || date==new DateTime(2026,12,25) ||
               date==new DateTime(2026,12,31) || date==new DateTime(2027,1,1) ||
               date==new DateTime(2027,1,18) || date==new DateTime(2027,2,15))return "Holiday exclusion";
            return null;
        }
        public static bool CanRoll(string previous,DateTime from,string next,DateTime to){
            return from.Date<to.Date && previous=="03-27" && next=="06-27" && Contract(from)==previous && Contract(to)==next;
        }
    }

    // Virtual budgets for an isolated run or linked Playback101 study. Never authorizes a broker account.
    // EL-F150. Independent Playback101 study. No account service or withdrawal API.
    internal sealed class Funded150
    {
        internal double Balance, Peak, Cycle;
        internal int Good, Paid, Gross;
        internal double Floor { get { return Paid>0?100:Math.Min(100,Peak-4500); } }
        internal static int Quantity(double room){return room>0 && !double.IsInfinity(room)?(room<2250?1:4):0;}
        internal static int Target(string key,int risk){
            int tenths;
            switch(key){
                case "H":tenths=15;break;
                case "COpen":tenths=17;break;
                case "CMid":tenths=16;break;
                case "D":tenths=11;break;
                case "E":tenths=25;break;
                default:throw new InvalidDataException("Unknown setup");
            }
            return checked((risk*tenths+9)/10);
        }
        // Balance is realised net after prior gross deductions, relative to $150k.
        internal int Settle(double daily){
            if(Paid>=5 || double.IsNaN(daily) || double.IsInfinity(daily) || Balance+daily<=Floor)
                throw new InvalidDataException("Invalid or terminal funded session");
            Balance+=daily;Cycle+=daily;
            if(daily>=250)Good++;
            Peak=Math.Max(Peak,Balance);
            if(Good<5 || Cycle<=0)return 0;
            int available=(int)Math.Floor(Math.Min(3000,Math.Min(Balance/2,Balance-2100)));
            if(available<500)return 0;
            int amount=Paid==0?500:available;
            Paid++;Gross+=amount;Balance-=amount;Cycle=0;Good=0;
            return amount;
        }

        static readonly CultureInfo Inv=CultureInfo.InvariantCulture;
        string folder,header,pending;
        internal DateTime Next;
        internal bool Complete {get{return Paid==5 || Next>AnnualPlayback.Last;}}
        internal void Load(string root,string id,int first,string expiry){
            if(string.IsNullOrEmpty(id)||!System.Text.RegularExpressions.Regex.IsMatch(id,@"\A[A-Za-z0-9_-]{1,32}\z"))
                throw new InvalidDataException("Give the funded replay a unique ID (1-32 letters, digits, - or _)");
            Next=DateTime.ParseExact(first.ToString(Inv),"yyyyMMdd",Inv);
            if(AnnualPlayback.Contract(Next)==null)throw new InvalidDataException("Start on a recorded paired session");
            folder=Path.Combine(root,"Funded150","run-"+id);
            header="ELF150-1|"+id+"|"+first.ToString(Inv)+"|";
            pending=Path.Combine(folder,"active.pending");
            Directory.CreateDirectory(folder);
            if(File.Exists(pending))throw new InvalidDataException("Incomplete funded day. Preserve this run for review. Use a fresh ID to replay.");
            string[] files=Directory.GetFiles(folder,"*.state");Array.Sort(files,StringComparer.Ordinal);
            foreach(string file in files){
                if(Complete || file!=StatePath())throw new InvalidDataException("Out of sequence funded checkpoint");
                string[] row=File.ReadAllText(file).Split('|');
                if(row.Length!=6 || row[5]!=AccountLedger.Digest(string.Join("|",row,0,5)))
                    throw new InvalidDataException("Invalid funded resume data");
                double daily=double.Parse(row[4],Inv);
                if(Record(daily)!=File.ReadAllText(file))throw new InvalidDataException("Wrong run, start date or funded session");
                Settle(daily);Next=AnnualPlayback.Following(Next);
            }
            if(Complete)throw new InvalidDataException("Funded run complete");
            if(AnnualPlayback.Contract(Next)!=expiry)throw new InvalidDataException("Next session needs MNQ "+AnnualPlayback.Contract(Next));
        }
        string StatePath(){return Path.Combine(folder,Next.ToString("yyyyMMdd",Inv)+".state");}
        string Record(double daily){
            string data=header+Next.ToString("yyyyMMdd",Inv)+"|"+daily.ToString("R",Inv);
            return data+"|"+AccountLedger.Digest(data);
        }
        internal void StartDay(DateTime date){
            if(Complete || Next!=date.Date)throw new InvalidDataException("Unexpected funded session");
            using(var f=new FileStream(pending,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                f.WriteByte(1);f.Flush(true);
            }
        }
        internal int Commit(DateTime date,double daily){
            if(date!=Next || !File.Exists(pending))throw new InvalidDataException("Missing open session marker");
            int amount=Settle(daily);
            byte[] bytes=System.Text.Encoding.UTF8.GetBytes(Record(daily));
            using(var f=new FileStream(pending,FileMode.Truncate,FileAccess.Write,FileShare.None)){
                f.Write(bytes,0,bytes.Length);f.Flush(true);
            }
            File.Move(pending,StatePath());
            Next=AnnualPlayback.Following(Next);
            return amount;
        }
    }

    public sealed class SessionPolicy
    {
        public readonly AccountPlan Plan;
        public readonly AccountPhase Phase;
        public bool Dynamic {get{return Plan==AccountPlan.Custom200Funded150Playback;}}
        public bool Funded { get { return Phase==AccountPhase.Funded; } }
        public bool HasDailyLimit { get { return Plan==AccountPlan.LucidFlex50KDaily1200; } }
        public const int DailyLimit=1200;
        public bool Valid {
            get { return Enum.IsDefined(typeof(AccountPlan),Plan) && Enum.IsDefined(typeof(AccountPhase),Phase); }
        }
        public SessionPolicy(AccountPlan plan,AccountPhase phase){Plan=plan;Phase=phase;}

        public string BlockReason(double room,double today,int qty,int riskTicks,bool confirmed=false){
            if(!Valid || qty<1 || (Dynamic?(!Funded || qty!=Funded150.Quantity(room)):qty>(Funded?1:2)) || riskTicks<=0 ||
               !(room>0) || double.IsInfinity(room) || double.IsNaN(today) || double.IsInfinity(today))
                return "Invalid budget or sizing";
            if(Plan==AccountPlan.V6Research)return null;
            // MNQ stop plus two adverse ticks and $2 round trip per contract.
            // Reject touches. This cannot bound gaps, latency, or actual slippage.
            double cost=qty*(.50*(riskTicks+2.0)+2);
            if(cost>=room)return confirmed?"Projected stop reaches confirmed loss floor":"Projected stop reaches virtual loss floor";
            if(HasDailyLimit && today-cost<=-DailyLimit)return "Projected stop reaches daily limit";
            return null;
        }
        public bool Qualified(double net,double bestDay){
            return Plan!=AccountPlan.V6Research && !Funded && net>=3000 && bestDay<=.40*net;
        }
    }

    // Read-only account risk. One exclusive writer per account across charts and expiries.
    // Broker-confirmed opening balance and MLL are authoritative. An intraday high
    // (including the strategy's 16:00 exit) is never a closing balance.
    public sealed class AccountLedger : IDisposable
    {
        static readonly CultureInfo Inv=CultureInfo.InvariantCulture;
        readonly FileStream lease;
        readonly string path, binding;
        readonly SessionPolicy policy;
        public readonly DateTime Session;
        public readonly decimal Opening, Floor;
        public decimal Equity {get;private set;}
        public decimal Low {get;private set;}
        public decimal Cash {get;private set;}
        public decimal Room {get{return Equity-Floor;}}
        public decimal Today {get{return Equity-Opening;}}
        public string LockReason {
            get {
                if(Low<=Floor)return "Loss floor touched";
                if(policy.HasDailyLimit && Low<=Opening-SessionPolicy.DailyLimit)return "Daily limit touched";
                return null;
            }
        }
        public static DateTime TradingDate(DateTime et){
            return et.Hour>=18 ? et.Date.AddDays(1) : et.Date;
        }
        internal static string Digest(string value){
            using(var sha=System.Security.Cryptography.SHA256.Create())
                return BitConverter.ToString(sha.ComputeHash(System.Text.Encoding.UTF8.GetBytes(value))).Replace("-","");
        }
        public static decimal Dollars(double value){
            if(!(value>0) || double.IsInfinity(value) || value>10000000)
                throw new InvalidDataException("Missing or invalid USD balance");
            decimal amount=decimal.Round((decimal)value,2,MidpointRounding.AwayFromZero);
            if(amount<=0)throw new InvalidDataException("Missing or invalid USD balance");
            return amount;
        }
        static decimal ReadMoney(string s){
            decimal n=decimal.Parse(s,NumberStyles.AllowDecimalPoint,Inv);
            if(n<=0 || n>10000000 || decimal.Round(n,2)!=n)throw new InvalidDataException("Invalid account state amount");
            return n;
        }
        static decimal MinimumFloor(decimal opening){return Math.Min(50100m,Math.Max(48000m,opening-2000m));}
        static void Validate(decimal opening,decimal floor){
            if(floor<MinimumFloor(opening) || floor>50100m || opening<=floor)
                throw new InvalidDataException("Check confirmed opening balance and loss floor");
        }
        public AccountLedger(string root,string account,string connection,SessionPolicy plan,DateTime session,
            double opening,double floor,double cash,double equity,bool initialize){
            if(!plan.Valid || plan.Dynamic || plan.Plan==AccountPlan.V6Research || string.IsNullOrWhiteSpace(account) ||
                string.IsNullOrWhiteSpace(connection))throw new InvalidDataException("Invalid monitor identity");
            policy=plan;Session=session.Date;Opening=Dollars(opening);Floor=Dollars(floor);
            Validate(Opening,Floor);
            if((decimal)opening!=Opening || (decimal)floor!=Floor)
                throw new InvalidDataException("Enter exact confirmed USD amounts in cents");
            Cash=Dollars(cash);Equity=Dollars(equity);
            if(Cash!=Equity)throw new InvalidDataException("Flat cash and net liquidation disagree");
            Low=Math.Min(Opening,Equity);
            string id=Digest(account);
            binding="EL08B1|"+id+"|"+Digest(connection)+"|"+plan.Plan+"|"+plan.Phase;
            string folder=Path.Combine(root,"AccountRisk");
            Directory.CreateDirectory(folder);
            path=Path.Combine(folder,id+".state");
            lease=new FileStream(path+".lock",FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None);
            try{
                if(File.Exists(path+".pending"))throw new InvalidDataException("Interrupted save. Reconcile account state");
                if(!File.Exists(path)){
                    if(!initialize || lease.Length!=0)throw new InvalidDataException("Missing state. Verify account before first initialization");
                    if(Cash!=Opening)throw new InvalidDataException("Initialize before activity with confirmed opening cash");
                    lease.WriteByte(1);lease.Flush(true);
                }else{
                    string[] row=File.ReadAllText(path).Split('|');
                    if(row.Length!=12 || string.Join("|",row,0,5)!=binding ||
                        Digest(string.Join("|",row,0,11))!=row[11])
                        throw new InvalidDataException("Damaged state or connection, profile or phase mismatch");
                    DateTime previous=DateTime.ParseExact(row[5],"yyyyMMdd",Inv);
                    decimal priorOpen=ReadMoney(row[6]),priorFloor=ReadMoney(row[7]);
                    decimal priorCash=ReadMoney(row[8]),priorEquity=ReadMoney(row[9]),priorLow=ReadMoney(row[10]);
                    Validate(priorOpen,priorFloor);
                    if(priorLow>Math.Min(priorOpen,priorEquity) || previous>Session || Floor<priorFloor)
                        throw new InvalidDataException("Inconsistent history, earlier date or lower floor");
                    if(priorLow<=priorFloor)throw new InvalidDataException("Loss floor touched. Verify account with provider");
                    if(previous==Session){
                        if(Opening!=priorOpen || Floor!=priorFloor || Cash!=priorCash || Equity!=priorEquity)
                            throw new InvalidDataException("Same-session balance or limits changed offline. Reconcile before continuing");
                        Low=priorLow;
                    }else if(Cash!=Opening)
                        throw new InvalidDataException("New session requires confirmed opening cash before activity");
                }
                Save();
            }catch{Dispose();throw;}
        }
        void Save(){
            string line=string.Format(Inv,"{0}|{1:yyyyMMdd}|{2:F2}|{3:F2}|{4:F2}|{5:F2}|{6:F2}",
                binding,Session,Opening,Floor,Cash,Equity,Low);
            byte[] bytes=System.Text.Encoding.UTF8.GetBytes(line+"|"+Digest(line));
            string temp=path+".pending";
            using(var f=new FileStream(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                f.Write(bytes,0,bytes.Length);f.Flush(true);
            }
            if(File.Exists(path))File.Replace(temp,path,null);
            else File.Move(temp,path);
        }
        public bool Sample(double cash,double equity){
            decimal c=Dollars(cash),e=Dollars(equity);
            if(c==Cash && e==Equity)return false;
            decimal oldLow=Low,oldCash=Cash;
            Cash=c;Equity=e;Low=Math.Min(Low,e);
            // Persist every new low and settled balance. Never do file I/O per market tick.
            if(Low<oldLow || Cash!=oldCash || Cash==Equity)Save();
            return true;
        }
        public string Summary(){
            return string.Format(Inv,"cash={0:F2} equity={1:F2} opening={2:F2} floor={3:F2} room={4:F2} today={5:F2} low={6:F2} dailyRoom={7} status={8}",
                Cash,Equity,Opening,Floor,Room,Today,Low,
                policy.HasDailyLimit?(SessionPolicy.DailyLimit+Today).ToString("F2",Inv):"off",LockReason??"observing");
        }
        public void Dispose(){lease.Dispose();}
    }

    // Use the order object for identity. Native order IDs can change. Only snapshots
    // from OnOrderUpdate count as acknowledgements, including Accepted-only stops.
    internal sealed class BracketBook
    {
        sealed class Leg {
            public Order Order;
            public string Group;
            public bool Stop, Active, Terminal;
            public int Remaining, Basis;
        }
        readonly List<Leg> legs=new List<Leg>();
        readonly List<int> lots=new List<int>();
        readonly int side, risk, target;
        public BracketBook(int direction,int riskTicks,int targetTicks){
            side=direction;risk=riskTicks;target=targetTicks;
        }
        static int Ticks(double price){
            if(!(price>0) || price*4!=Math.Round(price*4))throw new InvalidDataException("Invalid MNQ price");
            return checked((int)(price*4));
        }
        public void Enter(double price,int qty){
            for(int i=0;i<qty;i++)lots.Add(Ticks(price));
        }
        public void Exit(Order order,int qty){
            Leg leg=legs.Find(x=>x.Order==order);
            if(leg==null)throw new InvalidDataException("Unrecognized bracket execution");
            for(int i=0;i<qty;i++)if(!lots.Remove(leg.Basis))
                throw new InvalidDataException("Exit has no matching entry lot");
        }
        public void Update(Order order,OrderState state,int quantity,int filled,double limit,double stop){
            if(order.OrderAction!=(side>0?OrderAction.Sell:OrderAction.BuyToCover))
                throw new InvalidDataException("Wrong protective order side");
            var leg=legs.Find(x=>x.Order==order);
            if(leg==null){leg=new Leg{Order=order};legs.Add(leg);}
            bool terminal=state==OrderState.Filled || state==OrderState.Cancelled;
            if(leg.Terminal && !terminal)throw new InvalidDataException("Terminal bracket became active");
            leg.Terminal=terminal;
            leg.Active=state==OrderState.Accepted || state==OrderState.Working || state==OrderState.PartFilled;
            if(!leg.Active)return;
            if(quantity<=filled || filled<0 || (stop>0)==(limit>0))
                throw new InvalidDataException("Invalid protective quantity or price");
            if(order.OrderType!=(stop>0?OrderType.StopMarket:OrderType.Limit))
                throw new InvalidDataException("Unexpected protective order type");
            leg.Group=order.Oco;
            leg.Stop=stop>0;
            leg.Basis=leg.Stop?Ticks(stop)+side*risk:Ticks(limit)-side*target;
            leg.Remaining=quantity-filled;
        }
        public bool Settled {
            get {return !legs.Exists(x=>!x.Terminal);}
        }
        public bool Covered(int open){
            if(open<=0 || lots.Count!=open)return false;
            // Playback may hold up to four contracts. Match one stop and one target per
            // OCO group, at the correct offsets from the actual partial fills.
            int matched=0,mask=0;
            foreach(var leg in legs){
                if(leg.Terminal)continue;
                if(!leg.Active || string.IsNullOrWhiteSpace(leg.Group))return false;
                int peers=0;
                foreach(var other in legs){
                    if(other==leg || other.Terminal || other.Group!=leg.Group)continue;
                    if(!other.Active || other.Stop==leg.Stop || other.Basis!=leg.Basis ||
                        other.Remaining!=leg.Remaining)return false;
                    peers++;
                }
                if(peers!=1)return false;
                if(!leg.Stop)continue;
                int needed=leg.Remaining;
                for(int i=0;i<lots.Count && needed>0;i++){
                    if((mask&(1<<i))!=0 || lots[i]!=leg.Basis)continue;
                    mask|=1<<i;matched++;needed--;
                }
                if(needed!=0)return false;
            }
            return matched==open;
        }
    }

    // Only the two native simulators can acquire a writer. The marker is durable
    // before submission. A crash, forced disable or failure requires reconciliation.
    internal sealed class SimulationLease : IDisposable
    {
        readonly FileStream handle;
        readonly string marker;
        public readonly string StopPath;
        public bool Pending {get;private set;}
        public SimulationLease(string dir,string account){
            if(account!="Sim101" && account!="Playback101")throw new InvalidOperationException("Simulator required");
            string root=Path.Combine(dir,"Safety");
            Directory.CreateDirectory(root);
            string prefix=Path.Combine(root,account);
            marker=prefix+".pending";
            StopPath=prefix+".stop";
            handle=new FileStream(prefix+".lock",FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None);
            try{
                if(File.Exists(marker))throw new InvalidOperationException("Unresolved entry. Reconcile positions and orders before archiving "+marker);
                CheckStop();
            }catch{Dispose();throw;}
        }
        public bool HasSession {get{return handle.Length>0;}}
        public void MarkSession(){
            if(!HasSession){handle.WriteByte(1);handle.Flush(true);}
        }
        public void CheckStop(){
            if(File.Exists(StopPath))throw new InvalidOperationException("Emergency stop requested");
        }
        public void Begin(string detail){
            CheckStop();
            byte[] data=System.Text.Encoding.UTF8.GetBytes(detail);
            using(var f=new FileStream(marker,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                f.Write(data,0,data.Length);f.Flush(true);
            }
            Pending=true;
        }
        public void ConfirmFlat(){
            if(!Pending)return;
            File.Delete(marker);Pending=false;
        }
        public void Dispose(){handle.Dispose();}
    }

    // Strict studies reject every checkpoint carrying a data-quality exception.
    // These dates describe the recorded V6 sample, not a general holiday calendar.
    public sealed class AnnualPlayback : IDisposable
    {
        public static readonly DateTime First=new DateTime(2025,12,30);
        public static readonly DateTime Last=new DateTime(2026,12,23);
        public DateTime Next { get; private set; }
        public double Net { get; private set; }
        public double HighClose { get; private set; }
        public double HighDay { get; private set; }
        public bool Passed { get; private set; }
        readonly string folder;
        readonly string profile;
        readonly FileStream lease;
        static readonly CultureInfo inv=CultureInfo.InvariantCulture;

        public static string Contract(DateTime day){
            if(day<First || day>Last || day.DayOfWeek==DayOfWeek.Saturday || day.DayOfWeek==DayOfWeek.Sunday)return null;
            int stamp=day.Year*10000+day.Month*100+day.Day;
            switch(stamp){
                case 20260101: case 20260119: case 20260216: case 20260403: case 20260525:
                case 20260619: case 20260703: case 20260907: case 20261126: case 20261127:return null;
            }
            if(stamp<20260316)return "03-26";
            if(stamp<20260615)return "06-26";
            if(stamp<20260914)return "09-26";
            return stamp<20261214?"12-26":"03-27";
        }
        public static DateTime Following(DateTime date){
            do{date=date.AddDays(1);}while(date<=Last && Contract(date)==null);
            return date;
        }
        string FileFor(DateTime date){return Path.Combine(folder,date.ToString("yyyyMMdd",inv)+".state");}
        static bool Amount(double value){return !double.IsInfinity(value) && !double.IsNaN(value);}
        static void Validate(double net,double peak,double best){
            if(!Amount(net) || !Amount(peak) || !Amount(best) || peak<Math.Max(0,net) || best<0 ||
                net<=global::Ninjex.EdgeLab.V6.Rules.Floor(peak))throw new InvalidDataException("Invalid playback equity");
        }
        readonly bool allowGaps;
        readonly bool canPark;
        public int CleanDays {get;private set;}
        public int ShortDays {get;private set;}
        public int ParkedDays {get;private set;}
        public int SkippedDays {get;private set;}
        public int IncompleteDays {get{return ShortDays+ParkedDays+SkippedDays;}}
        public string Coverage {get{return "clean="+CleanDays+" short="+ShortDays+" parked="+ParkedDays+
            " skipped="+SkippedDays+(IncompleteDays==0?"":" provisional=True");}}
        void CheckQuality(string quality){
            if(quality=="")return;
            if(!allowGaps)throw new InvalidDataException("Study contains incomplete data. Strict mode cannot resume it");
            if(quality=="Incomplete")return; // Includes pre-8E short gaps.
            if(quality!="Parked" && quality!="Skipped")throw new InvalidDataException("Unknown playback quality");
            if(!canPark)throw new InvalidDataException("Study requires annual incomplete-day recovery");
        }
        void Count(string quality){
            if(quality=="")CleanDays++;
            else if(quality=="Incomplete")ShortDays++;
            else if(quality=="Parked")ParkedDays++;
            else SkippedDays++;
        }
        public AnnualPlayback(string root,string id,AccountPlan plan,string expiry,ReplayStart start,bool allowGaps=false,bool automatic=false,string blueprintPin="",bool recoverDays=false){
            this.allowGaps=allowGaps;
            canPark=allowGaps && automatic && recoverDays;
            // Require an explicit boundary. Never infer a later start from missing ticks or files.
            switch(start){
                case ReplayStart.Dec30_2025: Next=First;break;
                case ReplayStart.Dec31_2025: Next=new DateTime(2025,12,31);break;
                case ReplayStart.Jan02_2026: Next=new DateTime(2026,1,2);break;
                default:throw new ArgumentException("Unknown annual start");
            }
            if(string.IsNullOrEmpty(id) || id.Length>32)throw new ArgumentException("Use a 1-32 character annual ID");
            foreach(char c in id)if(!((c>='A' && c<='Z') || (c>='a' && c<='z') ||
                (c>='0' && c<='9') || c=='-' || c=='_'))throw new ArgumentException("Annual ID uses letters, digits, _ or - only");
            // Keep the original December 30 checkpoint format for pre-existing studies.
            profile="EL08A1|"+plan+"|Evaluation|"+(Next==First?"":Next.ToString("yyyyMMdd",inv)+"|");
            if(blueprintPin.Length>0)profile+="ELBP1|"+blueprintPin+"|";
            folder=Path.Combine(root,"Annual","run-"+id);
            Directory.CreateDirectory(folder);
            lease=new FileStream(Path.Combine(folder,"run.lock"),FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None);
            try{
                var files=Directory.GetFiles(folder,"*.state");
                // Bind even a replay that stops before the first checkpoint.
                // The existing run lock protects this metadata as well.
                string pinFile=Path.Combine(folder,"blueprint.pin");
                string expected=blueprintPin.Length==0?V6Blueprint.BuiltIn:blueprintPin;
                if(File.Exists(pinFile)){
                    if(File.ReadAllText(pinFile)!=expected)
                        throw new InvalidDataException("Blueprint mismatch. Use a new annual replay ID.");
                }else if(files.Length!=0){
                    if(blueprintPin.Length!=0)
                        throw new InvalidDataException("No matching blueprint pin. Use a new annual replay ID.");
                }else{
                    using(var pin=new FileStream(pinFile,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                        var bytes=System.Text.Encoding.UTF8.GetBytes(expected);
                        pin.Write(bytes,0,bytes.Length);
                        pin.Flush(true);
                    }
                }
                Array.Sort(files,StringComparer.Ordinal);
                if(files.Length>0 && !string.Equals(files[0],FileFor(Next),StringComparison.Ordinal))
                    throw new InvalidDataException("Check First paired session and annual ID. Initial checkpoint does not match.");
                foreach(string file in files){
                    if(Next>Last || !string.Equals(file,FileFor(Next),StringComparison.Ordinal))
                        throw new InvalidDataException("Missing or unexpected playback checkpoint");
                    string line=File.ReadAllText(file);
                    string head=profile+Next.ToString("yyyyMMdd",inv)+"|";
                    if(!line.StartsWith(head,StringComparison.Ordinal))throw new InvalidDataException("Playback profile or date mismatch");
                    string[] values=line.Substring(head.Length).Split('|');
                    if(values.Length!=4 && (values.Length!=5 || values[4].Length==0))
                        throw new InvalidDataException("Invalid playback checkpoint");
                    string quality=values.Length==5?values[4]:"";
                    CheckQuality(quality);
                    double net=double.Parse(values[0],NumberStyles.Float,inv);
                    double peak=double.Parse(values[1],NumberStyles.Float,inv);
                    double best=double.Parse(values[2],NumberStyles.Float,inv);
                    bool passed=bool.Parse(values[3]);
                    Validate(net,peak,best);
                    if((quality=="Skipped" && net!=Net) || peak!=Math.Max(HighClose,net) || best!=Math.Max(HighDay,net-Net) ||
                       passed!=(Passed || (net>=3000 && best<=.40*net)))
                        throw new InvalidDataException("Inconsistent playback checkpoint");
                    Count(quality);
                    Net=net;HighClose=peak;HighDay=best;Passed=passed;
                    Next=Following(Next);
                }
                if(Next>Last)throw new InvalidOperationException("Annual playback already completed");
                if(!automatic && Contract(Next)!=expiry)throw new InvalidOperationException("Next session "+Next.ToString("yyyy-MM-dd",inv)+" needs MNQ "+Contract(Next));
            }catch{lease.Dispose();throw;}
        }
        public void Record(DateTime date,double net,double peak,double best,bool passed,bool incomplete=false){
            Record(date,net,peak,best,passed,incomplete?"Incomplete":"");
        }
        public void Record(DateTime date,double net,double peak,double best,bool passed,string quality){
            CheckQuality(quality);
            if(quality=="Skipped" && (net!=Net || peak!=HighClose || best!=HighDay || passed!=Passed))
                throw new InvalidDataException("An absent session cannot change equity or qualification");
            if(date!=Next || date>Last)throw new InvalidOperationException("Unexpected playback date");
            Validate(net,peak,best);
            string path=FileFor(date);
            string temp=path+"."+Guid.NewGuid().ToString("N")+".tmp";
            File.WriteAllText(temp,profile+date.ToString("yyyyMMdd",inv)+"|"+
                net.ToString("R",inv)+"|"+peak.ToString("R",inv)+"|"+best.ToString("R",inv)+"|"+passed+(quality==""?"":"|"+quality));
            File.Move(temp,path); // never overwrite a completed session
            Count(quality);
            Net=net;HighClose=peak;HighDay=best;Passed=passed;
            Next=Following(date);
        }
        public void Dispose(){lease.Dispose();}
    }
}
namespace NinjaTrader.NinjaScript.Strategies
{
    public class NinjexSwingVwapPortfolio : Strategy
    {
        // NinjaTrader needs fixed subscriptions in Configure. The annual variant
        // only changes the selected indices, never the chart or its subscriptions.
        static readonly string[] Pairs={"03-26","06-26","09-26","12-26","03-27"};
        protected virtual bool AutomaticPlayback { get { return false; } }
        // FirstPair belongs to the fixed strategy type, never to runtime settings.
        // A resumed instance subscribes only to its starting window and later pairs.
        protected virtual int FirstPair { get { return 0; } }
        static string AnnualName(int pair){
            return "NinjexSwingVwapPortfolioAnnual"+(pair==0?"":Pairs[pair].Replace("-",""));
        }
        int executionIndex;
        int signalIndex { get { return executionIndex+1; } }
        protected virtual string Expiry { get { return AutomaticPlayback?Pairs[FirstPair+executionIndex/2]:"03-27"; } }
        protected virtual void AddSignalSeries(){AddDataSeries("NQ 03-27",BarsPeriodType.Minute,5);}
        bool HistoricalPair { get { return AutomaticPlayback || Expiry!="03-27"; } }
        string logDirectory;
        bool finished,rotateLog;
        bool keepTrading;
        string studyId;
        global::Ninjex.EdgeLab.Deployment.ReplayStart studyStart;
        global::Ninjex.EdgeLab.Deployment.AnnualPlayback annual;
        int mnqMinute=-1,missingMNQ;
        bool allowStudyGaps,recoverDays,dataParked,absentDay,observedWarmup;
        protected virtual bool RecoverDaysSetting {get{return false;}}
        string Build {get{return dynamic150?"EL-F150.1":AutomaticPlayback?"EL-08C.8F":simClock?"EL-08C.8G":"EL-08C.8C";}}
        [NinjaScriptProperty]
        [Display(Name="Continue through short gaps (incomplete results)", GroupName="Playback101 study", Order=4)]
        public bool AllowStudyGaps {get;set;}
        DateTime checkedDate;
        bool eligibleDate;

        [NinjaScriptProperty]
        [System.ComponentModel.TypeConverter(typeof(global::Ninjex.EdgeLab.Deployment.BlueprintConverter))]
        [Display(Name="Blueprint",GroupName="EdgeLab blueprint",Order=1,
            Description="Local research files for Playback101 or Observe Only. Use a new annual replay ID when switching.")]
        public string Blueprint {get;set;}

        global::Ninjex.EdgeLab.Deployment.V6Blueprint snapshot;
        string Models {get{return snapshot==null?"|H|COpen|D|E|CMid|":snapshot.Models;}}
        int WaitSeconds {get{return snapshot==null?10:snapshot.Delay;}}
        string Selection {get{return snapshot==null?global::Ninjex.EdgeLab.Deployment.V6Blueprint.BuiltIn:snapshot.Selection;}}
        void VerifyBlueprint(){
            if(Blueprint!=Selection)throw new InvalidOperationException("Blueprint selection changed. Restart with the intended template.");
            if(snapshot!=null){
                if(Mode!=global::Ninjex.EdgeLab.Deployment.ExecutionRoute.Playback101 &&
                   Mode!=global::Ninjex.EdgeLab.Deployment.ExecutionRoute.ObserveOnly)
                    throw new InvalidOperationException("Research blueprints require Playback101 or Observe Only.");
                // Verify the pin from the template, never replace the running snapshot.
                global::Ninjex.EdgeLab.Deployment.BlueprintCatalog.Resolve(Selection);
            }
        }
        [NinjaScriptProperty]
        [Display(Name="Funded 150K run ID",GroupName="Custom 200 · Playback101 only",Order=1)]
        public string FundedRunId {get;set;}
        [NinjaScriptProperty]
        [Display(Name="First funded date ET (YYYYMMDD)",GroupName="Custom 200 · Playback101 only",Order=2)]
        public int FundedFirstDate {get;set;}

        global::Ninjex.EdgeLab.Deployment.Funded150 fund;
        bool dynamic150 {get{return policy!=null && policy.Dynamic;}}
        string fundedId;
        int fundedFirst;
        bool usedShort,usedLong;
        int nextMemory;
        void SampleMemory(DateTime time){
            try{
                using(var p=System.Diagnostics.Process.GetCurrentProcess()){
                    Log(time,"Memory","processMB="+(p.WorkingSet64/1048576)+" privateMB="+(p.PrivateMemorySize64/1048576)+
                        " managedMB="+(GC.GetTotalMemory(false)/1048576)+" series="+BarsArray.Length+
                        " executions="+executions.Count+" entries="+submitted.Count);
                }
            }catch(Exception){ /* Diagnostics must never affect order handling. */ }
        }
        void FundedClose(DateTime t){
            if(!armed || !AccountFlat() || !Flat() || lease.Pending || engine.Gap || missingMNQ!=0 ||
               activeMinute!=539 || mnqMinute!=539 || minutesCaptured!=540 || day!=t.Date)
                throw new InvalidDataException("Funded close needs both full feeds and reconciled flat simulator");
            double daily=net-starting;
            int gross=fund.Commit(day,daily);
            net=fund.Balance;bestClose=fund.Peak;
            string msg=string.Format(inv,"dayNet={0:F2} balance={1:F2} floor={2:F2} room={3:F2} good={4} cycle={5:F2} gross={6} count={7} traderTotal={8:F2}",
                daily,150000+net,150000+fund.Floor,Room(),fund.Good,fund.Cycle,gross,fund.Paid,fund.Gross*.9);
            Log(t,"FundedClose",msg);
            if(gross>0){Log(t,"VirtualPayout",msg);Print(Name+" | SIMULATED payout | "+msg);}
            SampleMemory(t);
            string next=global::Ninjex.EdgeLab.Deployment.AnnualPlayback.Contract(fund.Next);
            finished=fund.Complete || next!=Expiry;
            string status=fund.Complete?"Complete":("Next "+fund.Next.ToString("yyyy-MM-dd",inv)+" MNQ "+next);
            Log(t,"Checkpoint",status);
            if(finished)Print(Name+" | No more entries | "+status+" | "+msg);
        }

        const int Policy=3;
        global::Ninjex.EdgeLab.Deployment.SessionPolicy policy;
        global::Ninjex.EdgeLab.Deployment.ExecutionRoute route;
        NinjaTrader.Cbi.Account boundAccount;
        NinjaTrader.Cbi.Connection boundConnection;
        string boundConnectionName;
        // NT owns connection-loss handling. An unavailable route cannot accept a
        // submission, but is not an execution fault or a reason to close the strategy.
        const string Unavailable="Order route unavailable";
        bool waitingForRoute, staleWarning;
        bool SameConnection(NinjaTrader.Cbi.Connection current){
            if(current==null)return false;
            if(string.IsNullOrWhiteSpace(boundConnectionName))return object.ReferenceEquals(current,boundConnection);
            return current.Options!=null && current.Options.Name==boundConnectionName;
        }
        double bestDay;
        bool qualified;
        readonly CultureInfo inv=CultureInfo.InvariantCulture;
        SignalEngine engine;
        SignalEngine.Idea pending;
        DateTime day, due, lastNQ, lastMNQ, sentAt, exitAt;
        bool armed, halted, parked, closing, closedDay;
        int requested, received, open, direction;
        double net, bestClose, starting, average;
        string tag;
        StreamWriter writer;
        readonly object safetySync=new object();
        global::Ninjex.EdgeLab.Deployment.SimulationLease lease;
        global::Ninjex.EdgeLab.Deployment.BracketBook book;
        readonly HashSet<string> submitted=new HashSet<string>();
        readonly Dictionary<string,string> executions=new Dictionary<string,string>();
        System.Threading.Timer watchdog;
        int queued;
        DateTime uncovered,settling,lastMark,positionDrift;
        // Multi-day recovery is mandatory on the isolated Sim101 order route.
        // The simulator lease serializes writers across charts and expiries.
        [NinjaScriptProperty]
        [Display(Name="Max losing trades per day (Sim101, 0 = unlimited)", GroupName="EdgeLab deployment", Order=7)]
        public int SimDailyLossCount {get;set;}

        DateTime calendarDate;
        string calendarBlock;
        string CheckCalendar(DateTime date){
            date=date.Date;
            if(calendarDate==date)return calendarBlock;
            string reason=global::Ninjex.EdgeLab.Deployment.SimSchedule.Block(date,Expiry);
            if(reason==null){
                try{
                    // Query once per ET date. Require the whole study window on both templates.
                    DateTime begin=date.AddHours(7);
                    foreach(var series in BarsArray){
                        var hours=new SessionIterator(series);
                        if(!hours.GetNextSession(begin,true) || hours.ActualSessionBegin>begin ||
                           hours.ActualSessionEnd<date.AddHours(16).AddMinutes(5)){
                            reason=series.Instrument.FullName+" closed, shortened or unverified session";
                            break;
                        }
                    }
                }catch(Exception ex){reason="Session hours unavailable - "+ex.Message;}
            }
            calendarDate=date;calendarBlock=reason;
            string status=reason==null?"Eligible calendar, awaiting risk and feed checks":"Entries blocked - "+reason;
            Log(date,"Calendar",status);
            Print(Name+" | Sim101 | NQ / MNQ "+Expiry+" | "+date.ToString("yyyy-MM-dd",inv)+" ET | "+status);
            return reason;
        }
        string recoveryFile, recoveryBinding;
        string SessionBinding(string contract){
            // Preserve the old identity for validated same-day upgrades.
            return global::Ninjex.EdgeLab.Deployment.AccountLedger.Digest(
                "EL08C2|Sim101|"+boundConnectionName+"|"+contract+"|"+policy.Plan+"|"+policy.Phase+"|"+lossCap);
        }
        bool simReady,signalLive;
        int simTrades,simWins,simLosses,lossCap,discardThrough=-1;
        double priorTradeNet;
        readonly HashSet<string> simFills=new HashSet<string>();
        readonly List<string> history=new List<string>();
        static string Fingerprint(string id,string instrument,OrderAction side,double price,int qty){
            if(string.IsNullOrWhiteSpace(id) || string.IsNullOrWhiteSpace(instrument) ||
                !(price>0) || double.IsInfinity(price) || qty<=0)throw new InvalidDataException("Incomplete execution");
            return global::Ninjex.EdgeLab.Deployment.AccountLedger.Digest(
                string.Format(CultureInfo.InvariantCulture,"{0}|{1}|{2}|{3:R}|{4}",id,instrument,side,price,qty));
        }
        void VerifyFills(){
            if(!simClock)return;
            if(boundAccount==null || !object.ReferenceEquals(Account,boundAccount) || Account.Name!="Sim101" ||
                SimDailyLossCount!=lossCap || EasternNow().Date!=day)
                throw new InvalidDataException("Sim101 account, settings or ET date changed");
            var actual=new HashSet<string>();
            var list=boundAccount.Executions;
            if(list==null)throw new InvalidDataException("Executions unavailable");
            lock(list)foreach(var e in list){
                if(e==null || e.Time==DateTime.MinValue)throw new InvalidDataException("Missing execution time");
                DateTime session=global::Ninjex.EdgeLab.Deployment.AccountLedger.TradingDate(e.Time);
                if(session<day)continue;
                if(session!=day || e.Order==null || e.Instrument==null ||
                    !actual.Add(Fingerprint(e.ExecutionId,e.Instrument.FullName,e.Order.OrderAction,e.Price,e.Quantity)))
                    throw new InvalidDataException("Ambiguous simulator execution history");
            }
            if(!simFills.SetEquals(actual))throw new InvalidDataException("Sim101 fills differ from saved session. Reconcile before trading");
        }
        void SaveSession(bool settled){
            if(!simReady)return;
            // Store only completed minutes. Never replay a historical signal as an order.
            string row=string.Format(inv,"{0}|{1:yyyyMMdd}|{2}|{3:R}|{4:R}|{5:R}|{6:R}|{7}|{8}|{9}|{10}|{11}|{12}|{13}|{14}|{15}|{16}|{17}|{18}",
                recoveryBinding,day,settled,net,starting,bestClose,bestDay,parked,qualified,simTrades,simWins,simLosses,
                string.Join(",",submitted),string.Join(",",simFills),string.Join(";",history),activeMinute,mnqMinute,Expiry,closedDay);
            string temp=recoveryFile+".pending";
            byte[] data=System.Text.Encoding.UTF8.GetBytes(row+"|"+global::Ninjex.EdgeLab.Deployment.AccountLedger.Digest(row));
            using(var stream=new FileStream(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                stream.Write(data,0,data.Length);stream.Flush(true);
            }
            if(File.Exists(recoveryFile))File.Replace(temp,recoveryFile,null);
            else File.Move(temp,recoveryFile);
        }
        void BeginSimSession(DateTime t){
            simReady=false;signalLive=false;lossCap=SimDailyLossCount;
            if(lossCap<0 || lease==null || lease.Pending || !AccountFlat() || string.IsNullOrWhiteSpace(boundConnectionName))
                throw new InvalidDataException("Check Sim101 plan, route, pending orders and exposure before recovery");
            recoveryFile=Path.Combine(Path.GetDirectoryName(lease.StopPath),"Sim101.session");
            recoveryBinding=SessionBinding(Expiry);
            simFills.Clear();submitted.Clear();history.Clear();executions.Clear();
            simTrades=simWins=simLosses=0;discardThrough=-1;
            if(File.Exists(recoveryFile+".pending"))throw new InvalidDataException("Interrupted Sim101 session save");
            bool restored=false,carried=false;
            if(File.Exists(recoveryFile)){
                string[] r=File.ReadAllText(recoveryFile).Split('|');
                bool legacy=r.Length==18;
                int end=r.Length-1;
                if((!legacy && r.Length!=20) || global::Ninjex.EdgeLab.Deployment.AccountLedger.Digest(string.Join("|",r,0,end))!=r[end])
                    throw new InvalidDataException("Damaged Sim101 session");
                DateTime saved=DateTime.ParseExact(r[1],"yyyyMMdd",inv);
                if(!bool.Parse(r[2]) || saved>day)throw new InvalidDataException("Unresolved or future Sim101 session");
                string previous=legacy?Expiry:r[17];
                if(r[0]!=SessionBinding(previous))throw new InvalidDataException("Sim101 profile, loss cap or route changed");
                bool complete=!legacy && bool.Parse(r[18]);
                net=double.Parse(r[3],inv);bestClose=double.Parse(r[5],inv);bestDay=double.Parse(r[6],inv);
                qualified=bool.Parse(r[8]);
                if(!(Room()>0) || double.IsInfinity(net) || !(bestClose>=0) || !(bestDay>=0) ||
                    double.IsInfinity(bestClose) || double.IsInfinity(bestDay))
                    throw new InvalidDataException("Invalid Sim101 risk history");
                if(saved<day){
                    if(!complete || bestClose<net)throw new InvalidDataException("Previous Sim101 close unverified. Reconcile before trading");
                    if(previous!=Expiry && !global::Ninjex.EdgeLab.Deployment.SimSchedule.CanRoll(previous,saved,Expiry,day))
                        throw new InvalidDataException("Unverified Sim101 rollover");
                    starting=net;carried=true;
                }else{
                    if(previous!=Expiry || complete)throw new InvalidDataException("Sim101 contract changed or day already closed");
                    starting=double.Parse(r[4],inv);parked=bool.Parse(r[7]);
                    simTrades=int.Parse(r[9],inv);simWins=int.Parse(r[10],inv);simLosses=int.Parse(r[11],inv);
                    if(r[12].Length>0)foreach(string k in r[12].Split(','))submitted.Add(k);
                    if(r[13].Length>0)foreach(string k in r[13].Split(','))simFills.Add(k);
                    if(simTrades<simWins+simLosses || simTrades>submitted.Count || simTrades*2>simFills.Count ||
                        !(Room()>0))throw new InvalidDataException("Inconsistent Sim101 session");
                    if(r[14].Length>0)foreach(string line in r[14].Split(';')){
                        string[] m=line.Split(',');
                        int minute=int.Parse(m[0],inv);
                        if(minute<=activeMinute || minute>=540)throw new InvalidDataException("Invalid recorded minute");
                        engine.Push(minute,int.Parse(m[1],inv),int.Parse(m[2],inv),int.Parse(m[3],inv),
                            long.Parse(m[4],inv),long.Parse(m[5],inv));
                        activeMinute=minute;minutesCaptured++;history.Add(line);
                    }
                    discardThrough=int.Parse(r[15],inv);
                    mnqMinute=int.Parse(r[16],inv);
                    if(Math.Max(discardThrough,mnqMinute)>t.Hour*60+t.Minute-420)throw new InvalidDataException("Sim101 session clock moved backwards");
                    restored=true;
                }
            }else if(lease.HasSession)throw new InvalidDataException("Missing Sim101 session file");
            if(!restored && (t.TimeOfDay>=TimeSpan.FromMinutes(570) || EasternNow()>=day.AddMinutes(570)))
                throw new InvalidDataException("No Sim101 baseline before 09:30 ET. Verify today's trading history");
            VerifyFills();
            if(policy.HasDailyLimit && net-starting<=-global::Ninjex.EdgeLab.Deployment.SessionPolicy.DailyLimit ||
                lossCap>0 && simLosses>=lossCap)parked=true;
            lease.MarkSession();
            simReady=true;
            if(!restored)SaveSession(true);
            string summary=string.Format(inv,"Sim101 trades={0} wins={1} losses={2} today={3:F2} parked={4} fills={5}",
                simTrades,simWins,simLosses,net-starting,parked,simFills.Count);
            string riskStatus=qualified?"Evaluation completed":parked?"Daily lock":"Pending signal, quote and projected stop checks";
            int maximum=qualified || parked?0:Rules.Size(Policy,policy.Funded,Room(),net-starting,1);
            Print(Name+" | Sim101 virtual | "+summary+string.Format(inv,
                " net={0:F2} floor={1:F2} room={2:F2} max MNQ={3} | {4}",net,Rules.Floor(bestClose),Room(),maximum,riskStatus));
            Log(t,restored?"Recovered":carried?"Carry":"Baseline",summary+
                string.Format(inv," floor={0:F2} bestDay={1:F2} qualified={2}",Rules.Floor(bestClose),bestDay,qualified));
            Print(Name+" | "+(restored?"Recovered ":"Baseline ")+summary);
        }

        bool SameExecutionPosition(){
            var owned=Positions[executionIndex];
            var actual=PositionsAccount[executionIndex];
            return owned!=null && actual!=null && owned.MarketPosition==actual.MarketPosition &&
                owned.Quantity==actual.Quantity;
        }
        bool protectedOnce;
        Order entryOrder;
        // Trace messages are diagnostic only. They never clear a pending lease or
        // affect order handling. An ignored stop/target must not identify an entry.
        volatile string ignoredEntry;
        protected override void OnOrderTrace(DateTime timestamp,string message){
            Print(timestamp.ToString("yyyy-MM-dd HH:mm:ss.fff",inv)+" | "+message);
            string signal=tag;
            if(AutomaticPlayback && signal!=null && message!=null &&
                message.IndexOf("ignored",StringComparison.OrdinalIgnoreCase)>=0 &&
                message.IndexOf("SignalName='"+signal+"'",StringComparison.OrdinalIgnoreCase)>=0 &&
                message.IndexOf("FromEntrySignal='"+signal+"'",StringComparison.OrdinalIgnoreCase)<0)
                ignoredEntry=signal;
        }
        bool simClock {get{return route==global::Ninjex.EdgeLab.Deployment.ExecutionRoute.Sim101;}}
        // Playback deadlines advance only on market time, even when paused at Max.
        DateTime SafetyTime(DateTime eventTime){return simClock?EasternNow():eventTime;}
        void ObserveProtection(DateTime now){
            if(open<=0 || closing){uncovered=DateTime.MinValue;return;}
            if(book!=null && book.Covered(open)){
                if(uncovered!=DateTime.MinValue || !protectedOnce)
                    Log(now,"Protected",tag+" qty="+open);
                protectedOnce=true;uncovered=DateTime.MinValue;
            }else if(uncovered==DateTime.MinValue)uncovered=now;
        }
        void Supervise(DateTime now){
            if(!armed || halted || lease==null || !lease.Pending)return;
            // Do not count time offline as an order timeout. Preserve the marker,
            // bracket book and execution identities. Never resubmit an entry.
            var connection=boundAccount.Connection;
            if(connection==null || connection.Status!=ConnectionStatus.Connected ||
                (!simClock && NinjaTrader.Cbi.Connection.PlaybackConnection==null)){
                waitingForRoute=true;return;
            }
            if(waitingForRoute){
                string problem=GateProblem();
                if(problem==Unavailable)return;
                if(problem!=null){Fault(now,problem,false);return;}
                waitingForRoute=false;
                if(requested>0)sentAt=now;
                if(closing)exitAt=now;
                if(uncovered!=DateTime.MinValue)uncovered=now;
                if(settling!=DateTime.MinValue)settling=now;
                positionDrift=DateTime.MinValue;
            }
            if(requested>0 && (now-sentAt).TotalSeconds>=10){
                string status=received>0?"Partial entry fill":entryOrder!=null?"Entry acknowledged without execution":
                    (tag!=null && ignoredEntry==tag)?"Entry ignored by NinjaTrader":"Entry not acknowledged";
                Fault(now,status+" after 10s | "+tag+" MNQ "+Expiry+" | filled="+received+"/"+requested+
                    " | Check NinjaScript Output and reconcile simulator orders and executions.");
                return;
            }
            if(closing && (now-exitAt).TotalSeconds>=10){Fault(now,"Exit timeout");return;}
            if(open>0 && !closing){
                var held=Positions[executionIndex];
                if(!SameExecutionPosition() || held.Quantity!=open ||
                    held.MarketPosition!=(direction>0?MarketPosition.Long:MarketPosition.Short)){
                    if(positionDrift==DateTime.MinValue)positionDrift=now;
                    else if((now-positionDrift).TotalSeconds>=2){
                        Fault(now,"Simulator and strategy exposure disagree. Reconcile manually",false);return;
                    }
                }else positionDrift=DateTime.MinValue;
                if(uncovered!=DateTime.MinValue && (now-uncovered).TotalSeconds>=(protectedOnce?1:3)){
                    Fault(now,"Bracket coverage missing or mismatched qty="+open);return;
                }
                if(simClock && !staleWarning && (now-lastMark).TotalSeconds>=15){
                    staleWarning=true;
                    Log(now,"Warning","No MNQ Last for 15 seconds during exposure");
                    Print(Name+" | No MNQ Last for 15 seconds. Verify simulator exposure and orders.");
                }
            }
            if(open==0 && requested==0 && !closing && received>0){
                if(book.Settled && AccountFlat()){
                    SaveSession(true);
                    lease.ConfirmFlat();
                    Log(now,"Reconciled",tag+" flat with no working orders");
                    return;
                }
                if((now-settling).TotalSeconds>=3)Fault(now,"Exit not reconciled with account or brackets");
            }
        }
        void QueueSafetyCheck(object unused){
            if(System.Threading.Interlocked.Exchange(ref queued,1)!=0)return;
            try{TriggerCustomEvent(SafetyCheck,null);}
            catch(Exception){System.Threading.Interlocked.Exchange(ref queued,0);}
        }
        void SafetyCheck(object unused){
            try{
                lock(safetySync){
                    if(State!=State.Realtime || !armed || halted || lease==null)return;
                    DateTime now=simClock?EasternNow():lastMNQ;
                    try{
                        lease.CheckStop();
                        string problem=GateProblem();
                        if(problem==Unavailable){
                            DropOfflineIdea(now);
                            if(lease.Pending)waitingForRoute=true;
                            return;
                        }
                        if(problem!=null){Fault(now,"Supervisor - "+problem);return;}
                        if(simClock){
                            if(warm!=null && now>=warm.Deadline)BlockWarmup(now,"NQ history timeout");
                            Supervise(now);
                            if(!halted && simReady && !closedDay && now>=day.AddHours(16))
                                FinishSession(now);
                        }
                    }catch(Exception ex){Fault(now,ex.Message);}
                }
            }finally{System.Threading.Interlocked.Exchange(ref queued,0);}
        }


        [NinjaScriptProperty]
        [Display(Name="Execution mode", GroupName="EdgeLab deployment", Order=1)]
        public global::Ninjex.EdgeLab.Deployment.ExecutionRoute Mode {get;set;}

        [NinjaScriptProperty]
        [Display(Name="Account profile", GroupName="EdgeLab deployment", Order=2)]
        public global::Ninjex.EdgeLab.Deployment.AccountPlan Profile {get;set;}

        [NinjaScriptProperty]
        [Display(Name="Account phase", GroupName="EdgeLab deployment", Order=3)]
        public global::Ninjex.EdgeLab.Deployment.AccountPhase Phase {get;set;}

        [NinjaScriptProperty]
        [Display(Name="Expected account (preflight or monitor)", GroupName="EdgeLab deployment", Order=4)]
        public string ExpectedAccount {get;set;}

        [NinjaScriptProperty]
        [Display(Name="Allow Playback101 orders", GroupName="EdgeLab deployment", Order=5)]
        public bool EnablePlaybackOrders {get;set;}

        [NinjaScriptProperty]
        [Display(Name="Allow Sim101 orders", GroupName="EdgeLab deployment", Order=6)]
        public bool EnableSimOrders {get;set;}

        [NinjaScriptProperty]
        [Display(Name="Continue after qualification", GroupName="Playback101 study", Order=1)]
        public bool ContinueEvaluation {get;set;}

        [NinjaScriptProperty]
        [Display(Name="Annual replay ID (blank = independent)", GroupName="Playback101 study", Order=2)]
        public string AnnualReplayId {get;set;}

        [NinjaScriptProperty]
        [Display(Name="First paired session", GroupName="Playback101 study", Order=3)]
        public global::Ninjex.EdgeLab.Deployment.ReplayStart FirstPairedSession {get;set;}

        [NinjaScriptProperty]
        [Display(Name="Confirmed trading date ET (YYYYMMDD)", GroupName="Read-only account monitor", Order=1)]
        public int ConfirmedDate {get;set;}
        [NinjaScriptProperty]
        [Display(Name="Confirmed session opening USD", GroupName="Read-only account monitor", Order=2)]
        public double ConfirmedOpening {get;set;}
        [NinjaScriptProperty]
        [Display(Name="Confirmed loss floor USD", GroupName="Read-only account monitor", Order=3)]
        public double ConfirmedFloor {get;set;}
        [NinjaScriptProperty]
        [Display(Name="Initialize new account history", GroupName="Read-only account monitor", Order=4)]
        public bool InitializeHistory {get;set;}

        readonly object monitorSync=new object();
        global::Ninjex.EdgeLab.Deployment.AccountLedger ledger;
        string monitorAccount,monitorConnection;
        DateTime nextPoll;
        bool monitoring {get{return route==global::Ninjex.EdgeLab.Deployment.ExecutionRoute.AccountMonitor;}}
        internal virtual DateTime EasternNow(){
            return TimeZoneInfo.ConvertTimeFromUtc(DateTime.UtcNow,NinjaTrader.Core.Globals.GeneralOptions.TimeZoneInfo);
        }
        string MonitorProblem(DateTime now){
            if(Mode!=route || HistoricalPair || ContinueEvaluation || !string.IsNullOrEmpty(AnnualReplayId) ||
                EnablePlaybackOrders || EnableSimOrders)return "Use current pair, no study and both permissions off";
            if(!policy.Valid || policy.Plan!=Profile || policy.Phase!=Phase ||
                Profile==global::Ninjex.EdgeLab.Deployment.AccountPlan.V6Research)return "Check LucidFlex profile and phase";
            if(Account==null || !object.ReferenceEquals(Account,boundAccount) || string.IsNullOrWhiteSpace(monitorAccount) ||
                Account.Name!=monitorAccount || ExpectedAccount!=monitorAccount || Account.Name=="Playback101")
                return "Expected account mismatch";
            if(Account.Denomination!=Currency.UsDollar)return "Requires USD account";
            var playback=NinjaTrader.Cbi.Connection.PlaybackConnection;
            var current=Account.Connection;
            if(current==null || current.Status!=ConnectionStatus.Connected)return Unavailable;
            if(!SameConnection(current) || string.IsNullOrWhiteSpace(monitorConnection) ||
                monitorConnection=="Playback" || monitorConnection=="Playback Connection" ||
                object.ReferenceEquals(playback,current) || (playback!=null && playback.Status==ConnectionStatus.Connected))
                return "Disconnect Playback and verify account connection";
            DateTime date=global::Ninjex.EdgeLab.Deployment.AccountLedger.TradingDate(now);
            if(date.DayOfWeek==DayOfWeek.Saturday || date.DayOfWeek==DayOfWeek.Sunday ||
                ConfirmedDate!=date.Year*10000+date.Month*100+date.Day ||
                (ledger!=null && (ledger.Session!=date || (decimal)ConfirmedOpening!=ledger.Opening || (decimal)ConfirmedFloor!=ledger.Floor)))
                return "Confirm current trading date, opening balance and floor";
            return PlatformProblem();
        }
        bool AccountFlat(){
            lock(boundAccount.Positions)foreach(var p in boundAccount.Positions)
                if(p==null || p.MarketPosition!=MarketPosition.Flat || p.Quantity!=0)return false;
            lock(boundAccount.Orders)foreach(var o in boundAccount.Orders)
                if(o==null || (o.OrderState!=OrderState.Filled && o.OrderState!=OrderState.Cancelled &&
                    o.OrderState!=OrderState.Rejected))return false;
            return Flat();
        }
        void StopMonitor(string reason){
            halted=true;pending=null;
            try{Log(EasternNow(),"MonitorBlocked",reason);}catch(Exception){}
            Print(Name+" | EL-08C.8C MONITOR BLOCKED | "+reason+" | NO ORDERS");
        }
        void StartMonitor(string dir){
            lock(monitorSync){
                armed=false;
                try{
                    monitorAccount=ExpectedAccount;
                    monitorConnection=boundConnectionName;
                    DateTime now=EasternNow();
                    string issue=MonitorProblem(now);
                    if(issue!=null){StopMonitor(issue);return;}
                    if(!AccountFlat()){StopMonitor("Account has exposure or working orders");return;}
                    ledger=new global::Ninjex.EdgeLab.Deployment.AccountLedger(dir,monitorAccount,monitorConnection,policy,
                        global::Ninjex.EdgeLab.Deployment.AccountLedger.TradingDate(now),ConfirmedOpening,ConfirmedFloor,
                        boundAccount.Get(AccountItem.CashValue,Currency.UsDollar),
                        boundAccount.Get(AccountItem.NetLiquidation,Currency.UsDollar),InitializeHistory);
                    string status=policy.Plan+" "+policy.Phase+" "+ledger.Summary();
                    Log(now,"MonitorStart",status);
                    Print(Name+" | EL-08C.8C READ ONLY | "+status+" | NO ORDERS");
                }catch(Exception ex){StopMonitor(ex.Message);}
            }
        }
        // Sample the selected account even outside the signal window. The event value
        // preserves transient equity lows which may no longer be observable via Get().
        bool SampleAccount(DateTime now,AccountItem? item,double value){
            string issue=MonitorProblem(now);
            if(issue==Unavailable)return false;
            if(issue!=null){StopMonitor(issue);return false;}
            double cash=item==AccountItem.CashValue?value:boundAccount.Get(AccountItem.CashValue,Currency.UsDollar);
            double equity=item==AccountItem.NetLiquidation?value:boundAccount.Get(AccountItem.NetLiquidation,Currency.UsDollar);
            string before=ledger.LockReason;
            if(!ledger.Sample(cash,equity))return true;
            Log(now,"Account",ledger.Summary());
            if(before!=ledger.LockReason || cash==equity)Print(Name+" | READ ONLY | "+ledger.Summary());
            return true;
        }
        protected override void OnAccountItemUpdate(Account account,AccountItem accountItem,double value){
            if(!monitoring || (accountItem!=AccountItem.NetLiquidation && accountItem!=AccountItem.CashValue))return;
            lock(monitorSync){
                if(State!=State.Realtime || halted || ledger==null || !object.ReferenceEquals(account,boundAccount))return;
                try{SampleAccount(EasternNow(),accountItem,value);}catch(Exception ex){StopMonitor(ex.Message);}
            }
        }
        void PreviewAccount(DateTime t,string key,int risk,int target,int side){
            DateTime now=EasternNow();
            if(!SampleAccount(now,null,0)){
                if(!halted)Log(t,"AccountSkip",key+" "+Unavailable);
                return;
            }
            string problem=ledger.LockReason;
            if(t.Date!=ledger.Session || Math.Abs((t-now).TotalSeconds)>5)problem="Stale market time";
            else if(!AccountFlat() || ledger.Cash!=ledger.Equity)problem="Account exposure, orders or unsettled balance";
            int qty=Rules.Size(Policy,policy.Funded,(double)ledger.Room,(double)ledger.Today,.5*(risk+2)+2);
            problem=problem??policy.BlockReason((double)ledger.Room,(double)ledger.Today,qty,risk,true);
            Log(t,problem==null?"AccountPreview":"AccountSkip",key+" qty="+qty+" riskTicks="+risk+" targetTicks="+target+
                " side="+side+" "+(problem??"NO ORDERS")+" "+ledger.Summary());
        }

        // The native strategy Account selector is the sole routing authority.
        // A string is never resolved into an account or used to redirect an order.
        string GateProblem(){
            if(State!=State.Realtime)return "Strategy is not realtime";
            if(policy==null || !policy.Valid)return "Invalid account profile or phase";
            if(dynamic150 && (route!=global::Ninjex.EdgeLab.Deployment.ExecutionRoute.Playback101 || !policy.Funded ||
               AutomaticPlayback || studyId.Length!=0 || keepTrading || snapshot!=null || Blueprint!=Selection ||
               fundedId!=FundedRunId || fundedFirst!=FundedFirstDate || allowStudyGaps || EnableSimOrders))
                return "Custom 200 funded requires single pair Playback101, Funded phase, built-in selection, strict data and no annual ID";
            if(route!=Mode || policy.Plan!=Profile || policy.Phase!=Phase)return "Deployment settings changed";
            if(recoverDays!=RecoverDaysSetting || allowStudyGaps!=AllowStudyGaps || keepTrading!=ContinueEvaluation || studyId!=(AnnualReplayId??string.Empty) ||
               (studyId.Length>0 && studyStart!=FirstPairedSession))return "Playback settings changed";
            if((HistoricalPair || keepTrading || studyId.Length>0) && route!=global::Ninjex.EdgeLab.Deployment.ExecutionRoute.Playback101)
                return "Historical pairs and study settings require Playback101";
            if(AutomaticPlayback && string.IsNullOrWhiteSpace(studyId))return "Automatic playback requires an annual replay ID";
            if(studyId.Length>0 && !keepTrading)return "Annual replay requires Continue after qualification";
            if(keepTrading && (policy.Funded || Profile==global::Ninjex.EdgeLab.Deployment.AccountPlan.V6Research))
                return "Continue after qualification requires a LucidFlex evaluation";
            if(route==global::Ninjex.EdgeLab.Deployment.ExecutionRoute.ObserveOnly)return "Observe only";
            if(Account==null || !object.ReferenceEquals(Account,boundAccount))return "Account missing or changed";
            var connection=Account.Connection;
            if(connection==null || connection.Status!=ConnectionStatus.Connected)return Unavailable;
            if(!SameConnection(connection))return "Account connection missing or changed";
            var playback=NinjaTrader.Cbi.Connection.PlaybackConnection;
            if(EnablePlaybackOrders && EnableSimOrders)return "Conflicting order permissions";
            switch(route){
                case global::Ninjex.EdgeLab.Deployment.ExecutionRoute.Playback101:
                    if(!EnablePlaybackOrders)return "Allow Playback101 orders is off";
                    if(Account.Name!="Playback101")return "Requires Playback101 account";
                    if(playback==null)return Unavailable;
                    if(!object.ReferenceEquals(connection,playback)){
                        var options=connection.Options;
                        if(options==null || (options.Name!="Playback Connection" && options.Name!="Playback"))
                            return "Account connection is not Playback";
                    }
                    break;
                case global::Ninjex.EdgeLab.Deployment.ExecutionRoute.Sim101:
                    if(!EnableSimOrders)return "Allow Sim101 orders is off";
                    if(Account.Name!="Sim101")return "Requires Sim101 account";
                    if(Profile==global::Ninjex.EdgeLab.Deployment.AccountPlan.V6Research)return "Select a simulation account profile";
                    if(object.ReferenceEquals(connection,playback) || (playback!=null && playback.Status==ConnectionStatus.Connected) ||
                       (connection.Options!=null && (connection.Options.Name=="Playback" || connection.Options.Name=="Playback Connection")))
                        return "Disconnect Playback before Sim101";
                    break;
                case global::Ninjex.EdgeLab.Deployment.ExecutionRoute.AccountMonitor:
                    return "Read-only account monitor";
                case global::Ninjex.EdgeLab.Deployment.ExecutionRoute.PropPreflight:
                    return "Prop preflight cannot submit orders";
                default:return "Unknown execution mode";
            }
            return PlatformProblem();
        }
        string Preflight(){
            if(HistoricalPair || keepTrading || studyId.Length>0)return "Playback settings cannot be used for preflight";
            if(EnablePlaybackOrders || EnableSimOrders)return "Switch both order permissions off";
            if(!policy.Valid || Profile==global::Ninjex.EdgeLab.Deployment.AccountPlan.V6Research)return "Choose a prop profile";
            if(Account==null || string.IsNullOrWhiteSpace(ExpectedAccount) ||
               !string.Equals(Account.Name,ExpectedAccount,StringComparison.Ordinal))return "Expected account mismatch";
            if(Account.Name=="Playback101" || Account.Name=="Sim101")return "Simulation account selected";
            if(boundConnection==null || boundConnection.Status!=ConnectionStatus.Connected ||
               object.ReferenceEquals(boundConnection,NinjaTrader.Cbi.Connection.PlaybackConnection))return "Check account connection";
            string issue=PlatformProblem();
            if(issue!=null)return issue;
            return Flat()?null:"MNQ position or working orders";
        }
        string PlatformProblem(){
            if(StartBehavior!=StartBehavior.WaitUntilFlat)return "Requires WaitUntilFlat";
            if(SetOrderQuantity!=SetOrderQuantity.Strategy)return "Requires strategy order quantity";
            if(StopTargetHandling!=StopTargetHandling.PerEntryExecution)return "Requires per-entry execution brackets";
            if(RealtimeErrorHandling!=RealtimeErrorHandling.StopCancelClose)return "Requires StopCancelClose";
            if(BarsArray[executionIndex].Instrument.FullName!="MNQ "+Expiry || BarsArray[signalIndex].Instrument.FullName!="NQ "+Expiry)
                return "Expected matching MNQ and NQ "+Expiry;
            return null;
        }
        bool Flat(){
            if(!SameExecutionPosition() || Positions[executionIndex].MarketPosition!=MarketPosition.Flat || Positions[executionIndex].Quantity!=0)return false;
            if(AutomaticPlayback){
                for(int i=0;i<BarsArray.Length;i++){
                    var owned=Positions[i];
                    var actual=PositionsAccount[i];
                    if(owned==null || actual==null || owned.Quantity!=0 || actual.Quantity!=0 ||
                       owned.MarketPosition!=MarketPosition.Flat || actual.MarketPosition!=MarketPosition.Flat)return false;
                }
            }
            lock(Account.Orders)foreach(Order o in Account.Orders)
                if(o.Instrument!=null && o.Instrument.FullName==BarsArray[executionIndex].Instrument.FullName &&
                   o.OrderState!=OrderState.Filled && o.OrderState!=OrderState.Cancelled && o.OrderState!=OrderState.Rejected)return false;
            return true;
        }
        protected override void OnStateChange(){
            if(State==State.SetDefaults){
                Name=AutomaticPlayback?AnnualName(FirstPair):"NinjexSwingVwapPortfolio"+(HistoricalPair?Expiry.Replace("-",""):"");
                if(AutomaticPlayback)TraceOrders=true;
                Blueprint=global::Ninjex.EdgeLab.Deployment.V6Blueprint.BuiltIn;
                WriteMonitorStatus=false;
                AnnualReplayId=string.Empty;
                FundedRunId=string.Empty;FundedFirstDate=20261214;
                FirstPairedSession=global::Ninjex.EdgeLab.Deployment.ReplayStart.Dec31_2025;
                ContinueEvaluation=AutomaticPlayback;AllowStudyGaps=AutomaticPlayback;SimDailyLossCount=0;
                Description=AutomaticPlayback?Build+" | Playback101 only | MNQ "+Pairs[FirstPair]+" chart | automatic MNQ/NQ rollover":
                    "EL-08C.8G | Swing VWAP V6 | "+Expiry+" | 5 min | Sim orders only. Preflight and AccountMonitor are read-only.";
                Mode=AutomaticPlayback?global::Ninjex.EdgeLab.Deployment.ExecutionRoute.Playback101:
                    global::Ninjex.EdgeLab.Deployment.ExecutionRoute.ObserveOnly;
                Profile=AutomaticPlayback?global::Ninjex.EdgeLab.Deployment.AccountPlan.LucidFlex50KDaily1200:
                    global::Ninjex.EdgeLab.Deployment.AccountPlan.V6Research;
                Phase=global::Ninjex.EdgeLab.Deployment.AccountPhase.Evaluation;
                ExpectedAccount=string.Empty;
                EnableSimOrders=false;
                Calculate=Calculate.OnBarClose;
                StopTargetHandling=StopTargetHandling.PerEntryExecution;
                EntriesPerDirection=1; BarsRequiredToTrade=1;
                EntryHandling=EntryHandling.AllEntries;
                StartBehavior=StartBehavior.WaitUntilFlat;
                SetOrderQuantity=SetOrderQuantity.Strategy;
                RealtimeErrorHandling=RealtimeErrorHandling.StopCancelClose;
                IsExitOnSessionCloseStrategy=false;
                EnablePlaybackOrders=false;
                IsInstantiatedOnEachOptimizationIteration=true;
            }else if(State==State.Configure){
                // Reject account synchronization before the platform can act on a template.
                if(StartBehavior!=StartBehavior.WaitUntilFlat)
                    throw new InvalidOperationException("EdgeLab requires WaitUntilFlat for every mode.");
                AddSignalSeries();
            }else if(State==State.DataLoaded){
                string zone=NinjaTrader.Core.Globals.GeneralOptions.TimeZoneInfo.Id;
                if(zone!="Eastern Standard Time" && zone!="America/New_York" && zone!="US/Eastern")
                    throw new InvalidOperationException("Select Eastern time in NinjaTrader.");
                if(Instrument.FullName!="MNQ "+Expiry || BarsArray[1].Instrument.FullName!="NQ "+Expiry ||
                   BarsPeriod.BarsPeriodType!=BarsPeriodType.Minute || BarsPeriod.Value!=5 ||
                   BarsPeriod.MarketDataType!=MarketDataType.Last || TickSize!=.25 || Instrument.MasterInstrument.PointValue!=2 ||
                   Calculate!=Calculate.OnBarClose || IsExitOnSessionCloseStrategy)
                    throw new InvalidOperationException("Use MNQ "+Expiry+" Last 5 Minute, On bar close. Disable Exit on session close.");
                if(AutomaticPlayback){
                    if(BarsArray.Length!=(Pairs.Length-FirstPair)*2)throw new InvalidOperationException("Unexpected annual series count");
                    for(int i=0;i<BarsArray.Length;i++){
                        var contract=BarsArray[i].Instrument;
                        string expected=(i%2==0?"MNQ ":"NQ ")+Pairs[FirstPair+i/2];
                        if(contract.FullName!=expected || contract.MasterInstrument.PointValue!=(i%2==0?2:20) ||
                            contract.MasterInstrument.TickSize!=.25)
                            throw new InvalidOperationException("Check annual data series "+i+" expected "+expected);
                    }
                }
                foreach(var series in BarsArray)if(series.TradingHours.Name!="CME US Index Futures ETH")
                    throw new InvalidOperationException("Use CME US Index Futures ETH on all series.");
                snapshot=global::Ninjex.EdgeLab.Deployment.BlueprintCatalog.Resolve(Blueprint);
            }else if(State==State.Realtime){
                VerifyBlueprint();
                string dir=Path.Combine(NinjaTrader.Core.Globals.UserDataDir,"NinjexData","EdgeLab","V6E");
                Directory.CreateDirectory(dir);
                route=Mode;
                logDirectory=dir;
                keepTrading=ContinueEvaluation;allowStudyGaps=AllowStudyGaps;recoverDays=RecoverDaysSetting;
                studyId=AnnualReplayId??string.Empty;
                studyStart=FirstPairedSession;
                policy=new global::Ninjex.EdgeLab.Deployment.SessionPolicy(Profile,Phase);
                if(policy.Dynamic){
                    fundedId=FundedRunId;fundedFirst=FundedFirstDate;
                    if(route!=global::Ninjex.EdgeLab.Deployment.ExecutionRoute.Playback101 ||
                       AutomaticPlayback || snapshot!=null || !policy.Funded || BarsArray.Length!=2)
                        throw new InvalidOperationException("Custom200Funded150Playback requires single pair Playback101, Funded and built-in selection.");
                }
                boundAccount=Account;
                boundConnection=Account==null?null:Account.Connection;
                boundConnectionName=boundConnection==null || boundConnection.Options==null?null:boundConnection.Options.Name;
                if(monitoring){
                    Print(Name+" | EL-08C.8C monitor log | "+OpenLog());
                    StartMonitor(dir);StartPulse();return;
                }
                string problem=GateProblem();
                if(route==global::Ninjex.EdgeLab.Deployment.ExecutionRoute.PropPreflight){
                    string issue=Preflight();
                    problem="Prop preflight "+(issue==null?"account checks passed":("blocked: "+issue))+" | NO ORDERS";
                }
                if(problem==null && !AccountFlat())problem="MNQ position or working orders at startup. Check entire simulator";
                if(problem==null){
                    try{lease=new global::Ninjex.EdgeLab.Deployment.SimulationLease(dir,Account.Name);}
                    catch(Exception ex){problem="Simulator blocked - "+ex.Message;}
                }
                if(problem==null && dynamic150){
                    try{
                        var resume=new global::Ninjex.EdgeLab.Deployment.Funded150();
                        resume.Load(dir,fundedId,fundedFirst,Expiry);
                        fund=resume;net=fund.Balance;bestClose=fund.Peak;
                        Print(Name+" | EL-F150.1 | "+fundedId+" | next "+fund.Next.ToString("yyyy-MM-dd",inv)+
                            " | room "+Room()+" | payouts "+fund.Paid+" | simulated cash "+fund.Gross*.9);
                    }catch(Exception ex){problem="Funded replay blocked - "+ex.Message;}
                }
                if(problem==null && studyId.Length>0){
                    try{
                        annual=new global::Ninjex.EdgeLab.Deployment.AnnualPlayback(dir,studyId,policy.Plan,Expiry,studyStart,allowStudyGaps,AutomaticPlayback,snapshot==null?"":snapshot.Pin,recoverDays);
                        net=annual.Net;bestClose=annual.HighClose;bestDay=annual.HighDay;qualified=annual.Passed;
                        if(AutomaticPlayback)SelectAnnualPair(true);
                        Print(Name+" | Annual "+studyId+" | next "+annual.Next.ToString("yyyy-MM-dd",inv)+
                            " | net "+net+" | remaining "+Room()+" | incomplete days "+annual.IncompleteDays+" | "+annual.Coverage);
                    }catch(Exception ex){
                        if(annual!=null){annual.Dispose();annual=null;}
                        problem="Annual playback blocked - "+ex.Message;
                    }
                }
                if(problem!=null && lease!=null){lease.Dispose();lease=null;}
                armed=problem==null;
                StartSegment(problem);
                StartPulse();
                if(armed){
                    Print(Name+" | Emergency stop file | "+lease.StopPath);
                    if(simClock){simEnabled=EasternNow();CheckCalendar(simEnabled);}
                    watchdog=new System.Threading.Timer(QueueSafetyCheck,null,250,250);
                }
            }else if(State==State.Terminated){
                if(pulseTimer!=null){pulseTimer.Dispose();pulseTimer=null;}
                lock(safetySync){
                    armed=false;ReleaseWarmup();
                    if(watchdog!=null){watchdog.Dispose();watchdog=null;}
                    if(lease!=null){
                        if(lease.Pending)Print(Name+" | RECONCILE simulator positions and orders. Unresolved entry marker retained.");
                        lease.Dispose();lease=null;
                    }
                }
                if(monitoring){
                    lock(monitorSync){
                        if(ledger!=null){ledger.Dispose();ledger=null;}
                        if(writer!=null){writer.Dispose();writer=null;}
                    }
                    return;
                }
                if(annual!=null){annual.Dispose();annual=null;}
                if(writer!=null){
                    Log(lastMNQ,"Terminated","Open="+open+" pending="+requested+" dayClosed="+closedDay);
                    writer.Dispose();writer=null;
                }
            }
        }
        // Opt-in local telemetry. CSV remains authoritative. There is no network,
        // command input, account identifier or checkpoint dependency here.
        [NinjaScriptProperty]
        [Display(Name="Write Strategy Monitor status",GroupName="EdgeLab deployment",Order=20,
            Description="Write a small .pulse next to this instance's CSV every three seconds. No order permissions.")]
        public bool WriteMonitorStatus {get;set;}
        string pulsePath;
        System.Threading.Timer pulseTimer;
        int pulseBusy,logRows;
        double monitorMark;
        DateTime monitorMarkTime;
        void StartPulse(){
            if(!WriteMonitorStatus)return;
            try{pulseTimer=new System.Threading.Timer(RequestPulse,null,1000,3000);}
            catch(Exception){Print(Name+" | Local status unavailable. CSV logging continues.");}
        }
        void RequestPulse(object unused){
            if(System.Threading.Interlocked.Exchange(ref pulseBusy,1)!=0)return;
            try{TriggerCustomEvent(CapturePulse,null);}
            catch(Exception){System.Threading.Interlocked.Exchange(ref pulseBusy,0);}
        }
        // Capture on NinjaTrader's event thread. Skip busy intervals, never
        // back up tasks behind a slow disk. Staleness is evaluated by the viewer.
        void CapturePulse(object unused){
            bool queuedWrite=false;
            try{
                string path,value;
                lock(monitoring?monitorSync:safetySync){
                    if(pulseTimer==null || State!=State.Realtime || writer==null || logRows==0)return;
                    path=pulsePath;
                    value=MonitorSnapshot(DateTime.UtcNow);
                }
                queuedWrite=System.Threading.ThreadPool.QueueUserWorkItem(_=>{
                    try{SavePulse(path,value);}catch(Exception){} // best effort, cannot affect execution
                    finally{System.Threading.Interlocked.Exchange(ref pulseBusy,0);}
                });
            }catch(Exception){}
            finally{if(!queuedWrite)System.Threading.Interlocked.Exchange(ref pulseBusy,0);}
        }
        internal static void SavePulse(string path,string value){
            string tmp=path+"."+Guid.NewGuid().ToString("N")+".tmp";
            try{
                File.WriteAllText(tmp,value);
                if(File.Exists(path))File.Replace(tmp,path,null);
                else File.Move(tmp,path);
            }finally{if(File.Exists(tmp))File.Delete(tmp);}
        }
        internal string MonitorSnapshot(DateTime now){
            var connection=boundAccount==null?null:boundAccount.Connection;
            bool connected=connection!=null && connection.Status==ConnectionStatus.Connected && SameConnection(connection);
            bool locked=parked || dataParked || (qualified && !keepTrading);
            string status=halted?"Halted":finished?"Complete":!connected?"Disconnected":monitoring?"ReadOnly":
                !armed?"Observe":closing?"TimeExit":requested>0?"EntryPending":open>0?"InPosition":
                lease!=null && lease.Pending?"Reconciling":closedDay?"Closed":locked?"Locked":
                warm!=null?"Warming":day==DateTime.MinValue?"Waiting":simReady && !signalLive?"WaitingForNQ":pending!=null?"SignalPending":"Armed";
            string result=string.Format(inv,"ELM1 utc={0} rows={1} state={2} connected={3} route={4} build={5} phase={6} nq={7:yyyyMMddHHmmss} mnq={8:yyyyMMddHHmmss}",
                new DateTimeOffset(now).ToUnixTimeMilliseconds(),logRows,status,connected,route,Build,policy.Phase,lastNQ,lastMNQ);
            if(monitoring || !armed || halted)return result;
            int ceiling=warm!=null || (simReady && !signalLive) || locked || closedDay || finished || day==DateTime.MinValue || !connected || open>0 ||
                requested>0 || closing || lease.Pending ? 0 : dynamic150?global::Ninjex.EdgeLab.Deployment.Funded150.Quantity(Room()):Rules.Size(Policy,policy.Funded,Room(),net-starting,1);
            result+=string.Format(inv," ceiling={0} open={1} pending={2} side={3} covered={4} today={5} parked={6} dataParked={7} qualified={8}",
                ceiling,open,Math.Max(0,requested-received),direction,open>0 && book!=null && book.Covered(open),net-starting,parked,dataParked,qualified);
            if(open>0){
                result+=" avg="+average.ToString("R",inv);
                if(monitorMarkTime.Date==day && monitorMark>0)
                    result+=string.Format(inv," mark={0} markAt={1:yyyyMMddHHmmss} unrealized={2}",
                        monitorMark,monitorMarkTime,(monitorMark-average)*direction*2*open-2*open);
            }
            return result;
        }

        string OpenLog(){
            string path=Path.Combine(logDirectory,(monitoring?"Monitor-":dynamic150?"ELF150-":snapshot==null?"V6E2-":"ELBP1-")+Expiry+"-"+DateTime.UtcNow.ToString("yyyyMMdd-HHmmss",inv)+"-"+Guid.NewGuid().ToString("N").Substring(0,6)+".csv");
            logRows=0;pulsePath=path+".pulse";
            writer=new StreamWriter(path,false);writer.AutoFlush=true;
            writer.WriteLine(monitoring?"TimeET,Event,Detail":"TimeET,Event,Detail,Net,BestClose,RemainingAtFlat");
            return path;
        }
        void StartSegment(string problem){
            string path=OpenLog();
            Log(DateTime.MinValue,armed?"Armed":"Observe",Models+" "+(dynamic150?"Custom200 CMidOnly H30>65 OnePerSide 4to1 Reserve2000 run="+fundedId:Rules.Names[Policy])+" Funded="+policy.Funded+" seconds="+WaitSeconds+
                " "+Build+" mode="+route+" profile="+policy.Plan+" virtual account only continue="+keepTrading+
                (annual==null?"":" study="+studyId+" next="+annual.Next.ToString("yyyyMMdd",inv)+" qualified="+qualified+" first="+studyStart+" allowGaps="+allowStudyGaps+" incompleteDays="+annual.IncompleteDays)+
                (AutomaticPlayback?" autoPairs=True recoverDays="+recoverDays+" primary="+Pairs[FirstPair]:"")+
                (snapshot==null?"":" blueprint="+snapshot.Audit)+
                (armed?"":" reason="+problem));
            Print(Name+" | "+(dynamic150?"Custom 200 fixed preset | CMid filter | one per side | H 30m >65%":snapshot==null?Selection:snapshot.Audit)+" | models="+Models+" delay="+WaitSeconds+"s");
            Print(Name+" "+Build+" | "+policy.Plan+" "+policy.Phase+" | "+(armed?route+" simulated orders":"Observe only - "+problem)+" | "+path);
        }
        void SelectAnnualPair(bool restoring){
            string expiry=global::Ninjex.EdgeLab.Deployment.AnnualPlayback.Contract(annual.Next);
            int pair=Array.IndexOf(Pairs,expiry);
            if(restoring && pair>=0 && pair<FirstPair)
                throw new InvalidDataException("Next session needs "+AnnualName(pair)+" on MNQ "+expiry);
            int index=(pair-FirstPair)*2;
            if(index<0 || (!restoring && index!=executionIndex+2))
                throw new InvalidDataException("Unexpected annual rollover "+expiry);
            if(lease==null || lease.Pending || open!=0 || requested!=0 || closing || !AccountFlat())
                throw new InvalidOperationException("Annual rollover needs flat account and no working orders");
            lease.CheckStop();
            if(restoring && index>0)
                Print(Name+" | Earlier primary MNQ "+Pairs[FirstPair]+". For a cold restart use "+AnnualName(pair)+" on MNQ "+expiry+".");
            executionIndex=index;
            string issue=GateProblem();
            if(issue!=null && (restoring || issue!=Unavailable))throw new InvalidOperationException("Annual pair blocked - "+issue);
            pending=null;tag=null;entryOrder=null;book=null;received=0;
            lastMNQ=lastNQ=checkedDate=gateAt=DateTime.MinValue;
            eligibleDate=false;
            Print(Name+" | Annual "+studyId+" | "+(restoring?"Selected ":"Rolled to ")+"MNQ / NQ "+Expiry+
                " | next "+annual.Next.ToString("yyyy-MM-dd",inv)+" | net "+net+" | remaining "+Room());
        }
        void AdvanceAnnualPair(){
            string next=global::Ninjex.EdgeLab.Deployment.AnnualPlayback.Contract(annual.Next);
            if(next==Expiry)return;
            if(next==null){
                finished=true;
                Print(Name+" | Annual "+studyId+" | Complete | net "+net+" | incomplete days "+annual.IncompleteDays+
                    " | "+annual.Coverage+" | verify flat and save Trades");
                return;
            }
            SelectAnnualPair(false);
            // The new CSV starts only when the next pair actually begins its segment.
            rotateLog=true;
        }
        double Room(){return net-(fund==null?Rules.Floor(bestClose):fund.Floor);}
        void Log(DateTime time,string evt,string detail){
            if(writer!=null)logRows++;
            if(monitoring){
                if(writer!=null)writer.WriteLine(string.Format(inv,"{0:yyyy-MM-dd HH:mm:ss.fff},{1},{2}",time,evt,detail.Replace(',',' ').Replace('\n',' ').Replace('\r',' ')));
                return;
            }
            if(writer!=null)writer.WriteLine(string.Format(inv,"{0:yyyy-MM-dd HH:mm:ss.fff},{1},{2},{3},{4},{5}",time,evt,detail.Replace(',',' ').Replace('\n',' ').Replace('\r',' '),net,bestClose,Room()));
        }
        void Fault(DateTime time,string why,bool requestClose=true){
            if(halted)return;
            bool shutdown=armed && lease!=null && lease.Pending;
            halted=true;armed=false;pending=null;ReleaseWarmup();
            try {Log(time,"Halt",why);} catch(Exception) {}
            Print(Name+" halted | "+why+(annual==null?"":" | saved "+annual.Coverage+" | next "+annual.Next.ToString("yyyy-MM-dd",inv)));
            if(!shutdown)return;
            // Latch before calling NT. CloseStrategy may deliver callbacks synchronously.
            // Native order errors are already handled by StopCancelClose.
            try{
                if(requestClose && GateProblem()==null && SameExecutionPosition()){
                    Print(Name+" | Requesting simulator strategy shutdown. Verify flat and all cancellations.");
                    CloseStrategy("EL6Fault");
                }else Print(Name+" | MANUAL CHECK REQUIRED. Verify simulator exposure and orders.");
            }catch(Exception ex){Print(Name+" | Shutdown failed. Check simulator immediately. "+ex.Message);}
        }
        bool Chosen(string key){return Models.Contains("|"+key+"|");}
        // OnMarketData is the only source of trades. Chart times are bar-end times.
        // Do not replay bar closes or cumulative chart volume into the engine.
        protected override void OnBarUpdate() {}

        // One detached snapshot per attempt. Only the strategy thread can publish
        // it. The provider callback cannot touch an account, writer or live engine.
        sealed class NqSnapshot {
            public readonly SignalEngine Engine=new SignalEngine();
            public readonly List<string> Minutes=new List<string>();
            public string Error;
            public void Read(Bars bars,DateTime cut){
                DateTime begin=cut.Date.AddHours(7),previous=DateTime.MinValue;
                int next=0,hi=0,lo=0,last=0;
                long qty=0,pv=0;
                int count=bars.Count;
                for(int i=0;i<count;i++){
                    DateTime time=bars.GetTime(i);
                    if(time<begin)continue;
                    if(time.Date!=begin.Date)throw new InvalidDataException("Missing same-day NQ boundary");
                    if(time<previous)throw new InvalidDataException("Unordered NQ ticks");
                    previous=time;
                    int minute=(int)(time-begin).TotalMinutes;
                    if(minute!=next){
                        if(qty>0){
                            Engine.Push(next,hi,lo,last,qty,pv); // discard every historical idea
                            Minutes.Add(string.Format(CultureInfo.InvariantCulture,"{0},{1},{2},{3},{4},{5}",next,hi,lo,last,qty,pv));
                            next++;qty=pv=0;
                        }
                        if(begin.AddMinutes(next)==cut)return; // boundary witness only
                        if(minute!=next)throw new InvalidDataException("Missing NQ minute "+begin.AddMinutes(next).ToString("HH:mm",CultureInfo.InvariantCulture)+" ET");
                    }
                    double price=bars.GetClose(i)*4;
                    long volume=bars.GetVolume(i);
                    if(!(price>0 && price<=int.MaxValue && price==Math.Truncate(price)) || volume<=0)
                        throw new InvalidDataException("Invalid NQ tick at "+time.ToString("HH:mm:ss",CultureInfo.InvariantCulture));
                    last=(int)price;
                    hi=qty==0?last:Math.Max(hi,last);
                    lo=qty==0?last:Math.Min(lo,last);
                    checked{qty+=volume;pv+=last*volume;}
                }
                throw new InvalidDataException("NQ history ends early. First unverified minute "+begin.AddMinutes(next).ToString("HH:mm",CultureInfo.InvariantCulture)+" ET");
            }
        }
        struct LivePrint {
            public DateTime Time;
            public double Price;
            public long Volume;
            public bool Late;
        }
        sealed class Warmup {
            public DateTime Cut,Deadline;
            public readonly List<LivePrint> Buffer=new List<LivePrint>();
            public volatile NqSnapshot Result;
            public BarsRequest Request;
            int claimed;
            public void Cancel(){
                // Whichever side owns the request disposes it, including late callbacks.
                if(System.Threading.Interlocked.Exchange(ref claimed,1)==0 && Request!=null)DisposeRequest();
            }
            void DisposeRequest(){
                // Teardown must not interrupt the account watchdog or lease cleanup.
                try{Request.Dispose();}catch(Exception){}
            }
            public void Receive(BarsRequest source,ErrorCode code,string message){
                if(System.Threading.Interlocked.Exchange(ref claimed,1)!=0)return;
                var result=new NqSnapshot();
                try{
                    if(code!=ErrorCode.NoError || source==null || source.Bars==null)
                        result.Error="NQ tick request failed "+code;
                    else result.Read(source.Bars,Cut);
                }catch(InvalidDataException ex){result.Error=ex.Message;}
                catch(Exception){result.Error="Invalid NQ history";}
                finally{DisposeRequest();}
                Result=result;
            }
        }
        Warmup warm;
        DateTime simEnabled;
        void ReleaseWarmup(){
            var old=warm;warm=null;
            if(old!=null)old.Cancel();
        }
        void BlockWarmup(DateTime t,string reason){
            ReleaseWarmup();
            Log(t,"WarmupBlocked",reason);
            ParkData(t,reason);
        }
        // Called only for Sim101 NQ Last, after session and account reconciliation.
        bool WarmSignal(DateTime t,int minute,double price,long volume,bool late,bool exposed){
            if(dataParked)return true;
            if(warm==null){
                int gap=minute-activeMinute-1;
                bool partial=activeMinute<0 && (minute>0 || simEnabled>day.AddHours(7) && simEnabled<=t);
                if(!partial && (gap<=0 || engine.Missing+gap<=SignalEngine.GapBudget))return false;
                pending=null;
                if(exposed || lease.Pending || !AccountFlat()){
                    BlockWarmup(t,"NQ recovery unavailable during exposure or settlement");return true;
                }
                // Drop the joining minute. Collect every live print from the next
                // minute while waiting for history covering the exclusive prefix.
                DateTime cut=day.AddMinutes(421+minute);
                if(cut>=day.AddHours(16) || !Recent(EasternNow(),t)){
                    BlockWarmup(t,"Stale NQ start or insufficient time before close");return true;
                }
                warm=new Warmup{Cut=cut,Deadline=cut.AddMinutes(2)};
                string notice="Rebuilding NQ Last from 07:00 to "+cut.ToString("HH:mm",inv)+" ET exclusive. Entries paused.";
                Log(t,"Warmup",notice);Print(Name+" | "+notice);
                return true;
            }
            DateTime now=EasternNow();
            var job=warm;
            if(now>=job.Deadline){BlockWarmup(t,"NQ history timeout");return true;}
            if(t<job.Cut)return true;
            int count=job.Buffer.Count;
            DateTime prior=count==0?job.Cut:job.Buffer[count-1].Time;
            if(count>=200000 || minute>prior.Hour*60+prior.Minute-420+(count==0?0:1)){
                BlockWarmup(t,"NQ live buffer full or missing a minute during recovery");return true;
            }
            job.Buffer.Add(new LivePrint{Time=t,Price=price,Volume=volume,Late=late});
            if(job.Request==null && t>=job.Cut.AddSeconds(3)){
                try{
                    var series=BarsArray[signalIndex];
                    job.Request=new BarsRequest(series.Instrument,day,day);
                    job.Request.TradingHours=series.TradingHours;
                    job.Request.BarsPeriod=new BarsPeriod{BarsPeriodType=BarsPeriodType.Tick,Value=1,MarketDataType=MarketDataType.Last};
                    job.Request.Request(job.Receive);
                }catch(Exception){BlockWarmup(t,"NQ tick request unavailable");}
                return true;
            }
            var snapshot=job.Result;
            if(snapshot==null)return true;
            if(snapshot.Error!=null){BlockWarmup(t,snapshot.Error);return true;}
            foreach(string line in history){
                int index=int.Parse(line.Split(',')[0],inv);
                if(index>=snapshot.Minutes.Count || snapshot.Minutes[index]!=line){
                    BlockWarmup(t,"Saved NQ minute differs at "+day.AddMinutes(420+index).ToString("HH:mm",inv)+" ET");return true;
                }
            }
            lease.CheckStop();
            if(!Recent(now,t) || now.Date!=day || now>=day.AddHours(16) || GateProblem()!=null ||
                lease.Pending || exposed || !AccountFlat()){
                BlockWarmup(t,"Check Sim101 route, clock and exposure before resuming");return true;
            }
            VerifyFills();
            engine=snapshot.Engine;history.Clear();history.AddRange(snapshot.Minutes);
            activeMinute=discardThrough=-1;firstQty=bucketQty=bucketPV=0;
            minutesCaptured=history.Count;pending=null;
            foreach(var tick in job.Buffer)
                Capture(tick.Time.Hour*60+tick.Time.Minute-420,tick.Price,tick.Volume,tick.Late);
            // All confirmations through this live tick were context only.
            ReleaseWarmup();signalLive=true;
            SaveSession(true);
            string detail="NQ history verified. "+snapshot.Minutes.Count+" minutes rebuilt through "+
                job.Cut.AddMinutes(-1).ToString("HH:mm",inv)+" ET. Only new live signals are eligible.";
            Log(t,"WarmupReady",detail);Print(Name+" | "+detail);
            return true;
        }

        int activeMinute=-1, bucketHigh,bucketLow,bucketLast;
        long bucketQty,bucketPV,firstQty;
        int firstPrice;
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
            if(simReady && activeMinute>=0 && firstQty>0){
                history.Add(string.Format(inv,"{0},{1},{2},{3},{4},{5}",activeMinute,bucketHigh,bucketLow,bucketLast,
                    checked(firstQty+bucketQty),checked(firstPrice*firstQty+bucketPV)));
            }
            firstQty=size;firstPrice=price;
            bucketQty=bucketPV=0;activeMinute=minute;minutesCaptured++;
            if(simReady && warm==null && !lease.Pending)SaveSession(true);
            // Include the first price in the range even if every following print is late.
            bucketLast=bucketHigh=bucketLow=price;
            return engine.Push(minute,price,price,price,size,checked(price*size));
        }

        protected override void OnMarketData(MarketDataEventArgs update){
            // Playback does not use Bid/Ask callbacks. NT maintains GetCurrentBid/Ask.
            if(dynamic150 && update.MarketDataType!=MarketDataType.Last)return;
            if(!monitoring){
                lock(safetySync){ProcessMarketData(update);}
                return;
            }
            lock(monitorSync){
                if(State!=State.Realtime || halted || ledger==null || update.MarketDataType!=MarketDataType.Last)return;
                try{
                    DateTime now=EasternNow();
                    if(now>=nextPoll){SampleAccount(now,null,0);nextPoll=now.AddSeconds(1);}
                    if(!halted && update.Time.Date==ledger.Session)ProcessMarketData(update);
                }catch(Exception ex){StopMonitor(ex.Message);}
            }
        }
        void ParkData(DateTime t,string why){
            pending=null;
            if(dataParked)return;
            dataParked=true;
            Log(t,"Gap",why+" No more entries this session.");
            Print(Name+" | "+day.ToString("yyyy-MM-dd",inv)+" | "+why+" No more entries this session.");
        }
        void BeginDay(DateTime t){
            ReleaseWarmup();
            mnqMinute=-1;missingMNQ=0;activeMinute=-1;bucketQty=bucketPV=0;lateNQ=lateMNQ=minutesCaptured=0;
            Log(t,"Session","07:00-16:00 ET");
            day=t.Date;engine=new SignalEngine();starting=net;parked=false;closedDay=false;pending=null;
            dataParked=false;absentDay=false;firstQty=0;
            if(armed && simClock)BeginSimSession(t);
        }
        void RotateIfNeeded(DateTime t){
            if(!rotateLog)return;
            string routeIssue=GateProblem();
            if((routeIssue!=null && routeIssue!=Unavailable) || lease.Pending || !AccountFlat()){
                Fault(t,"Check Playback101 before starting the next contract",false);return;
            }
            lease.CheckStop();
            writer.Dispose();writer=null;
            StartSegment(null);rotateLog=false;
        }
        // A later subscribed print can reveal a missing MNQ close or an entirely
        // absent session. Never fast-forward a cold start or a multi-day jump.
        void RecoverBoundary(DateTime observed){
            DateTime missing=annual.Next;
            if(!recoverDays || day==DateTime.MinValue ||
               observed.Date!=global::Ninjex.EdgeLab.Deployment.AnnualPlayback.Following(missing) ||
               (closedDay ? global::Ninjex.EdgeLab.Deployment.AnnualPlayback.Following(day)!=missing : day!=missing)){
                Fault(observed,"Missing session or incomplete close "+missing.ToString("yyyy-MM-dd",inv));return;
            }
            if(GateProblem()!=null || lease==null || lease.Pending || open!=0 || requested!=0 || closing ||
               positionDrift!=DateTime.MinValue || !AccountFlat()){
                Fault(observed,"Unverified account at missing session boundary");return;
            }
            VerifyBlueprint();
            lease.CheckStop();
            DateTime boundary=missing.AddHours(16);
            if(closedDay){
                RotateIfNeeded(boundary);
                if(halted)return;
                BeginDay(missing.AddHours(7));
                absentDay=true;
            }
            ParkData(boundary,(absentDay?"No paired session.":"Missing MNQ close.")+
                " Detected "+observed.ToString("yyyy-MM-dd HH:mm:ss",inv));
            FinishSession(boundary);
            if(!halted && (!closedDay || annual.Next!=observed.Date))
                Fault(observed,"Missing session could not be reconciled");
        }
        // Called under safetySync by the MNQ clock or the Sim101 watchdog.
        void FinishSession(DateTime t){
            if(halted || closedDay || day==DateTime.MinValue)return;
            if(warm!=null)BlockWarmup(t,"NQ warm-up incomplete at close");
            if(armed){
                string issue=GateProblem();
                if(issue==Unavailable)return;
                if(issue!=null){Fault(t,"Session close - "+issue,false);return;}
            }
            if(positionDrift!=DateTime.MinValue){Fault(t,"Position drift at time exit",false);return;}
            if(recoverDays && mnqMinute!=539 && (open!=0 || requested!=0 || closing || lease.Pending)){
                Fault(t,"Missing MNQ minutes during exposure or settlement at close");return;
            }
            if(bucketQty>0){
                engine.Push(activeMinute,bucketHigh,bucketLow,bucketLast,bucketQty,bucketPV);
                bucketQty=bucketPV=0;
            }
            pending=null;
            if(requested>0){Fault(t,"Entry pending at close");return;}
            if(open>0 && !closing){
                string problem=GateProblem();
                if(problem==Unavailable)return;
                if(!armed || problem!=null){Fault(t,"Time exit - "+(problem ?? "Disarmed"));return;}
                closing=true;exitAt=SafetyTime(t);
                if(simReady)Log(t,"TimeExit","Request "+tag+" qty="+open);
                if(direction==1)ExitLong(executionIndex,open,"EL6Time",tag);
                else ExitShort(executionIndex,open,"EL6Time",tag);
            }
            if(halted)return;
            if(lease!=null && lease.Pending){
                Supervise(SafetyTime(t));
                if(halted || lease.Pending)return;
            }
            if(!closedDay && open==0){
                if(annual!=null){
                    VerifyBlueprint();
                    if(minutesCaptured+engine.Missing!=activeMinute+1){
                        Fault(t,"Inconsistent NQ minute accounting. No checkpoint.");return;
                    }
                    if(recoverDays && (mnqMinute!=539 || activeMinute!=539)){
                        ParkData(t,"Incomplete paired session boundary.");
                    }else if(mnqMinute!=539 || activeMinute!=539 ||
                       (!allowStudyGaps && (engine.Gap || missingMNQ>0))){
                        Fault(t,"Incomplete paired session. No checkpoint.");return;
                    }
                    string issue=GateProblem();
                    if(issue==Unavailable)return;
                    if(issue!=null){Fault(t,issue);return;}
                    if(AutomaticPlayback){
                        lease.CheckStop();
                        if(lease.Pending || !AccountFlat()){Fault(t,"Annual checkpoint requires a flat account and no orders",false);return;}
                    }
                    if(!Flat()){
                        if(t>=day.AddHours(16).AddMinutes(1))Fault(t,"Waiting for flat account at checkpoint");
                        return;
                    }
                }
                if(simReady){
                    if(!AccountFlat()){Fault(t,"Unverified flat Sim101 close",false);return;}
                    VerifyFills();
                }
                if(recoverDays)missingMNQ+=539-mnqMinute;
                engine.Push(540,0,0,0,0,0);
                bestClose=Math.Max(bestClose,net);closedDay=true;
                bestDay=Math.Max(bestDay,net-starting);
                if(!qualified && policy.Qualified(net,bestDay)){
                    qualified=true;
                    Log(t,"Qualified",keepTrading?"Target met. Playback continues with evaluation sizing.":
                        "Virtual evaluation target met. No automatic transition or further entries.");
                }
                if(dynamic150)FundedClose(t);
                if(annual!=null){
                    string quality=absentDay?"Skipped":dataParked?"Parked":engine.Gap || missingMNQ>0?"Incomplete":"";
                    annual.Record(day,net,bestClose,bestDay,qualified,quality);
                    if(quality!=""){
                        string detail=quality+" | NQ minutes missing "+engine.Missing+" | MNQ minutes missing "+missingMNQ+
                            " | "+annual.Coverage;
                        Log(t,"Quality",detail);
                        Print(Name+" | Incomplete playback day "+day.ToString("yyyy-MM-dd",inv)+" | "+detail);
                    }
                    string nextExpiry=global::Ninjex.EdgeLab.Deployment.AnnualPlayback.Contract(annual.Next);
                    string status=nextExpiry==null?"Complete":"Next "+annual.Next.ToString("yyyy-MM-dd",inv)+" MNQ "+nextExpiry;
                    Log(t,"Checkpoint",status);
                    if(!AutomaticPlayback && nextExpiry!=Expiry)Print(Name+" | Annual "+studyId+" | "+status+" | export this segment");
                }
                SaveSession(true);
                Log(t,"Close","Gap="+(dataParked || engine.Gap || missingMNQ>0)+" Minutes="+minutesCaptured+" LateNQ="+lateNQ+" LateMNQ="+lateMNQ);
                if(AutomaticPlayback && annual!=null)AdvanceAnnualPair();
            }
        }
        DateTime bidAt,askAt;
        static bool Recent(DateTime now,DateTime sample){
            double age=(now-sample).TotalSeconds;
            return age>=-1 && age<=5;
        }
        string EntryClockProblem(DateTime trigger){
            if(!simClock)return null;
            DateTime now=EasternNow();
            if(now.Date!=day || !Recent(now,trigger))return "MNQ Last stale or clock skew";
            if(now<day.AddHours(7) || now>=day.AddHours(16) || calendarDate!=day || calendarBlock!=null)
                return "Outside eligible session";
            if(!Recent(now,lastNQ))return "NQ Last stale or clock skew";
            if(!Recent(now,bidAt) || !Recent(now,askAt))return "MNQ bid or ask stale or unavailable";
            if(now>due.AddSeconds(2))return "Entry deadline elapsed";
            return null;
        }
        void DropOfflineIdea(DateTime now){
            if(!simClock)return;
            if(warm!=null)BlockWarmup(now,"Disconnected during NQ recovery");
            bidAt=askAt=DateTime.MinValue;
            if(pending==null)return;
            Log(now,"Skip",pending.Key+" "+Unavailable);
            pending=null;
        }
        bool ExecutionGap(DateTime t){
            return t.Date>day || (t.Date==day && mnqMinute<539 && t.Hour*60+t.Minute-420>mnqMinute+1);
        }
        void ProcessMarketData(MarketDataEventArgs update){
            if(State!=State.Realtime ||
                halted || writer==null || update.Instrument==null)return;
            if(dynamic150){
                if(!armed || fund==null || finished || update.MarketDataType!=MarketDataType.Last)return;
                if(update.Time.Date<fund.Next && (closedDay || day==DateTime.MinValue))return;
            }
            if(AutomaticPlayback){
                if(!armed || finished || annual==null || update.MarketDataType!=MarketDataType.Last)return;
                // A different subscribed expiry can reveal a skipped session even
                // when the expected pair never produces a single print.
                if(update.Time.Date>annual.Next && update.Time.Hour>=7 && update.Time.Hour<16){
                    // An excluded date before the next scheduled session is not a boundary.
                    if(recoverDays && update.Time.Date<global::Ninjex.EdgeLab.Deployment.AnnualPlayback.Following(annual.Next))return;
                    foreach(var bars in BarsArray)if(bars.Instrument.FullName==update.Instrument.FullName){
                        try{RecoverBoundary(update.Time);}catch(Exception ex){Fault(update.Time,ex.Message);}
                        if(halted || finished)return;
                        break;
                    }
                }
            }
            int series;
            if(object.ReferenceEquals(update.Instrument,BarsArray[executionIndex].Instrument))series=0;
            else if(object.ReferenceEquals(update.Instrument,BarsArray[signalIndex].Instrument))series=1;
            else if(update.Instrument.FullName==BarsArray[executionIndex].Instrument.FullName)series=0;
            else if(update.Instrument.FullName==BarsArray[signalIndex].Instrument.FullName)series=1;
            else return;
            DateTime t=update.Time;
            if(update.MarketDataType!=MarketDataType.Last){
                if(armed && simClock && series==0){
                    if(update.MarketDataType==MarketDataType.Bid)bidAt=update.Price>0?t:DateTime.MinValue;
                    if(update.MarketDataType==MarketDataType.Ask)askAt=update.Price>0?t:DateTime.MinValue;
                }
                return;
            }
            int minute=t.Hour*60+t.Minute-420;
            bool exposed=open>0 || requested>0 || closing;
            // Detect a missing execution minute even if only the signal feed returns.
            // Do this before settlement can release a pending marker.
            if(recoverDays && (exposed || lease.Pending) && ExecutionGap(t)){
                Fault(t,"Missing MNQ minute while an order or position was outstanding");return;
            }
            // A late enable is indistinguishable from losing both feeds. Require
            // a pre-open print or a print in the opening minute on the first date.
            if(recoverDays && day==DateTime.MinValue && t.Date==annual.Next){
                if(minute<0)observedWarmup=true;
                if(minute>0 && !observedWarmup){
                    Fault(t,"Late annual start. Resume before 07:00 ET on "+annual.Next.ToString("yyyy-MM-dd",inv));return;
                }
            }
            // Ignore idle ETH ticks. Playback needs an MNQ print to settle.
            // Sim101 also has a wall-clock exit while NinjaTrader is responsive.
            bool settle=minute>=540 && series==0 && day==t.Date && !closedDay && (activeMinute>=0 || recoverDays);
            if(!exposed && (minute<0 || minute>=540) && !settle)return;
            if(annual!=null && !exposed && !settle){
                // Ignore warm-up ticks and the other expiries outside this segment.
                if(checkedDate!=t.Date){
                    checkedDate=t.Date;
                    eligibleDate=global::Ninjex.EdgeLab.Deployment.AnnualPlayback.Contract(checkedDate)==Expiry;
                }
                if(!eligibleDate || t.Date<annual.Next)return;
                if(t.Date!=annual.Next){Fault(t,"Missing session "+annual.Next.ToString("yyyy-MM-dd",inv));return;}
            }
            try{
                if(dynamic150){
                    if(t.Date!=fund.Next){
                        if(!exposed && minute<0)return;
                        Fault(t,"Expected funded session "+fund.Next.ToString("yyyy-MM-dd",inv));return;
                    }
                    if(day!=t.Date){
                        if(minute!=0){Fault(t,"Start Playback before 07:00 ET on the expected date");return;}
                        fund.StartDay(t.Date);usedShort=usedLong=false;nextMemory=0;
                    }
                    if(minute>=nextMemory && minute<540){SampleMemory(t);nextMemory=minute+60;}
                }
                RotateIfNeeded(t);
                if(halted)return;
                if(armed && lease!=null && lease.Pending){
                    Supervise(SafetyTime(t));
                    if(halted)return;
                    if(simClock && series==0 && Recent(EasternNow(),t)){lastMark=t;staleWarning=false;}
                }
                if(armed && simClock){
                    if(simReady && !closedDay && (t.Date!=day || minute>=540)){
                        DateTime now=EasternNow();
                        if(now>=day.AddHours(16))FinishSession(now);
                        if(!closedDay || halted)return;
                    }
                    if(t.Date==day && closedDay)return;
                    if(t.Date!=day){
                        DateTime now=EasternNow();
                        if(t.Date!=now.Date || now>=t.Date.AddHours(16) || CheckCalendar(t)!=null)return;
                    }
                }
                if(armed && exposed && t>=gateAt){
                    string problem=GateProblem();
                    if(problem!=null && problem!=Unavailable){Fault(t,"Exposure check - "+problem);return;}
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
                }else if(series==0){
                    lastMNQ=t;
                    if(pulseTimer!=null){monitorMark=update.Price;monitorMarkTime=t;}
                }else lastNQ=t;
                if(day!=t.Date){
                    if(exposed || (day!=DateTime.MinValue && !closedDay && net!=starting)){
                        Fault(t,"Previous session incomplete");return;
                    }
                    BeginDay(t);
                }
                if(simReady && series==1 && minute>=0 && minute<540){
                    if(WarmSignal(t,minute,update.Price,update.Volume,late,exposed))return;
                    if(minute<=discardThrough)return;
                }
                if(minute>=0 && minute<540){
                    int prior=series==0?mnqMinute:activeMinute;
                    int missing=minute-prior-1;
                    if(missing>0){
                        string gapInfo="Missing "+(series==0?"MNQ":"NQ")+" minute or partial start. First missing ET "+
                            t.Date.AddMinutes(420+prior+1).ToString("HH:mm",inv)+" count="+missing+
                            " previous="+(prior<0?"none":previous==DateTime.MinValue?"restored":previous.ToString("HH:mm:ss.fffffff",inv))+
                            " received="+t.ToString("HH:mm:ss.fffffff",inv);
                        if(series==0)missingMNQ+=missing;
                        // Playback cannot reconstruct fills during an execution feed outage.
                        bool severe=prior<0 || (series==0?missingMNQ:engine.Missing+missing)>SignalEngine.GapBudget;
                        if(dynamic150 || annual!=null && (!allowStudyGaps || (severe && !recoverDays) ||
                           (series==0 && (exposed || lease.Pending)))){
                            Fault(t,gapInfo+". Check stored ticks before retrying.");return;
                        }
                        pending=null;
                        if(recoverDays && severe)ParkData(t,gapInfo);
                        else Log(t,"Gap",gapInfo+(series==0?". Wait for fresh quotes.":". Rebuild NQ swings."));
                    }
                    if(series==0)mnqMinute=minute;
                }
                if(series==0 && minute<540 && pending==null && open==0 && requested==0)return;
                if(minute<0)return;
                if(minute>=540){
                    if(series==0 && !simReady)FinishSession(t);
                    return;
                }
                if(closedDay)return;
                if(series==1){
                    bool enough=engine.Enough;
                    SignalEngine.Idea idea=Capture(minute,update.Price,update.Volume,late);
                    if(dataParked)return;
                    if(simReady && !signalLive && engine.Enough){
                        signalLive=true;
                        string notice=minute==0?"NQ live from 07:00 ET.":"NQ live with saved context. Missing minutes="+engine.Missing;
                        Log(t,"SignalLive",notice);Print(Name+" | "+notice);
                    }
                    if(!engine.Enough){
                        if(enough)Log(t,"Gap","NQ missing-minute budget exceeded. No more signals today.");
                        pending=null;return;
                    }
                    if(idea==null)return;
                    DateTime confirmed=day.AddMinutes(420+idea.Minute);
                    Log(confirmed,"Candidate",idea.Key+" "+idea.Swing+" "+idea.Side+" "+idea.Pivot);
                    if(!Chosen(idea.Key)){Log(t,"Skip","Disabled "+idea.Key);return;}
                    if(parked || open>0 || requested>0 || pending!=null || closing){
                        Log(t,"Skip","Parked or busy "+idea.Key);return;
                    }
                    pending=idea;due=confirmed.AddSeconds(WaitSeconds);
                    if(armed && simClock && GateProblem()==Unavailable)DropOfflineIdea(t);
                    return;
                }

                if(open>0){

                    double mark=(update.Price-average)*direction*2*open-2*open;
                    if(Room()+mark<=0)Fault(t,"Virtual loss floor touched");
                    else if(policy.HasDailyLimit && net-starting+mark<=-global::Ninjex.EdgeLab.Deployment.SessionPolicy.DailyLimit)
                        Fault(t,"Virtual daily limit touched. Check simulation account before restarting.");
                    return;
                }
                if(late || pending==null || t<due)return;
                var next=pending;pending=null;
                if(dataParked || parked || (t-due).TotalSeconds>2 || Math.Abs((t-lastNQ).TotalSeconds)>5){
                    Log(t,"Skip","Stale feeds or parked "+next.Key);return;
                }
                // Managed orders also depend on the primary series after a rollover.
                // Never create a marker or checkpoint a lost entry for a cold primary.
                if(AutomaticPlayback && CurrentBars[0]<Math.Max(1,BarsRequiredToTrade)){
                    Fault(t,"Primary bars not ready for MNQ "+Pairs[FirstPair]+" (index="+CurrentBars[0]+
                        " required="+Math.Max(1,BarsRequiredToTrade)+"). No order attempted. Restart before 07:00 ET with "+
                        AnnualName(FirstPair+executionIndex/2)+" on MNQ "+Expiry+" and load warm-up bars.");
                    return;
                }
                if(CurrentBars[executionIndex]<BarsRequiredToTrade || CurrentBars[signalIndex]<BarsRequiredToTrade){
                    Log(t,"Skip","Bars not ready");return;
                }
                if(armed && simClock){
                    string stale=EntryClockProblem(t);
                    if(stale!=null){Log(t,"Skip",next.Key+" "+stale);return;}
                }
                double bid=GetCurrentBid(executionIndex),ask=GetCurrentAsk(executionIndex);
                if(!(bid>0 && ask>bid)){Log(t,"Skip","No MNQ quote "+next.Key);return;}
                int q=next.Side;
                int priceTicks=(int)Math.Round((q>0?ask:bid)*4);
                // Only check disk at flat decision boundaries, never during exit or protection.
                VerifyBlueprint();
                if(dynamic150){
                    if((q>0?usedLong:usedShort)){Log(t,"Skip","Side used "+next.Key);return;}
                    if(next.Key=="H" && !engine.HVolume(next.Minute)){Log(t,"Skip","H 30m <=65% wait");return;}
                    if(next.Key=="CMid" && engine.ChoppyMid(next.Minute)){
                        parked=true;Log(t,"Park","CMid wicks >=50% and overlap >=40%");return;
                    }
                }
                int risk=dynamic150?Math.Max(200,checked(q*(priceTicks-next.Swing)+12)):snapshot==null?Rules.Risk(next.Key,q,priceTicks,next.Swing):snapshot.Risk(next.Key,q,priceTicks,next.Swing);
                int target=dynamic150?global::Ninjex.EdgeLab.Deployment.Funded150.Target(next.Key,risk):snapshot==null?Rules.Target(next.Key,risk):snapshot.Target(next.Key,risk);
                if(monitoring){PreviewAccount(t,next.Key,risk,target,q);return;}
                int qty=dynamic150?global::Ninjex.EdgeLab.Deployment.Funded150.Quantity(Room()):Rules.Size(Policy,policy.Funded,Room(),net-starting,.5*(risk+2)+2);
                string blocked=qualified && !keepTrading?"Evaluation completed":policy.BlockReason(Room(),net-starting,qty,risk);
                if(blocked!=null){
                    Log(t,"Skip",next.Key+" "+blocked+" qty="+qty+" riskTicks="+risk+" today="+(net-starting));
                    return;
                }
                string detail=next.Key+" qty="+qty+" riskTicks="+risk+" targetTicks="+target+" side="+q;
                if(!armed){Log(t,"Preview",detail);return;}
                string entryProblem=GateProblem();
                if(entryProblem==Unavailable){Log(t,"Skip",next.Key+" "+Unavailable);return;}
                if(entryProblem!=null){Fault(t,"Entry blocked - "+entryProblem);return;}
                if(lease==null || lease.Pending || !AccountFlat()){
                    Fault(t,"MNQ position or working orders at entry. Verify simulator flat");return;
                }
                if(simClock){
                    if(!simReady){Fault(t,"Missing Sim101 recovery");return;}
                    VerifyFills();
                    priorTradeNet=net;
                }
                ignoredEntry=null;
                tag="EL6"+next.Key+t.ToString("yyyyMMddHHmmss",inv);
                if(!submitted.Add(next.Key+due.ToString("yyyyMMddHHmmss",inv))){Fault(t,"Duplicate entry "+tag);return;}
                lease.Begin(tag+" MNQ "+Expiry+" "+detail);
                SaveSession(false);
                Log(t,"Intent",detail);
                sentAt=lastMark=SafetyTime(t);direction=q;requested=qty;received=0;average=0;
                protectedOnce=waitingForRoute=staleWarning=false;uncovered=positionDrift=DateTime.MinValue;entryOrder=null;
                book=new global::Ninjex.EdgeLab.Deployment.BracketBook(q,risk,target);
                SetStopLoss(tag,CalculationMode.Ticks,risk,false);
                SetProfitTarget(tag,CalculationMode.Ticks,target);
                if(!armed || halted)return;
                lease.CheckStop();
                string finalIssue=GateProblem();
                if(finalIssue!=null && finalIssue!=Unavailable){Fault(t,"Simulator changed during submission");return;}
                if(finalIssue==null && !AccountFlat()){Fault(t,"Simulator changed during submission");return;}
                // Disk sync, risk checks and bracket configuration can consume the entry window.
                string expired=EntryClockProblem(t);
                if(finalIssue==Unavailable || expired!=null){
                    // EnterLong/EnterShort has not been called. No native order exists.
                    requested=0;SaveSession(true);lease.ConfirmFlat();
                    Log(t,"Skip",next.Key+" "+(finalIssue??expired)+" before submission");return;
                }
                if(dynamic150){if(q>0)usedLong=true;else usedShort=true;}
                if(q>0)EnterLong(executionIndex,qty,tag);else EnterShort(executionIndex,qty,tag);
            }catch(Exception ex){Fault(t,ex.Message);}
        }
        protected override void OnOrderUpdate(Order order,double limitPrice,double stopPrice,int quantity,
            int filled,double averageFillPrice,OrderState orderState,DateTime time,ErrorCode error,string comment){
            lock(safetySync){
                if(!armed || halted)return;
                try{
                    if(order==null){Fault(time,"Missing order");return;}
                    if((AutomaticPlayback || dynamic150) && (order.Instrument==null || order.Instrument.FullName!="MNQ "+Expiry)){
                        Fault(time,"Order outside selected MNQ pair",false);return;
                    }
                    Log(time,"Order",order.Name+" "+orderState+" qty="+quantity+" stop="+stopPrice+" limit="+limitPrice+" "+error);
                    if(error!=ErrorCode.NoError || orderState==OrderState.Rejected){
                        Fault(time,"Order error "+order.Name+" "+orderState+" - native StopCancelClose",false);return;
                    }
                    if(orderState==OrderState.Unknown){Fault(time,"Unknown order state");return;}
                    if(string.IsNullOrEmpty(tag)){Fault(time,"Order without an entry");return;}
                    if(order.Name==tag){
                        if(quantity!=(requested>0?requested:received) ||
                            order.OrderAction!=(direction>0?OrderAction.Buy:OrderAction.SellShort)){
                            Fault(time,"Entry quantity or side changed");return;
                        }
                        if(entryOrder!=null && entryOrder!=order){Fault(time,"Duplicate native entry");return;}
                        entryOrder=order;
                        if(orderState==OrderState.Cancelled)Fault(time,"Entry cancelled");
                        return;
                    }
                    if(order.FromEntrySignal!=tag || book==null){
                        if(orderState!=OrderState.Cancelled && orderState!=OrderState.Filled)
                            Fault(time,"Unexpected active order");
                        return;
                    }
                    if(order.Name=="EL6Time" && closing){
                        if(orderState==OrderState.Cancelled)Fault(time,"Time exit cancelled");
                        return;
                    }
                    book.Update(order,orderState,quantity,filled,limitPrice,stopPrice);
                    ObserveProtection(SafetyTime(time));
                }catch(Exception ex){Fault(time,ex.Message);}
            }
        }
        protected override void OnExecutionUpdate(Execution execution,string executionId,double price,
            int quantity,MarketPosition marketPosition,string orderId,DateTime time){
            lock(safetySync){
                if(!armed || halted)return;
                try{
                    if(execution==null || execution.Order==null || string.IsNullOrWhiteSpace(executionId) ||
                        quantity<=0 || !(price>0) || double.IsInfinity(price) || price*4!=Math.Round(price*4)){
                        Fault(time,"Incomplete execution");return;
                    }
                    Order o=execution.Order;
                    if((AutomaticPlayback || dynamic150) && (execution.Instrument==null || execution.Instrument.FullName!="MNQ "+Expiry ||
                        o.Instrument==null || o.Instrument.FullName!="MNQ "+Expiry)){
                        Fault(time,"Execution outside selected MNQ pair",false);return;
                    }
                    // An exit callback can arrive before the first Last after a data outage.
                    if(recoverDays && (requested>0 || open>0 || closing) && ExecutionGap(time)){
                        Fault(time,"Missing MNQ minute before execution callback",false);return;
                    }
                    string identity=o.Name+"|"+o.FromEntrySignal+"|"+quantity+"|"+price.ToString("R",inv);
                    string prior;
                    if(simReady && !executions.ContainsKey(executionId) &&
                        simFills.Contains(Fingerprint(executionId,"MNQ "+Expiry,o.OrderAction,price,quantity)))return;
                    if(executions.TryGetValue(executionId,out prior)){
                        if(identity!=prior)Fault(time,"Conflicting execution ID");
                        return;
                    }
                    executions.Add(executionId,identity);
                    if(o.Name==tag && requested>0 && received+quantity<=requested){
                        if((entryOrder!=null && entryOrder!=o) ||
                           o.OrderAction!=(direction>0?OrderAction.Buy:OrderAction.SellShort)){
                            Fault(time,"Unexpected entry identity or side");return;
                        }
                        entryOrder=o;book.Enter(price,quantity);
                        average=(average*open+price*quantity)/(open+quantity);
                        open+=quantity;received+=quantity;
                        if(received==requested)requested=0;
                    }else if(o.FromEntrySignal==tag && open>=quantity && requested==0){
                        if(o.OrderAction!=(direction>0?OrderAction.Sell:OrderAction.BuyToCover)){
                            Fault(time,"Unexpected exit side");return;
                        }
                        if(o.Name!="EL6Time" || !closing)book.Exit(o,quantity);
                        net+=((price-average)*direction*2-2)*quantity;
                        open-=quantity;
                        if(open==0){closing=false;settling=SafetyTime(time);}
                    }else{Fault(time,"Unexpected or interleaved fill");return;}
                    if(simReady){
                        if(!simFills.Add(Fingerprint(executionId,"MNQ "+Expiry,o.OrderAction,price,quantity)))
                            throw new InvalidDataException("Duplicate persisted fill");
                        if(open==0){
                            simTrades++;
                            if(net<priorTradeNet)simLosses++;
                            if(net>priorTradeNet)simWins++;
                            if(lossCap>0 && simLosses>=lossCap){
                                parked=true;pending=null;Log(time,"Park","Sim101 losing trade limit reached");
                            }
                        }
                        SaveSession(false);
                    }
                    Log(time,"Fill",o.Name+" "+tag+" qty="+quantity+" price="+price+" open="+open);
                    ObserveProtection(SafetyTime(time));
                    if(Room()<=0)Fault(time,"Virtual loss floor reached");
                    else if(policy.HasDailyLimit && net-starting<=-global::Ninjex.EdgeLab.Deployment.SessionPolicy.DailyLimit){
                        parked=true;pending=null;
                        Log(time,"Park","Virtual daily limit reached");
                        if(open>0)Fault(time,"Daily limit reached on partial exit");
                    }
                }catch(Exception ex){Fault(time,ex.Message);}
            }
        }
    }

    // One template, one Playback101 lease. Each MNQ is its own first Bars context.
    public class NinjexSwingVwapPortfolioAnnual : NinjexSwingVwapPortfolio
    {
        protected override bool AutomaticPlayback { get { return true; } }
        [NinjaScriptProperty]
        [Display(Name="Resume after incomplete days (requires short gaps)",GroupName="Playback101 study",Order=5,
            Description="Annual Playback101 research only. Block new entries for the affected day and continue only after a verified flat checkpoint.")]
        public bool ContinueIncompleteDays {get;set;}
        protected override bool RecoverDaysSetting {get{return AllowStudyGaps && ContinueIncompleteDays;}}
        protected override void OnStateChange(){
            if(State==State.SetDefaults)ContinueIncompleteDays=true;
            base.OnStateChange();
        }
        // Literal subscriptions in Configure. Never inspect the chart, files or
        // user settings to decide which series to add. Each MNQ appears once.
        protected override void AddSignalSeries(){
            if(FirstPair<=0)AddDataSeries("NQ 03-26",BarsPeriodType.Minute,5);
            if(FirstPair<1)AddDataSeries("MNQ 06-26",BarsPeriodType.Minute,5);
            if(FirstPair<=1)AddDataSeries("NQ 06-26",BarsPeriodType.Minute,5);
            if(FirstPair<2)AddDataSeries("MNQ 09-26",BarsPeriodType.Minute,5);
            if(FirstPair<=2)AddDataSeries("NQ 09-26",BarsPeriodType.Minute,5);
            if(FirstPair<3)AddDataSeries("MNQ 12-26",BarsPeriodType.Minute,5);
            if(FirstPair<=3)AddDataSeries("NQ 12-26",BarsPeriodType.Minute,5);
            if(FirstPair<4)AddDataSeries("MNQ 03-27",BarsPeriodType.Minute,5);
            AddDataSeries("NQ 03-27",BarsPeriodType.Minute,5);
        }
    }

    public sealed class NinjexSwingVwapPortfolioAnnual0626 : NinjexSwingVwapPortfolioAnnual
    {
        protected override int FirstPair { get { return 1; } }
    }

    public sealed class NinjexSwingVwapPortfolioAnnual0926 : NinjexSwingVwapPortfolioAnnual
    {
        protected override int FirstPair { get { return 2; } }
    }

    public sealed class NinjexSwingVwapPortfolioAnnual1226 : NinjexSwingVwapPortfolioAnnual
    {
        protected override int FirstPair { get { return 3; } }
    }

    public sealed class NinjexSwingVwapPortfolioAnnual0327 : NinjexSwingVwapPortfolioAnnual
    {
        protected override int FirstPair { get { return 4; } }
    }

    // Retain single-pair templates and manual playback for smaller data loads.
    // Historical variants cannot arm Sim101 or perform a prop preflight.
    public sealed class NinjexSwingVwapPortfolio0326 : NinjexSwingVwapPortfolio
    {
        protected override string Expiry { get { return "03-26"; } }
        protected override void AddSignalSeries(){AddDataSeries("NQ 03-26",BarsPeriodType.Minute,5);}
    }
    public sealed class NinjexSwingVwapPortfolio0626 : NinjexSwingVwapPortfolio
    {
        protected override string Expiry { get { return "06-26"; } }
        protected override void AddSignalSeries(){AddDataSeries("NQ 06-26",BarsPeriodType.Minute,5);}
    }
    public sealed class NinjexSwingVwapPortfolio0926 : NinjexSwingVwapPortfolio
    {
        protected override string Expiry { get { return "09-26"; } }
        protected override void AddSignalSeries(){AddDataSeries("NQ 09-26",BarsPeriodType.Minute,5);}
    }
    public sealed class NinjexSwingVwapPortfolio1226 : NinjexSwingVwapPortfolio
    {
        protected override string Expiry { get { return "12-26"; } }
        protected override void AddSignalSeries(){AddDataSeries("NQ 12-26",BarsPeriodType.Minute,5);}
    }
}
