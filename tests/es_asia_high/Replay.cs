using System;
using System.Globalization;
using System.IO;
using NinjaTrader.NinjaScript.Strategies;

class Replay
{
    static void Main(string[] args)
    {
        CultureInfo.CurrentCulture = CultureInfo.InvariantCulture;
        DateTime date = default(DateTime);
        AsiaHighEngine engine = null;
        string contract = "";
        Console.WriteLine(AsiaHighEngine.Header);
        foreach (string line in File.ReadLines(args[0]))
        {
            if (line[0]=='#')
            {
                var fields=line.Substring(1).Split('|');
                date=DateTime.ParseExact(fields[1],"yyyy-MM-dd",CultureInfo.InvariantCulture);
                if (fields[0]!=contract)
                {
                    if (engine!=null) engine.Close();
                    contract=fields[0];
                    engine=new AsiaHighEngine(contract,true,(type,text)=>{
                        if(type=="sessions") Console.WriteLine(text);
                    },null);
                }
                continue;
            }
            var a=line.Split(',');
            int m=int.Parse(a[0]);
            engine.Bar(m<=engine.Cutoff(date),date.AddMinutes(m),double.Parse(a[1]),
                       double.Parse(a[2]),double.Parse(a[3]),double.Parse(a[4]));
        }
        engine.Close();
    }
}
