const fs=require('node:fs');
const path=require('node:path');
function run(html){
 const check=(v,m)=>{if(!v)throw Error(m)};
 const src=html.slice(html.indexOf('const InkGeometry ='),html.indexOf('// END INK GEOMETRY'));
 const g=Function(src+';return InkGeometry')();
 const reference=(strokes,path,markerOnly,stats)=>{let a=strokes;for(let i=0;i<path.length;i++){stats.scanned=(stats.scanned||0)+a.length;a=g.erase(a,path[i-1]||path[i],path[i],markerOnly)}return a};
 const batch=(strokes,path,markerOnly,stats)=>g.erasePath?g.erasePath(strokes,path,markerOnly,stats):reference(strokes,path,markerOnly,stats);
 const same=(a,b)=>a.length===b.length&&a.every((v,i)=>v===b[i]);
 let seed=1234567;const rand=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296};
 const strokes=Array.from({length:10000},(_,i)=>{const x=(i%100)*40,y=Math.floor(i/100)*40;return {id:i,tool:i%3===0?'marker':'pen',width:1+i%12,points:[[x,y],[x+5,y+5],[x+10,y-2]]}});
 const path=Array.from({length:32},(_,i)=>[200+i*2,200+i%3]);
 const oldStats={scanned:0,candidates:0,segments:0},newStats={scanned:0,candidates:0,segments:0};
 let a=reference(strokes,path,false,oldStats),b=batch(strokes,path,false,newStats);
 check(same(a,b),'Sweep changed removed strokes');check(newStats.scanned===10000,'Page scanned repeatedly: '+newStats.scanned);
 check(batch(strokes,[[5000,5000]],false,{})===strokes,'Unchanged result allocated');
 let cases=0;
 for(let i=0;i<300;i++){
  const group=Array.from({length:200},(_,j)=>{const x=rand()*400,y=rand()*400;return {id:j,tool:j%2?'pen':'marker',width:1+rand()*11,points:[[x,y],[x+rand()*40,y+rand()*40],[x-rand()*20,y+rand()*20]]}});
  const path=Array.from({length:1+Math.floor(rand()*20)},()=>[rand()*450,rand()*450]);
  for(const marker of [false,true]){check(same(reference(group,path,marker,{candidates:0,segments:0}),batch(group,path,marker,{})),'Random sweep mismatch '+i);cases++}
 }
 check(batch(strokes,[],false,{})===strokes,'Empty path changed page');
 return {cases,oldScans:oldStats.scanned,newScans:newStats.scanned,removed:strokes.length-b.length};
}
console.log('Eraser batch regression passed',run(fs.readFileSync(path.join(__dirname,'../app/src/main/assets/index.html'),'utf8')));
