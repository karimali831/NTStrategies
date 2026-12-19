'use strict';
// Run with Node 20+. No browser libraries, data downloads or network required.
const fs=require('node:fs'),assert=require('node:assert/strict'),vm=require('node:vm');
const html=fs.readFileSync(process.argv[2]||__dirname+'/../../EdgeLab-Study.html','utf8');
const [sample,engine,ui]=[...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)].map(m=>m[1]);
const {reader,loadTicks,study,frame,parity,candles,archive,restore}=Function(engine+';return {reader,loadTicks,study,frame,parity,candles,archive,restore}')();
let passed=0;
function test(label,fn){fn();console.log('ok',++passed,label)}
function native(d,h,prices,stamped=false){
 return prices.flatMap((p,i)=>[0,2,59].map(s=>{
   const time=String(h+Math.floor(i/60)).padStart(2,'0')+String(i%60).padStart(2,'0')+String(s).padStart(2,'0');
   if(s===59&&prices[1]!==prices[0])p+=.5;return d+' '+time+' 0000000;'+p+(stamped?';'+(p-.25)+';'+p:'')+';1';
 }));
}
function parse(a,name='NQ 03-27.Last.txt'){
 const r=reader(name);a.forEach(l=>r.push(l));return r.finish();
}
const series=Array.from({length:92},(_,i)=>22000+i);
const both=native('20260105',14,series).concat(native('20260706',13,series,true));
const samples=parse(both);
test('multiple dates, UTC summer / winter and no inferred delta',()=>{
 assert.equal(samples.length,2);
 for(const s of samples){assert.equal(s.bars[0].m,540);assert.equal(s.bars[0].d,null);assert.equal(s.bars[0].v,3)}
});
test('compare shared minutes without exposing future differences',()=>{
 const x=structuredClone(samples[0]),y=structuredClone(x);
 y.bars[20].v++;y.bars.splice(30,1);y.bars[35].n--;
 assert.equal(parity(x,y,559).volume,0);
 const z=structuredClone(x);z.bars.splice(5,1);
 assert.equal(parity(x,z,600).first,'09:06');
 assert.deepEqual(parity(x,y,600),{common:60,missing:1,volume:1,ohlc:0,count:1,first:'09:21'});
});
test('wrong contract, broken order and missing minutes',()=>{
 assert.throws(()=>parse(both,'MNQ 03-27.Last.txt'));
 assert.throws(()=>parse(both.slice().reverse()));
 const b=samples[0].bars.slice();b.splice(40,1);let s=study(b).states[40];
 assert.ok(s.gap);assert.equal(s.bias[0].dir,null);assert.equal(s.signal,0);
});
test('rising, falling and flat windows, plus warm-up',()=>{
 for(const [dir,p] of [[1,series],[-1,series.slice().reverse()],[0,series.map(()=>23000)]]){
  const states=study(parse(native('20260105',14,p))[0].bars).states;
  assert.equal(states[58].bias[3].dir,null);assert.deepEqual(states[59].bias.map(x=>x.dir),[dir,dir,dir,dir]);
 }
});
test('wick and volatility warnings prevent new entries',()=>{
 const bars=samples[0].bars.map((b,i)=>({...b,h:b.c+1,l:b.c-1}));
 for(let i=40;i<48;i++){bars[i].h+=20;bars[i].l-=20}
 const s=study(bars).states[45];assert.ok(s.hot&&s.messy);assert.equal(s.signal,0);assert.equal(s.pending,null);
});
test('lag, one NQ costs, no lookahead, five bar horizon',()=>{
 const b=samples[0].bars,run=study(b);
 const [first,exit]=run.log;
 assert.equal(first.type,'Entry');assert.equal(first.entry,b[first.i].delay.price+.25);
 assert.equal(exit.i-first.i,5);assert.equal(exit.fill,b[exit.i].o-.25);
 assert.equal(exit.pnl,(exit.fill-first.entry)*20-5);
 for(let n=1;n<b.length;n+=3)assert.deepEqual(study(b.slice(0,n)).states,run.states.slice(0,n));
});
test('same-minute stop, delayed quote missing, gaps',()=>{
 const b=structuredClone(samples[0].bars);
 const start=study(b).log[0].i;b[start].delay.low=100;
 assert.equal(study(b).log[0].why,'Protective stop');
 b[start].delay=null;assert.equal(study(b).log[0].type,'Missed');
 b.splice(start,1);assert.equal(study(b).log[0].type,'Unscored');
});
test('unknown EL1 and stamped historical use same price series',()=>{
 const lines=series.flatMap((p,i)=>[0,2,59].map((s,k)=>[1+3*i+k,
   '20261216 '+String(9+Math.floor(i/60)).padStart(2,'0')+String(i%60).padStart(2,'0')+String(s).padStart(2,'0')+'.0000000',s===59?p+.5:p,p-.25,s===59?p+.5:p,1].join(',')));
 const source=v=>parse(['EL1,NQ 03-27,'+v+',ET','seq,time_et,last,bid,ask,volume',...lines],'ticks.csv')[0];
 const a=source('unknown'),b=source('declared_stamped_history');
 assert.equal(a.bars[0].d,null);assert.equal(b.bars[0].d,3);
 assert.deepEqual(study(a.bars),study(b.bars));
 assert.throws(()=>source('unknown,MNQ'));
});
test('clock closes, developing and clipped bars, rolling hour independent',()=>{
 const b=samples[0].bars.slice(28);
 assert.deepEqual(candles(b,60).map(t=>[t.from,t.end,t.until,t.status]),[[568,600,600,'Truncated'],[600,660,632,'Developing']]);
 const s=study(b).states.at(-1);
 assert.equal(s.closed[3],null);assert.equal(s.bias[3].dir,1);
 assert.equal(s.closed[0].end,630);assert.equal(s.closed[0].move,4.5);
 const split=b.slice();split.splice(34,1);
 const g=candles(split,5).filter(t=>t.end===605);
 assert.deepEqual(g.map(t=>t.status),['Truncated','Truncated']);
 assert.equal(study(split).states[35].closed[0],null);
});
test('pivots wait for right neighbour and reset after a gap',()=>{
 const b=parse(native('20260105',14,[1,3,2,4,3,5].flatMap(k=>Array(5).fill(20000+k))))[0].bars;
 const run=study(b).states;
 assert.equal(run[13].swings.length,0);assert.equal(run[14].swings[0].confirmed,555);
 assert.equal(run[29].structure.dir,1);
 assert.deepEqual(run[29].swings.map(t=>t.label),['H','L','HH','HL']);
 for(let n=1;n<=b.length;n++)assert.deepEqual(study(b.slice(0,n)).states.at(-1),run[n-1]);
 b.splice(24,1);assert.equal(study(b).states.at(-1).swings.length,0);
});
test('ES native Last only, no NQ ledger, real file edges and archive validation',()=>{
 const es=parse(both,'ES 06-24.Last.txt');
 assert.equal(es[0].contract,'ES 06-24');assert.deepEqual(study(es[0].bars,false).log,[]);
 assert.throws(()=>parse(['20260105 140000;100;110;90;105;3'],'ES 06-24.Last.txt'));
 const tail=both.slice(2);tail[0]=tail[0].replace('22000.5;1','22000.5;900');
 const trimmed=parse(tail)[0];assert.equal(trimmed.bars[0].m,541);assert.ok(trimmed.bars[0].pocVol<900);
 const saved=archive(es);
 assert.deepEqual(restore(saved),es);assert.throws(()=>restore(saved.replace('ES 06-24','<b>')));
 assert.throws(()=>restore(saved.replace('[540,','[-1,')));
});
class Element{
 constructor(){this.dataset={};this.children=[];this.style={};this.value='';this.files=[]}
 replaceChildren(...items){this.children=items}
 click(){if(this.onclick)this.onclick({target:this})}
}
const el=Object.fromEntries([...html.matchAll(/ id="([a-z0-9]+)"/g)].map(m=>[m[1],new Element()]));
el.sample.textContent=sample;
const ctx=vm.createContext({document:{getElementById:id=>el[id],createElement:()=>new Element()},
 Option:class{},innerWidth:1000,setInterval,clearInterval,setTimeout,Blob,URL,Intl,TextDecoder});
