const assert=require('node:assert/strict');
const {baseline,execute,run,stats,blockStress}=require('./structural_lab.js');
function trade(side){
    return {side,setup:side>0?'Prior close':'OFF_F',t:585,
        bars:Array.from({length:side>0?60:55},()=>[400,400,400,400])};
}
const long=trade(1);
long.bars[0]=[400,484,390,480];
long.bars[1]=[480,484,440,440];
const t=execute(long,Infinity,baseline,7);
assert.equal(t.end,587);
assert.equal(t.reason,'Trail');
assert.equal(t.exit,114);
long.bars[1][0]=430;
assert.equal(execute(long,Infinity,baseline,7).exit,107.5);
const short=trade(-1);
short.bars[0]=[400,450,320,400];
assert.equal(execute(short,Infinity,baseline,4).reason,'Stop');
short.ticks=[[400,328,327,450]];
assert.equal(execute(short,Infinity,baseline,4).net,344);
short.ticks=[[400,328,450]];
assert.equal(execute(short,Infinity,baseline,4).net,-266); // Two ticks through the stop at 448.
short.ticks=[[400,397],[394]];
assert.equal(execute(short,586,baseline,4).reason,'Yield');
const loss=trade(1);
loss.bars[0]=[400,405,150,240];
loss.bars[59]=[240,240,240,240];
const later=trade(1);
later.t=650;
const day={date:'2026-10-27',contract:'ES 12-26',signals:[loss,later]};
assert.equal(run([day],baseline).length,1);
assert.equal(run([day],{...baseline,stop:20}).length,2);
assert.equal(run([day],baseline,10)[0].net,-2040);
assert.equal(stats(run([day],baseline)).net,-1428);
assert.equal(blockStress([day],[]),null);
assert.equal(blockStress([day],[],3,1,1).median,0);
