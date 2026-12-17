using System;
using System.IO;
using NinjaTrader.NinjaScript.Strategies;
using Request = NinjaTrader.NinjaScript.Strategies.PlaybackSlot.Request;
using Period = Ninjex.ESResearch.PlaybackPeriod;

internal static class CheckPlayback
{
    private static void Need(bool ok,string description)
    {
        if (!ok) throw new InvalidDataException(description);
    }
    private static void MustThrow(Action run,string label)
    {
        try { run(); }
        catch (InvalidOperationException) { return; }
        throw new InvalidDataException("Should reject "+label);
    }
    private static void Windows()
    {
        var pilot = new StructuralPlaybackWindow(Period.Phase3A);
        var full = new StructuralPlaybackWindow(Period.Phase3B);
        var stress = new StructuralPlaybackWindow(Period.Phase3C);
        var open = new StructuralPlaybackWindow(Period.PlaybackDates);
        Need(pilot.Id=="3A" && full.Id=="3B" && stress.Id=="3C" && open.Id=="PlaybackDates","window names");
        int a=0,b=0,c=0;
        for (DateTime t=new DateTime(2025,2,27); t<=new DateTime(2025,4,14); t=t.AddDays(1))
        {
            bool weekday = t.DayOfWeek!=DayOfWeek.Saturday && t.DayOfWeek!=DayOfWeek.Sunday;
            bool inPilot = t.Month==4 && (t.Day==1 || t.Day==2);
            bool inFull = weekday && t>=new DateTime(2025,3,19) && t<=new DateTime(2025,4,11);
            bool inStress = weekday && t>=new DateTime(2025,2,28) && t<=new DateTime(2025,3,12);
            DateTime last = t.AddDays(1).AddTicks(-1);
            Need(pilot.Includes(t)==inPilot && pilot.Includes(last)==inPilot,"pilot dates");
            Need(full.Includes(t)==inFull && full.Includes(last)==inFull,"full dates");
            Need(stress.Includes(t)==inStress && stress.Includes(last)==inStress,"stress dates");
            Need(open.Includes(t)==weekday && open.Includes(last)==weekday,"playback dates");
            if (pilot.Includes(t)) a++;
            if (full.Includes(t)) b++;
            if (stress.Includes(t)) c++;
        }
        Need(a==2 && b==18 && c==9 && pilot.HasCoverage(a,2,2) && full.HasCoverage(b,11,11)
            && stress.HasCoverage(c,9,9),"coverage");
        Need(!full.HasCoverage(a,2,2) && !full.HasCoverage(b,0,0) && !full.HasCoverage(b-1,11,11)
            && !full.HasCoverage(b,12,12) && !pilot.HasCoverage(a,0,0) && !stress.HasCoverage(c,9,10),
            "missing or extra trades");
        Need(open.HasCoverage(1,0,0) && open.HasCoverage(61,28,28) && !open.HasCoverage(0,0,0)
            && !open.HasCoverage(15,7,8),"coverage must match observed sessions");
        Console.WriteLine("PASS  Playback dates and 3A through 3C boundaries, weekends and incomplete runs");
    }

    private static void Cases()
    {
        DateTime t = new DateTime(2025,4,1,10,55,0);
        PlaybackSlot s = new PlaybackSlot(t,"Asia high");
        MustThrow(()=>s.Buy(t.AddMinutes(1),5000),"stale fill");
        MustThrow(()=>s.Next(t.AddSeconds(10),5000),"missing acknowledgement");
        s.Buy(t.AddSeconds(2),5000);
        s.Last(t.AddSeconds(1),5050);
        s.Last(t.AddSeconds(3),5019.75);
        s.Completed(t.AddMinutes(1),5050);
        Need(s.Next(t.AddMinutes(1),5010)==Request.None,"pre-fill high was counted");
        s.Last(t.AddSeconds(70),5020.25);
        Need(s.Next(t.AddSeconds(71),5020)==Request.None,"stop activated too soon");
        s.Completed(t.AddMinutes(2),5020.25);
        Need(s.Next(t.AddMinutes(2),5020)==Request.Place && s.Stop==5010,"odd ticks");
        s.Acknowledge(5009);
        Need(s.Next(t.AddSeconds(121),5020)==Request.None,"stale price acknowledgement");
        s.Acknowledge(5010);
        s.Completed(t.AddMinutes(3),5020);
        Need(s.Next(t.AddMinutes(3),5020)==Request.None,"stop loosened");
        Need(s.Next(t.AddMinutes(60),5020)==Request.Cancel,"cancel at deadline");
        Need(s.Next(t.AddMinutes(60),5020)==Request.None,"premature market exit");
        s.Sell(true,5009.75);
        Need(s.Next(t.AddMinutes(60),5009.75)==Request.None && s.Reason=="Stop","double sell");
        MustThrow(()=>s.Sell(false,5010),"duplicate fill");

        s = new PlaybackSlot(t,"Prior close");
        s.Buy(t,5000.25);
        s.Last(t.AddSeconds(4),5020.25);
        s.Completed(t.AddMinutes(1),5020.25);
        Need(s.Next(t.AddMinutes(1),5010)==Request.Sell && s.Reason=="Through","stop under water");
        s.Sell(false,5009.25);
        Need(s.Within==550,"last-trade drawdown");
        s = new PlaybackSlot(t,"Asia high");
        s.Buy(t,5000);
        MustThrow(()=>s.Completed(t.AddMinutes(2),5001),"missing minute");
        Console.WriteLine("PASS  Timing, tick rounding, gaps, cancellation race and duplicate-fill checks");
    }

