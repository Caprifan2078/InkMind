const fs=require('node:fs'),assert=require('node:assert/strict'),vm=require('node:vm');
const html=fs.readFileSync('app/src/main/assets/index.html','utf8');
const start=html.indexOf('function inkBounds('),end=html.indexOf('// Deliberately conservative',start);
assert(start>=0&&end>start);
const context=vm.createContext({});
vm.runInContext(html.slice(start,end)+';this.actual=smartRecognitionBands;this.norm=normalizeRecognitionLine;this.segment=segmentInk;',context);
function referenceBands(items){
 if(!items.length)return [];
 const heights=items.filter(x=>x.h>=7).map(x=>x.h),typical=Math.max(8,median(heights));
 const gap=Math.max(4,typical*.45);
 let bands=[];
 const add=(g,x)=>{g.items.push(x);g.y0=Math.min(g.y0,x.y0);g.y1=Math.max(g.y1,x.y1);g.x0=Math.min(g.x0,x.x0);g.x1=Math.max(g.x1,x.x1);g.strong=g.strong||x.h>=typical*.5};
 for(const x of items.slice().sort((a,b)=>a.y0-b.y0||a.i-b.i)){
  let g=bands.at(-1);
  if(!g||x.y0-g.y1>gap){g={items:[],y0:x.y0,y1:x.y1,x0:x.x0,x1:x.x1,strong:false};bands.push(g)}
  add(g,x)
 }
 const join=(a,b)=>{for(const x of b.items)add(a,x);return a};
 // Join punctuation-only islands to the closest neighboring band.
 for(let i=0;i<bands.length&&bands.length>1;){
  const g=bands[i];
  if(g.strong&&g.y1-g.y0>=typical*.65){i++;continue}
  let left=i?g.y0-bands[i-1].y1:Infinity,right=i+1<bands.length?bands[i+1].y0-g.y1:Infinity;
  if(left<=right){join(bands[i-1],g);bands.splice(i,1);i=Math.max(0,i-1)}
  else{join(g,bands[i+1]);bands.splice(i+1,1)}
 }
 // Disjoint horizontal fragments are more likely a slanted single line
 // than two independently written rows. Merge rather than guess.
 let out=[];
 for(const g of bands){
  const prev=out.at(-1);
  if(prev){
   const overlap=Math.min(prev.x1,g.x1)-Math.max(prev.x0,g.x0);
   const minWidth=Math.max(1,Math.min(prev.x1-prev.x0,g.x1-g.x0));
   if(overlap<minWidth*.2){join(prev,g);continue}
  }
  out.push(g)
 }
 return out.map(g=>g.items.sort((a,b)=>a.i-b.i).map(x=>x.s));
}

function median(a){let b=a.slice().sort((x,y)=>x-y);return b.length?b[Math.floor(b.length/2)]:24}
let seed=246813579;const rand=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296);
function fixture(n){return Array.from({length:n},(_,i)=>{const x0=Math.floor(rand()*600),y0=Math.floor(rand()*1000),w=Math.floor(rand()*80),h=Math.floor(rand()*50);return {i,s:i,x0,y0,x1:x0+w,y1:y0+h,h}})}
for(let i=0;i<5000;i++){
 const a=fixture(i%100),before=JSON.stringify(a),r=context.actual(a);
 assert.equal(JSON.stringify(r),JSON.stringify(referenceBands(a)),'grouping parity '+i);
 assert.equal(JSON.stringify(a),before,'input mutated');
 assert.equal(new Set(r.flat()).size,a.length,'lost or duplicate strokes');
}
const dots=Array.from({length:20000},(_,i)=>({i,s:i,x0:0,x1:0,y0:i*20,y1:i*20,h:0}));
const startMs=performance.now(),groups=context.actual(dots);
assert.equal(groups.length,1);assert.equal(groups[0].length,20000);
assert.equal(new Set(groups[0]).size,20000);
console.log('PASS 5000 differential fixtures; 20000 isolated dots in '+(performance.now()-startMs).toFixed(1)+' ms');
const points=Array.from({length:100000},(_,i)=>[i%1000,Math.floor(i/1000),1700000000000+i,.5]);
const original=JSON.stringify(points),n=context.norm([{tool:'pen',points}]);
assert.equal(n.strokes[0].points.length,100000);assert.equal(n.strokes[0].points[99999][2],99999);assert.equal(JSON.stringify(points),original);
assert(n.width>0&&n.width<=1000000&&n.height>0);
console.log('PASS 100000 normalization points; source unchanged');
