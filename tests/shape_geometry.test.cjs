const fs=require('node:fs');
const path=require('node:path');
function run(html){
 const check=(v,m)=>{if(!v)throw Error(m)};
 const start=html.indexOf('function shapeAt('),end=html.indexOf('\ncanvas.onpointerdown',start);
 const source=html.slice(html.indexOf('function shapeCanCommit(')>=0?html.indexOf('function shapeCanCommit('):start,end);
 const api=Function('uid','color','pageSize','curPage',source+';return {shapeAt,shapeCanCommit:typeof shapeCanCommit==="function"?shapeCanCommit:(a,b,k)=>{const o=shapeAt(a,b,k);return o.w>4||o.h>4},lineEndpoints:typeof lineEndpoints==="function"?lineEndpoints:(o)=>[o.reverseX?o.w-1:1,o.reverseY?o.h-1:1,o.reverseX?1:o.w-1,o.reverseY?1:o.h-1],canAddObject:typeof canAddObject==="function"?canAddObject:null}')(()=> 'id','#123456',()=>({w:800,h:1000}),()=>({}));
 check(api.shapeAt([20,20],[120,20],'arrow').h>=16,'Horizontal arrowhead clipped by one-pixel bounds');
 check(api.shapeCanCommit([20,20],[120,20],'line'),'Horizontal line rejected');
 check(api.shapeCanCommit([20,20],[20,120],'arrow'),'Vertical arrow rejected');
 check(!api.shapeCanCommit([20,20],[120,20],'rect'),'Invalid rectangle accepted');
 check(!api.shapeCanCommit([20,20],[20,20],'arrow'),'Empty arrow accepted');
 let cases=0;
 for(const kind of ['line','arrow'])for(let i=0;i<2000;i++){
   const a=[(i*37)%801,(i*53)%1001],b=i%3===0?[a[0],(i*71)%1001]:i%3===1?[(i*89)%801,a[1]]:[(i*89)%801,(i*71)%1001];
   const o=api.shapeAt(a,b,kind),e=api.lineEndpoints(o);
   check(o.x>=0&&o.y>=0&&o.x+o.w<=800&&o.y+o.h<=1000,'Out of bounds');
   check(o.linePoints.every(v=>Number.isFinite(v)&&v>=0&&v<=1),'Invalid fractions');
   check(Math.abs(o.x+e[0]-a[0])<1e-8&&Math.abs(o.y+e[1]-a[1])<1e-8&&Math.abs(o.x+e[2]-b[0])<1e-8&&Math.abs(o.y+e[3]-b[1])<1e-8,'Endpoint changed');
   cases++;
 }
 check(api.lineEndpoints({w:100,h:50,reverseX:true,reverseY:false}).join(',')==='99,1,1,49','Legacy endpoint changed');
 check(api.canAddObject({objects:Array(499)})&&!api.canAddObject({objects:Array(500)}),'Object limit');
 return {cases};
}
console.log('Shape regression passed',run(fs.readFileSync(path.join(__dirname,'../app/src/main/assets/index.html'),'utf8')));
