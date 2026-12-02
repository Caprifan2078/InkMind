/* Real pen geometry arranged into an artificial two-column page.
 * This is layout regression, NOT recognition accuracy or a natural page corpus.
 */
'use strict';
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const h=fs.readFileSync('app/src/main/assets/index.html','utf8');
const a=h.indexOf('function inkBounds('),b=h.indexOf('// Deliberately conservative:',a);
assert.ok(a>=0&&b>a);
const segment=vm.runInNewContext(h.slice(a,b)+'\nsegmentInk');
const rows=fs.readFileSync(process.argv[2],'utf8').trim().split('\n').map(JSON.parse);
const words=['ещё','булок','французских','мягких'],page=[],owner=new Map();
for(let i=0;i<words.length;i++){
 const word=words[i],sample=rows.find(r=>r.id==='w_0_1/'+word&&r.kind==='human');
 assert.ok(sample,'Missing pinned source sample: '+word);
 const pts=sample.strokes.flat(),xs=pts.map(p=>p[0]),ys=pts.map(p=>p[1]);
 const xmin=Math.min(...xs),xmax=Math.max(...xs),ymin=Math.min(...ys),ymax=Math.max(...ys);
 const scale=Math.min(260/Math.max(1,xmax-xmin),32/Math.max(1,ymax-ymin)),ox=i%2?460:30,oy=i>=2?125:30;
 for(const stroke of sample.strokes){
  const moved={tool:'pen',points:stroke.map(p=>[(p[0]-xmin)*scale+ox,(p[1]-ymin)*scale+oy,p[2]+i*100000])};
  page.push(moved);owner.set(moved,word);
 }
}
const before=segment(page,'lines',800),after=segment(page,'columns',800);
const groups=lines=>Array.from(lines,l=>Array.from(new Set(l.strokes.map(s=>owner.get(s)))));
assert.deepEqual(groups(before),[['ещё','булок'],['французских','мягких']]);
assert.deepEqual(groups(after),[['ещё'],['французских'],['булок'],['мягких']]);
const all=after.flatMap(l=>l.strokes);
assert.equal(all.length,page.length);assert.equal(new Set(all).size,page.length);
assert.equal(after.map(l=>l.column).join(','),'1,1,2,2');
console.log(JSON.stringify({scope:'Genuine word traces arranged in artificial layout; no OCR claim',samples:4,points:page.reduce((n,s)=>n+s.points.length,0),strokes:page.length,before:groups(before),after:groups(after),all_strokes_preserved:true}));
