// All prices in integer ticks until the trade is booked. End times are Eastern minutes.
'use strict';
const baseline={long:7,short:4,stop:0,arm:20,trail:2,be:0,lock:1400,cost:4,slip:0,range:0,prior:true,asia:true};
function execute(signal, next, cfg, quantity) {
    const {side,t,setup,bars,ticks}=signal;
    const short=side<0, entry=ticks?ticks[0][0]:bars[0][0], unit=quantity*1.25;
    const limit=short?72:Infinity;
    let stop=short?-48:cfg.stop?-cfg.stop*4:-Infinity;
    let why=short?'Stop':'Initial', peak=0,low=0,within=0;
    function mark(x) {
        peak=Math.max(peak,x);
        low=Math.min(low,x);
        within=Math.max(within,peak-x);
    }
    function close(j,px,reason) {
        mark(px);
        const fees=quantity*(cfg.cost+2.5*cfg.slip);
        return {setup,side,quantity,t,end:t+j,entry:entry/4,exit:(entry+side*px)/4,
                reason,fees,net:px*unit-fees,high:peak*unit,low:low*unit,within:within*unit};
    }
    for(let i=0;i<bars.length;i++){
        const path=ticks&&ticks[i];
        const o=side*((path?path[0]:bars[i][0])-entry);
        if(o<=stop) return close(i,o,why);
        if(o>limit) return close(i,limit,'Target');
        if(short && t+i===next) return close(i,o,'Yield');
        let last;
        if(path){
            for(let p of path) {
                const move=side*(p-entry);
                if(move<=stop) return close(i+1,move,why);
                if(move>limit) return close(i+1,limit,'Target');
                mark(move);
                last=move;
            }
        }else{
            const bar=bars[i],hi=side*(bar[short?2:1]-entry),lo=side*(bar[short?1:2]-entry);
            last=side*(bar[3]-entry);
            mark(o);
            // Stop before target on an ambiguous bar. A limit needs a trade through.
            if(lo<=stop) { mark(Math.min(limit,hi)); return close(i+1,stop,why); }
            if(hi>limit) { mark(lo); return close(i+1,limit,'Target'); }
            mark(hi); mark(lo); mark(last);
        }
        if(i===bars.length-1) return close(i+1,last,short?'Time':'60m');
        if(!short){
            if(cfg.be && peak>=cfg.be*4 && stop<0) { stop=0; why='BE'; }
            if(cfg.trail && peak>=cfg.arm*4){
                const line=Math.floor(peak*cfg.trail/(cfg.trail+1));
                if(line>stop){ stop=line; why='Trail'; }
            }
        }
    }
    throw Error('Missing execution path');
}
function run(days,cfg,reprice=0) {
    const rows=[];
    for(const d of days){
        let core=0;
        const events=d.signals.filter(s=>s.side<0 || ((!cfg.range || s.atr<=cfg.range) && (s.setup==='Asia high'?cfg.asia:cfg.prior)));
        for(const [i,s] of events.entries()){
            const q=s.side>0?cfg.long:cfg.short;
            if(!q || (s.side>0 && cfg.lock && core<=-cfg.lock)) continue;
            const tr=execute(s,cfg.long && events[i+1]?events[i+1].t:Infinity,cfg,q);
            if(s.side>0) core+=tr.net;
            if(reprice){
                for(const k of ['fees','net','high','low','within']) tr[k]=tr[k]/q*reprice;
                tr.quantity=reprice;
            }
            rows.push({date:d.date,contract:d.contract,...tr});
        }
    }
    return rows;
}
function stats(rows){
    let net=0,peak=0,dd=0,closed=0,closedDD=0,wins=0,gains=0,losses=0,best=0;
    for(const r of rows) {
        dd=Math.max(dd,peak-net-r.low,r.within);
        peak=Math.max(peak,net+r.high);
        net+=r.net;
        dd=Math.max(dd,peak-net);
        closed=Math.max(closed,net);
        closedDD=Math.max(closedDD,closed-net);
        best=Math.max(best,r.net);
        if(r.net>0){wins++;gains+=r.net;}else losses-=r.net;
    }
    return {count:rows.length,net,dd,closedDD,wins,pf:losses?gains/losses:null,best};
}
if(typeof module!=='undefined') module.exports={baseline,run,stats,execute};

// Sample whole contiguous blocks to preserve quiet days and local losing streaks.
// Use the same random paths across settings. No extrapolation on short slices.
function blockStress(days,rows,paths=2000,horizon=252,block=20){
    if(days.length<horizon) return null;
    const byDay=new Map(days.map(d=>[d.date,[]]));
    for(const r of rows) byDay.get(r.date).push(r);
    const sessions=Array.from(byDay.values());
    let seed=24719;
    function random(){
        seed=(Math.imul(seed,1664525)+1013904223)>>>0;
        return seed/4294967296;
    }
    const profits=[],risks=[];
    for(let i=0;i<paths;i++){
        const trades=[];
        for(let n=0;n<horizon;n+=block){
            const take=Math.min(block,horizon-n);
            const start=Math.floor(random()*(sessions.length-take+1));
            for(let j=start;j<start+take;j++) trades.push(...sessions[j]);
        }
        let s=stats(trades);
        profits.push(s.net); risks.push(s.dd);
    }
    profits.sort((a,b)=>a-b);risks.sort((a,b)=>a-b);
    return {median:profits[Math.floor(paths*.5)],lower:profits[Math.floor(paths*.05)],
            upperDD:risks[Math.ceil(paths*.95)-1],negative:profits.filter(p=>p<0).length/paths};
}
if(typeof module!=='undefined') module.exports.blockStress=blockStress;
