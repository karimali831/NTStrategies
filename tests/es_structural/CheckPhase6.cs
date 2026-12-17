// Synthetic order callbacks and bars only. Never loaded into NinjaTrader.
using System;
using System.IO;
using NinjaTrader.Cbi;
using NinjaTrader.NinjaScript;
using NinjaTrader.NinjaScript.Strategies;

internal static class CheckPhase6
{
    static readonly DateTime D = new DateTime(2026,9,14);

    static void Need(bool ok,string detail)
    {
        if (!ok) throw new InvalidDataException("Phase 6: "+detail);
    }
    static void Reject(Action a)
    {
        try { a(); } catch (InvalidOperationException) { return; } catch (InvalidDataException) { return; }
        throw new InvalidDataException("Expected refusal");
    }
    static void Start(Strategy s)
    {
        s.SetState(State.Configure); s.SetState(State.DataLoaded); s.SetState(State.Historical); s.SetState(State.Realtime);
    }
    static NinjexEsStructuralPlayback Es(bool paired,bool match)
    {
        var s=new NinjexEsStructuralPlayback();
        s.SetState(State.SetDefaults);
        s.Instrument.FullName="ES 12-26";
        s.PublishToMes=paired;
        s.EnablePlaybackOrders=!paired;
        s.MatchPhase5Dates=match;
        return s;
    }
    static NinjexMesStructuralPlayback Mes(bool expand)
    {
        var s=new NinjexMesStructuralPlayback();
        s.SetState(State.SetDefaults);
        Need(!s.EnablePlaybackOrders,"unsafe MES defaults");
        s.IncludeShorts=expand;
        s.EnablePlaybackOrders=true;
        s.Instrument.FullName="MES 12-26";
        s.Instrument.MasterInstrument.Name="MES";
        s.Instrument.MasterInstrument.PointValue=5;
        return s;
    }

    static void Overnight(Strategy es,DateTime date,bool wide)
    {
        for (int t=-355;t<=180;t+=5) es.Bar(date.AddMinutes(t),true,5010);
        for (int t=181;t<=570;t++) es.Custom(date.AddMinutes(t),false,5000,5001,wide && t==330 ? 4940 : 4999,5000);
    }
    static void Warmup(bool gap)
    {
        var es=Es(false,false);
        Start(es);
        for (int n=0;n<=1;n++)
        {
            var d=D.AddDays(n);
            if (n>0 || !gap) Overnight(es,d,false);
            for (int t=571;t<=960;t++) es.Bar(d.AddMinutes(t),false,t==575 ? 5011 : 5001);
        }
        es.SetState(State.Terminated);
        Need(es.Buys.Count==1 && es.Buys[0]==D.AddDays(1).AddMinutes(575),"no-prior or gap must exclude only first session");
        Need(es.Output.Exists(v=>v.Contains("Skipped 2026-09-14")) && es.Output.Exists(v=>v.Contains("Finished | 1 complete session")),"skip status");
    }

    static void Paired(bool expand,bool wide,bool delayed,bool target,bool small=false)
    {
        string previousRoot=NinjaTrader.Core.Globals.UserDataDir;
        string root=Path.Combine(previousRoot,Guid.NewGuid().ToString("N"));
        NinjaTrader.Core.Globals.UserDataDir=root;
        var es=Es(true,true);
        var mes=Mes(expand);
        mes.SmallSize=small;
        Start(es); Start(mes);
        mes.DelayExit=delayed;
        mes.TestPrice=5100;
        es.Bar(D.AddMinutes(959),false,5001);
        mes.Bar(D.AddMinutes(959),false,5101);
        var d=D.AddDays(1);
        Overnight(es,d,wide);
        for (int t=571;t<=960;t++)
        {
            DateTime at=d.AddMinutes(t);
            // Narrow case triggers the opening fade. Wide case retests and
            // reclaims prior close two minutes later, requiring a flat handoff.
            double o=t==571 ? 5012 : wide && t>=575 ? 5000 : 5013;
            double c=wide && t>=575 ? (t==575 || t==576 ? 5000 : 5001) : 5013;
            es.Custom(at,false,o,Math.Max(o,c)+1,Math.Min(o,c)-1,c);
            mes.Bar(at,false,5101);
            if (delayed && t==577)
            {
                Need(mes.Buys.Count==0,"long before short exit");
                mes.ConfirmCover();
                mes.Tick(at.AddSeconds(1),5100);
            }
            if (target && t==586) { mes.TestPrice=5082; mes.Target(); }
        }
        mes.SetState(State.Terminated); es.SetState(State.Terminated);
        Need(es.Buys.Count==0 && es.ShortOrders==0 && es.Output.Exists(v=>v.Contains("Published | 1 complete")),"ES must be order-free");
        Need(mes.ShortOrders==(expand ? 1 : 0) && mes.Buys.Count==(wide ? 1 : 0),"wrong MES signals "+string.Join(" | ",mes.Output.ToArray()));
        Need(mes.Exits==mes.ShortOrders+mes.Buys.Count,"wrong number of MES exits");
        Need(mes.Output.Exists(v=>v.Contains("Finished | 1 complete sessions")),"incomplete MES "+string.Join(" | ",mes.Output.ToArray()));
        if (target) Need(mes.Output.Exists(v=>v.Contains(small ? "Net 172.00" : "Net 344.00")),"target must use MES fills and $4 per micro");
        NinjaTrader.Core.Globals.UserDataDir=previousRoot;
        string audit=Environment.GetEnvironmentVariable("NX_TEST_AUDIT");
        if (!String.IsNullOrEmpty(audit))
        {
            foreach (string checker in new string[] {audit,Path.Combine(Path.GetDirectoryName(audit),"review_structural_playback.py")})
            {
                var info=new System.Diagnostics.ProcessStartInfo("python","-B \""+checker+"\" \""+Path.Combine(root,"NinjexData")+"\"");
                info.UseShellExecute=false;
                using (var process=System.Diagnostics.Process.Start(info))
                {
                    process.WaitForExit();
                    Need(process.ExitCode==0,"paired CSV reconciliation failed");
                }
            }
        }
    }

