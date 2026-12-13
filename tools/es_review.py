"""Make a local HTML viewer next to a views/ folder. No server or network needed."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

PAGE = """<!doctype html><html lang=en><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>ES session review</title>
<style>
body{margin:0;background:#eef3f6;color:#142f42;font:15px system-ui}
main{max-width:1440px;margin:auto;padding:16px}h1{font-size:23px;margin:0 0 15px}
nav,footer{display:flex;gap:9px;align-items:center;flex-wrap:wrap;margin:12px 0}
button,select{font:inherit;background:white;border:1px solid #b7c9d4;padding:7px 12px;border-radius:7px;color:inherit}
button{cursor:pointer}button[aria-pressed=true]{background:#006956;color:white}
img{max-width:100%;border-radius:10px;display:block}#count{margin-left:auto}
p{margin:6px 0;color:#3d566a}small{color:#506b7e}
</style>
<main><h1>ES &nbsp; / &nbsp; Session review</h1>
<nav><select aria-label=Contract id=contract></select><select aria-label=Date id=day></select>
<button id=prev>Previous</button><button id=next>Next</button><span id=count></span></nav>
<nav><button data-view=Asia>1 &nbsp; Asia</button><button data-view=London>2 &nbsp; London</button>
<button data-view=NewYork>3 &nbsp; New York close</button><small>Changing date hides later sessions. Use left/right and 1–3.</small></nav>
<img id=chart alt="Session candlesticks"><footer id=details></footer>
<p>EMA 9 and 21, ATR 14 and Globex VWAP use completed five-minute bars. Dashed lines mark available reference levels.</p>
<small>For research only. Events can coincide. No simulated orders or fills.</small></main>
<script>
const rows=__DATA__, get=id=>document.getElementById(id);
const buttons=Array.from(document.querySelectorAll('[data-view]'));
let pool=[];
function view(key){
 const r=pool[get('day').selectedIndex];
 buttons.forEach(b=>b.setAttribute('aria-pressed',b.dataset.view===key));
 get('chart').src='views/'+r.Date+'_'+key+'.png';
 get('count').textContent=(get('day').selectedIndex+1)+' / '+pool.length;
 get('details').textContent=key==='NewYork'?r.events.join('    •    ')+'    |    RTH move '+r.NYMove+' pts':
 key==='London'?'Asia range '+r.AsiaRange+' pts    •    London range '+r.LondonRange+' pts    •    Overnight range '+r.PMRange+' pts':'Asia range '+r.AsiaRange+' pts';
}
function refresh(){
 pool=rows.filter(r=>!get('contract').value||r.Contract===get('contract').value);
 get('day').replaceChildren(...pool.map(r=>new Option(r.Date,r.Date)));
 view('Asia');
}
function step(n){
 const select=get('day');
 select.selectedIndex=(select.selectedIndex+n+pool.length)%pool.length;
 view('Asia');
}
get('contract').add(new Option('All contracts',''));
new Set(rows.map(r=>r.Contract)).forEach(c=>get('contract').add(new Option(c,c)));
get('contract').onchange=refresh;get('day').onchange=()=>view('Asia');
get('prev').onclick=()=>step(-1);get('next').onclick=()=>step(1);
buttons.forEach(b=>b.onclick=()=>view(b.dataset.view));
document.onkeydown=e=>{
 if(e.target.tagName==='SELECT')return;
 if(e.key==='ArrowLeft')step(-1);
 if(e.key==='ArrowRight')step(1);
 if(['1','2','3'].includes(e.key))buttons[Number(e.key)-1].click();
};
refresh();
</script></html>"""


def viewer(study, out):
    def read(name):
        with (study/name).open(encoding="utf8") as src:
            return list(csv.DictReader(src))
    events = defaultdict(list)
    for e in read("events.csv"):
        events[e["Date"]].append(e["AsOfET"][11:16]+" "+e["Event"])
    states = {r["Date"]: r for r in read("at_ny_open.csv")}
    data = []
    for r in read("day_labels.csv"):
        day = r["Date"]
        for name in ("Asia", "London", "NewYork"):
            if not (out/"views"/f"{day}_{name}.png").is_file():
                raise ValueError(f"Missing {name} image for {day}")
        data.append(dict(Date=day, Contract=r["Contract"], NYMove=r["NYMove"],
                         events=events[day], **{k:states[day][k] for k in
                                                ("AsiaRange","LondonRange","PMRange")}))
    with (out/"index.html").open("x", encoding="utf8") as f:
        f.write(PAGE.replace("__DATA__", json.dumps(data).replace("<", "&lt;")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("study", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    viewer(args.study, args.out)
