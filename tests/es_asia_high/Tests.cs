using System;
using System.Collections.Generic;
using System.Linq;
using NinjaTrader.NinjaScript.Strategies;

class Tests
{
    static void Check(bool ok,string message)
    {
        if (!ok) throw new Exception(message);
    }

    static List<string> Run(int trigger,bool sim=false,bool gap=false,bool above=false)
    {
        var logs=new List<string>();
        var e=new AsiaHighEngine("ES 06-25",sim,(k,s)=>logs.Add(k+","+s),null);
        var d=new DateTime(2025,3,19);
        Check(e.Cutoff(d)==240 && e.Cutoff(new DateTime(2025,4,7))==180,"DST");
        for(int m=-359;m<=961;m++)
        {
            if (gap && m==580) continue;
            double o=above && m==571 ? 101.25 : 100;
            double h=m==trigger ? 102 : m==240 ? 101 : o;
            if (m%5==0) e.Bar(true,d.AddMinutes(m),100,101,99,100);
            e.Bar(false,d.AddMinutes(m),o,h,99,100);
        }
        e.Close();
        e.Close();
        Check(logs.Count(x=>x.StartsWith("sessions,"))==1,"duplicate summary");
        return logs;
    }

    static void Main()
    {
        var a=Run(571,true);
        Check(a.Any(x=>x.Contains(",Trade,575,100,635,100,0,-30,")),"first entry");
        Check(a.Count(x=>x.StartsWith("path,"))==60,"duration");
        Check(a.Any(x=>x.EndsWith(",575,100.25,635,99.75,5,-30")),"virtual fill");
        Check(!Run(571).Any(x=>x.StartsWith("simulation,")),"research only");
        Check(Run(900,true).Any(x=>x.EndsWith(",900,100.25,960,99.75,5,-30")),"last entry");
        Check(Run(901).Any(x=>x.Contains(",NoProbe,")),"past cutoff");
        Check(Run(571,false,true).Any(x=>x.Contains(",Invalid,")),"gap");
        Check(Run(571,false,false,true).Any(x=>x.Contains(",Above,")),"above high");
        Console.WriteLine("Asia High boundary tests passed");
    }
}