    static void ProtectedEs()
    {
        var es=Es(false,true);
        Start(es);
        es.Bar(D.AddMinutes(959),false,5001);
        for (int n=1;n<=3;n++)
        {
            DateTime d=D.AddDays(n);
            Overnight(es,d,true);
            for (int t=571;t<=960;t++)
            {
                // Day one stops and refuses a second reservation. Day two is too
                // wide for one ES. The next quiet session can trade again.
                es.TestPrice=n==1 && t>=590 ? 4979.75 : 5000;
                es.Custom(d.AddMinutes(t),false,5000,t==575 ? (n==2 ? 5020 : 5011) : 5001,
                    4999,n==1 && t==636 ? 5001 : 5000);
            }
        }
        es.SetState(State.Terminated);
        Need(es.Stopped==1 && es.Buys.Count==2 && es.Buys[1].Date==D.AddDays(3),"ES stop, volatility or session lock");
        Need(es.Output.Exists(v=>v.Contains("Finished | 3 complete sessions") && v.Contains("2 risk exclusions")),
            "ES risk exclusions and reference counts");
    }

    static void LockedCore()
    {
        var es=Es(true,true);
        var mes=Mes(true);
        Start(es); Start(mes);
        es.Bar(D.AddMinutes(959),false,5001);
        mes.Bar(D.AddMinutes(959),false,5001);
        for (int n=1;n<=2;n++)
        {
            DateTime d=D.AddDays(n);
            Overnight(es,d,true);
            for (int t=571;t<=960;t++)
            {
                var at=d.AddMinutes(t);
                // Two reservations on the loss day. Only native prices touch the initial stop.
                es.Custom(at,false,5000,t==575 ? 5011 : 5001,4999,n==1 && t==636 ? 5001 : 5000);
                mes.TestPrice=n==1 && t>=590 ? 4968 : 5000;
                mes.Bar(at,false,5001);
            }
        }
        mes.SetState(State.Terminated); es.SetState(State.Terminated);
        Need(mes.Stopped==1 && mes.Buys.Count==2 && mes.Buys[1].Date==D.AddDays(2),"native core lock or next day reset");
        Need(es.Output.Exists(v=>v.Contains("3 ES signals")) && mes.Output.Exists(v=>v.Contains("Finished | 2 complete")),
            "lost core signal on locked day");
    }

