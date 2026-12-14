const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm')
const ui={}
const canvas=new Proxy({},{get:()=>()=>{}})
const page={document:{getElementById(id){
  return ui[id]??={value:id==='filter'?'all':'',getContext:()=>canvas,clientWidth:1000,clientHeight:480,add(){},replaceChildren(){}}
}},Option:function(a,b){this.name=a;this.value=b},devicePixelRatio:1,window:{}}
const code=fs.readFileSync(process.argv[2],'utf8').split('<script>')[1].split('</script>')[0]
vm.runInNewContext(code,page)
assert.equal(ui.count.textContent,'1 / 770 sessions')
for(const [name,n] of [['short',93],['long',79],['high',317],['low',245]]){
 ui.filter.value=name;ui.filter.onchange()
 assert.equal(ui.count.textContent,'1 / '+n+' sessions')
 for(const stage of ['open','approach','cross','full'])ui[stage].onclick()
 if(name==='short'){
  ui.day.value=vm.runInNewContext("group.findIndex(x=>x[0]==='2025-11-20')",page)
  ui.day.onchange()
  assert.ok(ui.stats.textContent.includes('3,795.00'))
 }
 ui.next.onclick();ui.prev.onclick()
}
console.log('Viewer data, filters, navigation and example P&L passed')
