/* Experimental template retrieval, NOT an open-vocabulary recognizer.
 * No fonts, OCR strings, or generated handwriting used as geometry.
 * Descriptors use equidistant arc-length samples, aspect ratio, tangents and
 * stroke boundaries. The training collection is explicit, never automatic.
 */
'use strict';
const POINTS=48,MAX_STROKES=24;
function descriptor(strokes, budget=POINTS){
 if(!Array.isArray(strokes)||!strokes.length||strokes.length>MAX_STROKES)return null;
 let xmin=Infinity,xmax=-Infinity,ymin=Infinity,ymax=-Infinity,n=0;
 const curves=[];
 for(const raw of strokes){
  const pts=Array.isArray(raw)?raw:raw.points;
  if(!Array.isArray(pts)||!pts.length)return null;
  let length=0,arc=[0];
  for(let i=0;i<pts.length;i++){
   const p=pts[i];if(++n>100000||!Array.isArray(p)||!Number.isFinite(p[0])||!Number.isFinite(p[1]))return null;
   xmin=Math.min(xmin,p[0]);xmax=Math.max(xmax,p[0]);ymin=Math.min(ymin,p[1]);ymax=Math.max(ymax,p[1]);
   if(i){length+=Math.hypot(p[0]-pts[i-1][0],p[1]-pts[i-1][1]);arc.push(length)}
  }
  curves.push({pts,length,arc});
 }
 const w=xmax-xmin,h=ymax-ymin,scale=Math.max(w,h);
 if(!Number.isFinite(scale)||scale<1)return null;
 const min=curves.map(c=>c.pts.length>1&&c.length>0?2:1),minimum=min.reduce((a,b)=>a+b,0);
 if(minimum>budget)return null;
 const weight=curves.reduce((a,c)=>a+c.length,0);
 if(!weight)return null;
 const ideal=curves.map(c=>(budget-minimum)*c.length/weight),sizes=ideal.map((v,i)=>min[i]+Math.floor(v));
 const left=budget-sizes.reduce((a,b)=>a+b,0);
 for(const i of ideal.map((v,i)=>i).sort((a,b)=>(ideal[b]%1)-(ideal[a]%1)||a-b).slice(0,left))sizes[i]++;
 const out=[];
 for(let i=0;i<curves.length;i++){
  const {pts,arc,length}=curves[i],size=sizes[i];let j=0;
  for(let k=0;k<size;k++){
   const at=k*length/Math.max(1,size-1);
   while(j<pts.length-2&&arc[j+1]<at)j++;
   let a=pts[j],b=pts[Math.min(j+1,pts.length-1)],f=arc[j+1]>arc[j]?(at-arc[j])/(arc[j+1]-arc[j]):0;
   f=Math.max(0,Math.min(1,f));
   const dx=b[0]-a[0],dy=b[1]-a[1],norm=Math.hypot(dx,dy);
   out.push([(a[0]+dx*f-xmin)/scale,(a[1]+dy*f-ymin)/scale,norm?dx/norm:0,norm?dy/norm:0,k===0?1:0]);
  }
 }
 return {points:out,aspect:Math.log((w+1e-6)/(h+1e-6)),strokes:curves.length};
}
function distance(a,b,band=8){
 if(!a||!b||a.points.length!==b.points.length)return Infinity;
 const n=a.points.length;
 let prev=new Float64Array(n+1),cur=new Float64Array(n+1);prev.fill(Infinity);prev[0]=0;
 for(let i=1;i<=n;i++){
  cur.fill(Infinity);
  for(let j=Math.max(1,i-band);j<=Math.min(n,i+band);j++){
   const x=a.points[i-1],y=b.points[j-1];
   const cost=(x[0]-y[0])**2+(x[1]-y[1])**2+.025*((x[2]-y[2])**2+(x[3]-y[3])**2)+.018*Math.abs(x[4]-y[4]);
   cur[j]=cost+Math.min(prev[j-1],prev[j]+.001,cur[j-1]+.001);
  }
  [prev,cur]=[cur,prev];
 }
 return prev[n]/n+.004*Math.min(6,Math.abs(a.aspect-b.aspect))+.002*Math.abs(a.strokes-b.strokes);
}
function rank(query,templates){
 const byWord=new Map();
 for(const t of templates){
  const d=distance(query,t.features);
  const old=byWord.get(t.word);
  if(!old||d<old.distance)byWord.set(t.word,{word:t.word,distance:d});
 }
 return [...byWord.values()].filter(x=>Number.isFinite(x.distance)).sort((a,b)=>a.distance-b.distance||a.word.localeCompare(b.word));
}
function suggest(query,templates,maxDistance,minMargin){
 const items=rank(query,templates),first=items[0],second=items[1];
 // A single stored word cannot establish an unknown-word rejection margin.
 if(!first||!second||first.distance>maxDistance||second.distance-first.distance<minMargin)return null;
 return first;
}
function selftest(){
 const assert=require('node:assert/strict');
 const a=[[[0,0],[4,0],[8,0],[8,8]],[[3,-3]]];
 const b=a.map(s=>s.map(p=>[p[0]*2+30,p[1]*2-10]));
 const c=[[[0,0],[0,8],[8,8],[8,0]],[[3,-3]]];
 const dense=[[[0,0],[2,0],[4,0],[6,0],[8,0],[8,4],[8,8]],[[3,-3]]];
 const da=descriptor(a),db=descriptor(b),dc=descriptor(c);
 assert.equal(da.points.length,POINTS);
 assert.equal(da.points.filter(p=>p[4]).length,2);
 assert.ok(distance(da,db)<1e-8);
 assert.ok(distance(da,dc)>distance(da,db));
 assert.ok(distance(da,descriptor(dense))<.003);
 assert.equal(descriptor([[[NaN,0]]]),null);
 assert.equal(descriptor([]),null);
 assert.equal(descriptor(Array.from({length:25},()=>[[1,2]])),null);
 assert.equal(descriptor([[[0,0],[0,0]]]),null);
 assert.equal(suggest(da,[{word:'a',features:da}],1,0),null);
 assert.equal(suggest(da,[{word:'a',features:da},{word:'b',features:dc}],.1,.001).word,'a');
 assert.equal(suggest(da,[{word:'a',features:da},{word:'b',features:da}],1,.001),null);
 console.log('PASS: 12 trajectory retrieval checks; shape fixtures, not OCR accuracy');
}
if(require.main===module)selftest();
module.exports={descriptor,distance,rank,suggest,selftest};