    static void Engine()
    {
        var s=new StructuralShorts(5000,199);
        for (int t=571;t<585;t++) Need(s.Minute(t,5002,5000,5000,null)==null,"close at Asia high triggered");
        Need(s.Minute(585,5002,5000,5003,null)=="OFF_F","narrow threshold");
        Need(s.Minute(590,5002,4999,4999,null)==null,"second short");
        s=new StructuralShorts(5000,200);
        s.Minute(571,5002,5000,5001,null);
        Need(s.Minute(575,5002,5000,5001,null)==null && s.Minute(580,5002,4999,4999,null)==null &&
            s.Minute(585,5002,4999,5003,null)==null,"retest retirement or width equality");
        s=new StructuralShorts(5000,150);
        s.Minute(571,5002,4999,5000,null);
        Need(s.Minute(575,5002,4999,4999,"Prior close")=="Prior close","priority at tie");

        DateTime at=D.AddMinutes(575);
        var sig=new StructuralPipe.Message(at,"Signal","Asia high",5000);
        Need(StructuralRisk.LongSize(false,false,0,false)==7 &&
            StructuralRisk.LongSize(false,true,0,false)==2 &&
            StructuralRisk.LongSize(false,false,-256,false)==6 &&
            StructuralRisk.LongSize(false,false,0,false,true)==3 &&
            StructuralRisk.LongSize(false,true,0,false,true)==1 &&
            StructuralRisk.LongSize(false,false,-128,false,true)==2 &&
            StructuralRisk.LongSize(false,false,-1236,false)==1 &&
            StructuralRisk.LongSize(false,false,-1237,false)==0 &&
            StructuralRisk.LongSize(false,false,400,true)==0 &&
            StructuralRisk.LongSize(true,true,0,false)==0 &&
            StructuralRisk.LongSize(true,false,-370,false)==1 &&
            StructuralRisk.LongSize(true,false,-371,false)==0,"size, stop lock and daily allowance");
        var risk=new StructuralRisk();
        for (int t=571;t<=575;t++) risk.Minute(t,5000,4980);
        for (int t=576;t<=580;t++) risk.Minute(t,5000,4999);
        Need(risk.Reduced,"opening range");
        for (int t=571;t<=575;t++) risk.Minute(t,5000,4985);
        Need(risk.Reduced,"rolling range");
        for (int t=576;t<=580;t++) risk.Minute(t,5000,4999);
        Need(!risk.Reduced,"old rolling range");
        Reject(()=>risk.Minute(582,5000,4999));
        var missing=new StructuralMesTrade(sig,at,7);
        missing.Enter(at,7,5100);
        Reject(()=>missing.Check(at.AddSeconds(2)));
        missing.StopAck=5068;
        missing.StopSize=6;
        Reject(()=>missing.Check(at.AddSeconds(2)));
        missing.StopSize=7;
        missing.Check(at.AddSeconds(2));
        var trade=new StructuralMesTrade(sig,at,7);
        trade.Enter(at,3,5100); trade.Enter(at,4,5100);
        trade.Last(at.AddSeconds(1),5119.75);
        trade.Complete(at.AddMinutes(1),5150);
        Need(trade.Desired==0,"entry high before fill");
        trade.Complete(at.AddMinutes(2),5120.25);
        Need(trade.Desired==5113.5,"two thirds of 81 ticks");
        trade.Complete(at.AddMinutes(3),5110);
        Need(trade.Desired==5113.5,"trail loosened");
        trade.Exit(at.AddMinutes(3),5,5113.5);
        trade.Exit(at.AddMinutes(3),2,5113);
        Need(trade.Value(4000)==467.5,"partial exit value");
        Reject(()=>trade.Exit(at.AddMinutes(3),1,5100));
        var shortLeg=new StructuralMesTrade(new StructuralPipe.Message(at,"Signal","AH_F",1),at,4);
        shortLeg.Enter(at,4,5000);
        Reject(()=>shortLeg.Check(at.AddSeconds(10)));
        var pipe=StructuralPipe.Publish("ES 12-26","test",false);
        Reject(()=>StructuralPipe.Join("MES 03-27"));
        Reject(()=>StructuralPipe.Publish("ES 12-26","duplicate",false));
        var paired=StructuralPipe.Join("MES 12-26");
        Reject(()=>StructuralPipe.Join("MES 12-26"));
        pipe.Send(at,"Signal","AH_F",123);
        Need(paired.Read(at.AddSeconds(-1))==null && paired.Read(at).Short && paired.Empty,"lookahead or repeated message");
        pipe.Send(at.AddMinutes(1),"Signal","Prior close",123);
        Reject(()=>pipe.Beat(at.AddMinutes(3)));
        pipe.End();
        Need(paired.Closed,"orphan listener");
        var cal=new StructuralSample("ES 12-26");
        Need(!cal.Contains(D) && cal.Contains(D.AddDays(1)) && !cal.Contains(new DateTime(2026,10,12)),"study dates");
    }

    internal static void Run()
    {
        Warmup(false); Warmup(true);
        var recording=Es(false,true);
        recording.EnablePlaybackOrders=false;
        Start(recording);
        recording.Bar(D.AddMinutes(959),false,5001);
        Overnight(recording,D.AddDays(1),false);
        for (int t=571;t<=960;t++) recording.Bar(D.AddDays(1).AddMinutes(t),false,t==575 ? 5011 : 5001);
        recording.SetState(State.Terminated);
        Need(recording.Buys.Count==0 && recording.Output.Exists(v=>v.Contains("Captured | 1 complete sessions | 1 signals")),
            "order-free ES-only fallback");
        Engine();
        var es=Es(true,false);
        es.EnablePlaybackOrders=true;
        Reject(()=>Start(es));
        es.SetState(State.Terminated);
        var mes=Mes(true);
        Reject(()=>Start(mes));
        mes.SetState(State.Terminated);
        mes=Mes(true); mes.Account.Name="Sim101"; Start(mes);
        Need(mes.Output.Exists(v=>v.Contains("DISARMED")),"account gate");
        mes.SetState(State.Terminated);
        ProtectedEs();
        LockedCore();
        Paired(true,true,false,false);
        Paired(true,true,true,false);
        Paired(true,false,false,true);
        Paired(true,false,false,true,true);
        Paired(true,true,false,false,true);
        Paired(true,false,false,false);
        Paired(false,true,false,false);
        Console.WriteLine("PASS  12-26 warm-up, paired charts, MES account/expiry, fills, brackets, handoff and trail");
    }
}