function run(s){return vm.runInContext(s,ctx)}
test('UI startup, stepping, all intervals and data sources',()=>{
 run(engine+'\n'+ui);
 for(let i=0;i<el.sessions.children.length;i++){
   run('selectDay('+i+')');
   for(let b of el.intervals.children)b.click();
   for(let b of el.views.children)b.click();
   el.jump.click();el.prev.click();el.next.click();el.end.click();
   assert.ok(el.plot.innerHTML.includes('<svg'));
   assert.ok(!/undefined|NaN|Infinity/.test(el.plot.innerHTML+el.narrative.innerHTML+el.stats.innerHTML));
 }
});
test('inspect bar, reset crosshair, close labels and ES study only',()=>{
 run('data.push({...data[0],contract:"ES 06-24",source:"historical_last"});selectDay(data.length-1);interval=60;go(40)');
 assert.equal(el.views.children.length,1);assert.equal(run('log.length'),0);
 assert.ok(el.inspect.innerHTML.includes('Developing')||el.inspect.innerHTML.includes('Truncated'));
 el.hair=new Element();el.plot.firstElementChild={getBoundingClientRect:()=>({width:852,height:402,top:0,left:0})};
 el.plot.onpointermove({clientX:30,clientY:134});assert.ok(el.hair.innerHTML.includes('line'));assert.ok(el.inspect.innerHTML.includes('Vol '));
 el.plot.onpointerleave();assert.equal(el.hair.innerHTML,'');
 run('data.pop();options();selectDay(0)');
});
async function check(){
 const file=new File([both.join('\r\n')],'NQ 03-27.Last.txt');
 await el.files.onchange({target:{files:[file]}});
 assert.equal(run('day.date'),'20260105');assert.equal(run('data.length'),JSON.parse(sample).length+4);
 console.log('ok',++passed,'browser File loader and session selector');
 const batch=new File([archive(parse(both,'ES 06-24.Last.txt'))],'sessions.elbars');
 for(let i=0;i<2;i++)await el.files.onchange({target:{files:[batch]}});
 assert.equal(run('data.length'),JSON.parse(sample).length+6);
 console.log('ok',++passed,'reload minute archive, skip exact duplicates');
 if(process.argv[3]){
   const text=fs.readFileSync(process.argv[3],'utf8');
   const actual=(await loadTicks(new File([text],'ticks.csv')))[0];
   if(sample.trim()!=='[]')assert.deepEqual(actual,JSON.parse(sample)[0]);
   const nt=text.trim().split(/\r?\n/).slice(2).map(row=>{
    const [,t,p,,,v]=row.split(',');
    return t.slice(0,9)+String(+t.slice(9,11)+5)+t.slice(11).replace('.',' ')+';'+p+';'+v;
   }).join('\r\n');
   const hist=(await loadTicks(new File([nt],'NQ 03-27.Last.txt')))[0];
   assert.deepEqual(study(hist.bars),study(actual.bars));
   assert.equal(parity(actual,hist,959).ohlc,0);
   await el.files.onchange({target:{files:[new File([nt],'NQ 03-27.Last.txt')]}});
   assert.equal(el.pair.hidden,false); assert.ok(el.pair.innerHTML.includes('OHLC 0'));
   console.log('ok',++passed,'re-encoded December UTC Last vs actual EL1, identical states');
 }
}
check().catch(e=>{console.error(e);process.exitCode=1});