    private static void TimeExit()
    {
        DateTime t = new DateTime(2025,4,2,10,30,0);
        var s = new PlaybackSlot(t,"Prior close");
        s.Buy(t,5000);
        s.Last(t.AddSeconds(30),5020);
        for (int i=1;i<=60;i++)
        {
            DateTime end = t.AddMinutes(i);
            s.Completed(end,i==1 ? 5020 : i==60 ? 5100 : 5025.75);
            Request r = s.Next(end,5020);
            if (i==1 || i==2)
            {
                Need(r==(i==1 ? Request.Place : Request.Amend),"wrong protective action");
                Need(s.Stop==(i==1 ? 5010 : 5012.75),"wrong stop price");
                s.Acknowledge(s.Stop);
            }
            else if (i<60) Need(r==Request.None,"unexpected instruction");
            else
            {
                Need(r==Request.Cancel && s.Stop==5012.75,"stop changed on final bar");
                Need(s.Next(end,5020)==Request.None,"sell before cancellation");
                s.Cancelled();
                Need(s.Next(end,5020)==Request.Sell,"missing sell on cancel");
                s.Sell(false,5020);
                Need(s.Reason=="Time" && s.State==PlaybackSlot.Phase.Closed,"wrong final state");
            }
        }
        s = new PlaybackSlot(t,"Prior close");
        s.Buy(t,5000);
        for (int i=1;i<=60;i++)
        {
            s.Completed(t.AddMinutes(i),5001);
            Need(s.Next(t.AddMinutes(i),4990)==(i==60 ? Request.Sell : Request.None),"unprotected exit");
        }
        s.Sell(false,4990);
        Need(s.Reason=="Time" && s.Low==-500,"wrong time exit without stop");
        Console.WriteLine("PASS  Amendments and timed exits with and without a working stop");
    }

    // A fully synthetic ET session. The first simulated trade stops out early.
    // A prior-close reclaim is still blocked by the original one-hour reservation.
    private static void Reference(DateTime day, int cutoff)
    {
        string date = day.ToString("yyyy-MM-dd",System.Globalization.CultureInfo.InvariantCulture);
        int signals=0, overlaps=0, stops=0, trades=0, complete=0;
        var engine = new StructuralReplay("ES 06-25",(table,line) => {
            string[] f = line.Split(',');
            if (f[0]!=date) return;
            if (table=="events")
            {
                if (f[3]=="Signal" && f[2]=="575" && f[4]=="Asia high") signals++;
                if (f[3]=="Overlap" && f[2]=="580" && f[4]=="Prior close") overlaps++;
                if (f[3]=="Protect" && f[2]=="576" && f[5]=="5010") stops++;
            }
            if (table=="trades")
            {
                Need(f[5]=="577" && f[6]=="5010" && f[7]=="Stop" && f[8]=="470","reference prices");
                trades++;
            }
            if (table=="sessions" && f[2]=="Complete" && int.Parse(f[3])==cutoff && f[9]=="1") complete++;
        },null);
        engine.Bar(false,day.AddMinutes(-481),5000,5001,4999,5000);
        for (int i=-355;i<=cutoff;i+=5)
            engine.Bar(true,day.AddMinutes(i),5000,i==-350 ? 5010 : 5001,4999,5000);
        for (int i=cutoff+1;i<=960;i++)
        {
            double h=i==575 ? 5010.25 : i==576 ? 5020.25 : i==577 ? 5017 : 5001;
            double l=i==cutoff+30 ? 4940 : i==577 ? 5009 : 4999;
            double o=i==577 ? 5015 : 5000;
            double c=i==577 ? 5010 : i==580 ? 5001 : 5000;
            engine.Bar(false,day.AddMinutes(i),o,h,l,c);
        }
        engine.Finish();
        Need(signals==1 && overlaps==1 && stops==1 && trades==1 && complete==1,"reference lifecycle");
        Console.WriteLine("PASS  "+date+" synthetic reference, London cutoff, stop and overlap");
    }

    public static int Main()
    {
        try
        {
            Windows();
            PlaybackHarness.Run();
            Cases();
            TimeExit();
            Reference(new DateTime(2025,3,19),240);
            Reference(new DateTime(2025,4,1),180);
            Reference(new DateTime(2025,4,11),180);
            return 0;
        }
        catch(Exception ex) { Console.Error.WriteLine("FAILED  "+ex.Message); return 1; }
    }
}
